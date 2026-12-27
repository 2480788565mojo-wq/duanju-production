# duanju-production 多 Agent 安装器（Windows PowerShell 5+）
#
# 用法:
#   powershell -ExecutionPolicy Bypass -File scripts\install_agents.ps1 -ProjectRoot "D:\dramas"
#   powershell -ExecutionPolicy Bypass -File scripts\install_agents.ps1 -ProjectRoot "D:\dramas" -Global
#
# 作用:
#   1) 在 <ProjectRoot> 下为各 agent 建项目级 skills 入口（目录联接 Junction，指向本 skill 目录）
#      Trae            .trae\skills\duanju-production
#      Claude Code     .claude\skills\duanju-production
#      Codex / Antigravity / DeepSeek Harness  .agents\skills\duanju-production（DSH 另认 .dsh\skills）
#      WorkBuddy       .workbuddy\skills\duanju-production（CodeBuddy 用 .codebuddy\skills）
#   2) -Global 时在用户主目录建用户级入口（.trae .trae-cn .claude .agents .dsh .workbuddy .codebuddy .codex .hermes .gemini\config）
#   3) 在 <ProjectRoot>\AGENTS.md 与 CLAUDE.md 写入 / 更新路由片段（带标记，幂等）
#
# 只建联接不复制文件：所有入口与权威副本内容永远一致；遇到真实目录不覆盖，只提示 SKIP。

param(
  [string]$ProjectRoot = "",
  [switch]$Global
)

$ErrorActionPreference = "Stop"
$SkillDir = Split-Path -Parent $PSScriptRoot          # ...\skills\duanju-production
$SkillName = Split-Path -Leaf $SkillDir
if (-not $ProjectRoot) { $ProjectRoot = (Get-Location).Path }
if (-not (Test-Path $ProjectRoot)) { Write-Host "BAD ProjectRoot: $ProjectRoot"; exit 1 }
$ProjectRoot = (Resolve-Path $ProjectRoot).Path
Write-Host "skill     : $SkillDir"
Write-Host "project   : $ProjectRoot"
Write-Host "global    : $Global"

function Ensure-Link([string]$linkPath, [string]$target) {
  $parent = Split-Path -Parent $linkPath
  if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
  if (Test-Path $linkPath) {
    $item = Get-Item $linkPath -Force -ErrorAction SilentlyContinue
    $isLink = $false
    if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { $isLink = $true }
    if ($isLink) { Write-Host "OK(exists)  $linkPath" } else { Write-Host "SKIP(real)  $linkPath" }
    return
  }
  try { New-Item -ItemType Junction -Path $linkPath -Target $target -ErrorAction Stop | Out-Null }
  catch { cmd /c mklink /J "$linkPath" "$target" | Out-Null }
  if (Test-Path $linkPath) { Write-Host "LINK        $linkPath  ->  $target" }
  else { Write-Host "FAIL        $linkPath" }
}

# 1) 项目级入口
$projTargets = @(
  '.trae\skills',
  '.claude\skills',
  '.agents\skills',
  '.dsh\skills',
  '.workbuddy\skills',
  '.codebuddy\skills'
)
foreach ($t in $projTargets) {
  Ensure-Link (Join-Path $ProjectRoot (Join-Path $t $SkillName)) $SkillDir
}

# 2) 用户级入口（可选）
if ($Global) {
  $homeTargets = @(
    '.trae\skills',
    '.trae-cn\skills',
    '.claude\skills',
    '.agents\skills',
    '.dsh\skills',
    '.workbuddy\skills',
    '.codebuddy\skills',
    '.codex\skills',
    '.hermes\skills',
    '.gemini\config\skills'
  )
  foreach ($t in $homeTargets) {
    Ensure-Link (Join-Path $HOME (Join-Path $t $SkillName)) $SkillDir
  }
}

# 3) 路由块：AGENTS.md / CLAUDE.md（幂等，带标记）
$begin = "<!-- duanju-production:begin -->"
$end = "<!-- duanju-production:end -->"
$body = @'
## 短剧 / 漫剧出片 → 使用 skill `duanju-production`

当用户提出「做短剧 / 做一集 / 做下一集 / 出片 / 写短剧剧本·分镜·提示词 / 出首帧图 / 图生视频 / 烧字幕·独白·名牌 / 整理交付」等请求时，先读本 skill 的 SKILL.md，严格按其中的「一句话出片」自动执行序列推进（立项→资产→五件套→首帧图→图生视频→逐镜验收→后期总装→独白/名牌→交付→下一集）。

- 权威副本：`.trae/skills/duanju-production/SKILL.md`（其余入口为目录联接/软链，内容一致）
- 各 agent 入口：`.claude/skills/`（Claude Code）、`.agents/skills/`（Codex / Antigravity / DeepSeek Harness）、`.dsh/skills/`、`.workbuddy/skills/` 或 `.codebuddy/skills/`（WorkBuddy / CodeBuddy）、`.trae/skills/`（Trae）；Hermes 用 `~/.hermes/skills/duanju-production/`
- 全部操作走 shell（python / node / ffmpeg / powershell），不依赖任何 agent 专有工具
- 最高优先级硬约束：叙事逻辑优先、爆款漫剧六条、台词逐字对齐剧本、锁脸不撞衣、画面零可读文字、独白与名牌、平台合规
'@
$block = $begin + "`n" + $body.Trim() + "`n" + $end

foreach ($doc in @('AGENTS.md', 'CLAUDE.md')) {
  $p = Join-Path $ProjectRoot $doc
  $old = ""
  if (Test-Path $p) { $old = [IO.File]::ReadAllText($p, [Text.Encoding]::UTF8) }
  if ($old.IndexOf($begin) -ge 0 -and $old.IndexOf($end) -gt $old.IndexOf($begin)) {
    $i = $old.IndexOf($begin)
    $j = $old.IndexOf($end) + $end.Length
    $new = $old.Substring(0, $i) + $block + $old.Substring($j)
    $act = "UPDATED"
  } elseif ([string]::IsNullOrWhiteSpace($old)) {
    $new = $block + "`n"
    $act = "CREATED"
  } else {
    $new = $old.TrimEnd() + "`n`n" + $block + "`n"
    $act = "APPENDED"
  }
  [IO.File]::WriteAllText($p, $new, (New-Object Text.UTF8Encoding($false)))
  Write-Host ("DOC {0,-8} {1}" -f $act, $p)
}

Write-Host "`nDone. 验证："
Write-Host ("  Test-Path '{0}\.claude\skills\{1}\SKILL.md'   ->  {2}" -f $ProjectRoot, $SkillName, (Test-Path (Join-Path $ProjectRoot ".claude\skills\$SkillName\SKILL.md")))
Write-Host ("  Test-Path '{0}\.agents\skills\{1}\SKILL.md'   ->  {2}" -f $ProjectRoot, $SkillName, (Test-Path (Join-Path $ProjectRoot ".agents\skills\$SkillName\SKILL.md")))
Write-Host ("  Test-Path '{0}\.workbuddy\skills\{1}\SKILL.md' ->  {2}" -f $ProjectRoot, $SkillName, (Test-Path (Join-Path $ProjectRoot ".workbuddy\skills\$SkillName\SKILL.md")))
