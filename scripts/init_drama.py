# -*- coding: utf-8 -*-
"""初始化新短剧项目骨架（duanju-production 工作流）。

用法:
  python init_drama.py <项目目录> --title "剧名" [--force]

生成:
  <root>/drama.json
  <root>/剧集/  <root>/交付/  <root>/_tts/
  <root>/设定集/{人物设定图,场景图,道具图,服装版本,单视图参考}
  <root>/项目开发/  <root>/创作者决策/  <root>/版权佐证/
  <root>/_tts/name_tag_registry.json
  <root>/_tts/name_tag_sides.json
  <root>/_tts/name_tag_overrides.json
"""
import argparse
import json
import os

DEFAULT_TAIL = '三维动画渲染，写实比例，9:16 竖屏。'
DEFAULT_NEG = '不要配乐，不要字幕，不要任何画面文字叠加，画面里不出现任何可读文字。'

DEFAULT_DRAMA = {
    'schema': 'duanju-production/1',
    'spec': {
        'aspect': '9:16',
        'resolution': '1080x1920',
        'gen_resolution': '720x1280',
        'fps': 24,
        'episode_seconds': [60, 75],
        'audio': 'aac/48kHz/2ch',
        'loudness_lufs': -21.0,
        'fade_out': 0.45,
    },
    'model': {
        'video': 'Agnes Video 2.5 Flash',
        'video_res': '720p',
        'image': 'Agnes Image 2.5 Flash',
        'image_res': '2K',
    },
    'refs': {},
    'scenes': {},
    'tail': DEFAULT_TAIL,
    'negative': DEFAULT_NEG,
    'camera': '机位固定、极缓推近',
    'voices': {},
}


def write_json(path, data, force=False):
    if os.path.exists(path) and not force:
        print('SKIP exists:', path)
        return
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print('WROTE', path)


def main():
    ap = argparse.ArgumentParser(description='初始化短剧项目骨架')
    ap.add_argument('root', help='项目根目录，如 D:\\dramas\\新剧名')
    ap.add_argument('--title', default=None, help='剧名（默认取目录名）')
    ap.add_argument('--force', action='store_true', help='覆盖已存在的 drama.json / 注册表')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    title = a.title or os.path.basename(root)

    for d in ['剧集', '交付', '_tts', '项目开发', '创作者决策', '版权佐证',
              os.path.join('设定集', '人物设定图'),
              os.path.join('设定集', '场景图'),
              os.path.join('设定集', '道具图'),
              os.path.join('设定集', '服装版本'),
              os.path.join('设定集', '单视图参考')]:
        p = os.path.join(root, d)
        os.makedirs(p, exist_ok=True)

    drama = dict(DEFAULT_DRAMA)
    drama['title'] = title
    drama['root'] = root
    write_json(os.path.join(root, 'drama.json'), drama, force=a.force)

    tt = os.path.join(root, '_tts')
    write_json(os.path.join(tt, 'name_tag_registry.json'), {
        '_说明': '角色名牌文字 = 身份 + 姓名（例：「女主母亲 林女士」）；身份串取自 设定集/资产总表.md 原词。',
    }, force=a.force)
    write_json(os.path.join(tt, 'name_tag_sides.json'), {
        '_说明': 'EPxxx: {"sides": "LR", "slots": [0, 0]}；sides 顺序 = name_tag_plan.json 的 first 顺序；L 贴画面左、R 贴画面右；同镜双人对开；一镜≥3人用 slots 分批。',
    }, force=a.force)
    write_json(os.path.join(tt, 'name_tag_overrides.json'), {
        '_说明': 'EPxxx: {"no_tag_shots": ["SHOT-EPxxx-001"], "no_tag_chars": ["不出场角色"]}；无脸手部镜、只出声/被念名/过场角色不挂牌。',
    }, force=a.force)

    sd = os.path.dirname(os.path.abspath(__file__))
    print('\n项目已初始化:', root)
    print('下一步: 1) 填 drama.json 的 refs / scenes；2) 按 07-资产制作.md 备资产；3) 写 剧集/EP001/_spec.json；')
    print('        4) python "%s" "%s" "%s"' % (
        os.path.join(sd, 'new_episode.py'), root, os.path.join(root, '剧集', 'EP001', '_spec.json')))


if __name__ == '__main__':
    main()
