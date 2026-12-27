# 02 · 生产 SOP（逐阶段操作）

> 每集严格按顺序执行，**不得跳过任何验收步骤**。环境：Windows PowerShell 5（禁 `&&`，用 `;` 或 `if ($LASTEXITCODE -eq 0)`；禁 cmd / Linux 语法；路径含空格用 `"` + `&`；curl 用 `curl.exe -sL -o`）。
> 命令里的 `scripts/` 指本 skill 目录下的 `scripts/`（本 SKILL.md 所在目录的 `scripts/`；各 agent 入口见 SKILL.md「跨 Agent 通用」）。`name_tag*.py` / `voice_match.py` 依次用 `$env:DRAMA_ROOT` → 从当前目录向上找 `drama.json` → 当前目录 定位项目根。
> 浏览器自动化走 `scripts/browser/` 的 Node 脚本（Edge CDP 9222，先跑 `start_edge.ps1` 并确保已登录 Pavo）；依赖 Node ≥ 22 与 ffmpeg/ffprobe。每阶段结束可跑 `scripts/qc_ep.py <EP目录> --stage ...` 自检。

## 项目目录约定

```
<项目根>/  （例：D:\dramas\新剧名）
├── drama.json               # 项目配置（剧名、规格、模型、refs、scenes、tail）
├── 设定集/
│   ├── 资产总表.md           # 人物 / 造型 / 地点 / 道具 + 板子索引
│   ├── 人物设定图/ 场景图/ 道具图/ 服装版本/ 单视图参考/
├── 项目开发/
│   ├── 分集地图.md           # 每集：集名 / 本集内容 / 集尾钩子
│   └── 市场调研.md（可选）
├── 创作者决策/方向决策.md
├── _tts/
│   ├── name_tag_registry.json   # 角色 → 「身份 姓名」
│   ├── name_tag_sides.json      # EPxxx → {"sides":"LR","slots":[0,1]}
│   ├── name_tag_overrides.json  # EPxxx → {"no_tag_shots":[...],"no_tag_chars":[...]}
│   ├── name_tag_plan.json       # name_tag_plan.py 输出
│   └── name_tag_schedule.json   # name_tag.py build 输出
├── 剧集/EP001/
│   ├── 剧本.md 分镜.md 视觉设定.md 图片提示词.md 视频提示词.md
│   ├── _spec.json  _ff_cfg.json  _vid_cfg.json  _ff_convs.json  _vid_convs.json
│   ├── 首帧图/EP001-001.firstframe.jpg ...
│   ├── 成片/EP001-001.mp4 ...  成片/_cut/EP001-001.mp4 ... 成片/_废片/
│   └── 完整视频/EP001_master_1080x1920.mp4、EP001.ass、EP001_vo.ass
└── 交付/EP001/
    ├── EP001_1080x1920_硬字幕.mp4
    ├── EP001_剧本.md ... EP001_视频提示词.md
    ├── EP001_生产指令单.md
    └── 旧版/EP001_1080x1920_硬字幕.无名牌.mp4
```

---

## 阶段 0 · 立项（新剧）

1. **初始化骨架**：
   ```powershell
   python scripts/init_drama.py "D:\dramas\新剧名" --title "新剧名"
   ```
   生成目录结构与 `drama.json`、`_tts/name_tag_registry.json`、`_tts/name_tag_sides.json`、`_tts/name_tag_overrides.json` 模板。
2. **定方向**（写入 `创作者决策/方向决策.md`）：剧名、题材配方、视觉形态（3D 动画漫剧）、结局基调、情绪结构、总集数、单集时长（60–75s）、画幅 9:16、目标模型。一句话钩子、人物身份表、核心信物、篇章结构。
3. **写分集地图**（`项目开发/分集地图.md`）：钩子纪律（一集=兑现一个旧钩子+埋一个新钩子；前 5 秒最糟时刻；后 5 秒付费墙钩子：揭示型/抉择型；台词单句 ≤15 字；镜头 ≥3 秒；每 20 集一次情绪兑现），100 集表格（集 / 集名 / 本集内容 / 集尾钩子）。
4. **备资产**（`设定集/资产总表.md`，提示词模板与批量出图命令见 [07-资产制作.md](07-资产制作.md)）：
   - 人物设定图：每个角色一套；同一人物一套服装一张「正面单视图」（锁脸用，优先用于参考图），另有三视图/服装版本；
   - 场景板：每场景一张无字场景板（用 `-无字` 后缀）；
   - 道具图；跨集连戏道具写明颜色/形制；
   - 去水印、裁切（`_cropped/`）；
   - 批量出图：`powershell -ExecutionPolicy Bypass -File scripts\browser\start_edge.ps1` → `node scripts\browser\ff_run.js "<项目根>\设定集\_asset_jobs"`。
