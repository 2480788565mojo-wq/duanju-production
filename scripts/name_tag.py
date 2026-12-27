# -*- coding: utf-8 -*-
r"""角色名牌：给已交付的 1080x1920 硬字幕版叠加「身份+姓名」标签条。

名牌样式：竖排白字 + 极细黑描边（BorderStyle=1，无底盒），\N 逐字换行。
出现时机：每集每个角色**首次出场**的那一镜开头，延迟 0.20s 出现，显示约 3 秒后淡出。
位置：贴人物所在的一侧（左=画面左侧 XL=70，右=画面右侧 XR=1010），竖直中心 y=1300。
落点判定：由《分镜.md》的首现镜抽帧目检得到，写在 _tts/name_tag_sides.json：
  {"EP001": {"sides": "LR", "slots": [0, 0]}}
  - sides 顺序 = _tts/name_tag_plan.json 的 first 顺序
  - slots 可选：一镜首现 ≥3 人时分批（0/1 批，每批 L/R 各一，间隔 BATCH_GAP 秒）

做法上不动母版与生成画面，只在**已交付成片**上再叠一层，原对白/独白字幕与音轨全部原样保留
（-c:a copy）。干净版归档到 交付\旧版\EP0NN_1080x1920_硬字幕.无名牌.mp4。

命令:
  python name_tag.py build            # 生成 _tts\name_tag_schedule.json
  python name_tag.py tags [EP0NN]     # 打印名牌时刻表
  python name_tag.py run  [EP0NN...]  # 烧录（不传集号=全部有交付版的集）
  （项目根：环境变量 DRAMA_ROOT 或当前目录；也可加 --project <项目根>）
"""
import json
import os
import re
import shutil
import subprocess
import sys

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
raw = sys.argv[1:]
if '--project' in raw:
    i = raw.index('--project')
    ROOT = raw[i + 1]
    del raw[i:i + 2]

TT = os.path.join(ROOT, '_tts')
EPD = os.path.join(ROOT, '剧集')
DLV = os.path.join(ROOT, '交付')
OLD = os.path.join(DLV, '旧版')
REG = os.path.join(TT, 'name_tag_registry.json')
PLAN = os.path.join(TT, 'name_tag_plan.json')
SCHED = os.path.join(TT, 'name_tag_schedule.json')
SIDES_P = os.path.join(TT, 'name_tag_sides.json')

# 竖排白字 + 极细黑描边（不要底盒，BorderStyle=1）
TAG_STYLE = ('Style: CharTag,Microsoft YaHei,54,&H00FFFFFF,&H00FFFFFF,&H00000000,'
             '&H00000000,0,0,0,0,100,100,0,0,1,3,0,7,60,60,1240,1')
YC = 1300          # 竖排文字列的竖直中心
XL, XR = 70, 1010  # 左/右两种锚点（列贴人物一侧）
LEAD = 0.20        # 首现镜内延迟出现
SHOW = 3.00        # 显示时长
BATCH_GAP = 3.4    # 两批名牌起始时刻间隔（SHOW 3.0 + 0.4 空档）


def load_sides():
    if not os.path.exists(SIDES_P):
        return {}
    try:
        d = json.load(open(SIDES_P, encoding='utf-8-sig'))
    except Exception as e:
        raise SystemExit('读取 %s 失败: %s' % (SIDES_P, e))
    return {k: v for k, v in d.items() if not k.startswith('_')}


def ts(t):
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    return '%d:%02d:%05.2f' % (h, m, t - h * 3600 - m * 60)


