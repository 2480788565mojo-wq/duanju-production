# -*- coding: utf-8 -*-
"""按《视频提示词.md》自动抽取对白/独白 + 逐镜 ASR 打点，生成硬字幕 ASS。

用法:  python build_ass.py <EP目录>            # 例如 D:\\dramas\\新剧名\\剧集\\EP001
       python build_ass.py <EP目录> --dry      # 只打印抽取结果与时间轴，不写 ASS

规则:
  - 从《视频提示词.md》的 MOTION-EP0NN-00X 段落里抽两种行:
      角色（中文）："……"                      -> 对白 (Default)
      角色的画外音（中文，……）："……"          -> 心理独白 (Monologue)
  - 段落内按出现顺序；整段文本按逗号/句号切成 ≤16 字的字幕行
  - 时间轴: 对每条字幕，取该镜音频的【词级 ASR】结果，按各字幕行字数占比切分
    （ASR 有同音错字，不逐字比对，只按字数占比对齐）
  - 字幕样式全白、与对白完全一致（独白不用斜体）
  - ASR 模型目录：环境变量 ASR_MODEL_DIR > 从 EP 目录/当前目录逐级向上找 .models/faster-whisper-small
"""
import sys, os, re, json, subprocess, wave
import numpy as np
from faster_whisper import WhisperModel

MODEL_DIR = os.environ.get('ASR_MODEL_DIR', '')


def find_model_dir(start):
    """定位 ASR 模型：ASR_MODEL_DIR > start 与当前目录逐级向上找 .models/faster-whisper-small。"""
    env = os.environ.get('ASR_MODEL_DIR')
    if env:
        return env
    bases = []
    for base0 in (start, os.getcwd()):
        cur = os.path.abspath(base0)
        for _ in range(6):
            if cur not in bases:
                bases.append(cur)
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    for b in bases:
        p = os.path.join(b, '.models', 'faster-whisper-small')
        if os.path.isdir(p):
            return p
    return os.path.join(os.getcwd(), '.models', 'faster-whisper-small')
PUNC = '，。、！？：；,.!?;:'
RE_MONO = re.compile(r'([\u4e00-\u9fa5]{1,8})的画外音（中文[^）]*）：“([^”]+)”')
RE_DIAL = re.compile(r'([\u4e00-\u9fa5]{2,8})（中文[^）]*）：“([^”]+)”')
# 同一镜里对白与独白可能混排，必须按在提示词正文里出现的先后抽，不能分两遍（否则独白恒排在对白前）
RE_ANY = re.compile(r'[\u4e00-\u9fa5]{1,8}的画外音（中文[^）]*）：“([^”]+)”|[\u4e00-\u9fa5]{2,8}（中文[^）]*）：“([^”]+)”')


def dur_of(p):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                          '-of', 'default=nw=1:nk=1', p], capture_output=True, text=True).stdout.strip()
    return float(out)


_MODEL = None


def get_model():
    # 逐镜都新建 WhisperModel 会反复申请大块内存，低内存时容易 mkl_malloc 失败
    global _MODEL
    if _MODEL is None:
        if not os.path.isdir(MODEL_DIR):
            raise SystemExit('找不到 ASR 模型目录: %s（可用环境变量 ASR_MODEL_DIR 指定 faster-whisper 模型目录）' % MODEL_DIR)
        _MODEL = WhisperModel(MODEL_DIR, device='cpu', compute_type='int8')
    return _MODEL


def asr_words(shot_path, cache):
    if os.path.exists(cache):
        return json.load(open(cache, encoding='utf-8'))
    wav = cache[:-5] + '.wav'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', shot_path, '-vn', '-ac', '1', '-ar', '16000', wav], check=True)
    m = get_model()
    w = wave.open(wav, 'rb')
    a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    w.close()
    segs, _ = m.transcribe(a, language='zh', vad_filter=False, beam_size=5,
                           temperature=0.0, word_timestamps=True)
    words = []
    for s in segs:
        for x in (s.words or []):
            t = ''.join(c for c in x.word if c not in PUNC and not c.isspace())
            if t:
                words.append([t, float(x.start), float(x.end)])
    json.dump(words, open(cache, 'w', encoding='utf-8'), ensure_ascii=False)
    return words


def parse_prompts(md):
    """-> [(shot_no, [(style, text), ...]), ...]"""
    out = []
    blocks = re.split(r'\n##\s+', md)[1:]
    for b in blocks:
        m = re.match(r'MOTION-EP\d+-(\d+[A-Z]?)', b)
        if not m:
            continue
        shot = m.group(1)
        lines = []
        for mm in re.finditer(r'### 可复制提示词\s*\n>\s*([^\n]+)', b):
            txt = mm.group(1)
            for mo in RE_ANY.finditer(txt):
                lines.append(('M', mo.group(1)) if mo.group(1) is not None else ('D', mo.group(2)))
        out.append((shot, lines))
    return out


def split_clauses(text):
    parts = re.split('[' + PUNC + ']', text)
    return [p for p in parts if p]


