---
name: duanju-production
description: "竖屏短剧/漫剧出片工作流（100 集实战沉淀）。当用户要做短剧、做一集/下一集、出片、写或改短剧剧本/分镜/五件套、出首帧图、图生视频、烧字幕/独白/名牌、整理交付目录时使用；按「立项→剧本五件套→首帧图→图生视频→逐镜验收→后期总装→字幕/独白/名牌→交付」推进，并强制执行叙事逻辑优先、爆款六条、台词逐字、锁脸、画面零可读文字、神态贴合、说话人绑定、独白与名牌、平台合规等硬约束。"
display_name: "短剧实战出片流水线"
display_name_en: "Short-Drama Production Pipeline"
description_zh: "抖音/红果竖屏短剧从立项、五件套、首帧图、图生视频到字幕名牌交付的全流程自动化工作流。"
description_en: "End-to-end production workflow for vertical short dramas: scripts, shot prompts, first frames, image-to-video, subtitles, name tags and delivery."
version: 1.0.0
author: "2480788565mojo-wq"
license: MIT
examples_zh:
  - "用 duanju-production 做一部短剧《xxx》，先做 EP001"
  - "用 duanju-production 做下一集"
  - "用 duanju-production 检查并交付 EP003"
examples_en:
  - "Use duanju-production to produce a short drama, starting with EP001"
  - "Use duanju-production for the next episode"
metadata:
  hermes:
    tags: [short-drama, video-production, workflow, douyin, hongguo]
---

# 短剧实战出片流水线（duanju-production）

沉淀自 100 集竖屏短剧量产实战；所有配置与资产都在项目目录内，自包含可复用。
**管线固定：先锁首帧静帧 → 再审图 → 再图生视频 → 逐镜验收 → 后期总装 → 字幕 → 名牌 → 交付。**
新剧按本 skill 的 `drama.json` 项目结构组织（`init_drama.py` 生成）：`refs` 填角色单视图、`scenes` 填场景板，资产与设定集都在项目目录内。

## 跨 Agent 通用（Claude Code / Codex / Antigravity / Trae / WorkBuddy / DeepSeek Harness / Hermes …）

本 skill 是 agentskills.io 标准结构（`SKILL.md + scripts/ + references/`），所有操作只调用 shell（python / node / ffmpeg / powershell），**不依赖任何 agent 专有工具**。

- **唯一真源**：`.trae/skills/duanju-production/`；其余位置均为目录联接/软链，内容完全一致：
  - Trae：`.trae/skills/duanju-production/`
  - Claude Code：`.claude/skills/duanju-production/`
  - Codex / Antigravity / DeepSeek Harness：`.agents/skills/duanju-production/`（DSH 也认 `.dsh/skills/`）
  - WorkBuddy / CodeBuddy：`.workbuddy/skills/duanju-production/`（或 `.codebuddy/skills/`）
  - Hermes：用户级 `~/.hermes/skills/duanju-production/`（无项目级约定）
- 一键补齐所有入口（幂等，不覆盖真实目录）：`scripts/install_agents.ps1 -ProjectRoot <项目根>`（Windows）/ `scripts/install_agents.sh <项目根>`（macOS/Linux）；加 `-Global` / `--global` 同时写入用户级目录。安装器还会在项目根写 `AGENTS.md` / `CLAUDE.md` 的路由块，任何 agent 读根规则即可自动找到本 skill。
- **`$SK` = 本 SKILL.md 所在目录的 `scripts/`**。在项目根可自动探测：
  ```powershell
  $SK = (@('.\.trae','.\.claude','.\.agents','.\.dsh','.\.workbuddy','.\.codebuddy') |
    ForEach-Object { Join-Path $_ 'skills\duanju-production\scripts' } |
    Where-Object { Test-Path $_ } | Select-Object -First 1)
  # 若为空：$SK = "<你加载 SKILL.md 的目录>\scripts"；bash: SK=$(ls -d .{trae,claude,agents,dsh,workbuddy,codebuddy}/skills/duanju-production/scripts 2>/dev/null | head -1)
  ```
