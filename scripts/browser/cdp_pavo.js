// Pavo 自动提交/轮询（CDP 版）。替代原 browser_* MCP 版 pavo_image.js / pavo_submit.js。
// 用法：
//   node cdp_pavo.js submit-image <cfg.json>
//   node cdp_pavo.js poll-image  <convId> [outDir]
//   node cdp_pavo.js submit-video <cfg.json>
//   node cdp_pavo.js poll-video  <convId> [outDir]
// cfg.json: { prompt, refs:[...], ratio, res, dur, imgs:[...], n }
const fs = require('fs');
const path = require('path');
const cdp = require('./cdp');
const sleep = cdp.sleep;

const FIRE = "['pointerdown','mousedown','mouseup','click','touchstart'].forEach(e=>n.dispatchEvent(new MouseEvent(e,{bubbles:true,cancelable:true,view:window})))";

function exact(txt) {
  return "Array.from(document.querySelectorAll('button,li,div,span')).filter(b=>(b.textContent||'').trim()===" + JSON.stringify(txt) + ").forEach(n=>{" + FIRE + "});'ok'";
}
function contains(txt) {
  return "Array.from(document.querySelectorAll('button,li,div,span')).filter(b=>(b.textContent||'').indexOf(" + JSON.stringify(txt) + ")>=0).forEach(n=>{" + FIRE + "});'ok'";
}

// ---- 页面激活 + 真实鼠标点击 ----
// Pavo 前端（antd popover）在标签页 document.hidden=true 时会停在 opacity:0：
// 面板文本在 DOM 里但看不见、点不动。必须先激活页面，再用真实 Input 事件点。
async function activate(s) {
  // 若 Edge 窗口被最小化，渲染器会被节流：antd 弹层的入场动画会永远停在「起始帧」
  // （opacity:0、尺寸 0），导致比例/分辨率选项点不到。先尝试把窗口恢复为 normal。
  try {
    const w = await s.send('Browser.getWindowForTarget', s._tabId ? { targetId: s._tabId } : {});
    // 无论当前是否 normal，都强制设一次：窗口被 OS 压回 minimized 时 antd 弹层会冻在 opacity:0
    if (w && w.windowId) {
      await s.send('Browser.setWindowBounds', { windowId: w.windowId,
        bounds: { left: 0, top: 0, width: 1280, height: 960, windowState: 'normal' } }).catch(() => {});
      await sleep(700);
    }
  } catch (e) {}
  await s.send('Page.bringToFront').catch(() => {});
  await s.send('Emulation.setFocusEmulationEnabled', { enabled: true }).catch(() => {});
  await s.send('Page.setWebLifecycleState', { state: 'active' }).catch(() => {});
  await sleep(700);
}
// 选模式（图片生成/视频生成）：真实鼠标点击 + 等弹层真正渲染 + 多次重试
// 关键：每次点击前后都强制窗口 normal，否则 antd 弹层停在 opacity:0，选项永远是空的
async function pickMode(s, label, L) {
  const SCOPE = '.ant-select-dropdown .ant-select-item-option,.ant-select-dropdown [role=option],.ant-select-item-option';
  const key = async (k, code, vk) => {
    await s.send('Input.dispatchKeyEvent', { type: 'keyDown', key: k, code, windowsVirtualKeyCode: vk }).catch(() => {});
    await sleep(90);
    await s.send('Input.dispatchKeyEvent', { type: 'keyUp', key: k, code, windowsVirtualKeyCode: vk }).catch(() => {});
  };
  for (let a = 1; a <= 6; a++) {
    await activate(s);
    const sel = await rectSel(s, '.intelli-input-select--primary .ant-select-selector');
    if (!sel) { L.push('modeSel=none#' + a); await sleep(1200); continue; }
    await mClick(s, sel.x, sel.y);
    // 注意：这里不能再调 activate()——重设窗口尺寸会让刚打开的 antd 弹层立刻收起
    await sleep(1500);
    let opt = null;
    for (let k = 0; k < 8; k++) {
      opt = await rectTxt(s, label, SCOPE);
      if (opt) break;
      await sleep(800);
    }
    L.push('modeTry' + a + '=' + JSON.stringify(opt));
    if (opt) {
      await mClick(s, opt.x, opt.y);
      await sleep(1800);
      const cur = await s.eval("Array.from(document.querySelectorAll('.intelli-input-select')).map(n=>n.textContent.trim()).join('|')");
      L.push('modeNow=' + cur);
      if (String(cur).indexOf(label) >= 0) return true;
    }
    // 键盘兜底：下拉项顺序固定为 剧情短片 / Agent / 图片生成 / 视频生成，
    // 当前默认停在最后一项「视频生成」，上移一格 + 回车即「图片生成」
    await key('ArrowUp', 'ArrowUp', 38);
    await sleep(600);
    await key('Enter', 'Enter', 13);
    await sleep(1800);
    let cur2 = await s.eval("Array.from(document.querySelectorAll('.intelli-input-select')).map(n=>n.textContent.trim()).join('|')");
    L.push('modeKey#' + a + '=' + cur2);
    if (String(cur2).indexOf(label) >= 0) return true;
    await key('Escape', 'Escape', 27);
    await sleep(800);
    // 页面可能没 hydrate 完：整页重载后再来一轮
    await s.send('Page.reload', { ignoreCache: true }).catch(() => {});
    await sleep(Number(process.env.RELOAD_WAIT || 18000));
    await activate(s);
  }
  return false;
}

