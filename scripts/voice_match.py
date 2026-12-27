# -*- coding: utf-8 -*-
"""声线匹配：把“视频里角色本来就有的声音”与 edge-tts 候选声线做客观比对。

用法（项目根取环境变量 DRAMA_ROOT 或当前目录）:
  python voice_match.py cands f|m|all          # 打印候选声线的基准 F0/质心/平坦度
  python voice_match.py scan  EP0NN            # 逐条测量该集 Default 对白（视频里角色已有的声音）
  python voice_match.py seg <wav|mp4> <t0> <t1> <文本> [f|m|all]   # 指定片段 vs 候选
  python voice_match.py f0 <wav|mp4> ...       # 直接测一组文件的 F0
  python voice_match.py sweep <voice> <文本> <pitch列表如 0Hz,-4Hz,-8Hz>

判定依据：中位基频 F0（说话人音高的主特征）为主，谱质心（明亮度）/谱平坦度（气声感）为辅。
"""
import sys, os, re, subprocess, wave
import numpy as np

FFMPEG = 'ffmpeg'


def _find_root():
    env = os.environ.get('DRAMA_ROOT')
    if env:
        return env
    cur = os.getcwd()
    for _ in range(8):
        if os.path.exists(os.path.join(cur, 'drama.json')):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.getcwd()


ROOT = _find_root()
ASS_DIR = os.path.join(ROOT, '剧集')
TMP = os.path.join(os.environ.get('TEMP', '.'), '_vm')
REF = '这句话，我只说给你一个人听。'

CANDS_F = [
    ('晓晓 +0% +0Hz', 'zh-CN-XiaoxiaoNeural', '+0%', '+0Hz'),
    ('晓晓 -10% -2Hz', 'zh-CN-XiaoxiaoNeural', '-10%', '-2Hz'),
    ('晓伊 +0% +0Hz', 'zh-CN-XiaoyiNeural', '+0%', '+0Hz'),
    ('晓伊 -6% -6Hz', 'zh-CN-XiaoyiNeural', '-6%', '-6Hz'),
    ('晓伊 +6% +10Hz', 'zh-CN-XiaoyiNeural', '+6%', '+10Hz'),
    ('Ava  -8% -2Hz', 'en-US-AvaMultilingualNeural', '-8%', '-2Hz'),
    ('Emma -8% -6Hz', 'en-US-EmmaMultilingualNeural', '-8%', '-6Hz'),
    ('晓臻 -8% -6Hz', 'zh-TW-HsiaoChenNeural', '-8%', '-6Hz'),
]
CANDS_M = [
    ('云健 +0% +0Hz', 'zh-CN-YunjianNeural', '+0%', '+0Hz'),
    ('云健 -10% -6Hz', 'zh-CN-YunjianNeural', '-10%', '-6Hz'),
    ('云希 +0% +0Hz', 'zh-CN-YunxiNeural', '+0%', '+0Hz'),
    ('云希 -6% -4Hz', 'zh-CN-YunxiNeural', '-6%', '-4Hz'),
    ('云扬 +0% +0Hz', 'zh-CN-YunyangNeural', '+0%', '+0Hz'),
    ('云扬 -6% -4Hz', 'zh-CN-YunyangNeural', '-6%', '-4Hz'),
    ('云夏 +0% +0Hz', 'zh-CN-YunxiaNeural', '+0%', '+0Hz'),
    ('Andrew -6% -4Hz', 'en-US-AndrewMultilingualNeural', '-6%', '-4Hz'),
    ('Brian  -6% -4Hz', 'en-US-BrianMultilingualNeural', '-6%', '-4Hz'),
]


def load(path, t0=None, t1=None):
    os.makedirs(TMP, exist_ok=True)
    w = os.path.join(TMP, 'x.wav')
    cmd = [FFMPEG, '-y', '-v', 'error']
    if t0 is not None:
        cmd += ['-ss', str(t0), '-t', str(t1 - t0)]
    cmd += ['-i', path, '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', w]
    subprocess.run(cmd, check=True)
    f = wave.open(w, 'rb')
    a = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    f.close()
    return a, 16000


def f0_track(x, sr, lo_hz=70, hi_hz=420):
    """40ms 帧、10ms 步长，自相关估计 F0，返回 voiced 帧的中位 F0"""
    N, H = int(0.040 * sr), int(0.010 * sr)
    lo, hi = int(sr / hi_hz), int(sr / lo_hz)
    vals = []
    for i in range(0, max(0, len(x) - N), H):
        fr = x[i:i + N]
        if np.sqrt(np.mean(fr ** 2)) < 0.01:
            continue
        fr = fr - fr.mean()
        ac = np.correlate(fr, fr, 'full')[N - 1:]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        seg = ac[lo:hi]
        if len(seg) == 0:
            continue
        pk = int(np.argmax(seg)) + lo
        if ac[pk] > 0.4:
            vals.append(sr / pk)
    if not vals:
        return 0.0, 0
    return float(np.median(vals)), len(vals)


