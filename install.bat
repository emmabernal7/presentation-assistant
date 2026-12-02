@echo off
title Install Presentation Assistant and Bundled Skills
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
echo.
pause