async function mClick(s, x, y) {
  await s.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', clickCount: 0 });
  await sleep(220);
  await s.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
  await sleep(120);
  await s.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
  await sleep(450);
}
async function rectSel(s, sel) {
  const r = await s.eval("(function(){var n=document.querySelector(" + JSON.stringify(sel) + ");if(!n)return '';var r=n.getBoundingClientRect();return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});})()");
  return r ? JSON.parse(r) : null;
}
// 在 scope 内取「文本以 txt 开头且可见」的最小元素中心（模型选项带描述后缀）
async function rectPre(s, txt, scope) {
  const sc = scope || 'button,li,div,span,label,a';
  const r = await s.eval("(function(){var t=" + JSON.stringify(String(txt).toLowerCase()) + ";var ns=Array.from(document.querySelectorAll(" + JSON.stringify(sc) + ")).filter(b=>{var q=(b.textContent||'').trim().toLowerCase();var rr=b.getBoundingClientRect();return q.indexOf(t)===0&&rr.width>4&&rr.height>4;});if(!ns.length)return '';ns.sort(function(a,b){var ra=a.getBoundingClientRect(),rb=b.getBoundingClientRect();return ra.width*ra.height-rb.width*rb.height;});var n=ns[0];var r=n.getBoundingClientRect();return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});})()");
  return r ? JSON.parse(r) : null;
}
// 选视频模型：.intelli-input-select 第 2 个（index 1）是模型下拉
// 该下拉是 max-height 虚拟列表，屏幕外的选项 getBoundingClientRect 有值但被裁掉、点不到，
// 必须先滚动 .rc-virtual-list-holder 让目标项进入可视区，再用真实鼠标点击。
async function pickVideoModel(s, label, L) {
  const probe = async () => s.eval("(function(){var ds=Array.from(document.querySelectorAll('.ant-select-dropdown')).filter(function(d){var st=getComputedStyle(d);return st.display!=='none'&&Number(st.opacity)>0.1;});if(!ds.length)return 'NODROP';var d=ds[ds.length-1];var h=d.querySelector('.rc-virtual-list-holder')||d;var opts=Array.from(d.querySelectorAll('.ant-select-item-option,[role=option]'));var o=opts.filter(function(x){var t=(x.textContent||'').trim();var l=" + JSON.stringify(String(label)) + ";return t.indexOf(l)===0;}).sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;})[0];if(!o)return 'NOOPT';var hr=h.getBoundingClientRect(),or=o.getBoundingClientRect();return JSON.stringify({hTop:Math.round(hr.top),hBot:Math.round(hr.bottom),x:Math.round(or.left+or.width/2),y:Math.round(or.top+or.height/2),scroll:Math.round(h.scrollTop)});})()");
  const scrollTo = async (delta) => s.eval("(function(){var ds=Array.from(document.querySelectorAll('.ant-select-dropdown')).filter(function(d){var st=getComputedStyle(d);return st.display!=='none'&&Number(st.opacity)>0.1;});if(!ds.length)return 'NODROP';var h=ds[ds.length-1].querySelector('.rc-virtual-list-holder');if(!h)return 'NOHOLDER';h.scrollTop=Math.max(0,h.scrollTop+(" + delta + "));return 'S'+h.scrollTop;})()");
  for (let a = 1; a <= 4; a++) {
    await activate(s);
    const selRaw = await s.eval("(function(){var n=document.querySelectorAll('.intelli-input-select')[1];if(!n)return '';var b=n.querySelector('.ant-select-selector');if(!b)return '';var r=b.getBoundingClientRect();return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});})()");
    if (!selRaw) { L.push('modelSel=none#' + a); await sleep(1200); continue; }
    const sel = JSON.parse(selRaw);
    await mClick(s, sel.x, sel.y);
    await sleep(1500);
    let info = null, raw = '';
    for (let k = 0; k < 6; k++) {
      raw = await probe();
      if (String(raw).indexOf('{') === 0) { info = JSON.parse(raw); break; }
      await sleep(700);
    }
    L.push('modelProbe#' + a + '=' + raw);
    if (info) {
      // 滚动到可视区：目标项中心落在 holder 上下边界内
      for (let k = 0; k < 5; k++) {
        if (info.y > info.hTop + 8 && info.y < info.hBot - 8) break;
        const dy = info.y - Math.round((info.hTop + info.hBot) / 2);
        const r = await scrollTo(dy);
        L.push('modelScroll=' + r);
        await sleep(900);
        raw = await probe();
        if (String(raw).indexOf('{') !== 0) break;
        info = JSON.parse(raw);
      }
    }
    if (info) {
      L.push('modelClick=' + JSON.stringify(info));
      await mClick(s, info.x, info.y);
      await sleep(1800);
      const cur = await s.eval("Array.from(document.querySelectorAll('.intelli-input-select')).map(n=>n.textContent.trim()).join('|')");
      L.push('modelNow=' + cur);
      const ccur = String(cur).toLowerCase(), lcur = String(label).toLowerCase();
      if (ccur.indexOf(lcur) >= 0 && (ccur.indexOf('flash') < 0 || lcur.indexOf('flash') >= 0)) return true;
    }
    await s.send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 }).catch(() => {});
    await sleep(900);
  }
  return false;
}
// 在 scope 内取「文本完全相等且可见」的最小元素中心（避免命中工具栏同名标签）
async function rectTxt(s, txt, scope) {
  const sc = scope || 'button,li,div,span,label,a';
  const r = await s.eval("(function(){var t=" + JSON.stringify(String(txt).toLowerCase()) + ";var ns=Array.from(document.querySelectorAll(" + JSON.stringify(sc) + ")).filter(b=>{var q=(b.textContent||'').trim().toLowerCase();var rr=b.getBoundingClientRect();return q===t&&rr.width>4&&rr.height>4;});if(!ns.length)return '';ns.sort(function(a,b){var ra=a.getBoundingClientRect(),rb=b.getBoundingClientRect();return ra.width*ra.height-rb.width*rb.height;});var n=ns[0];var r=n.getBoundingClientRect();return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});})()");
  return r ? JSON.parse(r) : null;
}
const POP_SCOPE = '.ant-popover button,.ant-popover li,.ant-popover label,.ant-popover [role=option]';
const settingsStr = s => s.eval("document.querySelector('#dle_setting')?document.querySelector('#dle_setting').innerText.replace(/\\n/g,''):''");
// 时长控件已从按钮列表改成 range slider（aria-label=时长，min=4 max=12 step=1）：
// 用原生 value setter + 派发 input/change 事件驱动 React 受控组件。
async function setDurSlider(s, dur, L) {
  const r = await s.eval("(function(){var i=document.querySelector('input[type=range][aria-label=\"\\u65f6\\u957f\"]');if(!i)return 'NOSLIDER';var mn=parseFloat(i.min),mx=parseFloat(i.max),v=" + JSON.stringify(dur) + ";if(isNaN(mn)||isNaN(mx)||v<mn||v>mx)return 'RANGE ' + mn + '-' + mx;var setter=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;setter.call(i,String(v));i.dispatchEvent(new Event('input',{bubbles:true}));i.dispatchEvent(new Event('change',{bubbles:true}));return 'SET ' + v;})()");
  L.push('durSlider=' + r);
  await sleep(700);
  return String(r).indexOf('SET') === 0;
}
// 打开设置面板→点比例/时长/分辨率→关闭；返回回读到的设置串
async function applySettings(s, ratio, dur, res, L) {
  const btn = await rectSel(s, '#dle_setting');
  if (!btn) { L.push('settingsBtn=none'); return ''; }
  const popVis = async () => Number(await s.eval("Array.from(document.querySelectorAll('.ant-popover')).filter(n=>{const st=getComputedStyle(n);const r=n.getBoundingClientRect();return st.display!=='none'&&Number(st.opacity)>0.1&&r.height>10}).length")) || 0;
  const open = async () => {
    for (let a = 1; a <= 5; a++) {
      await mClick(s, btn.x, btn.y);
      await sleep(1100);
      if (await popVis() > 0) return true;
    }
    return false;
  };
  const pick = async (t) => {
    for (let k = 0; k < 8; k++) {
      const c = await rectTxt(s, t, POP_SCOPE);
      if (c) { await mClick(s, c.x, c.y); await sleep(900); return true; }
      await sleep(600);
    }
    return false;
  };
  let opened = await open();
  L.push('settingsOpen=' + opened);
  if (!opened) {
    await s.send('Page.reload', { ignoreCache: true }).catch(() => {});
    await sleep(Number(process.env.RELOAD_WAIT || 18000));
    await activate(s);
    opened = await open();
    L.push('settingsOpenRetry=' + opened);
  }
  if (!opened) return '';
  const durBySlider = await setDurSlider(s, dur, L);
  const okRatio = await pick(ratio);
  const okRes = await pick(res);
  if (!durBySlider) await pick(dur + 's');
  await mClick(s, btn.x, btn.y); await sleep(800);
  const setStr = await settingsStr(s);
  L.push('settingsPick r=' + okRatio + ' res=' + okRes + ' setStr=' + setStr);
  // 设置按钮可能只显示图标、回读为空：此时以「选项确实点到」为准
  return setStr || (okRatio && okRes ? ratio + dur + 's' + res : '');
}
// 真实点击发送；返回点击后的 location.href（含 conversationId）
async function sendReal(s, L) {
  L = L || [];
  // 发送键在参考图仍在处理时会保持 disabled：轮询等待它可用，最多约 40s
  for (let a = 1; a <= 20; a++) {
    const r = await s.eval("(function(){var b=Array.from(document.querySelectorAll('button')).find(x=>(x.getAttribute('aria-label')||'')==='\u53d1\u9001');if(!b)return '';var r=b.getBoundingClientRect();return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2),dis:!!b.disabled});})()");
    if (!r) { if (a % 5 === 0) L.push('sendBtn=none#' + a); await sleep(2000); continue; }
    const o = JSON.parse(r);
    if (o.dis) { if (a % 5 === 0) L.push('sendBtn=disabled#' + a); await sleep(2000); continue; }
    await mClick(s, o.x, o.y);
    await sleep(7000);
    const href = await s.eval('location.href');
    if (String(href).indexOf('conversationId') >= 0) { L.push('sendBtn=ok#' + a); return href; }
    L.push('sendRetry#' + a);
    await sleep(3000);
  }
  return '';
}
// 文件输入控件常驻：直接把参考图注入即可（无需走 @/资产 菜单）
async function uploadDirect(s, files, L) {
  // 每次尝试都重新取 nodeId：模式切换/重渲染会让旧 nodeId 失效（Could not find node with given id）
  const findInput = async () => {
    const doc = await s.send('DOM.getDocument', { depth: -1, pierce: true });
    const q = await s.send('DOM.querySelectorAll', { nodeId: doc.root.nodeId, selector: 'input[type=file]' });
    return (q && q.nodeIds && q.nodeIds.length) ? q.nodeIds[q.nodeIds.length - 1] : null;
  };
  // 上传成功的判据：composer 里出现本地预览图（blob: / data:），不随页面重渲染抖动
  // 上传成功的判据：composer 里出现参考图缩略（本地 blob / data / 已上传到 chat_attachment）
  const cnt = async () => Number(await s.eval("Array.from(document.querySelectorAll('img')).filter(i=>/^blob:/.test(i.src)||/^data:/.test(i.src)||i.src.indexOf('chat_attachment')>=0).length")) || 0;
  for (let a = 0; a < 4; a++) {
    const nodeId = await findInput();
    if (!nodeId) { L.push('noFileInput#' + a); await sleep(1500); continue; }
    const b = await cnt();
    try { await s.send('DOM.setFileInputFiles', { nodeId, files }); }
    catch (e) { L.push('uploadErr#' + a + '=' + e.message); await sleep(1500); continue; }
    await sleep(7000);
    const a2 = await cnt();
    L.push('uploadAttempt' + a + ' blob=' + b + '->' + a2);
    if (a2 >= files.length) return true;
  }
  return false;
}

