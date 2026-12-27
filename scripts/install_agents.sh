#!/usr/bin/env bash
# duanju-production 多 Agent 安装器（macOS / Linux；Windows 用 install_agents.ps1）
#
# 用法:
#   bash scripts/install_agents.sh [项目根] [--global]
#
# 作用:
#   1) 在 <项目根> 下建项目级 skills 软链（.trae / .claude / .agents / .dsh / .workbuddy / .codebuddy）
#   2) --global 时在 $HOME 下建用户级软链（.trae .trae-cn .claude .agents .dsh .workbuddy .codebuddy .codex .hermes .gemini/config）
#   3) 在 <项目根>/AGENTS.md 与 CLAUDE.md 追加路由片段（带标记，幂等）
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILL_NAME="$(basename "$SKILL_DIR")"
PROJECT_ROOT="$PWD"
GLOBAL=0
for a in "$@"; do
  case "$a" in
    --global) GLOBAL=1 ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) PROJECT_ROOT="$a" ;;
  esac
done
mkdir -p "$PROJECT_ROOT"
PROJECT_ROOT="$(cd "$PROJECT_ROOT" && pwd)"
echo "skill   : $SKILL_DIR"
echo "project : $PROJECT_ROOT"
echo "global  : $GLOBAL"

link() {
  local link_path="$1" target="$2"
  mkdir -p "$(dirname "$link_path")"
  if [ -L "$link_path" ]; then echo "OK(exists)  $link_path"; return; fi
  if [ -e "$link_path" ]; then echo "SKIP(real)  $link_path"; return; fi
  ln -s "$target" "$link_path"
  echo "LINK        $link_path  ->  $target"
}

for t in .trae .claude .agents .dsh .workbuddy .codebuddy; do
  link "$PROJECT_ROOT/$t/skills/$SKILL_NAME" "$SKILL_DIR"
done

if [ "$GLOBAL" = "1" ]; then
  for t in .trae .trae-cn .claude .agents .dsh .workbuddy .codebuddy .codex .hermes .gemini/config; do
    link "$HOME/$t/skills/$SKILL_NAME" "$SKILL_DIR"
  done
fi

BEGIN='<!-- duanju-production:begin -->'
END='<!-- duanju-production:end -->'
append_doc() {
  local doc="$1"
  if [ -f "$doc" ] && grep -q "duanju-production:begin" "$doc"; then
    echo "DOC OK       $doc"
    return
  fi
  {
    [ -s "$doc" ] && printf '\n'
    echo "$BEGIN"
    cat <<'EOF'
## 短剧 / 漫剧出片 → 使用 skill `duanju-production`

当用户提出「做短剧 / 做一集 / 做下一集 / 出片 / 写短剧剧本·分镜·提示词 / 出首帧图 / 图生视频 / 烧字幕·独白·名牌 / 整理交付」等请求时，先读本 skill 的 SKILL.md，严格按其中的「一句话出片」自动执行序列推进（立项→资产→五件套→首帧图→图生视频→逐镜验收→后期总装→独白/名牌→交付→下一集）。

- 权威副本：`.trae/skills/duanju-production/SKILL.md`（其余入口为目录联接/软链，内容一致）
- 各 agent 入口：`.claude/skills/`（Claude Code）、`.agents/skills/`（Codex / Antigravity / DeepSeek Harness）、`.dsh/skills/`、`.workbuddy/skills/` 或 `.codebuddy/skills/`（WorkBuddy / CodeBuddy）、`.trae/skills/`（Trae）；Hermes 用 `~/.hermes/skills/duanju-production/`
- 全部操作走 shell（python / node / ffmpeg / powershell），不依赖任何 agent 专有工具
- 最高优先级硬约束：叙事逻辑优先、爆款漫剧六条、台词逐字对齐剧本、锁脸不撞衣、画面零可读文字、独白与名牌、平台合规
EOF
    echo "$END"
  } >> "$doc"
  echo "DOC NEW      $doc"
}

append_doc "$PROJECT_ROOT/AGENTS.md"
append_doc "$PROJECT_ROOT/CLAUDE.md"
echo "Done."