- 非 Windows：python / node 脚本同样可用；浏览器用 `--remote-debugging-port=9222 --user-data-dir=<目录>` 自行拉起 Edge/Chrome（`start_edge.ps1` 仅 Windows 用）。

## 三条最高优先级（任何阶段不得违反）

1. **叙事逻辑优先于画面质量**：普通人光看视频要能看懂「谁 / 发生了什么 / 为什么 / 接下来要干什么」；跨镜、跨集逻辑相通、合乎常理。画面质量达标后，唯一要修的就是逻辑 bug。
2. **爆款漫剧六条**：① 开篇 3 秒强反差（不铺垫世界观）② 画风 100% 统一（五官/穿搭/光影跨集零跳变）③ 核心意象贯穿（一个具象小元素串全片，少用台词解释）④ 镜头节奏跟情绪（冲突快切特写、情感全景慢推，禁止固定机位单调）⑤ 动态细节活人感（发丝、衣料、眼神）⑥ 节奏必须快（开头入戏、镜内不留无效停顿、台词按平常语速）。反面：不沉迷 AI 特效而忽略故事逻辑与画面统一。
3. **台词逐字对齐剧本**：不得改写、删减、漏说、错说。提交前比对 → 生成后抽帧看口型 + ffprobe 确认音轨 + ASR 逐字比对 → 不符即判废重做，不带病归档。

## 一句话出片：收到「用 duanju-production 做短剧：… / 做下一集」后的自动执行序列

不追问细节，按顺序一路执行到底（只在付费积分、平台登录/验证码、真实创作分叉时才停）：

1. **立项**：`init_drama.py` 建骨架 → 写 `创作者决策/方向决策.md`（一句话钩子/人物/篇章）、`项目开发/分集地图.md`（集名/内容/集尾钩子）、`设定集/资产总表.md`。
2. **资产**：按 [07-资产制作.md](references/07-资产制作.md) 出「人物三视图 + 正面单视图」「场景板-无字」「道具图」→ 落库命名 → 填 `drama.json` 的 `refs/scenes` 与 `_tts/name_tag_registry.json`。
3. **五件套**：写 `剧集/EP001/_spec.json` → `new_episode.py` → `qc_ep.py <EP目录> --stage spec` 与 `--stage prompt` 必须 PASS（WARN 逐条判断是否可接受）。
4. **首帧图**：`start_edge.ps1` 起 Edge（CDP 9222）→ `node ff_run.js <EP目录>` 出全部首帧 → 审图四问（脸 / 衣发 / 构图 face-dominant / 因果）+ 无文字；不过就改提示词重出。
5. **图生视频**：`node vid_serial.js <EP目录>`（串行稳健，默认；批量可用 `vid_run.js`）→ 逐镜验收：`qc_ep.py <EP目录> --stage video` + `asr_judge.py --ep <EP目录>`（ASR 逐字判定，全 PASS）+ 抽帧目检（神态/口型归属/文字零容忍）→ 判废改名归档重出。
6. **后期总装**：`ep_post.py <EP目录>`（裁切 0.3s → 逐镜 1080×1920 → ASS 字幕 → 母版 → 烧硬字幕 + 0.45s 淡出）。
7. **独白/名牌**：`ep_vo_sub.py <EP目录>`（ASS 已含 Monologue 会自动跳过）→ `name_tag_plan.py EPxxx` → 人工核 `first` 并写 `_tts/name_tag_overrides.json` → 写 `_tts/name_tag_sides.json` → `name_tag.py build` / `run EPxxx`。
8. **交付**：`_norm_loud.py -21 <交付成片>` → `deliver_ep.py <EP目录>`（复制五件套 + 自动生成生产指令单）→ 补全指令单里的修复清单/异常披露 → `qc_ep.py <EP目录>` 全绿 → 中文汇报 → 自动进入下一集（回第 3 步）。