async function getWorkTab(excludeId) {
  // 每次提交都用**全新标签页**：复用旧标签会让 Pavo 的 SPA 状态累积，
  // 表现为模式选择弹层点不开（modeTry=null）、设置面板不展开。
  // 先开新标签、再关旧标签：否则关掉最后一个标签页会让 Edge 直接退出（CDP 端口消失）
  const tabs = await cdp.listTabs();
  const stale = tabs.filter(x => x.type === 'page' && /pavo-ai\.cn/.test(x.url || '') && x.id !== excludeId);
  const t = await cdp.newTab('https://app.pavo-ai.cn/');
  for (const x of stale) { if (x.id !== t.id) { try { await cdp.closeTab(x.id); } catch (e) {} } }
  await sleep(800);
  const s = await cdp.connectTab(t);
  s._tabId = t.id;
  return { s, tab: t };
}

async function closeExtras() {
  const tabs = await cdp.listTabs();
  const pages = tabs.filter(t => t.type === 'page');
  const pavo = pages.filter(t => /pavo-ai\.cn/.test(t.url || ''));
  // 页面全关完会让 Edge 退出：至少留一个 Pavo 页
  if (!pavo.length) { try { await cdp.newTab('https://app.pavo-ai.cn/'); } catch (e) {} }
  for (const t of pages) {
    if (!/pavo-ai\.cn/.test(t.url || '')) { await cdp.closeTab(t.id).catch(() => {}); }
  }
}

