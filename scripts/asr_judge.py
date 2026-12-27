# -*- coding: utf-8 -*-
"""单镜 / 整集 ASR 判废器：从《视频提示词.md》自动取出本镜台词，转写后判定是否只有这些台词。

用法:
  python asr_judge.py <视频文件> --ep <EP目录> --shot EP001-001
  python asr_judge.py <视频文件> --lines "示例台词一|示例台词二"   # 多条用 | 分隔
  python asr_judge.py <视频文件> --lines NONE              # 无对白镜
  python asr_judge.py --ep <EP目录>                        # 整集：逐镜判 成片/<EP>-<n>.mp4
  python asr_judge.py --ep <EP目录> --shots 003,005        # 只判指定镜

输出末行 JUDGE PASS / JUDGE FAIL；退出码 0=PASS 1=FAIL。
判定规则（字符级覆盖率，繁简先统一）:
  1) 有对白镜：把整轨转写拼成一条串，与期望台词串做最优对齐；
     未被对齐上的中文字数 >= 4 即判「额外念白」；
     另要求每一句期望台词被覆盖到 60% 以上（防漏说）；拼音级同音差异不算错。
  2) 无对白镜：任何一段中文字数 >= 4 且 no_speech_prob < 0.45 即判废
     （近静音轨的 ASR 幻觉用底噪能量阈值复核，不直接判废）。
  3) 电平只作披露不参与判定。
"""
import sys, os, re, difflib, subprocess, tempfile, wave
import numpy as np
from faster_whisper import WhisperModel

try:
    import zhconv
except Exception:
    zhconv = None

try:
    from pypinyin import lazy_pinyin
except Exception:  # 无 pypinyin 时退化为纯字符比对
    lazy_pinyin = None


def _model_dir():
    """环境变量 ASR_MODEL_DIR > 从命令行路径/当前目录逐级向上找 .models/faster-whisper-{medium,small}。"""
    env = os.environ.get('ASR_MODEL_DIR')
    if env:
        return env
    starts = [os.getcwd()] + [a for a in sys.argv[1:] if not a.startswith('-') and os.path.exists(a)]
    bases = []
    for st in starts:
        cur = os.path.abspath(st)
        if os.path.isfile(cur):
            cur = os.path.dirname(cur)
        for _ in range(6):
            if cur not in bases:
                bases.append(cur)
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    for name in ('faster-whisper-medium', 'faster-whisper-small'):
        for b in bases:
            p = os.path.join(b, '.models', name)
            if os.path.isdir(p):
                return p
    return os.path.join(os.getcwd(), '.models', 'faster-whisper-medium')


MODEL_DIR = _model_dir()
_m = None


def model():
    global _m
    if _m is None:
        _m = WhisperModel(MODEL_DIR, device='cpu', compute_type='int8')
    return _m


_CN = '零一二三四五六七八九'


