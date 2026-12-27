# -*- coding: utf-8 -*-
"""一集质检门（duanju-production）：spec / prompt / video / delivery 四关。

用法:
  python qc_ep.py <EP目录> [--stage spec|prompt|video|delivery|all]

  spec     检查 _spec.json：台词/独白字数、镜时长、时长总和、参考图键是否存在、字段完整性
  prompt   检查 视频提示词.md / 图片提示词.md：块数、台词逐字出现且仅一次、说话人、负向声明、全角引号
  video    检查 成片/EPxxx-00N.mp4：画幅/帧率/音轨/时长/可解码（防截断）
  delivery 检查 交付/EPxxx/ 成片规格（1080x1920/24fps/aac 48k）、七件文档、无名牌归档

退出码：有 FAIL 则 1，否则 0（WARN 不阻塞）。
"""
import argparse
import json
import os
import re
import subprocess
import sys

PUNC = '，。、！？：；,.!?;:“”「」『』（）()—–… \t'


def spoken_len(s):
    return sum(1 for ch in s if ch not in PUNC)


class QC:
    def __init__(self):
        self.fails = []
        self.warns = []

    def fail(self, stage, msg):
        self.fails.append('[%s] FAIL %s' % (stage, msg))
        print(self.fails[-1])

    def warn(self, stage, msg):
        self.warns.append('[%s] WARN %s' % (stage, msg))
        print(self.warns[-1])

    def ok(self, msg):
        print('PASS ' + msg)


def dur_of(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nw=1:nk=1', p], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def probe(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                        'stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate',
                        '-show_entries', 'format=duration', '-of', 'json', p],
                       capture_output=True, text=True)
    try:
        d = json.loads(r.stdout)
    except Exception:
        return None
    v = next((s for s in d.get('streams', []) if s.get('codec_type') == 'video'), None)
    a = next((s for s in d.get('streams', []) if s.get('codec_type') == 'audio'), None)
    try:
        dur = float(d.get('format', {}).get('duration'))
    except (TypeError, ValueError):
        dur = None
    return dict(v=v, a=a, dur=dur)


def decode_ok(p):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-f', 'null', '-'],
                       capture_output=True, text=True)
    return (r.returncode == 0) and not r.stderr.strip()