async function navHome(s) {
  // 新标签本来就落在首页：再 navigate 一次会让 SPA 重新挂载，模式下拉弹层变得点不开。
  // 只有当前不在首页时才跳转；随后等 composer 真正渲染出来再返回。
  const href = String(await s.eval('location.href') || '');
  if (!/^https:\/\/app\.pavo-ai\.cn\/?(\?|#|$)/.test(href)) {
    await s.send('Page.navigate', { url: 'https://app.pavo-ai.cn/' }).catch(() => {});
  }
  for (let i = 0; i < 24; i++) {
    const ok = await s.eval("!!document.querySelector('.intelli-input-select--primary')").catch(() => false);
    if (ok) break;
    await sleep(1500);
  }
  await sleep(Number(process.env.HOME_WAIT || 4000));
  await s.send('Page.bringToFront').catch(() => {});
  await sleep(800);
}
async function uploadAll(s, files, L) {
  const doc = await s.send('DOM.getDocument', { depth: -1, pierce: true });
  const q = await s.send('DOM.querySelectorAll', { nodeId: doc.root.nodeId, selector: 'input[type=file]' });
  if (!q.nodeIds || !q.nodeIds.length) throw new Error('no input[type=file] found');
  const nodeId = q.nodeIds[q.nodeIds.length - 1];
  L.push('fileInputs=' + q.nodeIds.length);
  const cnt = async () => { const v = await s.eval("document.querySelectorAll('img').length"); return Number(v) || -1; };
  for (let a = 0; a < 3; a++) {
    const b = await cnt();
    await s.send('DOM.setFileInputFiles', { nodeId, files });
    await sleep(6000);
    const a2 = await cnt();
    L.push('uploadAttempt' + a + ' delta=' + (a2 - b));
    if (a2 - b >= files.length) return true;
  }
  return false;
}

async function insertPrompt(s, prompt) {
  const js = "(function(){var el=document.querySelector('[contenteditable=true]');el.focus();document.execCommand('insertText',false," +
    JSON.stringify(prompt) + ");return el.innerText.length;})()";
  return s.eval(js);
}

async function send(s, L, times) {
  for (let a = 0; a < 6; a++) {
    const st = await s.eval("((b=>b?(!b.disabled):false)(Array.from(document.querySelectorAll('button')).find(x=>(x.getAttribute('aria-label')||'')==='发送')))");
    if (String(st).indexOf('true') >= 0) {
      for (let k = 0; k < times; k++) {
        await s.eval("Array.from(document.querySelectorAll('button')).filter(x=>(x.getAttribute('aria-label')||'')==='发送'&&!x.disabled).forEach(n=>{" + FIRE + "});'sent'");
        await sleep(k === times - 1 ? 7000 : 2500);
      }
      return await s.eval("location.href");
    }
    await sleep(3000);
  }
  return '';
}

async function submitImage(cfg) {
  const { s } = await getWorkTab(cfg.excludeTabId);
  const L = [];
  const ratio = cfg.ratio || '9:16';
  const res = cfg.res || '2K';
  try {
    await navHome(s);
    await activate(s);
    // 切「图片生成」：真实鼠标点击（合成 MouseEvent 在 document.hidden 下点不动弹层）
    const modeOk = await pickMode(s, '图片生成', L);
    const modeStr = await s.eval("Array.from(document.querySelectorAll('.intelli-input-select')).map(n=>n.textContent.trim()).join('|')");
    L.push('mode=' + modeStr);
    if (!modeOk || String(modeStr).indexOf('图片生成') < 0) return { ok: false, log: L, err: 'not image mode' };
    await sleep(1500);

    // 比例 + 分辨率：打开设置弹层，真实点击选项
    const setBtn = await rectSel(s, '.intelli-input-settings');
    if (setBtn) { await mClick(s, setBtn.x, setBtn.y); await sleep(1200); }
    for (const t of [ratio, res]) {
      const c = await rectTxt(s, t, POP_SCOPE);
      L.push('opt ' + t + '=' + JSON.stringify(c));
      if (c) { await mClick(s, c.x, c.y); await sleep(900); }
    }
    if (setBtn) { await mClick(s, setBtn.x, setBtn.y); await sleep(700); }
    const setStr = await s.eval("Array.from(document.querySelectorAll('.intelli-input-settings')).map(x=>x.textContent.trim()).join('|')");
    L.push('settings=' + setStr);
    if (String(setStr).indexOf(ratio) < 0) return { ok: false, log: L, err: 'ratio not applied' };

    if ((cfg.refs || []).length) {
      await s.eval(exact('上传参考'));
      await sleep(2000);
      await s.eval(exact('本地上传'));
      await sleep(2000);
      const okUp = await uploadDirect(s, cfg.refs, L);
      L.push('uploadVerified=' + okUp);
      if (!okUp && !cfg.softUpload) return { ok: false, log: L, err: 'upload not verified' };
    }
    L.push('ceLen=' + await insertPrompt(s, cfg.prompt));
    await sleep(2500);
    const url = await sendReal(s, L);
    L.push('url=' + url);
    const convId = String(url).indexOf('conversationId') >= 0 ? String(url).split('conversationId=')[1].split('&')[0] : '';
    return { ok: !!convId, convId, url, log: L };
  } catch (e) {
    L.push('FATAL ' + e.message);
    return { ok: false, log: L, err: e.message };
  } finally { s.close(); }
}

// 选第三个下拉（生成模式：全能模式 / 首尾帧）
async function pickVideoMode(s, label, L) {
  for (let a = 1; a <= 3; a++) {
    const sel = await s.eval("(function(){var n=document.querySelectorAll('.intelli-input-select')[2];if(!n)return '';var b=n.querySelector('.ant-select-selector');if(!b)return '';var r=b.getBoundingClientRect();return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});})()");
    if (!sel) { L.push('vmodeSel=none#' + a); await sleep(1000); continue; }
    const p = JSON.parse(sel);
    await mClick(s, p.x, p.y); await sleep(1400);
    const opt = await s.eval("(function(){var w=" + JSON.stringify(String(label)) + ";var ds=Array.from(document.querySelectorAll('.ant-select-dropdown')).filter(function(d){var st=getComputedStyle(d);return st.display!=='none'&&Number(st.opacity)>0.1;});if(!ds.length)return '';var d=ds[ds.length-1];var ns=Array.from(d.querySelectorAll('.ant-select-item-option,[role=option]')).filter(function(e){return (e.textContent||'').trim()===w;});if(!ns.length)return '';var r=ns[0].getBoundingClientRect();return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});})()");
    if (!opt) { L.push('vmodeOpt=none#' + a); await s.send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 }).catch(() => {}); await sleep(600); continue; }
    const q = JSON.parse(opt);
    await mClick(s, q.x, q.y); await sleep(1600);
    const cur = await s.eval("Array.from(document.querySelectorAll('.intelli-input-select')).map(n=>n.textContent.trim()).join('|')");
    L.push('vmodeNow=' + cur);
    if (String(cur).indexOf(label) >= 0) return true;
  }
  return false;
}

