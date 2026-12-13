param([switch]$PurgeData)

$ErrorActionPreference = "Continue"
Write-Host "== work-context-rebuild 卸载 ==" -ForegroundColor Cyan

schtasks /Delete /TN "work-context-rebuild" /F 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Host "已删除计划任务"
} else {
    Write-Host "计划任务不存在或删除失败（可能本来就没装）"
}

if ($PurgeData) {
    $data = Join-Path $PSScriptRoot "data"
    if (Test-Path $data) {
        Remove-Item $data -Recurse -Force
        Write-Host "已删除 data/（含日志与纠错记录）"
    }
} else {
    Write-Host "保留 data/（加 -PurgeData 可一并删除）"
}

$local = Join-Path $PSScriptRoot "config.local.json"
if (Test-Path $local) {
    Remove-Item $local -Force
    Write-Host "已删除 config.local.json"
}