## 硬约束速查（详见 [references/01-硬约束清单.md](references/01-硬约束清单.md)）

| 维度 | 必须做到 |
|---|---|
| 画面文字 | 生成画面不出现任何可读文字（汉字/英文/数字/招牌/屏幕）；字幕、片名、名牌全部后期加；否定式约束不可靠——**不提及**该物体、物理遮挡、纸张正面不入画、正向形制锁 |
| 锁脸与服装 | 人物只用本剧 `人物设定图` 素材；每镜只挂 1 张人物参考图；同集同角色同一件衣服（LOCK-*）；**不同角色服装必须明显区分**；同框双人镜查跨图串色 |
| 神态 | 每镜显式写神态词，抽帧逐镜核对，不到位即重出 |
| 说话人绑定 | 镜内唯一开口的人＝这句台词的人；提示词点名「由画面里的 A 开口，B 嘴合着不出声」；运镜别推给非说话人的嘴 |
| 独白 | 补心理独白（画外音，写进视频提示词由模型生成，不后期 TTS）；有他人在场时**不张嘴**；单句 ≤15 字、每集 2–4 处、总量 ≤30%；独白字幕纯白非斜体，与对白同样式；须与对白做时间叠压检查 |
| 名牌 | 角色首现镜左侧或右侧加竖排名牌「身份 姓名」，约 3 秒；同镜双人对开、≥3 人分批；无脸手部镜/只出声/被念名不出场者不挂；按裁切后母版时间轴算 |
| 规格 | 9:16 竖屏，720×1280 生成 → 1080×1920 交付，24fps，单集 60–75s，aac / 48kHz / 2ch，0.45s 淡出，响度 −21 LUFS |
| 交付 | 每集独立文件夹 `交付/EP0NN/`，含成片 + 五件套 + 生产指令单；不得在根目录散落；废片只改名归档不覆盖不删除；修复只能重生成对应片段视频，禁止靠烧字幕/后期配音掩盖 |
| 平台合规 | 抖音 + 红果：禁止美化极端暴力复仇/私刑、灼伤痛苦尸体细节、封建迷信；禁止剧情重复拼接、画面异常、音画不同步、字幕错乱 |

## 阶段路由

| 阶段 | 做什么 | 入口 |
|---|---|---|
| 0 立项 | 建项目骨架、设定集（人物/场景/道具/服装板 + 资产总表）、分集地图、角色名牌注册表 | `scripts/init_drama.py` → [references/02-生产SOP.md](references/02-生产SOP.md) |
| 0b 资产 | 人物三视图 + 正面单视图、场景板-无字、道具图；落库命名；填 `drama.json` 的 refs/scenes | [references/07-资产制作.md](references/07-资产制作.md) + `scripts/browser/ff_run.js` |
| 1 五件套 | 写 `_spec.json` → 生成 `剧本.md`/`分镜.md`/`视觉设定.md`/`图片提示词.md`/`视频提示词.md` + `_ff_cfg.json`/`_vid_cfg.json`；`qc_ep.py --stage spec/prompt` | `scripts/new_episode.py` → [references/03-剧本与五件套规范.md](references/03-剧本与五件套规范.md) |
| 2 首帧图 | `ff_run.js` 先出静帧 → 审图四问（脸 / 衣发 / 构图 face-dominant / 因果）→ 不过就重出，不进视频环节 | `scripts/browser/ff_run.js` |
| 3 图生视频 | `vid_serial.js`（串行）→ Pavo / Agnes Video 2.5 Flash，9:16 + 时长档 + 720p + 首帧图 1 张 + 提示词 | `scripts/browser/vid_serial.js`、`vid_run.js` → [references/04-提示词与镜头规范.md](references/04-提示词与镜头规范.md) |
| 4 验收判废 | `qc_ep.py --stage video`（规格/音轨/可解码）→ `asr_judge.py --ep`（逐镜台词覆盖/多念/无对白幻觉）→ 抽帧目检 → 判废/归档/重提 | `scripts/qc_ep.py`、`scripts/asr_judge.py` → [references/05-验收判废与已知坑.md](references/05-验收判废与已知坑.md) |
| 5 后期总装 | 裁切 0.3s 头 → 逐镜 1080×1920 → ASS 字幕（词级 ASR 打点，对白+独白）→ 母版 → 烧硬字幕 + 淡出 | `scripts/ep_post.py`、`scripts/build_ass.py` |
| 6 独白/名牌 | `ep_vo_sub.py`（仅 ASS 无 Monologue 时兜底，已含会自动跳过）；`name_tag_plan.py` → 核 plan → 写侧别 → `name_tag.py build / run` | `scripts/ep_vo_sub.py`、`scripts/name_tag_plan.py`、`scripts/name_tag.py` |
| 7 交付 | 响度统一、`deliver_ep.py` 打包（五件套 + 指令单）、`qc_ep.py` 全绿、中文汇报、自动进入下一集 | `scripts/_norm_loud.py`、`scripts/deliver_ep.py`、`scripts/qc_ep.py` → [references/06-后期交付与合规.md](references/06-后期交付与合规.md) |