async function submitVideo(cfg) {
  const { s } = await getWorkTab(cfg.excludeTabId);
  const L = [];
  const ratio = cfg.ratio || '9:16';
  const dur = String(cfg.dur || '8s').replace(/s$/, '');
  try {
    await navHome(s);
    await activate(s);
    const vModeOk = await pickMode(s, '视频生成', L);
    L.push('vMode=' + vModeOk);
    if (cfg.model) {
      const mOk = await pickVideoModel(s, cfg.model, L);
      L.push('model=' + mOk);
      if (!mOk) return { ok: false, log: L, err: 'model not applied' };
      await sleep(1500);
    }
    if (cfg.vmode) {
      const vOk = await pickVideoMode(s, cfg.vmode, L);
      L.push('vmode=' + vOk);
      if (!vOk) return { ok: false, log: L, err: 'vmode not applied' };
      await sleep(1200);
    }
    const setStr = await applySettings(s, ratio, dur, cfg.res || '720p', L);
    L.push('settings=' + setStr);
    if (String(setStr).indexOf(ratio) < 0) return { ok: false, log: L, err: 'ratio not applied' };
    if (String(setStr).indexOf(dur + 's') < 0) return { ok: false, log: L, err: 'dur not applied' };

    if ((cfg.imgs || []).length) {
      const okUp = await uploadDirect(s, cfg.imgs, L);
      L.push('uploadVerified=' + okUp);
      if (!okUp && !cfg.softUpload) return { ok: false, log: L, err: 'upload not verified' };
    }
    L.push('ceLen=' + await insertPrompt(s, cfg.prompt));
    await sleep(2500);
    const url = await sendReal(s, L);
    L.push('url=' + url);
    const convId = String(url).indexOf('conversationId') >= 0 ? String(url).split('conversationId=')[1].split('&')[0] : '';
    return { ok: !!convId, convId, url, log: L };
  } catch (e) {
    L.push('FATAL ' + e.message);
    return { ok: false, log: L, err: e.message };
  } finally { s.close(); }
}

