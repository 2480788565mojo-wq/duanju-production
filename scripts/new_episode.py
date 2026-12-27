# -*- coding: utf-8 -*-
"""按 spec.json 生成一集五件套与提交配置（duanju-production 工作流）。

用法: python new_episode.py <项目目录> <spec.json>

读取 <项目目录>/drama.json（refs / scenes / tail / negative / camera / model）。
生成到 <项目目录>/剧集/<EP>/：
  剧本.md  分镜.md  视觉设定.md  图片提示词.md  视频提示词.md
  _ff_cfg.json（首帧图提交配置）  _vid_cfg.json（视频提交配置）

spec 字段（顶层）：ep / title / logline / continuity / cold_open
  location: {name, anchor, board, bg, shots}
  characters: [{name, anchor, look, state, shots, lock}]
  props: [{name, desc, role}]
  light / tone_note / video_note / image_note / image_zero_text / rhythm
  shots: [{n, dur, speaker, line, tone, purpose, framing, framing_short,
           screen_action, action, still, light, sfx, refs, narration,
           narration_speaker, narration_t, pacing, camera, board, bg,
           static_char, duo, on_screen, solo_text, off_line, scene, time}]
  speaker 为空 = 无台词镜；static_char=true 表示画面不出现人物脸（不挂人物板）。
"""
import json
import os
import sys

DEFAULT_TAIL = '三维动画渲染，写实比例，9:16 竖屏。'
DEFAULT_NEG = '不要配乐，不要字幕，不要任何画面文字叠加，画面里不出现任何可读文字。'


def load_drama(project):
    p = os.path.join(project, 'drama.json')
    if not os.path.exists(p):
        raise SystemExit('缺少 %s，请先运行 init_drama.py 初始化项目' % p)
    cfg = json.load(open(p, encoding='utf-8'))

    def resolve(d):
        out = {}
        for k, v in (d or {}).items():
            if k.startswith('_'):
                continue
            out[k] = v if os.path.isabs(v) else os.path.normpath(os.path.join(project, v))
        return out

    cfg['_refs'] = resolve(cfg.get('refs'))
    cfg['_scenes'] = resolve(cfg.get('scenes'))
    return cfg


def style_of(spec, cfg):
    return {
        'tail': spec.get('tail') or cfg.get('tail') or DEFAULT_TAIL,
        'neg': spec.get('negative') or cfg.get('negative') or DEFAULT_NEG,
        'camera': spec.get('camera') or cfg.get('camera') or '机位固定、极缓推近',
    }


def img_prompt(sp, spec, style):
    tail = style['tail'] + style['neg']
    if sp.get('static_char'):
        head = '%s，%s' % (sp['framing'], sp.get('still', ''))
        return head + '；%s，背景是虚化的%s。%s' % (
            sp.get('light') or spec['light'], sp.get('bg') or spec['location']['bg'], tail)
    still = sp.get('still', '')
    lips = '' if '嘴唇' in still else '，嘴唇合着'
    head = '%s，%s%s' % (sp['framing'], still, lips)
    bg = sp.get('bg') or spec['location']['bg']
    on_screen = sp.get('on_screen') or sp.get('speaker') or '她'
    solo = sp.get('solo_text') or ('画面里只有这两个人，两人不牵手、不拥抱。'
                                   if sp.get('duo') else '画面里只有%s一个人。' % on_screen)
    return head + '；%s，背景是虚化的%s；%s%s' % (
        sp.get('light') or spec['light'], bg, solo, tail)


def mov_prompt(sp, spec, style):
    body = '以参考图为第一帧，场景、服装与构图保持与参考图一致，' + '%s，%s。' % (sp['framing'], sp['action'])
    narr = sp.get('narration')
    who = sp.get('narration_speaker') or spec.get('narration_default') or (
        spec['characters'][0]['name'] if spec.get('characters') else '')
    if sp.get('off_line'):
        body += '画外传来%s的声音（中文，%s）：“%s”；画面里的人不开口。' % (
            sp['speaker'], sp.get('tone', '平静'), sp['line'])
    elif sp.get('speaker'):
        body += '%s开口说话，%s（中文，%s）：“%s”；说完嘴唇合上。' % (
            sp['speaker'], sp['speaker'], sp.get('tone', '平静'), sp['line'])
    elif narr:
        body += '整镜没有对白。' if sp.get('static_char') else '画面里的人嘴唇闭着、不出声。'
    elif sp.get('static_char'):
        body += '整镜没有对白。'
    else:
        body += '整镜没有对白、画面里的人嘴唇闭着不出声。'
    if narr:
        body += '%s的画外音（中文，低声）：“%s”。' % (who, narr.rstrip('。'))
    if sp.get('solo_text'):
        body += sp['solo_text']
    elif not sp.get('static_char'):
        if sp.get('duo'):
            body += '画面里只有这两个人，不要出现第三个人。'
        else:
            body += '画面里只有%s一个人，不要出现第二个人。' % (sp.get('on_screen') or sp.get('speaker') or '她')
    cam = sp.get('camera') or style['camera']
    pacing = sp.get('pacing') or ''
    return body + '%s%s。%s。音效：%s。%s%s' % (
        pacing, cam, sp.get('light') or spec['light'], sp.get('sfx', '室内底噪'),
        style['tail'], style['neg'])


