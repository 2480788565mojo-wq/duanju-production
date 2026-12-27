// 视频批处理：读 <EP>/_vid_cfg.json -> 提交 Pavo 图生视频 -> 轮询 -> 下载到 成片/<ID>.mp4
// 用法: node vid_run.js <EP目录> <SHOT1,SHOT2,...>   (shots 省略则全部)
//   默认「先全部提交、再逐个轮询」：服务端可并行渲染时显著提速；已是串行队列时总耗时不变。
//   SUBMIT_ALL=0 则退回「逐镜提交+立刻轮询」的老流程。
//   断点续跑：已有 convId 且成片缺失时先轮询旧会话，命中即下载，不重复提交（NO_RESUME=1 关闭）。
const fs = require('fs');
const path = require('path');
const https = require('https');
const cp = require('./cdp_pavo');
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

(async () => {
  const epdir = process.argv[2];
  const cfg = JSON.parse(fs.readFileSync(path.join(epdir, '_vid_cfg.json'), 'utf8'));
  const outdir = path.join(epdir, '成片');
  fs.mkdirSync(outdir, { recursive: true });
  const want = process.argv[3] ? process.argv[3].split(',') : cfg.shots.map(s => s.id);
  const logPath = path.join(epdir, '_vid_convs.json');
  const convs = fs.existsSync(logPath) ? JSON.parse(fs.readFileSync(logPath, 'utf8')) : (cfg._convs || {});
  const save = () => fs.writeFileSync(logPath, JSON.stringify(convs, null, 1));
  const results = [];
  const submitAll = process.env.SUBMIT_ALL !== '0';

  // 下完后用 ffprobe 校验规格与时长：竖屏 + 时长与剧本一致（±1s），不符即判废并删除
  const { execFileSync } = require('child_process');
  function verify(id, dest, sh) {
    const out = execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'stream=width,height',
      '-show_entries', 'format=duration', '-of', 'csv=p=0', dest], { encoding: 'utf8' }).trim().split('\n');
    let w = 0, h = 0, d = 0;
    for (const l of out) {
      const m = l.match(/^(\d+),(\d+)/);
      if (m) { w = +m[1]; h = +m[2]; } else if (/^[\d.]+$/.test(l)) { d = parseFloat(l); }
    }
    const want = parseFloat(String(sh.dur).replace(/s$/, ''));
    const ok = h > w && Math.abs(d - want) <= 1.0;
    console.log(id + ' VERIFY ' + w + 'x' + h + ' ' + d + 's expect=' + sh.dur + 's ' + (ok ? 'OK' : 'MISMATCH'));
    if (!ok) fs.unlinkSync(dest);
    return ok;
  }

  // 1) 提交阶段（或续跑命中直接下载）
  const pending = [];
  for (const id of want) {
    const sh = cfg.shots.find(s => s.id === id);
    if (!sh) { console.log('SKIP ' + id); continue; }
    const dest = path.join(outdir, id + '.mp4');
    // 取提示词里第一段连续中文做校验：拼接整串会因标点/空格断开而匹配失败
    const expect = ((String(sh.prompt).match(/[\u4e00-\u9fa5]{8,}/) || [''])[0] || '').slice(0, 10);
    if (convs[id] && !fs.existsSync(dest) && process.env.NO_RESUME !== '1') {
      const pr = await cp.poll('vid', convs[id], null, 24, expect);
      console.log(id + ' RESUME-POLL ' + JSON.stringify({ convId: convs[id], ok: pr.ok, err: pr.err, log: pr.log }));
      if (pr.ok && pr.urls.length) {
        await download(pr.urls[pr.urls.length - 1], dest);
        if (verify(id, dest, sh)) {
          console.log(id + ' SAVED(resume) ' + dest + ' ' + fs.statSync(dest).size + 'B');
          results.push({ id, ok: true, convId: convs[id], dest, resume: true });
          continue;
        }
      }
    }
    const sub = { prompt: sh.prompt, imgs: sh.imgs, ratio: '9:16', dur: sh.dur, softUpload: true };
    if (sh.model || cfg.model) sub.model = sh.model || cfg.model;
    const r = await cp.submitVideo(sub);
    console.log(id + ' SUBMIT ' + JSON.stringify({ ok: r.ok, convId: r.convId, err: r.err, log: r.log }));
    if (!r.ok) { results.push({ id, ok: false, err: r.err }); continue; }
    convs[id] = r.convId;
    save();
    pending.push(id);
    if (!submitAll) {
      const p = await cp.poll('vid', r.convId, null, 40, expect);
      console.log(id + ' POLL ' + JSON.stringify({ ok: p.ok, err: p.err, log: p.log }));
      if (!p.ok || !p.urls.length) { results.push({ id, ok: false, convId: r.convId, err: 'poll fail' }); continue; }
      await download(p.urls[p.urls.length - 1], dest);
      if (!verify(id, dest, sh)) { results.push({ id, ok: false, convId: r.convId, err: 'spec mismatch' }); continue; }
      console.log(id + ' SAVED ' + dest + ' ' + fs.statSync(dest).size + 'B');
      results.push({ id, ok: true, convId: r.convId, dest });
    }
  }

  // 2) 轮询+下载阶段
  for (const id of pending) {
    const sh = cfg.shots.find(s => s.id === id);
    const dest = path.join(outdir, id + '.mp4');
    // 取提示词里第一段连续中文做校验：拼接整串会因标点/空格断开而匹配失败
    const expect = ((String(sh.prompt).match(/[\u4e00-\u9fa5]{8,}/) || [''])[0] || '').slice(0, 10);
    let p = null;
    for (let a = 0; a < 2; a++) {
      p = await cp.poll('vid', convs[id], null, a === 0 ? 40 : 20, expect);
      console.log(id + ' POLL' + (a ? '(retry)' : '') + ' ' + JSON.stringify({ ok: p.ok, err: p.err, log: p.log }));
      if (p.ok && p.urls.length) break;
    }
    if (!p || !p.ok || !p.urls.length) { results.push({ id, ok: false, convId: convs[id], err: 'poll fail' }); continue; }
    await download(p.urls[p.urls.length - 1], dest);
    if (!verify(id, dest, sh)) { results.push({ id, ok: false, convId: convs[id], err: 'spec mismatch' }); continue; }
    console.log(id + ' SAVED ' + dest + ' ' + fs.statSync(dest).size + 'B');
    results.push({ id, ok: true, convId: convs[id], dest });
  }

  console.log('SUMMARY ' + JSON.stringify(results));
  process.exit(0);
})().catch(e => { console.error('FATAL ' + e.message); process.exit(1); });