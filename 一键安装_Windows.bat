@echo off
chcp 65001 >nul
title Antigravity CLI 快捷面板 - 一键安装
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
echo.
pause
