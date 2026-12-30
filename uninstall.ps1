param(
    [switch]$RemovePresets
)

$ErrorActionPreference = 'Stop'

try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {}

Write-Host ''
Write-Host '正在卸载 Antigravity CLI 快捷面板 ...' -ForegroundColor Cyan

# 1. Stop background service
try {
    Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:18440/api/shutdown' -ContentType 'application/json' -Body '{}' -TimeoutSec 2 | Out-Null
    Start-Sleep -Milliseconds 600
} catch {}

# 2. Remove HKCU context menu entries
$keys = @(
    'HKCU:\Software\Classes\Directory\shell\OpenWithAntigravityCLI',
    'HKCU:\Software\Classes\Directory\Background\shell\OpenWithAntigravityCLI'
)
foreach ($key in $keys) {
    if (Test-Path -LiteralPath $key) {
        Remove-Item -LiteralPath $key -Recurse -Force
        Write-Host "  已移除右键菜单: $key" -ForegroundColor Green
    }
}

# 3. Remove desktop shortcut
$desktop = [Environment]::GetFolderPath('Desktop')
$lnkPath = Join-Path $desktop 'Antigravity CLI 快捷面板.lnk'
if (Test-Path -LiteralPath $lnkPath) {
    Remove-Item -LiteralPath $lnkPath -Force
    Write-Host "  已移除桌面快捷方式: $lnkPath" -ForegroundColor Green
}

# 4. Remove installed files (optionally keep presets.json)
$installDir = Join-Path $env:LOCALAPPDATA 'antigravity-cli-launcher'
if (Test-Path -LiteralPath $installDir) {
    if ($RemovePresets) {
        Remove-Item -LiteralPath $installDir -Recurse -Force
        Write-Host "  已彻底删除目录: $installDir" -ForegroundColor Green
    } else {
        Get-ChildItem -LiteralPath $installDir -Force | Where-Object { $_.Name -ne 'presets.json' } | Remove-Item -Recurse -Force
        Write-Host "  已移除程序文件，保留了你的自定义预设: $(Join-Path $installDir 'presets.json')" -ForegroundColor Green
    }
}

Write-Host ''
Write-Host '✅ 卸载完成（未卸载官方 agy CLI 本体）。' -ForegroundColor Green
Write-Host ''
