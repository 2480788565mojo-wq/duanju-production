// 首帧图批处理：读 <EP>/_ff_cfg.json -> 逐镜提交 Pavo 图片生成 -> 轮询 -> 下载到 首帧图/<ID>.firstframe.jpg
// 用法: node ff_run.js <EP目录> <SHOT1,SHOT2,...>    (shots 省略则全部)
const fs = require('fs');
const path = require('path');
const https = require('https');
const cp = require('./cdp_pavo');
const cdp = require('./cdp');
const sleep = ms => new Promise(r => setTimeout(r, ms));

// 恢复所有 Pavo 标签页所在窗口为 normal（最小化→渲染器节流→弹层点不到的根治手段）
async function fixWindows() {
  try {
    const tabs = await cdp.listTabs();
    for (const t of tabs.filter(x => x.type === 'page' && /pavo-ai\.cn/.test(x.url || ''))) {
      const s = await cdp.connectTab(t);
      try {
        const w = await s.send('Browser.getWindowForTarget', { targetId: t.id });
        if (w.bounds && w.bounds.windowState && w.bounds.windowState !== 'normal') {
          await s.send('Browser.setWindowBounds', { windowId: w.windowId, bounds: { windowState: 'normal' } });
          console.log('WINDOW restored normal (tab ' + t.id + ')');
        }
        await s.send('Page.bringToFront').catch(() => {});
      } catch (e) {} finally { s.close(); }
    }
  } catch (e) {}
}

// 带重试的提交：每次失败后恢复窗口、等渲染器完全恢复再重试（最多 3 次）
async function submitImageRetry(sub, id) {
  for (let a = 1; a <= 3; a++) {
    await fixWindows();
    await sleep(a === 1 ? 1500 : 8000);
    const r = await cp.submitImage(sub);
    if (r.ok) return r;
    console.log(id + ' SUBMIT-RETRY ' + a + '/3 failed: ' + r.err);
  }
  return { ok: false, err: 'submit failed after 3 retries' };
}

function download(url, dest) {
  return new Promise((res, rej) => {
    const go = u => https.get(u, r => {
      if (r.statusCode >= 300 && r.statusCode < 400 && r.headers.location) { r.resume(); return go(r.headers.location); }
      if (r.statusCode !== 200) { r.resume(); return rej(new Error('HTTP ' + r.statusCode)); }
      const f = fs.createWriteStream(dest);
      r.pipe(f); f.on('finish', () => f.close(() => res(dest))); f.on('error', rej);
    }).on('error', rej);
    go(url);
  });
}

(async () => {
  const epdir = process.argv[2];
  const cfgPath = path.join(epdir, '_ff_cfg.json');
  const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
  const ffdir = path.join(epdir, '首帧图');
  fs.mkdirSync(ffdir, { recursive: true });
  const want = process.argv[3] ? process.argv[3].split(',') : cfg.shots.map(s => s.id);
  const logPath = path.join(epdir, '_ff_convs.json');
  const convs = fs.existsSync(logPath) ? JSON.parse(fs.readFileSync(logPath, 'utf8')) : {};
  const results = [];

  for (const id of want) {
    const sh = cfg.shots.find(s => s.id === id);
    if (!sh) { console.log('SKIP ' + id + ' (not in cfg)'); continue; }
    const refs = (sh.refs || []).map(r => cfg._refs[r]);
    const sub = { prompt: sh.prompt, ratio: sh.ratio || cfg.ratio || '9:16', res: sh.res || cfg.res || '2K' };
    if (refs.length) sub.refs = refs; else sub.softUpload = true;
    console.log('=== ' + id + ' refs=' + JSON.stringify(refs.map(r => path.basename(r))));
    const r = await submitImageRetry(sub, id);
    console.log(id + ' SUBMIT ' + JSON.stringify({ ok: r.ok, convId: r.convId, err: r.err, log: r.log }));
    if (!r.ok) { results.push({ id, ok: false, err: r.err }); continue; }
    convs[id] = r.convId;
    fs.writeFileSync(logPath, JSON.stringify(convs, null, 1));
    const p = await cp.poll('img', r.convId);
    console.log(id + ' POLL ' + JSON.stringify({ ok: p.ok, urls: p.urls, err: p.err }));
    if (!p.ok || !p.urls.length) { results.push({ id, ok: false, convId: r.convId, err: 'poll fail' }); continue; }
    const dest = path.join(ffdir, id + '.firstframe.jpg');
    await download(p.urls[0], dest);
    const sz = fs.statSync(dest).size;
    console.log(id + ' SAVED ' + dest + ' ' + sz + 'B');
    results.push({ id, ok: true, convId: r.convId, url: p.urls[0], dest, size: sz });
    await sleep(1000);
  }
  console.log('SUMMARY ' + JSON.stringify(results));
  process.exit(0);
})().catch(e => { console.error('FATAL ' + e.message); process.exit(1); });