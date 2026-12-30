param(
    [Parameter(Mandatory = $true)]
    [string]$WorkDir,
    [string]$Model = '',
    [string]$Mode = '',
    [switch]$Hub,
    [int]$HubPort = 4400,
    [string]$AddDirs = ''
)

$ErrorActionPreference = 'Stop'

function Normalize-DirPath([string]$raw) {
    if ($null -eq $raw) { return '' }
    $d = $raw.Trim().Trim('"')
    if (-not $d) { return '' }
    if ($d -match '^[A-Za-z]:\\?$') {
        return $d.Substring(0, 2) + '\'
    }
    return $d.TrimEnd('\')
}

$targetDir = Normalize-DirPath $WorkDir
if (-not $targetDir -or -not (Test-Path -LiteralPath $targetDir -PathType Container)) {
    $targetDir = [Environment]::GetFolderPath('UserProfile')
}

try {
    [Console]::InputEncoding = [System.Text.Encoding]::UTF8
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {}

$defaultAgyBin = Join-Path $env:LOCALAPPDATA 'agy\bin'
if (Test-Path -LiteralPath $defaultAgyBin) {
    if (($env:PATH -split ';') -notcontains $defaultAgyBin) {
        $env:PATH = "$defaultAgyBin;$env:PATH"
    }
}

$agyCmd = Get-Command 'agy' -ErrorAction SilentlyContinue
if ($agyCmd) {
    $agyExe = $agyCmd.Source
} else {
    $agyExe = Join-Path $defaultAgyBin 'agy.exe'
}

if (-not (Test-Path -LiteralPath $agyExe)) {
    Write-Host ''
    Write-Host '[未找到 agy CLI] 请先安装 Antigravity CLI：' -ForegroundColor Red
    Write-Host '  irm https://antigravity.google/cli/install.ps1 | iex' -ForegroundColor Yellow
    Write-Host ''
    exit 1
}

# Parse pipe-delimited additional directories (--add-dir)
$extraDirs = @()
if ($AddDirs) {
    foreach ($part in ($AddDirs -split '\|')) {
        $norm = Normalize-DirPath $part
        if ($norm -and (Test-Path -LiteralPath $norm -PathType Container)) {
            if ($norm.ToLowerInvariant() -ne $targetDir.ToLowerInvariant() -and ($extraDirs -notcontains $norm)) {
                $extraDirs += $norm
            }
        }
    }
}

$extraDirArgs = @()
foreach ($ed in $extraDirs) {
    $extraDirArgs += @('--add-dir', $ed)
}

Set-Location -LiteralPath $targetDir

if ($Hub) {
    Write-Host ''
    Write-Host '正在启动 Antigravity Web 工作台 (--hub)' -ForegroundColor Cyan
    Write-Host "  主工作目录 : $targetDir" -ForegroundColor Gray
    Write-Host "  监听端口   : $HubPort" -ForegroundColor Gray
    if ($extraDirs.Count -gt 0) {
        Write-Host "  附加目录   : $($extraDirs -join ' , ')" -ForegroundColor Gray
    }
    Write-Host "请在下方出现 http://localhost:$HubPort/#t=... 链接后，按住 Ctrl 点击链接在浏览器打开（关闭服务请按 Ctrl+C）。" -ForegroundColor Yellow
    Write-Host ''
    $hubArgs = @('--hub', '--hub-port', "$HubPort") + $extraDirArgs
    & $agyExe @hubArgs
} else {
    $agyArgs = @()
    if ($Model) {
        $agyArgs += @('--model', $Model)
    }
    if ($Mode -in @('auto', 'accept-edits', 'plan')) {
        $agyArgs += @('--mode', $Mode)
    }
    $agyArgs += $extraDirArgs
    & $agyExe @agyArgs
}
