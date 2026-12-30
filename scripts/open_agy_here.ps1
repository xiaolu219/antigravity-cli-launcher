param(
    [Parameter(Mandatory = $true)]
    [string]$Path
)

$ErrorActionPreference = 'Stop'

# Safely trim trailing quotes or backslashes from Explorer's %V / %1
$targetDir = $Path.Trim().Trim('"')
if ($targetDir -match '^[A-Za-z]:\\?$') {
    $targetDir = $targetDir.Substring(0, 2) + '\'
} else {
    $targetDir = $targetDir.TrimEnd('\')
}

if (-not (Test-Path -LiteralPath $targetDir -PathType Container)) {
    $targetDir = [Environment]::GetFolderPath('UserProfile')
}

$sessionScript = Join-Path $PSScriptRoot 'run_agy_session.ps1'

$pwshCmd = Get-Command 'pwsh.exe' -ErrorAction SilentlyContinue
if ($pwshCmd) {
    $shellExe = $pwshCmd.Source
} else {
    $shellExe = (Get-Command 'powershell.exe' -ErrorAction Stop).Source
}

$wtCmd = Get-Command 'wt.exe' -ErrorAction SilentlyContinue
$folderName = Split-Path -Path $targetDir -Leaf
if (-not $folderName) {
    $folderName = $targetDir
}

if ($wtCmd) {
    Start-Process -FilePath $wtCmd.Source -ArgumentList @(
        '-d', $targetDir,
        '--title', "Antigravity CLI - $folderName",
        $shellExe,
        '-NoExit',
        '-NoLogo',
        '-ExecutionPolicy', 'Bypass',
        '-File', $sessionScript,
        '-WorkDir', $targetDir
    )
} else {
    Start-Process -FilePath $shellExe -WorkingDirectory $targetDir -ArgumentList @(
        '-NoExit',
        '-NoLogo',
        '-ExecutionPolicy', 'Bypass',
        '-File', $sessionScript,
        '-WorkDir', $targetDir
    )
}