async function poll(kind, convId, outDir, maxRounds, expectSub) {
  const { s } = await getWorkTab();
  const L = [];
  try {
    await s.send('Page.navigate', { url: 'https://app.pavo-ai.cn/chat?conversationId=' + convId });
    await sleep(10000);
    await activate(s);
    const sel = kind === 'img'
      ? "Array.from(document.querySelectorAll('img')).map(i=>i.src).filter(s=>s&&s.indexOf('self-i01/pavo-')>=0&&s.indexOf('thumbnails')<0).join(',')"
      // 只认竖屏成片：落地页/推荐位会挂一段 1920x1080、150s 的横屏宣传片，
      // 若不加约束会在会话还没渲染出来时被误判成结果（曾遇到先下到 236MB 横屏宣传片）
      : "Array.from(document.querySelectorAll('video')).filter(v=>v.videoWidth&&v.videoHeight&&v.videoHeight>v.videoWidth&&v.duration>0&&v.duration<60).map(v=>v.src||v.currentSrc).filter(Boolean).join(',')";
    const maxR = maxRounds || (kind === 'img' ? 30 : 45);
    // 必须等本会话自己的内容渲染出来（页面上能看到这一镜提示词的片段）才认结果，
    // 否则 SPA 还没切过去时会把上一屏/推荐位里的旧视频当成本镜成片
    const expJs = expectSub ? "(document.body.innerText.indexOf(" + JSON.stringify(expectSub) + ")>=0)" : "true";
    for (let i = 0; i < maxR; i++) {
      if (await s.eval(expJs)) {
        const hit = await s.eval(sel);
        if (hit && String(hit).length > 10) {
          L.push('round=' + i);
          const urls = String(hit).split(',').filter(Boolean);
          if (outDir) {
            const outs = [];
            for (let k = 0; k < urls.length; k++) {
              const ext = kind === 'img' ? '.jpg' : '.mp4';
              const fp = path.join(outDir, (kind === 'img' ? 'img' : 'vid') + '-' + (k + 1) + ext);
              await s.send('Page.navigate', { url: 'about:blank' });
              await sleep(300);
              await s.send('Page.navigate', { url: urls[k] });
              await sleep(1500);
              outs.push(urls[k]);
            }
            L.push('NOTE: urls listed; download externally');
            return { ok: true, urls, out: outs, log: L };
          }
          return { ok: true, urls, log: L };
        }
      }
      await sleep(kind === 'img' ? 12000 : 15000);
    }
    return { ok: false, urls: [], log: L, err: 'timeout' };
  } catch (e) {
    L.push('FATAL ' + e.message);
    return { ok: false, log: L, err: e.message };
  } finally { s.close(); }
}

