# -*- coding: utf-8 -*-
"""角色名牌时刻表骨架：解析《分镜.md》得到逐镜人物，读《成片》实际时长换算绝对起点。

输出 JSON：
  { "EP001": { "shots": [ {"id","nominal","actual","start","chars":[...],"offscreen":[...]} ],
               "first":  [ {"name","shot","start","end"} ] },
    ... }

用法: python name_tag_plan.py [--project <项目根>] [EP0NN ...]
  - 项目根取 --project > 环境变量 DRAMA_ROOT > 当前目录
  - 无脸手部镜 / 不挂牌角色 写在 <项目根>/_tts/name_tag_overrides.json：
      {"EP001": {"no_tag_shots": ["SHOT-EP001-001"], "no_tag_chars": ["不出场角色"]}}
"""
import os
import re
import json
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
args = sys.argv[1:]
if '--project' in args:
    i = args.index('--project')
    ROOT = args[i + 1]
    del args[i:i + 2]

EPD = os.path.join(ROOT, '剧集')
PLAN = os.path.join(ROOT, '_tts', 'name_tag_plan.json')
REG = os.path.join(ROOT, '_tts', 'name_tag_registry.json')
OVR = os.path.join(ROOT, '_tts', 'name_tag_overrides.json')

# 默认空字典；main() 里从 overrides json 装载
NO_TAG_SHOTS = {}
NO_TAG_CHARS = {}


def load_overrides():
    global NO_TAG_SHOTS, NO_TAG_CHARS
    NO_TAG_SHOTS, NO_TAG_CHARS = {}, {}
    if not os.path.exists(OVR):
        return
    try:
        d = json.load(open(OVR, encoding='utf-8-sig'))
    except Exception as e:
        print('WARN bad overrides:', e)
        return
    for ep, v in d.items():
        if ep.startswith('_') or not isinstance(v, dict):
            continue
        if v.get('no_tag_shots'):
            NO_TAG_SHOTS[ep] = set(v['no_tag_shots'])
        if v.get('no_tag_chars'):
            NO_TAG_CHARS[ep] = set(v['no_tag_chars'])


def reg_names():
    try:
        d = json.load(open(REG, encoding='utf-8'))
    except Exception:
        return []
    return [k for k in d if not k.startswith('_')]


def dur(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nk=1:nw=1', p], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def parse(ep):
    p = os.path.join(EPD, ep, '分镜.md')
    txt = open(p, encoding='utf-8').read()
    parts = re.split(r'\n##\s+(SHOT-[A-Z0-9]+-\d+[A-Z]?)[^\n]*', txt)
    shots = []
    for i in range(1, len(parts), 2):
        hid, body = parts[i], parts[i + 1]
        m = re.search(r'- 时长：([\d.]+)s', body)
        nominal = float(m.group(1)) if m else None
        on, off = [], []
        for mm in re.finditer(r'(画外[：:]?)?\s*人物「([^」]+)」', body):
            tag, name = mm.group(1), mm.group(2)
            # 去掉人名后的括注（如「某角色（本集只出声，不出画面）」→「某角色」），
            # 名牌注册表里的人名一律不带括号
            name = re.sub(r'（[^）]*）', '', name).strip()
            (off if tag else on).append(name)
        # 分镜「视觉依据」里没标、但确实在镜内的人物：按名牌注册表人名扫镜次描述
        # （剔除「来源/视觉依据/台词纪律/修订/可复制提示词」等行，避免台词或变更日志里的
        #  人名被误判为出场——如某镜写「某角色本集不出镜」、修订行里提到的角色）
        keep = [l for l in body.split('\n')
                if not (l.strip().startswith('- 来源：') or l.strip().startswith('>')
                        or l.strip().startswith('- 视觉依据：')
                        or l.strip().startswith('- 输入参考图：')
                        or l.strip().startswith('- 台词纪律：')
                        or l.strip().startswith('- 独白：')
                        or l.strip().startswith('- 修订')
                        or l.strip().startswith('- 目的：')
                        or l.strip().startswith('- 图片提示词项：'))]
        keep = '\n'.join(keep)
        # 台词/引文里提到的人名不算出场（只在台词与目的说明里出现的角色不挂牌）
        keep = re.sub(r'“[^”]*”', '', keep)
        for name in reg_names():
            # 该镜已明确标注为「画外」的人物不得回填为镜内出场
            # （否则仅由分镜标题/描述提到的人名会误挂名牌）
            if name in keep and name not in on and name not in off:
                on.append(name)
        no_char = NO_TAG_CHARS.get(ep, ())
        on = [n for n in on if n not in no_char]
        off = [n for n in off if n not in no_char]
        if hid in NO_TAG_SHOTS.get(ep, ()):
            on = []
        shots.append(dict(id=hid, nominal=nominal,
                          chars=sorted(set(on)), offscreen=sorted(set(off))))
    return shots


def main():
    eps = args
    load_overrides()
    try:
        out = json.load(open(PLAN, encoding='utf-8-sig'))
    except Exception:
        out = {}
    if not eps:
        eps = sorted(d for d in os.listdir(EPD)
                     if re.match(r'^EP\d+$', d) and os.path.isdir(os.path.join(EPD, d, '成片')))
    for ep in eps:
        shots = parse(ep)
        cut = os.path.join(EPD, ep, '成片')
        cutsub = os.path.join(cut, '_cut')
        if os.path.isdir(cutsub):
            cut = cutsub  # 名牌时刻表按母版时间轴（_cut 逐镜裁切后）计算，避免用原始成片时长导致累积漂移
        files = sorted(f for f in os.listdir(cut)
                       if re.match(r'^%s-\d+[A-Z]?\.mp4$' % ep, f))
        t = 0.0
        for s in shots:
            # 按分镜的镜号（文档顺序）取同名成片，避免 sorted 把 001A 排到 001 之前导致错位
            fp = os.path.join(cut, s['id'].replace('SHOT-', '') + '.mp4')
            s['actual'] = dur(fp) if os.path.exists(fp) else None
            s['start'] = round(t, 3)
            t += s['actual'] or s['nominal'] or 0
            s['end'] = round(t, 3)
        first, seen = [], set()
        for s in shots:
            for n in s['chars']:
                if n not in seen:
                    seen.add(n)
                    first.append(dict(name=n, shot=s['id'], start=s['start'], end=s['end']))
        out[ep] = dict(shots=shots, first=first,
                       shots_in_files=len(files), shots_in_storyboard=len(shots))
    os.makedirs(os.path.dirname(PLAN), exist_ok=True)
    json.dump(out, open(PLAN, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('->', PLAN)
    for ep in eps:
        print('%-6s %s' % (ep, ' '.join('%s@%s' % (f['name'], f['shot'][-3:]) for f in out[ep]['first'])))


if __name__ == '__main__':
    main()