def build():
    reg = json.load(open(REG, encoding='utf-8'))
    plan = json.load(open(PLAN, encoding='utf-8-sig'))
    sides_map = load_sides()
    sched = {}
    for ep, v in plan.items():
        ent = sides_map.get(ep)
        if not ent:
            print('SKIP %s：未在 _tts/name_tag_sides.json 配置 sides（先抽首现镜帧定 L/R）' % ep)
            continue
        if isinstance(ent, dict):
            sides = ent.get('sides', '')
            slots = ent.get('slots', []) or []
        else:
            sides, slots = str(ent), []
        smap = {s['id']: s for s in v['shots']}
        items = []
        for i, f in enumerate(v['first']):
            if i >= len(sides):
                print('WARN %s first=%d sides=%s 长度不足，截断' % (ep, len(v['first']), sides))
                break
            side = sides[i]
            slot = slots[i] if i < len(slots) else 0
            s = smap[f['shot']]
            st = round(s['start'] + LEAD + slot * BATCH_GAP, 3)
            en = round(min(st + SHOW, s['end'] - 0.05), 3)
            items.append(dict(name=f['name'], text=reg[f['name']], shot=f['shot'],
                              side=side, start=st, end=en))
        sched[ep] = items
    json.dump(sched, open(SCHED, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('->', SCHED)
    cmd_tags(sched=sched)


def cmd_tags(eps=None, sched=None):
    sched = sched or json.load(open(SCHED, encoding='utf-8'))
    for ep, items in sched.items():
        if eps and ep not in eps:
            continue
        print(ep, ' '.join('%s[%s]%.1f-%.1f' % (i['text'], i['side'], i['start'], i['end'])
                           for i in items))


def vtext(text):
    """「身份 姓名」转竖排：逐字换行；原空格处留一个空行。"""
    parts = [p for p in text.split(' ') if p]
    return '\\N\\N'.join('\\N'.join(list(p)) for p in parts)


def write_tag_ass(ep, items):
    p = os.path.join(EPD, ep, '完整视频', ep + '.tags.ass')
    out = ['[Script Info]',
           '; %s 角色名牌（叠加在交付版之上，不进母版）' % ep,
           'ScriptType: v4.00+', 'PlayResX: 1080', 'PlayResY: 1920',
           'WrapStyle: 0', 'ScaledBorderAndShadow: yes', '',
           '[V4+ Styles]',
           'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, '
           'OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, '
           'ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, '
           'MarginL, MarginR, MarginV, Encoding',
           TAG_STYLE, '', '[Events]',
           'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    for i in items:
        pos = ('\\an4\\pos(%d,%d)' % (XL, YC)) if i['side'] == 'L' else ('\\an6\\pos(%d,%d)' % (XR, YC))
        out.append('Dialogue: 0,%s,%s,CharTag,,0,0,0,,{%s\\fad(200,250)}%s'
                   % (ts(i['start']), ts(i['end']), pos, vtext(i['text'])))
    open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
    return p


def run(eps):
    sched = json.load(open(SCHED, encoding='utf-8'))
    os.makedirs(OLD, exist_ok=True)
    done = 0
    for ep, items in sched.items():
        if eps and ep not in eps:
            continue
        sub = os.path.join(DLV, ep)  # 交付按集归档：优先取 交付\EP0NN\ 下的交付版
        dst = os.path.join(sub, '%s_1080x1920_硬字幕.mp4' % ep) if os.path.isdir(sub) else os.path.join(DLV, '%s_1080x1920_硬字幕.mp4' % ep)
        arch_ep = os.path.join(sub, '旧版', '%s_1080x1920_硬字幕.无名牌.mp4' % ep)
        arch_old = os.path.join(OLD, '%s_1080x1920_硬字幕.无名牌.mp4' % ep)
        arch = arch_ep if os.path.exists(arch_ep) else arch_old
        # 优先用「无名牌」归档做源，避免把已烧过的名牌再叠一层
        src = arch if os.path.exists(arch) else dst
        if not os.path.exists(src):
            print('%-6s 跳过：无可烧录的源（交付版与无名牌归档都不存在）' % ep)
            continue
        if src == dst:  # 首次烧录：先把干净版归档到 交付/<EP>/旧版/
            os.makedirs(os.path.dirname(arch_ep), exist_ok=True)
            shutil.copy2(dst, arch_ep)
        ass = write_tag_ass(ep, items)
        tmp = os.path.join(os.path.dirname(dst), '%s_名牌.tmp.mp4' % ep)
        cmd = ['ffmpeg', '-y', '-v', 'error', '-i', src,
               '-filter_complex', '[0:v]ass=%s[v]' % os.path.basename(ass),
               '-map', '[v]', '-map', '0:a',
               '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p',
               '-r', '24', '-c:a', 'copy', '-movflags', '+faststart', tmp]
        subprocess.run(cmd, check=True, cwd=os.path.dirname(ass))
        shutil.move(tmp, dst)
        done += 1
        print('%-6s 名牌 %d 处（竖排白字无底）  ->  %s' % (ep, len(items), os.path.basename(dst)))
    print('共处理 %d 集' % done)


if __name__ == '__main__':
    c = raw[0] if len(raw) > 0 else 'tags'
    if c == 'build':
        build()
    elif c == 'tags':
        cmd_tags(set(raw[1:]) or None)
    elif c == 'run':
        run(set(raw[1:]) or None)
    else:
        raise SystemExit(__doc__)
