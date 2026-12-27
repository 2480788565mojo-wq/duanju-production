// 极简 CDP 驱动（Edge 155 remote-debugging-port=9222，专用 user-data-dir 以绕过 136+ 默认 profile 限制）
const http = require('http');
const PORT = Number(process.env.CDP_PORT || 9222);

function httpGet(path) {
  return new Promise((res, rej) => {
    http.get({ host: '127.0.0.1', port: PORT, path }, r => {
      let d = ''; r.on('data', c => d += c); r.on('end', () => res(d));
    }).on('error', rej);
  });
}
function httpPut(path) {
  return new Promise((res, rej) => {
    const req = http.request({ host: '127.0.0.1', port: PORT, path, method: 'PUT' }, r => {
      let d = ''; r.on('data', c => d += c); r.on('end', () => res(d));
    });
    req.on('error', rej); req.end();
  });
}

class Session {
  constructor(ws) { this.ws = ws; this.id = 0; this.pending = new Map(); this.handlers = []; }
  static async attach(wsUrl) {
    const ws = new WebSocket(wsUrl);
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = e => rej(new Error('ws error')); });
    const s = new Session(ws);
    ws.onmessage = m => {
      let msg; try { msg = JSON.parse(m.data); } catch (e) { return; }
      if (msg.id && s.pending.has(msg.id)) {
        const p = s.pending.get(msg.id); s.pending.delete(msg.id);
        msg.error ? p.rej(new Error(JSON.stringify(msg.error))) : p.res(msg.result);
      } else if (msg.method) {
        s.handlers.slice().forEach(h => h(msg));
      }
    };
    return s;
  }
  send(method, params = {}, timeout = 180000) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((res, rej) => {
      this.pending.set(id, { res, rej });
      setTimeout(() => { if (this.pending.has(id)) { this.pending.delete(id); rej(new Error('cdp timeout ' + method)); } }, timeout);
    });
  }
  async eval(expr, awaitPromise = true) {
    const r = await this.send('Runtime.evaluate', { expression: expr, awaitPromise, returnByValue: true, allowUnsafeEvalBlockedByCSP: true });
    if (r.exceptionDetails) throw new Error('eval exception: ' + JSON.stringify(r.exceptionDetails).slice(0, 800));
    return r.result ? r.result.value : undefined;
  }
  on(fn) { this.handlers.push(fn); }
  waitEvent(method, timeout = 60000) {
    return new Promise((res, rej) => {
      const h = m => { if (m.method === method) { const i = this.handlers.indexOf(h); if (i >= 0) this.handlers.splice(i, 1); res(m.params); } };
      this.on(h);
      setTimeout(() => { const i = this.handlers.indexOf(h); if (i >= 0) this.handlers.splice(i, 1); rej(new Error('event timeout ' + method)); }, timeout);
    });
  }
  close() { try { this.ws.close(); } catch (e) { } }
}

async function newTab(url = 'about:blank') { return JSON.parse(await httpPut('/json/new?' + encodeURIComponent(url))); }
async function listTabs() { return JSON.parse(await httpGet('/json/list')); }
async function closeTab(id) { try { await httpGet('/json/close/' + id); } catch (e) { } }

async function connectTab(tab) {
  const s = await Session.attach(tab.webSocketDebuggerUrl);
  await s.send('Page.enable'); await s.send('Runtime.enable'); await s.send('DOM.enable');
  return s;
}

// 打开一个标签页并等待页面基本就绪
async function openPage(url, settleMs = 4000) {
  const tab = await newTab(url);
  const s = await connectTab(tab);
  await s.send('Page.navigate', { url });
  await sleep(settleMs);
  return { s, tab };
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function navTo(s, url, settleMs = 4000) {
  await s.send('Page.navigate', { url });
  await sleep(settleMs);
}

// 点选：优先按 aria-label / 可见文本，做完整的鼠标事件序列
const CLICK_HELPERS = `
window.__clk = b => ['pointerdown','mousedown','mouseup','click'].forEach(ev=>b.dispatchEvent(new MouseEvent(ev,{bubbles:true,cancelable:true,view:window})));
window.__byText = (txt, ci) => { const list=[...document.querySelectorAll('button,div,span,li')].filter(b=>{const s=(b.textContent||'').trim(); const t=(b.getAttribute&&b.getAttribute('aria-label'))||''; return (ci?(s.toLowerCase()===String(txt).toLowerCase()):(s===txt))||t===txt;}); list.forEach(window.__clk); return list.length; };
window.__byLabel = lbl => { const list=[...document.querySelectorAll('button')].filter(b=>(b.getAttribute('aria-label')||'')===lbl); list.forEach(window.__clk); return list.length; };
window.__q = sel => document.querySelector(sel);
window.__txt = () => (document.body && document.body.innerText || '');
1`;

async function injectHelpers(s) { return s.eval(CLICK_HELPERS); }

// 上传文件到指定 file input（selector 或 handle）
async function setFileInput(s, selector, filePaths) {
  await s.send('DOM.enable');
  const doc = await s.send('DOM.getDocument', { depth: -1, pierce: true });
  const q = await s.send('DOM.querySelectorAll', { nodeId: doc.root.nodeId, selector });
  if (!q.nodeIds || !q.nodeIds.length) throw new Error('no file input for ' + selector);
  const nodeId = q.nodeIds[0];
  await s.send('DOM.setFileInputFiles', { nodeId, files: filePaths });
  return nodeId;
}

module.exports = { PORT, httpGet, httpPut, Session, newTab, listTabs, closeTab, connectTab, openPage, navTo, sleep, injectHelpers, setFileInput, CLICK_HELPERS };