## 命令速查（`$SK` = 本 SKILL.md 所在目录的 `scripts\`，探测方法见「跨 Agent 通用」）

```powershell
# 在项目根（或任意含已安装入口的目录）自动定位脚本目录
$SK = (@('.\.trae','.\.claude','.\.agents','.\.dsh','.\.workbuddy','.\.codebuddy') |
  ForEach-Object { Join-Path $_ 'skills\duanju-production\scripts' } |
  Where-Object { Test-Path $_ } | Select-Object -First 1)
if (-not $SK) { $SK = "<本 SKILL.md 所在目录>\scripts" }   # 兜底：填 skill 目录下的 scripts 绝对路径
$P  = "D:\dramas\新剧名"                                  # 按实际项目目录替换

# 0) 新剧立项（目录骨架 + drama.json + _tts 注册表模板）
python "$SK\init_drama.py" "$P" --title "新剧名"

# 0b) 资产图：起 Edge（CDP 9222，profile 在 D 盘；首次手动登录 Pavo）
powershell -ExecutionPolicy Bypass -File "$SK\browser\start_edge.ps1"
# 用 设定集\_asset_jobs\_ff_cfg.json 批量出图（详见 references/07-资产制作.md）
node "$SK\browser\ff_run.js" "$P\设定集\_asset_jobs"

# 1) 生成一集五件套 + 提交配置（_spec.json 放 剧集/EP001/ 下）+ 质检
python "$SK\new_episode.py" "$P" "$P\剧集\EP001\_spec.json"
python "$SK\qc_ep.py" "$P\剧集\EP001" --stage spec
python "$SK\qc_ep.py" "$P\剧集\EP001" --stage prompt

# 2) 首帧图（读 _ff_cfg.json → 首帧图/EP001-001.firstframe.jpg …）
node "$SK\browser\ff_run.js" "$P\剧集\EP001"

# 3) 图生视频（串行稳健，默认；批量版 vid_run.js）
node "$SK\browser\vid_serial.js" "$P\剧集\EP001"

# 4) 验收（规格/音轨/可解码 + 逐镜 ASR 台词判定）
python "$SK\qc_ep.py" "$P\剧集\EP001" --stage video
python "$SK\asr_judge.py" --ep "$P\剧集\EP001"          # 整集逐镜 JUDGE PASS 才过
python "$SK\asr_judge.py" "$P\剧集\EP001\成片\EP001-003.mp4" --ep "$P\剧集\EP001" --shot EP001-003  # 单镜

# 5) 后期总装（成片 EPxxx-00N.mp4 齐全后）
python "$SK\ep_post.py" "$P\剧集\EP001"

# 6) 独白字幕 / 名牌（name_tag*.py 需项目根：设 $env:DRAMA_ROOT，或传 --project "$P"）
$env:DRAMA_ROOT = $P
python "$SK\ep_vo_sub.py" "$P\剧集\EP001"
python "$SK\name_tag_plan.py" EP001
python "$SK\name_tag.py" build
python "$SK\name_tag.py" run EP001

# 7) 响度 → 打包交付 → 终检（全绿才交付）
python "$SK\_norm_loud.py" -21 "$P\交付\EP001\EP001_1080x1920_硬字幕.mp4"
python "$SK\deliver_ep.py" "$P\剧集\EP001"      # 复制五件套 + 自动生成 生产指令单
python "$SK\qc_ep.py" "$P\剧集\EP001"
```