5. **注册表**：`_tts/name_tag_registry.json` 按「身份 姓名」写全角色（身份串取自资产总表原词）；`drama.json` 的 `refs` / `scenes` 填角色/场景键 → 资产路径。
6. **新角色**：任何新角色首现前先补 registry、参考图、SIDES，并抽帧确认站位。

---

## 阶段 1 · 剧本与五件套

1. 写 `剧集/EPxxx/_spec.json`（字段说明见 [03-剧本与五件套规范.md](03-剧本与五件套规范.md)）：
   - 每镜：`n / dur / speaker / line / tone / purpose / framing / framing_short / screen_action / action / still / light / sfx / refs / narration / narration_t / pacing`
   - 全局：`ep / title / logline / continuity / cold_open / location / characters / props / light / tone_note / video_note / image_note / image_zero_text / rhythm`
2. 生成五件套与提交配置：
   ```powershell
   python scripts/new_episode.py "D:\dramas\新剧名" "D:\dramas\新剧名\剧集\EP001\_spec.json"
   ```
   产出：`剧本.md / 分镜.md / 视觉设定.md / 图片提示词.md / 视频提示词.md / _ff_cfg.json / _vid_cfg.json`。
3. **提交前自检**（硬闸门，先跑机器质检再过人眼）：
   ```powershell
   python scripts/qc_ep.py "D:\dramas\新剧名\剧集\EP001" --stage spec
   python scripts/qc_ep.py "D:\dramas\新剧名\剧集\EP001" --stage prompt
   ```
   FAIL 必须清零；WARN 逐条判断（如终章台词偏少、总时长略偏长属正常）。人工再对：
   - [ ] 每句台词与 `_spec.json` / 剧本逐字一致；提示词里是干净正向句，不含多余解释；
   - [ ] 每镜唯一说话人，写「由画面里的 A 开口」；有他人在场时独白镜写清「嘴唇闭着、不出声」；
   - [ ] 单句 ≤15 字、总台词 130–200 字、独白 2–4 条（≤15 字）、3 个节拍、结尾钩子；
   - [ ] 无画面文字风险：没有纸面/屏幕/招牌正对镜头；台词里不写「写字」「读出来」类画面；
   - [ ] 服装：同集锁 LOCK-*，角色之间明显区分；道具连戏每镜重述；
   - [ ] 开场 3 秒强反差；镜头类型多样；建立/关系/戏眼/转场齐备；无大远景开场；
   - [ ] 每镜 `refs` 只有 1 张人物单视图（空镜/无脸镜不挂人物板）；场景板与场景匹配。

---

## 阶段 2 · 首帧图（先锁静帧）

1. 读 `剧集/EPxxx/_ff_cfg.json`：`shots[] = {id, refs, prompt}`，`_refs` 是键→绝对路径；模型 `Agnes Image 2.5 Flash`，2K，9:16。
2. 起 Edge 后批量生成（读 `_ff_cfg.json`，逐镜走 Pavo「图片生成」2K 9:16，自动下载）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\browser\start_edge.ps1
   node scripts\browser\ff_run.js "D:\dramas\新剧名\剧集\EP001" [可选: 001,003]
   ```
   - 脚本已封装：切「图片生成」→ 设 9:16/2K → 上传 refs（校验 composer 缩略图数，失败重试 3 次）→ 注入提示词 → 真鼠标点发送 → 轮询取图 → 下载 → 写 `_ff_convs.json`。
   - 如果手动走浏览器工具：单次调用内完成「切模式→设 9:16/2K→上传参考→写提示词→发送」；上传未验证成功绝不发送。
   - 一人一镜只挂 1 张人物参考图 + 场景板；不挂 2 张人物图。
3. 产物：`剧集/EPxxx/首帧图/EPxxx-00N.firstframe.jpg`。
4. **首帧审图四问**（任一不过重出，不进视频环节）：
   1. 脸：是不是 canonical 那张脸（对身份/造型板）？
   2. 衣与发：造型、发型、配饰逐项一致？角色之间服装明显不同？
   3. 构图：face-dominant？主体居中 80%？前中后三层纵深？无大远景？
   4. 因果：这镜要交代的动作/信息，静帧能看出来？
   5. 文字：画面里有没有任何可读文字/水印？
5. 旧首帧改名归档（`_废片/`），不覆盖不删。

---

## 阶段 3 · 图生视频

1. 读 `剧集/EPxxx/_vid_cfg.json`：`shots[] = {id, dur, imgs:[首帧图], prompt, softUpload:true}`，模型 `Agnes Video 2.5 Flash`，`720p`。
2. 批量提交（读 `_vid_cfg.json` → 图生视频 → 轮询 → 下载 `成片/EPxxx-00N.mp4` + 记 `_vid_convs.json` + ffprobe 校验）：
   ```powershell
   # 串行稳健版（默认用它：一镜一提交、短轮询、队列满等 10 分钟重提）
   node scripts\browser\vid_serial.js "D:\dramas\新剧名\剧集\EP001" [可选: 001,003] [--max=30]
   # 批量版（先全部提交再逐个轮询；支持断点续跑，已有 cid 且成片缺失时先轮询旧会话）
   node scripts\browser\vid_run.js "D:\dramas\新剧名\剧集\EP001" [可选: 001,003]
   ```
3. 脚本内部步骤（手动排查时参考）：新开标签页 → 切「视频生成」→ 选模型 → 设 **9:16 + 时长档 + 720p**（时长用 range slider 驱动）→ 上传首帧图（校验缩略图）→ 注入提示词 → 真鼠标点发送 → 记下 `conversationId` → 轮询对话页取竖屏成片 URL（`https://cos-aigc-default.agnes-ai.cn/pavo/cos_video_transcode/self-v03_videos/...mp4`）→ 下载。
4. **串行**：禁止并发抢同一个浏览器实例；队列满时降提交频率、延长回扫间隔（脚本已内置等待/重试）。
5. **取片即可验**：`ffprobe` 720×1280 / 24fps / h264+aac / 时长；`ffmpeg -v error -i x -f null -` 完整解码（防截断）。

