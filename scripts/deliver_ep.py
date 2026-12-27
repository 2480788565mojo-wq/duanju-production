# -*- coding: utf-8 -*-
"""按集打包交付（duanju-production）：五件套复制 + 自动生成《生产指令单》+ 规格复核。

用法:
  python deliver_ep.py <EP目录> [--force]

前置: 已跑 ep_post.py（交付成片存在）；已跑 name_tag.py（可选）；已跑 _norm_loud.py（可选）。
动作:
  1) 把 剧集/EPxxx 下五件套复制为 交付/EPxxx/EPxxx_*.md
  2) 由 _spec.json / _cut / ASS / name_tag_schedule.json / ffprobe / volumedetect
     自动生成 交付/EPxxx/EPxxx_生产指令单.md（已存在时仅 --force 覆盖）
  3) 打印交付清单与下一步提示
"""
import json
import os
import re
import shutil
import subprocess
import sys

FADE = 0.45


def run_out(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, errors='ignore')
    return r.stdout + r.stderr


def probe(p):
    out = run_out(['ffprobe', '-v', 'error', '-show_entries',
                   'stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels',
                   '-show_entries', 'format=duration,bit_rate', '-of', 'json', p])
    try:
        d = json.loads(out)
    except Exception:
        return {}
    v = next((s for s in d.get('streams', []) if s.get('codec_type') == 'video'), {})
    a = next((s for s in d.get('streams', []) if s.get('codec_type') == 'audio'), {})
    try:
        dur = float(d.get('format', {}).get('duration'))
    except (TypeError, ValueError):
        dur = None
    return dict(w=v.get('width'), h=v.get('height'), fps=v.get('r_frame_rate'),
                vcodec=v.get('codec_name'), acodec=a.get('codec_name'),
                sr=a.get('sample_rate'), ch=a.get('channels'), dur=dur)


def loudness(p):
    out = run_out(['ffmpeg', '-hide_banner', '-nostats', '-i', p, '-vn', '-af', 'volumedetect',
                   '-f', 'null', '-'])
    mi = re.search(r'mean_volume:\s*([-\d.]+) dB', out)
    mx = re.search(r'max_volume:\s*([-\d.]+) dB', out)
    return (mi.group(1) if mi else '?', mx.group(1) if mx else '?')


def ass_counts(p):
    d = m = 0
    if os.path.exists(p):
        for ln in open(p, encoding='utf-8', errors='ignore'):
            if ln.startswith('Dialogue:'):
                if ',Monologue,' in ln:
                    m += 1
                else:
                    d += 1
    return d, m


