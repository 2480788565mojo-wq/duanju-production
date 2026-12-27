# 启动 Pavo 自动化用的 Edge（CDP 调试端口 9222，profile 放 D 盘，避免 C 盘爆满/崩溃）
# 用法： powershell -ExecutionPolicy Bypass -File scripts\browser\start_edge.ps1
# 前提：该 profile 里已登录 https://app.pavo-ai.cn/（首次请手动登录一次）
$ErrorActionPreference = 'SilentlyContinue'
$edge = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
if (-not (Test-Path $edge)) { $edge = 'C:\Program Files\Microsoft\Edge\Application\msedge.exe' }
if (-not (Test-Path $edge)) { Write-Host 'EDGE-NOT-FOUND'; exit 1 }
$port = if ($env:CDP_PORT) { $env:CDP_PORT } else { '9222' }
if ($env:PAVO_PROFILE) {
  $profile = $env:PAVO_PROFILE
} else {
  # 默认：从本脚本所在目录逐级向上找已有的 _pavo_profile；找不到则用 D:\pavo_profile（D 盘防 C 盘爆满）
  $profile = $null
  $cur = $PSScriptRoot
  for ($i = 0; $i -lt 6 -and $cur; $i++) {
    $cand = Join-Path $cur '_pavo_profile'
    if (Test-Path $cand) { $profile = $cand; break }
    $cur = Split-Path -Parent $cur
  }
  if (-not $profile) {
    if (Test-Path 'D:\') { $profile = 'D:\pavo_profile' } else { $profile = (Join-Path $env:USERPROFILE 'pavo_profile') }
  }
}
New-Item -ItemType Directory -Force -Path $profile | Out-Null

# 端口已开 = 已有实例，直接复用，不重复启动
$alive = $false
try {
  $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri ("http://127.0.0.1:{0}/json/version" -f $port)
  if ($r.StatusCode -eq 200) { $alive = $true }
} catch {}
if ($alive) { Write-Host ("CDP-ALREADY-UP port={0}" -f $port); exit 0 }

$edgeArgs = @(
  "--remote-debugging-port=$port",
  "--user-data-dir=$profile",
  '--no-first-run',
  '--no-default-browser-check',
  '--no-restore-session-state',
  'https://app.pavo-ai.cn/'
)
Start-Process -FilePath $edge -ArgumentList $edgeArgs
Start-Sleep -Seconds 5
try {
  $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -Uri ("http://127.0.0.1:{0}/json/version" -f $port)
  Write-Host ("CDP-UP port={0} profile={1}" -f $port, $profile)
} catch {
  Write-Host ("CDP-DOWN port={0}（请确认 Edge 已启动；首次需手动在该窗口登录 Pavo）" -f $port)
  exit 2
}