def _int2cn(n):
    """阿拉伯数字转中文读法（0-9999），修 ASR 把「十一点四十」转成「11点40」的字符级误判。"""
    if n < 10:
        return _CN[n]
    if n < 20:
        return '十' + (_CN[n % 10] if n % 10 else '')
    if n < 100:
        return _CN[n // 10] + '十' + (_CN[n % 10] if n % 10 else '')
    if n < 1000:
        s = _CN[n // 100] + '百'
        r = n % 100
        if r == 0:
            return s
        return s + ('零' if r < 10 else '') + _int2cn(r)
    s = _CN[n // 1000] + '千'
    r = n % 1000
    if r == 0:
        return s
    return s + ('零' if r < 100 else '') + _int2cn(r)


def norm(t):
    if zhconv is not None:
        t = zhconv.convert(t, 'zh-cn')
    t = re.sub(r'\d+', lambda m: _int2cn(int(m.group())), t)
    return re.sub(r'[^\u4e00-\u9fff]', '', t)


def cjk_len(t):
    return len(norm(t))


def py(t):
    """中文转无调拼音音节序列；无 pypinyin 时返回字符序列。"""
    if lazy_pinyin is None:
        return list(norm(t))
    return [x for x in lazy_pinyin(norm(t)) if x]


def seg_db(v, t0, t1):
    """取片段平均电平（dBFS），用于识别静音轨上的 ASR 幻觉。"""
    p = subprocess.run(['ffmpeg', '-hide_banner', '-ss', '%.2f' % t0, '-t', '%.2f' % max(0.05, t1 - t0),
                        '-i', v, '-af', 'volumedetect', '-f', 'null', 'NUL'],
                       capture_output=True, text=True)
    m = re.search(r'mean_volume: (-?[\d.]+) dB', p.stderr)
    return float(m.group(1)) if m else -99.0


def parse_md(ep_dir, shot):
    md = os.path.join(ep_dir, '视频提示词.md')
    txt = open(md, encoding='utf-8').read()
    m = re.search(r'^## MOTION-' + re.escape(shot) + r'\b.*?(?=^## MOTION-|\Z)',
                  txt, re.M | re.S)
    if not m:
        raise SystemExit('shot %s not found in %s' % (shot, md))
    lines = re.findall(r'：“([^”]+)”', m.group(0))
    return [x.strip() for x in lines if x.strip()]


def probe_volume(v):
    p = subprocess.run(['ffmpeg', '-hide_banner', '-i', v, '-af', 'volumedetect',
                        '-f', 'null', 'NUL'], capture_output=True, text=True)
    s = p.stderr
    mean = re.search(r'mean_volume: (-?[\d.]+) dB', s)
    mx = re.search(r'max_volume: (-?[\d.]+) dB', s)
    return (float(mean.group(1)) if mean else 0.0,
            float(mx.group(1)) if mx else 0.0)


def transcribe(v):
    # 只在整轨偏小时提升电平（提升过大会削波、反而让识别变差；正常电平轨不提升）
    mean_db, _ = probe_volume(v)
    boost = int(max(0, min(18, round(-24.0 - mean_db)))) if mean_db < -24 else 0
    wav = os.path.join(tempfile.gettempdir(), 'asrjudge_%d.wav' % os.getpid())
    cmd = ['ffmpeg', '-y', '-v', 'error', '-i', v, '-vn', '-ac', '1', '-ar', '16000']
    if boost:
        cmd += ['-filter:a', 'volume=%ddB' % boost]
    cmd.append(wav)
    subprocess.run(cmd, check=True)
    w = wave.open(wav, 'rb')
    a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    w.close()
    os.remove(wav)
    segs, _ = model().transcribe(a, language='zh', vad_filter=False, beam_size=5,
                                 temperature=0.0, condition_on_previous_text=False)
    return [(s.start, s.end, s.no_speech_prob, s.text.strip()) for s in segs]


def judge(v, exp, quiet=False):
    """返回 (ok, reason_list, segs)。"""
    segs = transcribe(v)
    mean_db, max_db = probe_volume(v)
    reasons = []

    if not exp:
        for (a, b, nsp, t) in segs:
            if cjk_len(t) >= 4 and nsp < 0.45:
                db = seg_db(v, a, b)
                if db < -33.0:
                    continue  # 近静音轨上的 ASR 幻觉，不算人声
                reasons.append('无对白镜却检出人声 %.2f-%.2f nsp=%.2f seg=%.1fdB 「%s」' % (a, b, nsp, db, t))
    else:
        refs = [norm(x) for x in exp]
        asr_all = norm(''.join(t for (_a, _b, _n, t) in segs))
        sm = difflib.SequenceMatcher(None, asr_all, ''.join(refs))
        covered = sum(bl.size for bl in sm.get_matching_blocks())
        extra = len(asr_all) - covered
        ref_py = [py(x) for x in exp]
        asr_py = py(asr_all)
        all_ref_py = [s for r in ref_py for s in r]
        py_extra = len(asr_py) - sum(bl.size for bl in
                                     difflib.SequenceMatcher(None, asr_py, all_ref_py).get_matching_blocks())
        py_ok = (py_extra < 4)
        py_cov = []
        for r in ref_py:
            cov = sum(bl.size for bl in difflib.SequenceMatcher(None, asr_py, r).get_matching_blocks())
            py_cov.append(cov / float(len(r)) if r else 1.0)
        py_homophone_ok = py_ok and all(c >= 0.7 for c in py_cov)

        char_reasons = []
        for i, r in enumerate(refs):
            cov = sum(bl.size for bl in difflib.SequenceMatcher(None, asr_all, r).get_matching_blocks())
            if len(r) and cov < 0.6 * len(r):
                char_reasons.append('未命中/漏说台词「%s」(覆盖 %d/%d 字)' % (exp[i], cov, len(r)))
        if extra >= 4:
            char_reasons.append('台词外多出 %d 个中文字：转写「%s」/ 期望「%s」'
                                % (extra, asr_all, ''.join(refs)))
        if char_reasons:
            if py_homophone_ok:
                print('  NOTE: 字符级未过，拼音级同音对齐通过（ASR 同音字差异，非真错）')
            else:
                reasons.extend(char_reasons)

    if not quiet:
        print('--- 转写 ---')
        for (a, b, nsp, t) in segs:
            print('  %6.2f-%6.2f nsp=%.3f %s' % (a, b, nsp, t))
        print('  期望: %s' % ('（无对白）' if not exp else ' | '.join(exp)))
        print('  电平: mean=%.1fdB max=%.1fdB' % (mean_db, max_db))
        for r in reasons:
            print('  FAIL: %s' % r)
    return (len(reasons) == 0), reasons, segs


def main():
    argv = sys.argv[1:]
    if '--ep' in argv and (argv[0] == '--ep' or len(argv) == 0 or argv[0].startswith('--')):
        # 整集模式： python asr_judge.py --ep <EP目录> [--shots 003,005]
        epdir = os.path.abspath(argv[argv.index('--ep') + 1])
        ep = os.path.basename(os.path.normpath(epdir)).replace('_', '')
        shots_filter = None
        if '--shots' in argv:
            raw = argv[argv.index('--shots') + 1]
            # PowerShell 会把未加引号的 002,005,012 归一成 2,5,12 —— 这里补零对齐镜号
            shots_filter = set(x.strip().zfill(3) for x in str(raw).split(',') if x.strip())
        md = open(os.path.join(epdir, '视频提示词.md'), encoding='utf-8').read()
        nums = re.findall(r'^##\s+MOTION-' + re.escape(ep) + r'-(\d+[A-Z]?)', md, re.M)
        cut = os.path.join(epdir, '成片')
        ok_all = True
        ran = 0
        for n in nums:
            if shots_filter and n not in shots_filter:
                continue
            ran += 1
            v = os.path.join(cut, '%s-%s.mp4' % (ep, n))
            if not os.path.exists(v):
                print('%s-%s MISSING %s' % (ep, n, v))
                ok_all = False
                continue
            exp = parse_md(epdir, '%s-%s' % (ep, n))
            print('=== %s-%s ===' % (ep, n))
            ok, reasons, _ = judge(v, exp)
            print('%s-%s %s' % (ep, n, 'JUDGE PASS' if ok else 'JUDGE FAIL'))
            if not ok:
                ok_all = False
        if ran == 0:
            print('NO SHOTS MATCHED（可用镜号: %s）' % ','.join(nums))
            return 2
        print('SUMMARY JUDGE %s (%d 镜)' % ('PASS' if ok_all else 'FAIL', ran))
        return 0 if ok_all else 1

    # 单镜模式： python asr_judge.py <视频文件> --ep <EP目录> --shot EP001-001 | --lines ...
    v = argv[0]
    exp = None
    if '--ep' in argv:
        ep = argv[argv.index('--ep') + 1]
        shot = argv[argv.index('--shot') + 1]
        exp = parse_md(ep, shot)
    elif '--lines' in argv:
        raw = argv[argv.index('--lines') + 1]
        exp = [] if raw.strip().upper() == 'NONE' else raw.split('|')
    if exp is None:
        raise SystemExit(__doc__)
    ok, reasons, segs = judge(v, exp)
    print('JUDGE %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
