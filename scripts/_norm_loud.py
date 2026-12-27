# -*- coding: utf-8 -*-
"""两遍 loudnorm 把成片响度统一到指定 LUFS（视频流直接复制，只重编码音频）。

用法: python _norm_loud.py <目标I> <文件1> [文件2 ...]
例:   python _norm_loud.py -21 "D:\\dramas\\新剧名\\交付\\EP001\\EP001_1080x1920_硬字幕.mp4"
"""
import json, os, re, subprocess, sys

I = float(sys.argv[1])
files = sys.argv[2:]


def measure(p):
    r = subprocess.run(['ffmpeg', '-y', '-i', p, '-vn', '-af',
                        'loudnorm=I=%s:TP=-2:LRA=11:print_format=json' % I, '-f', 'null', 'NUL'],
                       capture_output=True, text=True, encoding='utf-8', errors='ignore')
    m = re.search(r'\{[\s\S]*?"input_i"[\s\S]*?\}', r.stderr)
    return json.loads(m.group(0))


for p in files:
    if not os.path.exists(p):
        print('SKIP-MISSING', p); continue
    d = measure(p)
    if str(d.get('input_i', '')).startswith('-inf') or str(d.get('input_i', '')) == 'inf':
        print('SKIP-SILENT（无有效音频可测）', os.path.basename(p))
        continue
    tmp = p + '.norm.tmp.mp4'
    af = ('loudnorm=I=%s:TP=-2:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:'
          'measured_thresh=%s:offset=%s:linear=true' % (
              I, d['input_i'], d['input_tp'], d['input_lra'], d['input_thresh'], d['target_offset']))
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', p, '-c:v', 'copy', '-af', af,
                    '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
                    '-movflags', '+faststart', tmp], check=True)
    os.replace(tmp, p)
    print('NORMALIZED', os.path.basename(p), d['input_i'], '->', I)