# ---------------- spec ----------------
def stage_spec(epdir, q):
    sp_path = os.path.join(epdir, '_spec.json')
    if not os.path.exists(sp_path):
        q.fail('spec', '缺少 _spec.json: %s' % sp_path)
        return None
    spec = json.load(open(sp_path, encoding='utf-8'))
    ep = os.path.basename(os.path.normpath(epdir))
    if spec.get('ep') != ep:
        q.fail('spec', 'ep=%r 与目录名 %s 不一致' % (spec.get('ep'), ep))
    shots = spec.get('shots') or []
    if not shots:
        q.fail('spec', 'shots 为空')
        return spec
    ff_keys = set()
    ffp = os.path.join(epdir, '_ff_cfg.json')
    if os.path.exists(ffp):
        try:
            ff_keys = set(json.load(open(ffp, encoding='utf-8')).get('_refs', {}).keys())
        except Exception:
            pass
    seen_n = set()
    narr_count = 0
    dlg_chars = 0
    total_dur = 0.0
    lines_seen = {}
    narr_seen = {}
    for s in shots:
        n = s.get('n', '?')
        if n in seen_n:
            q.fail('spec', '镜号重复: %s' % n)
        seen_n.add(n)
        try:
            d = float(s.get('dur', 0))
        except (TypeError, ValueError):
            d = 0.0
            q.fail('spec', '%s dur 非数字' % n)
        total_dur += d
        if d and (d < 3 or d > 10):
            q.warn('spec', '%s dur=%s 不在 3–10s 常规区间' % (n, s.get('dur')))
        for k in ('purpose', 'framing', 'framing_short', 'screen_action', 'action'):
            if not str(s.get(k, '')).strip():
                q.fail('spec', '%s 缺少字段 %s' % (n, k))
        speaker = (s.get('speaker') or '').strip()
        line = (s.get('line') or '').strip()
        if speaker and not line:
            q.fail('spec', '%s 有 speaker=%s 但 line 为空' % (n, speaker))
        if line and not speaker:
            q.fail('spec', '%s 有 line 但 speaker 为空' % n)
        if line:
            if '“' in line or '”' in line or '"' in line:
                q.fail('spec', '%s line 里不要带引号: %s' % (n, line))
            ln = spoken_len(line)
            dlg_chars += ln
            if ln > 15:
                q.fail('spec', '%s 台词 %d 字 > 15 字: %s' % (n, ln, line))
            if line in lines_seen:
                q.warn('spec', '%s 与 %s 台词重复: %s' % (n, lines_seen[line], line))
            lines_seen[line] = n
        narr = (s.get('narration') or '').strip()
        if narr:
            narr_count += 1
            ln = spoken_len(narr)
            if ln > 15:
                q.fail('spec', '%s 独白 %d 字 > 15 字: %s' % (n, ln, narr))
            if narr in narr_seen:
                q.warn('spec', '%s 与 %s 独白重复' % (n, narr_seen[narr]))
            narr_seen[narr] = n
            if 'narration_t' not in s:
                q.warn('spec', '%s 有独白但缺 narration_t（默认 0.6s 起）' % n)
            if speaker:
                q.warn('spec', '%s 既有台词又有独白：确认独白是否与对白时间叠压' % n)
        refs = s.get('refs') or []
        if not s.get('static_char'):
            if len(refs) > 1:
                q.warn('spec', '%s refs=%s（每镜只挂 1 张人物参考图）' % (n, refs))
            if not refs:
                q.warn('spec', '%s 未指定 refs（确认是空镜/无脸镜，否则会不挂人物板）' % n)
        for r in refs:
            if ff_keys and r not in ff_keys:
                q.fail('spec', '%s refs 键 %r 不在 _ff_cfg.json._refs 中（会被静默丢弃）' % (n, r))
    if narr_count < 2 or narr_count > 4:
        q.warn('spec', '独白 %d 条（建议每集 2–4 条）' % narr_count)
    if dlg_chars < 130 or dlg_chars > 200:
        q.warn('spec', '总台词 %d 字（建议 130–200 字）' % dlg_chars)
    if total_dur < 60 or total_dur > 75:
        q.warn('spec', '计划总时长 %.1fs（目标 60–75s）' % total_dur)
    q.ok('spec: %d 镜, 计划 %.1fs, 台词 %d 字, 独白 %d 条' % (len(shots), total_dur, dlg_chars, narr_count))
    return spec


# ---------------- prompt ----------------
def parse_motion(md):
    out = {}
    for b in re.split(r'\n(?=##\s+)', md):
        m = re.match(r'##\s+MOTION-EP\d+-(\d+[A-Z]?)', b)
        if not m:
            continue
        pm = re.search(r'### 可复制提示词\s*\n>\s*([^\n]+)', b)
        out[m.group(1)] = pm.group(1).strip() if pm else ''
    return out


def parse_image(md):
    out = {}
    for b in re.split(r'\n(?=###\s+)', md):
        m = re.match(r'###\s+EP\d+-(\d+[A-Z]?)', b)
        if not m:
            continue
        pm = re.search(r'^>\s*([^\n]+)', b, re.M)
        out[m.group(1)] = pm.group(1).strip() if pm else ''
    return out