async function pickModelTest(model) {
  const { s } = await getWorkTab();
  const L = [];
  try {
    await navHome(s);
    await activate(s);
    const v = await pickMode(s, '视频生成', L);
    L.push('vMode=' + v);
    const m = await pickVideoModel(s, model, L);
    L.push('model=' + m);
    return { ok: !!m, log: L };
  } catch (e) {
    L.push('FATAL ' + e.message);
    return { ok: false, log: L, err: e.message };
  } finally { s.close(); }
}

async function main() {
  const [op, arg, outDir] = process.argv.slice(2);
  await closeExtras();
  let r;
  if (op === 'submit-image') r = await submitImage(JSON.parse(fs.readFileSync(arg, 'utf8')));
  else if (op === 'submit-video') r = await submitVideo(JSON.parse(fs.readFileSync(arg, 'utf8')));
  else if (op === 'pick-model') r = await pickModelTest(arg);
  else if (op === 'poll-image') r = await poll('img', arg, outDir);
  else if (op === 'poll-video') r = await poll('vid', arg, outDir);
  else { console.error('unknown op'); process.exit(1); }
  console.log('RESULT ' + JSON.stringify(r));
  process.exit(r.ok ? 0 : 2);
}

module.exports = { submitImage, submitVideo, poll, navHome, insertPrompt, getWorkTab, exact, contains, FIRE };

if (require.main === module) main().catch(e => { console.error('FATAL ' + e.message); process.exit(1); });