# 不计入字数的非发声符号：破折号/省略号/引号/括号等，ASR 不会念出来，
# 若算进字数占比会把字幕边界推到相邻句上去（如 006 的「——」让首句多挂近 2 秒）
NONSPOKEN = '—–…「」『』“”‘’《》〈〉（）()'


def spoken_len(s):
    return sum(1 for ch in s if ch not in PUNC and ch not in NONSPOKEN and not ch.isspace())


def build(epdir, dry=False):
    global MODEL_DIR
    MODEL_DIR = find_model_dir(epdir)
    ep = os.path.basename(os.path.normpath(epdir))
    md = open(os.path.join(epdir, '视频提示词.md'), encoding='utf-8').read()
    shots = parse_prompts(md)
    cut = os.path.join(epdir, '成片')
    cutsub = os.path.join(cut, '_cut')
    if os.path.isdir(cutsub):
        cut = cutsub
    tc = os.path.join(cut, '_t')
    os.makedirs(tc, exist_ok=True)

    # 逐镜时长（只统计实际存在的成片；未采用镜位不占时间轴）
    durs = {}
    for shot, _ in shots:
        p = os.path.join(cut, '%s-%s.mp4' % (ep, shot))
        if os.path.exists(p):
            durs[shot] = dur_of(p)
    starts = {}
    acc = 0.0
    for shot, _ in shots:
        if shot not in durs:
            continue
        starts[shot] = acc
        acc += durs[shot]
    total = acc

    events = []
    for shot, lines in shots:
        clauses = []
        for style, text in lines:
            for c in split_clauses(text):
                clauses.append((style, c))
        if not clauses or shot not in durs:
            continue
        p = os.path.join(cut, '%s-%s.mp4' % (ep, shot))
        words = asr_words(p, os.path.join(tc, 'asr-%s.json' % shot))
        # 词级 -> 字符时间轴
        pts = []
        for w, s, e in words:
            n = len(w)
            for i in range(n):
                pts.append(s + (e - s) * (i + 0.5) / n)
        if not pts:
            pts = [0.0]
        A = len(pts)
        L = sum(spoken_len(c) for _, c in clauses) or 1
        prev = 0
        for style, c in clauses:
            n = spoken_len(c) or 1
            a = int(round(A * prev / L))
            b = int(round(A * (prev + n) / L))
            t0 = pts[min(max(a, 0), A - 1)] - 0.15
            # 收尾取本句最后一个字的时间点（b-1），否则会把之后那句的第一个字算进来，
            # 一遇到句中停顿（如「姓何」后停了 2.5s）字幕就会多挂两三秒
            t1 = pts[min(max(b - 1, 0), A - 1)] + 0.30
            t0 = max(0.0, min(t0, durs[shot] - 0.5))
            t1 = max(t0 + 0.6, min(t1, durs[shot] - 0.05))
            events.append([style, c, starts[shot] + t0, starts[shot] + t1, shot])
            prev += n

    # 同一镜内相邻字幕不允许叠压：相接处取中点
    for k in range(len(events) - 1):
        if events[k][4] == events[k + 1][4] and events[k][3] > events[k + 1][2]:
            mid = (events[k][3] + events[k + 1][2]) / 2.0
            events[k][3] = mid
            events[k + 1][2] = mid

    if dry:
        for style, c, t0, t1, shot in events:
            print('%-4s %-6.2f-%-6.2f  [%s] %s' % (shot, t0, t1, style, c))
        print('total=%.3f' % total)
        return None

    def ts(t):
        h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
        return '%d:%02d:%05.2f' % (h, m, s)

    hdr = ['[Script Info]',
           '; %s 硬字幕（烧入 1080x1920 交付版）' % ep,
           '; 对白/独白由《视频提示词.md》自动抽取；时间轴由逐镜词级 ASR 按字数占比打点',
           'ScriptType: v4.00+', 'PlayResX: 1080', 'PlayResY: 1920', 'WrapStyle: 0',
           'ScaledBorderAndShadow: yes', '',
           '[V4+ Styles]',
           'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, '
           'BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, '
           'BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
           'Style: Default,Microsoft YaHei,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,'
           '0,0,0,0,100,100,0,0,1,4,0,2,40,40,280,1',
           'Style: Monologue,Microsoft YaHei,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,'
           '0,0,0,0,100,100,0,0,1,4,0,2,40,40,280,1',
           '', '[Events]',
           'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    for style, c, t0, t1, shot in events:
        hdr.append('Dialogue: 0,%s,%s,%s,,0,0,0,,%s' % (ts(t0), ts(t1),
                                                        'Monologue' if style == 'M' else 'Default', c))
    out = os.path.join(epdir, '完整视频', '%s.ass' % ep)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'w', encoding='utf-8').write('\n'.join(hdr) + '\n')
    print('WROTE %s  (%d 行, 总时长 %.3fs)' % (out, len(events), total))
    for style, c, t0, t1, shot in events:
        print('  %-4s %-6.2f-%-6.2f [%s] %s' % (shot, t0, t1, style, c))
    return out


if __name__ == '__main__':
    build(sys.argv[1], dry=('--dry' in sys.argv))
