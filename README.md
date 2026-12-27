# duanju-production

经 100 集竖屏短剧量产实战沉淀的**短剧 / 漫剧出片工作流 Skill**（agentskills.io 标准结构）。
一句话 → 从立项一路做到可交付成片。

> 面向抖音 / 红果 9:16 竖屏短剧、AI 漫剧；默认视频模型 Pavo · Agnes Video 2.5 Flash（720p 图生视频）。

## 流水线

```
立项 → 资产（三视图 / 单视图 / 无字场景板）
→ 五件套（剧本 · 分镜 · 视觉设定 · 图片提示词 · 视频提示词）
→ 首帧图（先锁静帧，审图四问）
→ 图生视频（9:16 + 时长档 + 720p，挂首帧图）
→ 逐镜验收（规格 + ASR 逐字 + 抽帧目检）
→ 后期总装（裁切 → 字幕 → 母版 → 烧 1080p 硬字幕 + 淡出）
→ 独白字幕 / 角色名牌 → 响度统一 → 打包交付 → 自动下一集
```

## 核心特点

- **硬约束内置**：叙事逻辑优先、爆款漫剧六条、台词逐字对齐剧本、锁脸不撞衣、画面零可读文字、神态贴合、说话人绑定、独白与名牌、平台合规
- **机器质检门**：`qc_ep.py` 四关（spec / prompt / video / delivery）+ `asr_judge.py` 逐镜台词判定
- **全链路脚本**：建项目、生成五件套与提交配置、首帧/视频批量提交（Edge CDP 自动化）、词级 ASR 字幕打点、名牌烧录、生产指令单与交付打包
- **跨 Agent 通用**：Trae / Claude Code / Codex / Antigravity / WorkBuddy / CodeBuddy / DeepSeek Harness / Hermes；全流程只走 shell，无 agent 专有依赖

## 安装

把本目录放进任一 agent 的 skills 目录即可：

| Agent | 项目级入口 |
|---|---|
| Trae | `.trae/skills/duanju-production/` |
| Claude Code | `.claude/skills/duanju-production/` |
| Codex / Antigravity / DeepSeek Harness | `.agents/skills/duanju-production/`（DSH 也认 `.dsh/skills/`） |
| WorkBuddy / CodeBuddy | `.workbuddy/skills/duanju-production/`（或 `.codebuddy/skills/`） |
| Hermes | `~/.hermes/skills/duanju-production/`（用户级） |

一键装到全部入口（幂等，不覆盖真实目录；加 `-Global` / `--global` 同时装用户级）：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install_agents.ps1 -ProjectRoot "D:\dramas" -Global
```

```bash
bash scripts/install_agents.sh /path/to/project --global
```

安装器会在项目根写入 `AGENTS.md` / `CLAUDE.md` 路由块，任意 agent 读根规则即可自动发现本 skill。

## 使用

对 agent 说一句即可：

> 用 duanju-production 做一部短剧《xxx》，先做 EP001
> 用 duanju-production 做下一集

Agent 会先读 `SKILL.md`，按「一句话出片」自动执行序列推进（只在付费积分、平台登录/验证码、真实创作分叉时停下询问）。

## 目录结构

```
duanju-production/
├── SKILL.md                    # 入口：硬约束速查 + 一句话出片自动执行序列 + 命令速查
├── README.md
├── LICENSE                     # MIT
├── references/
│   ├── 01-硬约束清单.md          # 用户硬约束与项目规则
│   ├── 02-生产SOP.md            # 0–7 阶段逐步操作
│   ├── 03-剧本与五件套规范.md     # _spec.json 字段与五件套格式
│   ├── 04-提示词与镜头规范.md     # 提示词写法、口型、神态、景别、连戏
│   ├── 05-验收判废与已知坑.md     # 验收标准、判废命名、踩坑经验
│   ├── 06-后期交付与合规.md       # 字幕 / 独白 / 名牌 / 响度 / 合规
│   └── 07-资产制作.md            # 人物三视图、场景板、道具图制作
└── scripts/
    ├── init_drama.py           # 初始化新剧项目
    ├── new_episode.py          # 由 _spec.json 生成五件套 + 提交配置
    ├── qc_ep.py                # 四关机器质检
    ├── asr_judge.py            # 逐镜 ASR 台词判定
    ├── ep_post.py / build_ass.py / ep_vo_sub.py   # 后期总装与字幕
    ├── name_tag_plan.py / name_tag.py             # 角色名牌
    ├── deliver_ep.py / _norm_loud.py              # 打包交付 / 响度
    ├── voice_match.py          # 声线 F0 比对
    ├── install_agents.ps1|.sh  # 多 agent 安装器
    └── browser/                # Pavo CDP 自动化（ff_run / vid_serial / vid_run / cdp_pavo / start_edge）
```

## 环境依赖

- Windows 10/11（PowerShell 5+）；macOS / Linux 可用全部 python、node 脚本，浏览器需自行以 `--remote-debugging-port=9222` 启动
- Python 3.10+：`numpy`、`faster-whisper`、`zhconv`、`pypinyin`（ASR 模型目录可用环境变量 `ASR_MODEL_DIR` 指定）
- Node ≥ 22（自带 WebSocket）+ Edge / Chrome（CDP 9222，已登录 Pavo）
- ffmpeg / ffprobe
- Pavo 账号（Agnes Video 2.5 Flash 视频、Agnes Image 2.5 Flash 图片）；默认免费队列

## License

MIT © [2480788565mojo-wq](https://github.com/2480788565mojo-wq) · 见 [LICENSE](LICENSE)