def stage_prompt(epdir, q, spec):
    ep = os.path.basename(os.path.normpath(epdir))
    vp = os.path.join(epdir, '视频提示词.md')
    ip = os.path.join(epdir, '图片提示词.md')
    if not os.path.exists(vp):
        q.fail('prompt', '缺少 视频提示词.md')
        return
    motions = parse_motion(open(vp, encoding='utf-8').read())
    images = parse_image(open(ip, encoding='utf-8').read()) if os.path.exists(ip) else {}
    shots = (spec or {}).get('shots') or []
    if spec:
        want = [str(s.get('n')) for s in shots]
        if len(motions) != len(want):
            q.fail('prompt', 'MOTION 块数 %d ≠ 镜数 %d' % (len(motions), len(want)))
        if images and len(images) != len(want):
            q.warn('prompt', '图片提示词块数 %d ≠ 镜数 %d' % (len(images), len(want)))
    ncheck = 0
    for n, pr in motions.items():
        if not pr:
            q.fail('prompt', 'MOTION-%s 无可复制提示词' % n)
            continue
        ncheck += 1
        s = next((x for x in shots if str(x.get('n')) == n), None)
        if s:
            sp = (s.get('speaker') or '').strip()
            line = (s.get('line') or '').strip()
            narr = (s.get('narration') or '').strip()
            if line:
                c = pr.count('“%s”' % line)
                if c != 1:
                    q.fail('prompt', 'MOTION-%s 台词「%s」在提示词出现 %d 次（应恰好 1 次）' % (n, line, c))
                if not s.get('off_line') and (sp + '开口说话') not in pr:
                    q.warn('prompt', 'MOTION-%s 未写「%s开口说话」' % (n, sp))
            if narr:
                narr_q = narr.rstrip('。.')
                if ('“%s”' % narr_q) not in pr and ('“%s”' % narr) not in pr:
                    q.warn('prompt', 'MOTION-%s 独白未写进视频提示词（将由 ep_vo_sub 兜底补字幕）' % n)
            quotes = len(re.findall(r'（中文[^）]*）：“', pr))
            expect = (1 if line else 0) + (1 if narr else 0)
            if quotes != expect:
                q.warn('prompt', 'MOTION-%s 引号台词数量 %d（预期 %d：对白/独白各 1）' % (n, quotes, expect))
        if '不要字幕' not in pr or '不要任何画面文字叠加' not in pr:
            q.warn('prompt', 'MOTION-%s 缺少「不要字幕/不要画面文字叠加」负向声明' % n)
        if '"' in pr:
            q.warn('prompt', 'MOTION-%s 含 ASCII 直引号（应使用全角引号“”）' % n)
    q.ok('prompt: 校验 %d/%d 个 MOTION 块' % (ncheck, len(motions)))


# ---------------- video ----------------
def stage_video(epdir, q, spec):
    ep = os.path.basename(os.path.normpath(epdir))
    cut = os.path.join(epdir, '成片')
    shots = (spec or {}).get('shots') or []
    if not os.path.isdir(cut):
        q.fail('video', '缺少 成片 目录')
        return
    bad = 0
    for s in shots:
        n = str(s.get('n'))
        p = os.path.join(cut, '%s-%s.mp4' % (ep, n))
        if not os.path.exists(p):
            q.fail('video', '缺少 %s-%s.mp4' % (ep, n))
            bad += 1
            continue
        pr = probe(p)
        if not pr or not pr['v']:
            q.fail('video', '%s 无法读取视频流' % os.path.basename(p))
            bad += 1
            continue
        w, h = pr['v'].get('width', 0), pr['v'].get('height', 0)
        if not h > w:
            q.fail('video', '%s 非竖屏 %dx%d' % (os.path.basename(p), w, h))
            bad += 1
        elif (w, h) != (720, 1280):
            q.warn('video', '%s 分辨率 %dx%d（生成标准 720x1280）' % (os.path.basename(p), w, h))
        if not pr['a']:
            q.fail('video', '%s 无音轨' % os.path.basename(p))
            bad += 1
        want = float(s.get('dur') or 0)
        if pr['dur'] and want:
            diff = abs(pr['dur'] - want)
            if diff > 2.0:
                q.fail('video', '%s 实际 %.2fs 与计划 %ss 差 %.2fs' % (os.path.basename(p), pr['dur'], want, diff))
                bad += 1
            elif diff > 1.0:
                q.warn('video', '%s 实际 %.2fs 与计划 %ss 差 %.2fs' % (os.path.basename(p), pr['dur'], want, diff))
        if not decode_ok(p):
            q.fail('video', '%s 解码报错（可能截断，需重下）' % os.path.basename(p))
            bad += 1
    if bad == 0:
        q.ok('video: %d 镜文件齐全、规格合格' % len(shots))
    # 已裁切目录（若存在）
    cutsub = os.path.join(cut, '_cut')
    cutjson = os.path.join(epdir, '_cut_%s.json' % ep)
    if os.path.isdir(cutsub) and os.path.exists(cutjson):
        cj = json.load(open(cutjson, encoding='utf-8'))
        for n in cj:
            fp = os.path.join(cutsub, '%s-%s.mp4' % (ep, n))
            if not os.path.exists(fp):
                q.fail('video', '_cut 缺少 %s-%s.mp4' % (ep, n))
        q.ok('video: _cut 共 %d 镜' % len(cj))


