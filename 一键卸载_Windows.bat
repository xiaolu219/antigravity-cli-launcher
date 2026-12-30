@echo off
chcp 65001 >nul
title Antigravity CLI 快捷面板 - 一键卸载
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1"
echo.
pause