def main():
    args = [x for x in sys.argv[1:] if not x.startswith('--')]
    force = '--force' in sys.argv
    if not args:
        raise SystemExit('用法: python deliver_ep.py <EP目录> [--force]')
    epdir = os.path.abspath(args[0])
    ep = os.path.basename(epdir).replace('_', '')
    proj = os.path.dirname(os.path.dirname(epdir))
    dlv = os.path.join(proj, '交付', ep)
    os.makedirs(dlv, exist_ok=True)

    spec = json.load(open(os.path.join(epdir, '_spec.json'), encoding='utf-8'))
    shots = spec.get('shots', [])
    final = os.path.join(dlv, '%s_1080x1920_硬字幕.mp4' % ep)
    if not os.path.exists(final):
        raise SystemExit('缺少交付成片 %s（请先运行 ep_post.py）' % final)
    pr = probe(final)
    mean_db, max_db = loudness(final)
    d_cnt, m_cnt = ass_counts(os.path.join(epdir, '完整视频', '%s.ass' % ep))

    cutp = os.path.join(epdir, '_cut_%s.json' % ep)
    cut = json.load(open(cutp, encoding='utf-8')) if os.path.exists(cutp) else {}

    tags = ''
    sched_p = os.path.join(proj, '_tts', 'name_tag_schedule.json')
    if os.path.exists(sched_p):
        try:
            items = json.load(open(sched_p, encoding='utf-8')).get(ep) or []
            if items:
                tags = '%d 处（%s）' % (len(items), '、'.join(
                    '%s %s %.1fs' % (i.get('text', ''),
                                     {'L': '左', 'R': '右'}.get(i.get('side'), i.get('side')),
                                     float(i.get('start', 0)))
                    for i in items))
            else:
                tags = '0 处'
        except Exception:
            tags = '?'
    else:
        tags = '0 处'

    narrs = [s for s in shots if s.get('narration')]

    # 1) 五件套复制
    copied = []
    for src_name, dst_name in [('剧本.md', '剧本'), ('分镜.md', '分镜'), ('视觉设定.md', '视觉设定'),
                               ('图片提示词.md', '图片提示词'), ('视频提示词.md', '视频提示词')]:
        src = os.path.join(epdir, src_name)
        if os.path.exists(src):
            dst = os.path.join(dlv, '%s_%s.md' % (ep, dst_name))
            shutil.copy2(src, dst)
            copied.append(os.path.basename(dst))

    # 2) 生产指令单
    order_p = os.path.join(dlv, '%s_生产指令单.md' % ep)
    if force or not os.path.exists(order_p):
        L = ['# %s 生产指令单' % ep, '', '## 一、成片规格', '', '| 项目 | 值 |', '|---|---|',
             '| 文件 | `%s_1080x1920_硬字幕.mp4` |' % ep,
             '| 分辨率 | %s × %s（%s） |' % (pr.get('w'), pr.get('h'),
                                            '9:16 竖屏' if (pr.get('h') or 0) > (pr.get('w') or 0) else '横屏'),
             '| 帧率 | 24 fps |' if str(pr.get('fps')) == '24/1' else '| 帧率 | %s |' % pr.get('fps'),
             '| 音频 | %s kHz / %s / %s |' % (
                 int(pr.get('sr') or 0) // 1000 if str(pr.get('sr') or '').isdigit() else pr.get('sr'),
                 str(pr.get('acodec') or '').upper(),
                 {1: '单声道', 2: '立体声'}.get(pr.get('ch'), '%s 声道' % pr.get('ch'))),
             '| 时长 | %.2f s |' % (pr.get('dur') or 0),
             '| 镜数 | %d 镜（全视频） |' % len(shots),
             '| 画面文字 | 无可读文字 |',
             '| 字幕 | %d 行（%d 行对白 + %d 行独白），白色、非斜体 |' % (d_cnt + m_cnt, d_cnt, m_cnt),
             '| 名牌 | %s |' % tags,
             '| 独白 | %d 段 |' % len(narrs),
             '| 结尾 | %.2f s 淡出 |' % FADE,
             '| 响度 | 均值 %s dB，峰值 %s dB |' % (mean_db, max_db),
             '', '## 二、逐镜表', '', '| 镜位 | 内容 | 台词/音 | 裁切 | 源时长 |', '|---|---|---|---|---|']
        total_cut = 0.0
        for s in shots:
            n = str(s.get('n'))
            v = os.path.join(epdir, '成片', '%s-%s.mp4' % (ep, n))
            src_d = probe(v).get('dur') if os.path.exists(v) else None
            c = cut.get(n) or {}
            c_s = c.get('dur')
            if c_s:
                total_cut += float(c_s)
            line = s.get('line') if s.get('speaker') else ''
            say = ('%s：%s' % (s['speaker'], line)) if line else '无台词'
            if s.get('narration'):
                say += ' / OS：%s' % s['narration']
            L.append('| %s | %s | %s | %s | %s |' % (
                n, s.get('purpose', ''), say,
                ('%.2f / %.2f' % (c.get('start', 0), c_s)) if c_s else '-',
                ('%.3f' % src_d) if src_d else '-'))
        L += ['', '合计 %.2f s。' % total_cut if total_cut else '', '']
        L += ['## 三、本次修复清单', '', '- （无；如有重出/返修，在此逐条记录镜位、原因、处理）', '',
              '## 四、独白与字幕', '']
        if narrs:
            acc, tstart = 0.0, {}
            for s in shots:
                n = str(s.get('n'))
                tstart[n] = acc
                if cut.get(n):
                    acc += float(cut[n].get('dur', 0))
            for s in narrs:
                n = str(s.get('n'))
                at = tstart.get(n, 0.0) + float(s.get('narration_t', 0.6))
                L.append('- %s 起 %.1fs：%s' % (n, at, s['narration']))
        else:
            L.append('- （本集无独白）')
        L += ['- 对白字幕 %d 行，独白字幕 %d 行（样式一致：白、非斜体、无底盒）。' % (d_cnt, m_cnt), '',
              '## 五、异常披露', '', '- （无）', '',
              '## 六、验收清单', '',
              '- [ ] 台词与《剧本.md》逐字一致',
              '- [ ] 每镜唯一说话人开口，旁人嘴闭合',
              '- [ ] 造型 / 配饰 / 道具连戏，角色之间服装区分',
              '- [ ] 画面无可读文字',
              '- [ ] 字幕白色、非斜体、无叠压',
              '- [ ] 名牌竖排、不压字幕',
              '- [ ] 1080×1920 / 24fps / 48kHz / 响度 / 淡出']
        open(order_p, 'w', encoding='utf-8').write('\n'.join(L) + '\n')
        print('WROTE', order_p)
    else:
        print('SKIP exists（--force 可覆盖）:', order_p)

    print('交付目录:', dlv)
    for f in sorted(os.listdir(dlv)):
        fp = os.path.join(dlv, f)
        print('  %-40s %10d B' % (f, os.path.getsize(fp)) if os.path.isfile(fp) else '  [dir] %s' % f)
    print('下一步: python qc_ep.py "%s"  # 终检全绿后汇报' % epdir)


if __name__ == '__main__':
    main()
