// 串行稳健出片：一镜一提交，短轮询，遇「视频队列已满」自动退回重提。
// 用法: node vid_serial.js <EP目录> [SHOT1,SHOT2,...] [--max=6]
const fs = require('fs');
const path = require('path');
const https = require('https');
const cp = require('./cdp_pavo');
const { execFileSync } = require('child_process');
const sleep = ms => new Promise(r => setTimeout(r, ms));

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

function probe(p) {
  const out = execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'stream=width,height',
    '-show_entries', 'format=duration', '-of', 'csv=p=0', p], { encoding: 'utf8' }).trim().split('\n');
  let w = 0, h = 0, d = 0;
  for (const l of out) {
    const m = l.match(/^(\d+),(\d+)/);
    if (m) { w = +m[1]; h = +m[2]; } else if (/^[\d.]+$/.test(l)) { d = parseFloat(l); }
  }
  return { w, h, d };
}

async function pageState(convId) {
  const { s } = await cp.getWorkTab();
  try {
    await s.send('Page.navigate', { url: 'https://app.pavo-ai.cn/chat?conversationId=' + convId });
    await sleep(9000);
    const txt = await s.eval("document.body.innerText");
    const bad = /视频队列已满|生图队列已满|未能完成|暂时无法生成|生成失败/.test(txt);
    const urls = await s.eval("Array.from(document.querySelectorAll('video')).filter(v=>v.videoHeight>v.videoWidth&&v.duration>0&&v.duration<60).map(v=>v.src||v.currentSrc).filter(Boolean).join(',')");
    return { bad, urls: urls ? String(urls).split(',').filter(Boolean) : [], tail: txt.slice(-260) };
  } catch (e) {
    return { bad: false, urls: [], tail: 'PAGE-ERR ' + e.message };
  } finally { s.close(); }
}

(async () => {
  const epdir = process.argv[2];
  const idsArg = process.argv.slice(3).filter(a => !a.startsWith('--'))[0];
  const maxArg = process.argv.find(a => a.startsWith('--max='));
  const maxAttempts = maxArg ? parseInt(maxArg.split('=')[1], 10) : 30;
  const cfg = JSON.parse(fs.readFileSync(path.join(epdir, '_vid_cfg.json'), 'utf8'));
  const outdir = path.join(epdir, '成片');
  fs.mkdirSync(outdir, { recursive: true });
  const convPath = path.join(epdir, '_vid_convs.json');
  let convs = fs.existsSync(convPath) ? JSON.parse(fs.readFileSync(convPath, 'utf8')) : {};
  const save = () => fs.writeFileSync(convPath, JSON.stringify(convs, null, 1));
  const ids = idsArg ? idsArg.split(',') : cfg.shots.map(s => s.id);
  const results = [];

  for (const id of ids) {
    const sh = cfg.shots.find(s => s.id === id);
    if (!sh) { console.log('SKIP ' + id); continue; }
    const dest = path.join(outdir, id + '.mp4');
    if (fs.existsSync(dest)) {
      const v = probe(dest);
      if (v.h > v.w && Math.abs(v.d - parseFloat(String(sh.dur))) <= 1.0) {
        console.log(id + ' ALREADY-OK ' + v.w + 'x' + v.h + ' ' + v.d + 's');
        results.push(id + ':ok(already)');
        continue;
      }
    }
    let done = false;
    for (let a = 1; a <= maxAttempts && !done; a++) {
      const sub = { prompt: sh.prompt, imgs: sh.imgs, ratio: '9:16', dur: sh.dur, softUpload: true };
      if (sh.model || cfg.model) sub.model = sh.model || cfg.model;
      const r = await cp.submitVideo(sub);
      console.log(id + ' SUBMIT#' + a + ' ' + JSON.stringify({ ok: r.ok, convId: r.convId, err: r.err }));
      if (!r.ok) { await sleep(30000); continue; }
      convs[id] = r.convId; save();
      // 轮询最多 ~25 分钟；一旦看到队列已满，等 10 分钟再重提，避免把队列塞满
      let queueFull = false;
      for (let k = 0; k < 60 && !done && !queueFull; k++) {
        await sleep(k === 0 ? 20000 : 25000);
        const st = await pageState(r.convId);
        if (st.urls.length) {
          await download(st.urls[st.urls.length - 1], dest);
          const v = probe(dest);
          const want = parseFloat(String(sh.dur));
          const ok = v.h > v.w && Math.abs(v.d - want) <= 1.0;
          console.log(id + ' SAVED ' + fs.statSync(dest).size + 'B ' + v.w + 'x' + v.h + ' ' + v.d + 's ' + (ok ? 'OK' : 'MISMATCH'));
          if (ok) { done = true; results.push(id + ':ok'); }
          else { fs.unlinkSync(dest); queueFull = true; }
          break;
        }
        if (st.bad) {
          console.log(id + ' QUEUE-FULL#' + a + ' tail=' + JSON.stringify(st.tail));
          queueFull = true;
        }
      }
      if (!done && queueFull) await sleep(600000);
    }
    if (!done) results.push(id + ':FAIL');
  }
  console.log('SUMMARY ' + JSON.stringify(results));
  process.exit(0);
})().catch(e => { console.error('FATAL ' + e.message); process.exit(1); });