- 项目根定位：`new_episode.py` / `ep_post.py` / `ep_vo_sub.py` / `qc_ep.py` 由 EP 目录自动推导；`name_tag*.py` / `voice_match.py` 依次取 `DRAMA_ROOT` → 从当前目录向上找 `drama.json` → 当前目录。
- `browser/` 里的 Node 脚本（`ff_run.js` 出首帧/资产图、`vid_serial.js`/`vid_run.js` 出视频、`cdp_pavo.js` 页面自动化、`cdp.js` 极简 CDP）：依赖 Node ≥ 22（全局 WebSocket）+ 已登录的 Edge CDP 9222，无需浏览器 MCP。
- `build_ass.py` 的 ASR 模型目录可用 `$env:ASR_MODEL_DIR` 覆盖；未设时自动在**当前目录及各级上级目录的 `.models/`** 下查找 `faster-whisper-small`（`asr_judge.py` 优先 `faster-whisper-medium`，没有再用 small）。
- 质检门：`qc_ep.py` 四关（`spec`/`prompt`/`video`/`delivery`），FAIL 必须修完再往下走，WARN 逐条判断。
- 音色比对（独白声线匹配）：`$SK\voice_match.py`。

## 每集开工前必做

1. 通读上一集《剧本.md》与《分镜.md》结尾，本集第 0 秒直接承接。
2. 逐字核对 `_spec.json` 的台词与剧本；单句 ≤15 字、总台词 130–200 字、独白 2–4 条、每集 3 个核心节拍（冲突+伏笔+爆点）、结尾留钩子。
3. 标风险镜：群像（≥4 人）、纸面/屏幕文字、双人同时说话、新场景、新角色，提前改写提示词或拆镜。
4. 确认本集服装（LOCK-*）与上集承接，且角色之间服装明显区分。

## 汇报与推进

- 每集交付后单独中文汇报：成片规格、逐镜表、修复清单、独白与字幕、异常披露、验收清单。
- 汇报完立即做下一集，全程自动推进；用户休息期间可代为做项目内决策（仅限项目范围）。
- 用户明确授权的付费积分才可消耗；默认免费队列。

## 参考文档

- [01-硬约束清单.md](references/01-硬约束清单.md) — 全部用户硬约束与项目规则
- [02-生产SOP.md](references/02-生产SOP.md) — 0–7 阶段逐步操作与命令
- [03-剧本与五件套规范.md](references/03-剧本与五件套规范.md) — 剧本范式、五件套格式、`_spec.json` 字段
- [04-提示词与镜头规范.md](references/04-提示词与镜头规范.md) — 图片/视频提示词写法、口型、神态、景别、连戏
- [05-验收判废与已知坑.md](references/05-验收判废与已知坑.md) — 验收标准、抽帧、ASR、判废命名、踩过的坑
- [06-后期交付与合规.md](references/06-后期交付与合规.md) — 裁切/字幕/独白/名牌/响度/封面/合规/版权佐证
- [07-资产制作.md](references/07-资产制作.md) — 人物三视图/单视图、场景板-无字、道具图、Pavo 出图落库与登记