def write(path, text):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def build(project, spec, src_path=None):
    project = os.path.abspath(project)
    cfg = load_drama(project)
    REF, SCENE = cfg['_refs'], cfg['_scenes']
    style = style_of(spec, cfg)
    spec.setdefault('title', cfg.get('title', ''))
    ep, title = spec['ep'], spec['title']
    d = os.path.join(project, '剧集', ep)
    os.makedirs(os.path.join(d, '首帧图'), exist_ok=True)
    os.makedirs(os.path.join(d, '完整视频'), exist_ok=True)
    # 始终把最终 spec 同步回 剧集/EPxxx/_spec.json（ep_post / ep_vo_sub / qc_ep 都读它）
    sp_dst = os.path.join(d, '_spec.json')
    if src_path is None or os.path.abspath(src_path) != os.path.abspath(sp_dst):
        with open(sp_dst, 'w', encoding='utf-8') as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)
        print('同步 _spec.json ->', sp_dst)
    shots = spec['shots']

    # ---------- 剧本 ----------
    L = ['# %s %s' % (ep, title), '', spec['logline'], '']
    if spec.get('cold_open'):
        L += ['## 冷开场（0-%ss）' % shots[0]['dur'], '', spec['cold_open'], '']
    for sp in (shots[1:] if spec.get('cold_open') else shots):
        scene = sp.get('scene') or spec['location']['name'].split('（')[0]
        tod = sp.get('time') or spec.get('time', '日')
        L += ['## %s-SC%03d 内 · %s · %s' % (ep, int(sp['n']), scene, tod), '']
        L += [sp['screen_action'], '']
        sa = sp.get('screen_action', '')
        if sp.get('speaker') and sp['line'] not in sa:
            L += ['%s：%s' % (sp['speaker'], sp['line']), '']
        if sp.get('narration') and sp['narration'] not in sa:
            L += ['[VO] %s：%s' % (sp.get('narration_speaker') or spec.get('narration_default')
                                   or (spec['characters'][0]['name'] if spec.get('characters') else ''),
                                   sp['narration']), '']
    L += ['[连续性] ' + spec['continuity'], '']
    write(os.path.join(d, '剧本.md'), '\n'.join(L))

    # ---------- 分镜 ----------
    L = ['# %s 分镜（%d 镜·叙事连贯版）' % (ep, len(shots)), '', '> ' + spec['logline'], '',
         '> 规则沿用：每镜唯一说话人开口、旁人嘴闭合；全片 %d 镜均为视频；钩子只说一次。' % len(shots),
         '> 地点：%s（%s）；人物：%s。' % (spec['location']['name'], spec.get('time', '日'),
                                        '、'.join(c['name'] for c in spec['characters'])), '']
    for sp in shots:
        L += ['## SHOT-%s-%s · %s' % (ep, sp['n'], sp.get('purpose', '')), '',
              '- 时长：%ss' % sp['dur'],
              '- 台词：%s' % (sp['line'] if sp.get('speaker') else '无')]
        if sp.get('speaker'):
            L += ['- 台词纪律：由画面里的%s开口' % sp['speaker']]
        if sp.get('narration'):
            L += ['- 独白：%s（画外音，低声）%s' % (
                sp.get('narration_speaker') or spec.get('narration_default')
                or (spec['characters'][0]['name'] if spec.get('characters') else ''), sp['narration'])]
        L += ['- 景别：%s' % sp['framing_short'], '']
    L += ['## 全集节奏', '',
          '- %d 镜，成片约 %.1fs；%s。' % (len(shots), sum(s['dur'] for s in shots), spec['location']['name']),
          '- ' + spec['rhythm'], '']
    write(os.path.join(d, '分镜.md'), '\n'.join(L))

    # ---------- 视频提示词 ----------
    L = ['# %s 视频提示词（%d 镜·叙事连贯版）' % (ep, len(shots)), '',
         '> 全部图生视频，每镜只挂本镜首帧图 1 张。台词逐字照《剧本.md》。',
         '> 台词镜只写「谁开口 + 台词」；%s' % spec['video_note'], '']
    for sp in shots:
        L += ['## MOTION-%s-%s · %s' % (ep, sp['n'], sp.get('purpose', '')), '',
              '- 时长：%ss' % sp['dur'],
              '- 台词：%s' % (sp['line'] if sp.get('speaker') else '无'), '',
              '### 可复制提示词',
              '> ' + mov_prompt(sp, spec, style), '']
    write(os.path.join(d, '视频提示词.md'), '\n'.join(L))

    # ---------- 图片提示词 ----------
    L = ['# %s 图片提示词' % ep, '', spec['image_note'], '',
         '首帧图内不得出现任何可读文字；%s。' % spec['image_zero_text'], '', '## 逐镜首帧', '']
    for sp in shots:
        L += ['### %s-%s · %s' % (ep, sp['n'], sp.get('purpose', '')), '',
              '> ' + img_prompt(sp, spec, style), '']
    write(os.path.join(d, '图片提示词.md'), '\n'.join(L))

    # ---------- 视觉设定 ----------
    L = ['# %s 视觉设定' % ep, '']
    for c in spec['characters']:
        L += ['## 人物 · %s' % c['name'], '',
              '- 识别锚点：%s' % c['anchor'],
              '- 本集造型：%s' % c['look'],
              '- 状态变化：%s' % c['state'],
              '- 连续性锁：%s（镜头：%s）' % (c['lock'], c['shots']), '']
    L += ['## 地点 · %s' % spec['location']['name'], '',
          '- 识别锚点：%s' % spec['location']['anchor'],
          '- 场景板：`%s`。' % spec['location']['board'],
          '- 本集用于 %s。' % spec['location']['shots'], '']
    for p in spec.get('props', []):
        L += ['## 道具 · %s' % p['name'], '', '- %s' % p['desc'], '- 本集作用：%s' % p['role'], '']
    L += ['## 光线与调性', '', '- ' + spec['light'], '- ' + spec['tone_note'], '']
    write(os.path.join(d, '视觉设定.md'), '\n'.join(L))

    # ---------- _ff_cfg.json ----------
    fshots = []
    for sp in shots:
        refs = []
        if not sp.get('static_char'):
            refs = [r for r in sp.get('refs', []) if r in REF]
            board = sp['board'] if 'board' in sp else spec['location']['board']
            if board and board in SCENE:
                refs.append(board)
        fshots.append({'id': '%s-%s' % (ep, sp['n']), 'refs': refs,
                       'prompt': img_prompt(sp, spec, style)})
    fcfg = {'_note': spec['image_note'], '_refs': dict(REF, **SCENE),
            'model': cfg.get('model', {}).get('image', 'Agnes Image 2.5 Flash'),
            'res': cfg.get('model', {}).get('image_res', '2K'),
            'ratio': cfg.get('spec', {}).get('aspect', '9:16'),
            'shots': fshots}
    write(os.path.join(d, '_ff_cfg.json'), json.dumps(fcfg, ensure_ascii=False, indent=1))

    # ---------- _vid_cfg.json ----------
    vshots = [{'id': '%s-%s' % (ep, s['n']), 'dur': '%ss' % s['dur'], 'softUpload': True,
               'imgs': [os.path.join(d, '首帧图', '%s-%s.firstframe.jpg' % (ep, s['n']))],
               'prompt': mov_prompt(s, spec, style)} for s in shots]
    vcfg = {'_note': '%s 视频提交配置（%s / %s）。由 new_episode.py 生成。' % (
        ep, cfg.get('model', {}).get('video', 'Agnes Video 2.5 Flash'),
        cfg.get('model', {}).get('video_res', '720p')),
        '_dir': os.path.join(d, '首帧图').replace('\\', '/') + '/', '_convs': {},
        'shots': vshots,
        'model': cfg.get('model', {}).get('video', 'Agnes Video 2.5 Flash'),
        'res': cfg.get('model', {}).get('video_res', '720p')}
    write(os.path.join(d, '_vid_cfg.json'), json.dumps(vcfg, ensure_ascii=False, indent=1))

    print('%s 已生成：%d 镜，计划 %.1fs' % (ep, len(shots), sum(s['dur'] for s in shots)))
    print('目录:', d)


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit('用法: python new_episode.py <项目目录> <spec.json>')
    spec = json.load(open(sys.argv[2], encoding='utf-8'))
    build(sys.argv[1], spec, sys.argv[2])