def centroid(x, sr):
    X = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    f = np.fft.rfftfreq(len(x), 1.0 / sr)
    return float(np.sum(f * X) / max(1e-9, np.sum(X)))


def flatness(x):
    X = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2 + 1e-12
    return float(np.exp(np.mean(np.log(X))) / np.mean(X))


def tts_feats(name, voice, rate, pitch, text=REF):
    mp3 = os.path.join(TMP, 'c.mp3')
    w = os.path.join(TMP, 'c.wav')
    for p in (mp3, w):
        if os.path.exists(p):
            os.remove(p)
    subprocess.run([sys.executable, '-m', 'edge_tts', '--voice', voice, '--rate=' + rate,
                    '--pitch=' + pitch, '--text', text, '--write-media', mp3],
                   capture_output=True)
    if not os.path.exists(mp3):
        return None
    subprocess.run([FFMPEG, '-y', '-v', 'error', '-i', mp3, '-ac', '1', '-ar', '16000',
                    '-c:a', 'pcm_s16le', w], check=True)
    f = wave.open(w, 'rb')
    y = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    f.close()
    c, n = f0_track(y, 16000)
    return c, centroid(y, 16000), flatness(y), len(y) / 16000.0


def cmd_cands(which, text=REF):
    c = CANDS_F + CANDS_M if which == 'all' else (CANDS_M if which == 'm' else CANDS_F)
    print('候选声线（念：%s）' % text)
    for name, voice, rate, pitch in c:
        r = tts_feats(name, voice, rate, pitch, text)
        if r is None:
            print('  %-18s TTS失败' % name); continue
        print('  %-18s F0=%3.0fHz  质心=%4.0fHz  平坦度=%.4f  时长=%.2fs' % (name, r[0], r[1], r[2], r[3]))


def cmd_scan(ep):
    p = os.path.join(ASS_DIR, ep, '完整视频', ep + '.mp4')
    if not os.path.exists(p):
        p = os.path.join(ASS_DIR, ep, '完整视频', ep + '_master_1080x1920.mp4')
    a = os.path.join(ASS_DIR, ep, '完整视频', ep + '.ass')
    lines = []
    for ln in open(a, encoding='utf-8', errors='ignore'):
        if not ln.startswith('Dialogue:'):
            continue
        m = re.match(r'Dialogue:\s*\d+,(\d+):(\d+):(\d+)\.(\d+),(\d+):(\d+):(\d+)\.(\d+),(\w+),', ln)
        if not m or m.group(9) != 'Default':
            continue
        g = [int(x) for x in m.groups()[:8]]
        s = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 100.0
        e = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 100.0
        txt = ln.split(',,0,0,0,,', 1)[-1].strip()
        lines.append((s, e, txt))
    print('%s 视频内既有声音（Default 对白）' % ep)
    for s, e, txt in sorted(lines):
        x, sr = load(p, s, e)
        f0, n = f0_track(x, sr)
        flag = '样本不足' if n < 25 else ''
        print('  %6.2f-%6.2f F0=%3.0fHz 质心=%4.0fHz 平坦=%0.4f 帧%3d %s  %s'
              % (s, e, f0, centroid(x, sr), flatness(x), n, flag, txt))


def cmd_seg(path, t0, t1, text, which):
    x, sr = load(path, t0, t1)
    f0, n = f0_track(x, sr)
    print('目标 %s [%.2f-%.2f]  F0=%.0fHz  质心=%.0fHz  平坦度=%.4f  (voiced帧%d)'
          % (os.path.basename(path), t0, t1, f0, centroid(x, sr), flatness(x), n))
    cmd_cands(which, text)


def cmd_sweep(text, voice, pitches):
    print('声线 %s 念：%s' % (voice, text))
    for p in pitches.split(','):
        name = '%s %s' % (voice.split('-')[-1], p)
        r = tts_feats(name, voice, '-10%', p, text)
        if r is None:
            print('  %-16s TTS失败' % p); continue
        print('  pitch %-8s F0=%3.0fHz  质心=%4.0fHz  时长=%.2fs' % (p, r[0], r[1], r[3]))


def cmd_f0(path):
    x, sr = load(path)
    f0, n = f0_track(x, sr)
    print('  %-24s F0=%3.0fHz  质心=%4.0fHz  平坦=%.4f  帧%3d  时长=%.2fs'
          % (os.path.basename(path), f0, centroid(x, sr), flatness(x), n, len(x) / sr))


if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'f0':
        for p in sys.argv[2:]:
            cmd_f0(p)
    elif c == 'cands':
        cmd_cands(sys.argv[2] if len(sys.argv) > 2 else 'all')
    elif c == 'sweep':
        cmd_sweep(sys.argv[2], sys.argv[3], sys.argv[4])
    elif c == 'scan':
        cmd_scan(sys.argv[2])
    elif c == 'seg':
        cmd_seg(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), sys.argv[5],
                sys.argv[6] if len(sys.argv) > 6 else 'f')
    else:
        raise SystemExit(__doc__)