---

## 阶段 4 · 逐镜验收与判废

对每镜必做（详见 [05-验收判废与已知坑.md](05-验收判废与已知坑.md)）：

0. **机器质检**（先跑，FAIL 清零）：
   ```powershell
   python scripts/qc_ep.py "D:\dramas\新剧名\剧集\EP001" --stage video
   python scripts/asr_judge.py --ep "D:\dramas\新剧名\剧集\EP001"          # 整集逐镜 ASR 判定
   python scripts/asr_judge.py "D:\dramas\新剧名\剧集\EP001\成片\EP001-003.mp4" --ep "D:\dramas\新剧名\剧集\EP001" --shot EP001-003
   ```
   `qc_ep` 管规格/音轨/可解码；`asr_judge` 管台词（逐句覆盖 ≥60%、台词外多念 <4 字、拼音同音不算错、无对白镜幻觉用底噪复核）；两者全 PASS 再做抽帧目检。
1. **规格**：720×1280 / 24fps / h264+aac；时长允许 ±0.5s。
2. **抽帧目检**：每句台词抽多帧（覆盖全句窗口 + 句末帧，1–7s 分段抽），看：可读文字、自渲字幕、旋转/倾斜 90°/45°、场景漂移、神态、服装连戏、道具连戏、人物是否被复制、口型归属是否正确、手部是否畸形、道具是否遮挡嘴。
3. **ASR 逐字比对**：`faster-whisper`（词级时间戳；模型目录见 `ASR_MODEL_DIR` 或 `.models/faster-whisper-small`）转写该镜，与剧本台词逐字比对（同音错字可人工判）；极安静无对白片段出现「字幕by索兰娅」类幻觉需用底噪能量阈值复核，不直接判废。
4. **判废**：命中任一不合格即废。处理：改名为 `EPxxx-00N.旧版vN_<原因>.mp4` 移到 `成片/_废片/`（不覆盖不删）；dead cid 写入 `_vid_convs.json`；重写提示词重提。
5. **重提坑**：先清 `_vid_convs.json` 里该镜旧 cid、删掉误下载旧文件；改文生视频前先移除 `首帧图/NNN.firstframe.jpg`。
6. 通过 → 该镜定稿（放 `成片/EPxxx-00N.mp4`）。

---

## 阶段 5 · 后期总装

1. 确认 `成片/EPxxx-001..NNN.mp4` 齐全，`_spec.json` 为最终版。
2. 运行：
   ```powershell
   python scripts/ep_post.py "D:\dramas\新剧名\剧集\EP001"
   ```
   依次完成：
   - 生成 `_cut_EPxxx.json`（每镜 `start=0.30s`，`dur=min(计划时长, 实际−0.3)`）；
   - 逐镜裁切并统一 `1080×1920 / 24fps / 48kHz / 2ch` → `成片/_cut/`；
   - 调 `build_ass.py`：从《视频提示词.md》抽对白/独白 → 逐镜词级 ASR 按字数占比打点 → `完整视频/EPxxx.ass`（≤16 字一行、白字无底盒、对白与独白同字号同样式）；
   - concat 母版 → `完整视频/EPxxx_master_1080x1920.mp4`；
   - 烧硬字幕 + 0.45s 淡出 → `交付/EPxxx/EPxxx_1080x1920_硬字幕.mp4`。
