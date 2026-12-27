# -*- coding: utf-8 -*-
"""通用后期：按 _spec.json 的每镜计划时长裁切 1080×1920 → 字幕 → 母版 → 烧录 1080p。

用法: python ep_post.py <EP目录>        （<EP目录> = <项目根>/剧集/EP0NN）
前置: 成片/<EP>-001..NNN.mp4 齐全；视频提示词.md / _spec.json 已生成。
输出: 成片/_cut、完整视频/<EP>.ass、<EP>_master_1080x1920.mp4、
      交付/<EP>/<EP>_1080x1920_硬字幕.mp4
"""
import os, sys, json, subprocess

epdir = os.path.abspath(sys.argv[1])
ep = os.path.basename(epdir).replace('_', '')
project = os.path.dirname(os.path.dirname(epdir))
src = os.path.join(epdir, '成片')
cutdir = os.path.join(src, '_cut')
os.makedirs(cutdir, exist_ok=True)
spec = json.load(open(os.path.join(epdir, '_spec.json'), encoding='utf-8'))
dur_of = lambda p: float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                         '-of', 'default=nw=1:nk=1', p], capture_output=True, text=True).stdout.strip())


def run(cmd, cwd=None):
    subprocess.run(cmd, check=True, cwd=cwd)


# 1) 裁剪表
cut = {}
total = 0.0
for sp in spec['shots']:
    v = os.path.join(src, '%s-%s.mp4' % (ep, sp['n']))
    if not os.path.exists(v):
        raise SystemExit('MISSING ' + v)
    L = dur_of(v)
    s = 0.30 if L > 1.0 else 0.0
    d = min(float(sp['dur']), L - s)
    cut[sp['n']] = {'start': round(s, 2), 'dur': round(d, 2)}
    total += d
json.dump(cut, open(os.path.join(epdir, '_cut_%s.json' % ep), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('CUT total %.2fs' % total)

# 2) 逐镜裁切到 1080×1920 / 48kHz
for n, c in sorted(cut.items()):
    dst = os.path.join(cutdir, '%s-%s.mp4' % (ep, n))
    run(['ffmpeg', '-y', '-v', 'error', '-ss', '%.3f' % c['start'],
         '-i', os.path.join(src, '%s-%s.mp4' % (ep, n)), '-t', '%.3f' % c['dur'],
         '-vf', 'scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,fps=24',
         '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
         '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2', dst])

# 3) 字幕（按 _cut 时间轴）
run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_ass.py'), epdir])

# 4) 母版
full = os.path.join(epdir, '完整视频'); os.makedirs(full, exist_ok=True)
lst = os.path.join(full, '_list.txt')
with open(lst, 'w', encoding='utf-8') as f:
    for n in sorted(cut):
        f.write("file '%s'\n" % os.path.join(cutdir, '%s-%s.mp4' % (ep, n)).replace('\\', '/'))
master = os.path.join(full, '%s_master_1080x1920.mp4' % ep)
run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
     '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
     '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', master])
print('MASTER', round(dur_of(master), 2), 's')

# 5) 烧录 1080×1920
dlv = os.path.join(project, '交付', ep); os.makedirs(dlv, exist_ok=True)
out = os.path.join(dlv, '%s_1080x1920_硬字幕.mp4' % ep)
D = dur_of(master); fade = 0.45; st = round(D - fade, 3)
run(['ffmpeg', '-y', '-v', 'error', '-i', master,
     '-vf', 'scale=1080:1920:flags=lanczos,ass=%s.ass,fade=t=out:st=%s:d=%s' % (ep, st, fade),
     '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
     '-r', '24', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-movflags', '+faststart', out], cwd=full)
print('BURNED', out, round(dur_of(out), 2), 's')
