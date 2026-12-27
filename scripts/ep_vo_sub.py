# -*- coding: utf-8 -*-
"""独白字幕版：独白由视频模型以画外音生成，这里只按 _cut 时间轴补 Monologue 字幕并重烧交付版。

用法: python ep_vo_sub.py <EP目录>
输入: <EP目录>/_spec.json（narration / narration_t）、_cut_<EP>.json、
      完整视频/<EP>.ass、完整视频/<EP>_master_1080x1920.mp4
输出: 完整视频/<EP>_vo.ass、交付/<EP>/<EP>_1080x1920_硬字幕.mp4（含 0.45s 淡出）
"""
import json, os, re, subprocess, sys


def run(cmd, cwd=None):
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if r.returncode != 0:
        raise SystemExit('FAIL ' + ' '.join(cmd) + '\n' + r.stderr[-600:])
    return r


def dur_of(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nw=1:nk=1', p], capture_output=True, text=True)
    return float(r.stdout.strip())


def ts(t):
    h = int(t // 3600); m = int((t % 3600) // 60)
    return '%d:%02d:%05.2f' % (h, m, t - h * 3600 - m * 60)


epdir = os.path.abspath(sys.argv[1])
ep = os.path.basename(epdir).replace('_', '')
project = os.path.dirname(os.path.dirname(epdir))
spec = json.load(open(os.path.join(epdir, '_spec.json'), encoding='utf-8'))
cut = json.load(open(os.path.join(epdir, '_cut_%s.json' % ep), encoding='utf-8'))

start, t = {}, 0.0
for n in sorted(cut, key=lambda x: int(x)):
    start[n] = round(t, 3); t += cut[n]['dur']

lines = []
for s in spec['shots']:
    if not s.get('narration'):
        continue
    a = start[s['n']] + float(s.get('narration_t', 0.6))
    est = max(1.2, min(5.0, len(s['narration']) / 4.2 + 0.6))
    b = min(start[s['n']] + cut[s['n']]['dur'] - 0.15, a + est)
    lines.append('Dialogue: 0,%s,%s,Monologue,,0,0,0,,%s' % (ts(a), ts(b), s['narration']))
if not lines:
    print('NO NARRATION（_spec.json 无 narration，跳过）')
    sys.exit(0)

ass_in = os.path.join(epdir, '完整视频', '%s.ass' % ep)
ass_out = os.path.join(epdir, '完整视频', '%s_vo.ass' % ep)
if not os.path.exists(ass_in):
    raise SystemExit('缺少 %s（请先运行 ep_post.py）' % ass_in)
src_ass = open(ass_in, encoding='utf-8-sig').read()
# build_ass 会从《视频提示词.md》的「画外音（中文…）：…」行自动抽出 Monologue 字幕；
# 若 ASS 里已经有 Monologue 行，再追加会重复，这里直接跳过（幂等）。
if ',Monologue,' in src_ass:
    print('SKIP: %s 已含 Monologue 字幕（build_ass 已从提示词抽取），不重复追加' % os.path.basename(ass_in))
    sys.exit(0)
src = src_ass.rstrip('\n') + '\n' + '\n'.join(lines) + '\n'
open(ass_out, 'w', encoding='utf-8').write(src)

master = os.path.join(epdir, '完整视频', '%s_master_1080x1920.mp4' % ep)
dlv = os.path.join(project, '交付', ep); os.makedirs(dlv, exist_ok=True)
out = os.path.join(dlv, '%s_1080x1920_硬字幕.mp4' % ep)
D = dur_of(master); fade = 0.45; st = round(D - fade, 3)
run(['ffmpeg', '-y', '-v', 'error', '-i', master,
     '-vf', 'scale=1080:1920:flags=lanczos,ass=%s_vo.ass,fade=t=out:st=%s:d=%s' % (ep, st, fade),
     '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
     '-r', '24', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-movflags', '+faststart', out],
    cwd=os.path.join(epdir, '完整视频'))
print('DONE', out, round(dur_of(out), 2))
