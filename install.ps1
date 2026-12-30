param(
    [string]$Repo = 'xiaolu219/antigravity-cli-launcher',
    [string]$Branch = 'main',
    [switch]$WithRules,
    [switch]$NoLaunch,
    [switch]$SkipContextMenu
)

$ErrorActionPreference = 'Stop'

try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {}

Write-Host ''
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host '  Antigravity CLI 快捷面板 · Windows 一键安装/升级工具' -ForegroundColor Cyan
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host ''

# 1. Check / locate source files (local folder OR download from GitHub)
$tempExtract = $null
$sourceDir = ''
if ($PSScriptRoot -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'server.py'))) {
    $sourceDir = $PSScriptRoot
}

if (-not $sourceDir) {
    if (-not $Repo) {
        $Repo = $env:AGY_LAUNCHER_REPO
    }
    if (-not $Repo -or $Repo -like '*<OWNER>*') {
        Write-Host '[提示] 未检测到本地源码目录，也未指定 GitHub 仓库。' -ForegroundColor Yellow
        Write-Host '请下载并解压本工具压缩包后双击 一键安装_Windows.bat，或指定参数运行：' -ForegroundColor Yellow
        Write-Host '  .\install.ps1 -Repo "你的GitHub用户名/仓库名"' -ForegroundColor Gray
        exit 1
    }
    $zipUrl = "https://codeload.github.com/$Repo/zip/refs/heads/$Branch"
    Write-Host "[1/5] 正在从 GitHub 下载安装包: $Repo ($Branch) ..." -ForegroundColor Cyan
    $tempBase = Join-Path $env:TEMP ("agy-launcher-dl-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
    $zipPath = "$tempBase.zip"
    $tempExtract = $tempBase
    New-Item -ItemType Directory -Path $tempExtract -Force | Out-Null
    Invoke-WebRequest -Uri $zipUrl -OutFile $zipPath -UseBasicParsing
    Expand-Archive -Path $zipPath -DestinationPath $tempExtract -Force
    Remove-Item -LiteralPath $zipPath -Force -ErrorAction SilentlyContinue
    $firstSub = Get-ChildItem -LiteralPath $tempExtract -Directory | Select-Object -First 1
    if ($firstSub -and (Test-Path -LiteralPath (Join-Path $firstSub.FullName 'server.py'))) {
        $sourceDir = $firstSub.FullName
    } else {
        throw '下载的压缩包结构不正确，未找到 server.py。'
    }
}

try {
    # 2. Check Python 3
    Write-Host '[2/5] 检测 Python 3 运行环境 ...' -ForegroundColor Cyan
    $pyExe = $null
    $pywExe = $null

    foreach ($cand in @('pythonw.exe', 'python.exe')) {
        $cmd = Get-Command $cand -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -notlike '*WindowsApps*') {
            if ($cand -eq 'pythonw.exe' -and -not $pywExe) { $pywExe = $cmd.Source }
            if ($cand -eq 'python.exe' -and -not $pyExe) { $pyExe = $cmd.Source }
        }
    }

    if (-not $pyExe -and (Get-Command 'py.exe' -ErrorAction SilentlyContinue)) {
        $pyCheck = & py -3 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $pyCheck) {
            $pyExe = $pyCheck.Trim()
        }
    }

    if ($pyExe -and -not $pywExe) {
        $candPyw = Join-Path (Split-Path -Parent $pyExe) 'pythonw.exe'
        if (Test-Path -LiteralPath $candPyw) { $pywExe = $candPyw } else { $pywExe = $pyExe }
    }

    if (-not $pyExe) {
        Write-Host '  未检测到可用的 Python 3。' -ForegroundColor Yellow
        if (Get-Command 'winget' -ErrorAction SilentlyContinue) {
            $ans = Read-Host '  是否自动通过 winget 安装 Python 3.11？(Y/n)'
            if (-not $ans -or $ans -match '^[Yy]') {
                winget install -e --id Python.Python.3.11 --accept-package-agreements --accept-source-agreements
                $pyCmd = Get-Command 'python.exe' -ErrorAction SilentlyContinue
                if ($pyCmd -and $pyCmd.Source -notlike '*WindowsApps*') {
                    $pyExe = $pyCmd.Source
                } else {
                    $guess = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs\Python') -Filter 'python.exe' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
                    if ($guess) { $pyExe = $guess.FullName }
                }
                if ($pyExe) {
                    $candPyw = Join-Path (Split-Path -Parent $pyExe) 'pythonw.exe'
                    if (Test-Path -LiteralPath $candPyw) { $pywExe = $candPyw } else { $pywExe = $pyExe }
                }
            }
        }
    }

    if (-not $pyExe) {
        Write-Host '  [中止] 请先安装 Python 3（https://www.python.org/downloads/，勾选 Add Python to PATH），然后重新运行安装。' -ForegroundColor Red
        exit 1
    }
    Write-Host "  已找到 Python: $pyExe" -ForegroundColor Green

    # 3. Check / install agy CLI
    Write-Host '[3/5] 检测 Antigravity CLI (agy) ...' -ForegroundColor Cyan
    $agyBinDir = Join-Path $env:LOCALAPPDATA 'agy\bin'
    $agyExe = Join-Path $agyBinDir 'agy.exe'
    $agyCmd = Get-Command 'agy' -ErrorAction SilentlyContinue
    if ($agyCmd) {
        $agyExe = $agyCmd.Source
        Write-Host "  已安装 agy: $agyExe" -ForegroundColor Green
    } elseif (Test-Path -LiteralPath $agyExe) {
        Write-Host "  已安装 agy: $agyExe" -ForegroundColor Green
    } else {
        Write-Host '  未检测到 agy CLI，正在调用官方安装脚本安装 ...' -ForegroundColor Yellow
        try {
            Invoke-RestMethod 'https://antigravity.google/cli/install.ps1' | Invoke-Expression
            if (Test-Path -LiteralPath (Join-Path $agyBinDir 'agy.exe')) {
                $agyExe = Join-Path $agyBinDir 'agy.exe'
                Write-Host '  agy CLI 安装成功！' -ForegroundColor Green
            }
        } catch {
            Write-Host "  [提示] 自动安装 agy CLI 失败（可能受网络/代理影响）：$($_.Exception.Message)" -ForegroundColor Yellow
            Write-Host '  面板仍会继续安装；稍后你可在 PowerShell 手动运行：irm https://antigravity.google/cli/install.ps1 | iex' -ForegroundColor Gray
        }
    }

    # 4. Copy files to install dir (preserve existing presets.json on upgrade)
    $installDir = Join-Path $env:LOCALAPPDATA 'antigravity-cli-launcher'
    Write-Host "[4/5] 正在安装到: $installDir ..." -ForegroundColor Cyan

    # Stop running panel server politely if active
    try {
        Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:18440/api/shutdown' -ContentType 'application/json' -Body '{}' -TimeoutSec 2 | Out-Null
        Start-Sleep -Milliseconds 700
    } catch {}

    New-Item -ItemType Directory -Path $installDir -Force | Out-Null
    $uiDest = Join-Path $installDir 'ui'
    $scriptsDest = Join-Path $installDir 'scripts'
    $templatesDest = Join-Path $installDir 'templates'
    New-Item -ItemType Directory -Path $uiDest -Force | Out-Null
    New-Item -ItemType Directory -Path $scriptsDest -Force | Out-Null
    New-Item -ItemType Directory -Path $templatesDest -Force | Out-Null

    foreach ($f in @('server.py', 'launch.py', 'launch.pyw', 'presets.default.json', 'uninstall.ps1', 'README.md', 'LICENSE')) {
        $src = Join-Path $sourceDir $f
        if (Test-Path -LiteralPath $src) {
            Copy-Item -LiteralPath $src -Destination (Join-Path $installDir $f) -Force
        }
    }
    Copy-Item -LiteralPath (Join-Path $sourceDir 'ui\index.html') -Destination (Join-Path $uiDest 'index.html') -Force
    foreach ($sf in @('run_agy_session.ps1', 'open_agy_here.ps1')) {
        $src = Join-Path (Join-Path $sourceDir 'scripts') $sf
        if (Test-Path -LiteralPath $src) {
            Copy-Item -LiteralPath $src -Destination (Join-Path $scriptsDest $sf) -Force
        }
    }
    $tplRule = Join-Path (Join-Path $sourceDir 'templates') 'GEMINI.md'
    if (Test-Path -LiteralPath $tplRule) {
        Copy-Item -LiteralPath $tplRule -Destination (Join-Path $templatesDest 'GEMINI.md') -Force
    }

    $userPresets = Join-Path $installDir 'presets.json'
    if (-not (Test-Path -LiteralPath $userPresets)) {
        Copy-Item -LiteralPath (Join-Path $installDir 'presets.default.json') -Destination $userPresets -Force
    } else {
        Write-Host '  检测到已有 presets.json，已为你完整保留自定义按钮与偏好。' -ForegroundColor Green
    }

    # Resolve best icon
    $iconExe = Join-Path $env:LOCALAPPDATA 'Programs\antigravity\Antigravity.exe'
    if (-not (Test-Path -LiteralPath $iconExe)) {
        if (Test-Path -LiteralPath $agyExe) {
            $iconExe = $agyExe
        } else {
            $iconExe = $pywExe
        }
    }
    $iconVal = "$iconExe,0"

    # Create Desktop shortcut
    $desktop = [Environment]::GetFolderPath('Desktop')
    $lnkPath = Join-Path $desktop 'Antigravity CLI 快捷面板.lnk'
    $launchPyw = Join-Path $installDir 'launch.pyw'
    $wsh = New-Object -ComObject WScript.Shell
    $sc = $wsh.CreateShortcut($lnkPath)
    $sc.TargetPath = $pywExe
    $sc.Arguments = "`"$launchPyw`""
    $sc.WorkingDirectory = $installDir
    $sc.IconLocation = $iconVal
    $sc.Description = 'Antigravity CLI 图形化快捷启动面板'
    $sc.Save()
    Write-Host "  已创建桌面快捷方式: $lnkPath" -ForegroundColor Green

    # Register Explorer context menu (HKCU, no admin required)
    if (-not $SkipContextMenu) {
        $pwshCmd = Get-Command 'pwsh.exe' -ErrorAction SilentlyContinue
        if ($pwshCmd) {
            $shellExe = $pwshCmd.Source
        } else {
            $shellExe = (Get-Command 'powershell.exe').Source
        }
        $openHereScript = Join-Path $scriptsDest 'open_agy_here.ps1'

        $entries = @(
            @{ Key = 'HKCU:\Software\Classes\Directory\shell\OpenWithAntigravityCLI'; Arg = '%1' },
            @{ Key = 'HKCU:\Software\Classes\Directory\Background\shell\OpenWithAntigravityCLI'; Arg = '%V' }
        )
        foreach ($entry in $entries) {
            $k = $entry.Key
            $cmdKey = "$k\command"
            New-Item -Path $k -Force | Out-Null
            Set-ItemProperty -Path $k -Name '(Default)' -Value '在此处用 Antigravity CLI 打开'
            Set-ItemProperty -Path $k -Name 'Icon' -Value $iconVal
            New-Item -Path $cmdKey -Force | Out-Null
            $cmdStr = "`"$shellExe`" -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$openHereScript`" -Path `"$($entry.Arg)`""
            Set-ItemProperty -Path $cmdKey -Name '(Default)' -Value $cmdStr
        }
        Write-Host '  已添加资源管理器右键菜单：「在此处用 Antigravity CLI 打开」' -ForegroundColor Green
    }

    # 5. Optional global rules template & Orchestrator default
    Write-Host '[5/5] 检查可选增强配置 ...' -ForegroundColor Cyan
    $applyRules = $WithRules.IsPresent
    if (-not $applyRules -and [Environment]::UserInteractive -and -not $env:CI) {
        $rAns = Read-Host '  是否同时写入「简体中文 + 边做边汇报」全局规则并对齐 CLI 默认模型为 Orchestrator？(y/N)'
        if ($rAns -match '^[Yy]') { $applyRules = $true }
    }

    if ($applyRules) {
        $geminiDir = Join-Path $env:USERPROFILE '.gemini'
        New-Item -ItemType Directory -Path $geminiDir -Force | Out-Null
        $ruleDest = Join-Path $geminiDir 'GEMINI.md'
        $tplContent = Get-Content -Raw -Encoding utf8 (Join-Path $templatesDest 'GEMINI.md')
        if (Test-Path -LiteralPath $ruleDest) {
            $existing = Get-Content -Raw -Encoding utf8 $ruleDest
            if ($existing -notlike '*工作汇报规范*') {
                Copy-Item -LiteralPath $ruleDest -Destination "$ruleDest.bak" -Force
                $merged = $existing.TrimEnd() + "`n`n# 工作汇报规范`n`n- 动手前，用一句话说明接下来要做什么。`n- 执行过程中，有新发现、需要换方向或遇到卡点时，及时同步一句当前判断和下一步。`n"
                [System.IO.File]::WriteAllText($ruleDest, $merged, (New-Object System.Text.UTF8Encoding($false)))
                Write-Host "  已追加「工作汇报规范」到 $ruleDest（原文件已备份 .bak）" -ForegroundColor Green
            } else {
                Write-Host '  全局规则已包含「工作汇报规范」，跳过重复写入。' -ForegroundColor Gray
            }
        } else {
            [System.IO.File]::WriteAllText($ruleDest, $tplContent, (New-Object System.Text.UTF8Encoding($false)))
            Write-Host "  已写入全局规则: $ruleDest" -ForegroundColor Green
        }

        $cliDir = Join-Path $geminiDir 'antigravity-cli'
        New-Item -ItemType Directory -Path $cliDir -Force | Out-Null
        $cliSettings = Join-Path $cliDir 'settings.json'
        $cfg = @{}
        if (Test-Path -LiteralPath $cliSettings) {
            Copy-Item -LiteralPath $cliSettings -Destination "$cliSettings.bak" -Force
            try {
                $parsed = Get-Content -Raw -Encoding utf8 $cliSettings | ConvertFrom-Json
                foreach ($p in $parsed.PSObject.Properties) { $cfg[$p.Name] = $p.Value }
            } catch {}
        }
        $cfg['model'] = 'Orchestrator (Neon)'
        $cfg['orchestrator'] = @{ planner = 'Gemini Neon (High)'; executor = 'Gemini Helium (High)' }
        $cfg['usageIndicators'] = @('context', 'quota', 'reset')
        $cfg['notifications'] = $true
        $jsonText = $cfg | ConvertTo-Json -Depth 6
        [System.IO.File]::WriteAllText($cliSettings, $jsonText, (New-Object System.Text.UTF8Encoding($false)))
        Write-Host "  已更新 CLI 默认配置为 Orchestrator (Neon): $cliSettings" -ForegroundColor Green
    }

    Write-Host ''
    Write-Host '✅ 安装完成！以后双击桌面「Antigravity CLI 快捷面板」即可使用。' -ForegroundColor Green
    Write-Host '   (Win11 右键菜单如未直接显示，请点「显示更多选项」或按 Shift+F10)' -ForegroundColor Gray
    Write-Host ''

    if (-not $NoLaunch) {
        Start-Process -FilePath $pywExe -ArgumentList @("`"$launchPyw`"") -WorkingDirectory $installDir
    }
} finally {
    if ($tempExtract -and (Test-Path -LiteralPath $tempExtract)) {
        Remove-Item -LiteralPath $tempExtract -Recurse -Force -ErrorAction SilentlyContinue
    }
}