3. 检查：字幕行是否与台词逐字一致、无跨句、无叠压、无遗漏、无漂移（用成片音频能量段逐帧校正）。

---

## 阶段 6 · 独白字幕与名牌

> 以下 `name_tag*.py` 以 `DRAMA_ROOT` 环境变量或当前目录为项目根；执行前先 `$env:DRAMA_ROOT = "D:\dramas\新剧名"`。

1. **独白字幕（兜底，幂等）**：`ep_post.py` 里的 `build_ass.py` 已会从《视频提示词.md》的「画外音（中文…）：“…”」行自动抽 Monologue 字幕并按词级 ASR 打点；只有当 ASS 里没有 Monologue（独白没写进提示词、只写在 `_spec.json` 的 `narration`）时才需要跑：
   ```powershell
   python scripts/ep_vo_sub.py "D:\dramas\新剧名\剧集\EP001"
   ```
   它按 `_cut` 时间轴为带 `narration` 的镜补 `Dialogue: ...,Monologue,...` 并重烧交付版（白、非斜体、同样式，不压对白）；**如果 ASS 已含 Monologue 行会自动跳过**，不会重复。若走兜底，独白起止时间要人工核一遍不压对白。
2. **名牌**：
   ```powershell
   python scripts/name_tag_plan.py EP001     # 基于 成片/_cut 时间轴，输出 _tts/name_tag_plan.json
   ```
   人工核 `first`（首现角色与首现镜）：台词里提到的名字不算；无脸手部镜、只出声、被念名不出场、身份不交代的过场角色——写进 `_tts/name_tag_overrides.json`：
   ```json
   { "EP001": { "no_tag_shots": ["SHOT-EP001-001"], "no_tag_chars": ["不出场角色"] } }
   ```
   重跑 `name_tag_plan.py EP001`。
3. **写侧别**：抽首现镜帧确认人物在画面左/右 → 写入 `_tts/name_tag_sides.json`：
   ```json
   { "EP001": { "sides": "LR", "slots": [0, 0] } }
   ```
   `sides` 顺序 = `first` 顺序；L 贴左、R 贴右；同镜双人对开；一镜 ≥3 人用 `slots` 分批（0/1 相隔 3.4s，每批 L/R 各一）。
4. **烧录**：
   ```powershell
   python scripts/name_tag.py build        # 生成 _tts/name_tag_schedule.json
   python scripts/name_tag.py tags EP001   # 打印时刻表复核
   python scripts/name_tag.py run EP001    # 叠名牌（自动先归档无名牌版）
   ```

---

## 阶段 7 · 交付与汇报

1. **响度统一**（两遍 loudnorm，视频流复制）：
   ```powershell
   python scripts/_norm_loud.py -21 "D:\dramas\新剧名\交付\EP001\EP001_1080x1920_硬字幕.mp4"
   ```
2. **打包交付**（复制五件套为 `EPxxx_*.md` + 自动生成生产指令单骨架）：
   ```powershell
   python scripts/deliver_ep.py "D:\dramas\新剧名\剧集\EP001"
   ```
   自动写入成片规格表（ffprobe/volumedetect/ASS 行数/名牌时刻/独白时间轴）、逐镜表（裁切/源时长）。之后把「本次修复清单 / 异常披露」补实（无则写「无」）。
3. **交付目录**：`交付/EPxxx/` 放 7 件 + `旧版/EPxxx_1080x1920_硬字幕.无名牌.mp4` 无名牌归档（`name_tag.py run` 自动归档）。
4. **终检**（全绿才交付）：
   ```powershell
   python scripts/qc_ep.py "D:\dramas\新剧名\剧集\EP001"
   ```
   再抽几帧看成片（字幕/名牌/淡出/音画）。
5. **中文汇报**（规格、逐镜、修复、异常、验收）→ **自动进入下一集**（回到阶段 1）。
6. 可选：封面从成片抽帧合成（保证脸与服装与正片一致，避免换脸风险）；版权佐证按平台要求打包 PDF。

---

## 单集流水线总览

```
阶段1 五件套 → 阶段2 首帧图+审图 → 阶段3 图生视频 → 阶段4 验收判废
→ 阶段5 ep_post 总装 → 阶段6 独白字幕+名牌 → 阶段7 响度+指令单+交付+汇报 → 下一集
```
