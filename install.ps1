param(
    [string]$ApiBase = "",
    [string]$Model = "",
    [string]$ApiKeyEnv = "OPENAI_API_KEY",
    [int]$IntervalMinutes = 2,
    [switch]$SkipTask
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$scriptPath = Join-Path $root "scripts\time_state.py"

Write-Host "== work-context-rebuild 安装 ==" -ForegroundColor Cyan

# 1. Python
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { throw "未找到 python，请先安装 Python 3.10+ 并加入 PATH" }
$ver = & python -c "import sys; print('%d.%d' % sys.version_info[:2])"
Write-Host "Python $ver  ($($py.Source))"

# 2. 目录
New-Item -ItemType Directory -Force -Path (Join-Path $root "data\logs") | Out-Null
Write-Host "已创建 data/ 目录"

# 3. 本地配置（不入版本库）
$localFile = Join-Path $root "config.local.json"
if (-not (Test-Path $localFile)) {
    if (-not $ApiBase) { $ApiBase = Read-Host "模型 API Base（回车用 https://api.openai.com/v1）"; if (-not $ApiBase) { $ApiBase = "https://api.openai.com/v1" } }
    if (-not $Model) { $Model = Read-Host "模型名（回车用 gpt-4o-mini）"; if (-not $Model) { $Model = "gpt-4o-mini" } }
    @{ api_base = $ApiBase; model = $Model; api_key_env = $ApiKeyEnv } |
        ConvertTo-Json | Set-Content -Path $localFile -Encoding UTF8
    Write-Host "已写入 config.local.json（api_key_env=$ApiKeyEnv）"
} else {
    Write-Host "config.local.json 已存在，跳过"
}

# 4. 计划任务
if (-not $SkipTask) {
    $pythonw = Join-Path (Split-Path $py.Source) "pythonw.exe"
    if (-not (Test-Path $pythonw)) { $pythonw = $py.Source }
    $action = "`"$pythonw`" `"$scriptPath`""
    schtasks /Create /TN "work-context-rebuild" /TR $action /SC MINUTE /MO $IntervalMinutes /F /RL LIMITED | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "计划任务创建失败（schtasks 返回 $LASTEXITCODE）" }
    Write-Host "已注册计划任务 work-context-rebuild，每 $IntervalMinutes 分钟运行一次"
} else {
    Write-Host "已跳过计划任务注册"
}

# 5. 自检
Write-Host "`n== 自检 ==" -ForegroundColor Cyan
& python (Join-Path $root "scripts\rebuild.py") --window 2 --no-notify --no-model

Write-Host "`n安装完成。提示：" -ForegroundColor Green
Write-Host "  - 模型 key 通过环境变量 $ApiKeyEnv 提供，不写入任何文件"
Write-Host "  - 卸载：.\uninstall.ps1"
exit 0