# ---------------- delivery ----------------
def stage_delivery(epdir, q, spec):
    ep = os.path.basename(os.path.normpath(epdir))
    proj = os.path.dirname(os.path.dirname(epdir))
    dlv = os.path.join(proj, '交付', ep)
    out = os.path.join(dlv, '%s_1080x1920_硬字幕.mp4' % ep)
    if not os.path.exists(out):
        q.fail('delivery', '缺少 %s' % out)
        return
    pr = probe(out)
    if not pr or not pr['v']:
        q.fail('delivery', '成片无法读取')
        return
    w, h = pr['v'].get('width'), pr['v'].get('height')
    if (w, h) != (1080, 1920):
        q.fail('delivery', '成片分辨率 %sx%s ≠ 1080x1920' % (w, h))
    if pr['v'].get('r_frame_rate') != '24/1':
        q.warn('delivery', '成片帧率 %s（应 24/1）' % pr['v'].get('r_frame_rate'))
    if not pr['a'] or pr['a'].get('codec_name') != 'aac':
        q.warn('delivery', '成片音轨不是 aac: %s' % (pr['a'] or {}).get('codec_name'))
    if pr['a'] and str(pr['a'].get('sample_rate')) != '48000':
        q.warn('delivery', '成片采样率 %s（应 48000）' % pr['a'].get('sample_rate'))
    if pr['dur'] and (pr['dur'] < 60 or pr['dur'] > 75):
        q.warn('delivery', '成片时长 %.2fs（目标 60–75s）' % pr['dur'])
    need = ['剧本', '分镜', '视觉设定', '图片提示词', '视频提示词', '生产指令单']
    for k in need:
        f = os.path.join(dlv, '%s_%s.md' % (ep, k))
        if not os.path.exists(f):
            q.warn('delivery', '交付目录缺少 %s_%s.md' % (ep, k))
    arch = os.path.join(dlv, '旧版', '%s_1080x1920_硬字幕.无名牌.mp4' % ep)
    arch_old = os.path.join(proj, '交付', '旧版', '%s_1080x1920_硬字幕.无名牌.mp4' % ep)
    if not (os.path.exists(arch) or os.path.exists(arch_old)):
        q.warn('delivery', '缺少无名牌归档（尚未烧名牌或未归档）')
    q.ok('delivery: %s  %.2fs  %sx%s' % (os.path.basename(out), pr['dur'] or 0, w, h))


def main():
    ap = argparse.ArgumentParser(description='一集质检门')
    ap.add_argument('epdir')
    ap.add_argument('--stage', default='all', choices=['spec', 'prompt', 'video', 'delivery', 'all'])
    a = ap.parse_args()
    epdir = os.path.abspath(a.epdir)
    q = QC()
    spec = None
    if a.stage in ('spec', 'all'):
        spec = stage_spec(epdir, q)
    elif a.stage in ('prompt', 'video', 'delivery'):
        sp = os.path.join(epdir, '_spec.json')
        if os.path.exists(sp):
            spec = json.load(open(sp, encoding='utf-8'))
    if a.stage in ('prompt', 'all'):
        stage_prompt(epdir, q, spec)
    if a.stage in ('video', 'all'):
        stage_video(epdir, q, spec)
    if a.stage in ('delivery', 'all'):
        stage_delivery(epdir, q, spec)
    print('RESULT: %s  (FAIL %d, WARN %d)' % ('FAIL' if q.fails else 'PASS', len(q.fails), len(q.warns)))
    sys.exit(1 if q.fails else 0)


if __name__ == '__main__':
    main()
