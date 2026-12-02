@echo off
title Push Presentation Assistant to GitHub
cd /d "%~dp0"

echo =======================================================
echo   Syncing and pushing Presentation Assistant to GitHub
echo   Repository: emmabernal7/presentation-assistant
echo =======================================================
echo.

if exist "%USERPROFILE%\.gemini\config\skills\presentation-assistant\SKILL.md" (
    echo [1/3] Syncing changes from active skill...
    xcopy /E /I /Y /Q "%USERPROFILE%\.gemini\config\skills\presentation-assistant\*" "%~dp0" >nul
)

echo [2/3] Checking local changes...
git add -A
git diff --cached --quiet
if %ERRORLEVEL% NEQ 0 (
    git commit -m "chore: sync presentation-assistant skill updates"
) else (
    echo No new changes pending commit.
)

echo [3/3] Pushing to GitHub (origin/main)...
git push -u origin main

if %ERRORLEVEL% EQU 0 (
    echo.
    echo =======================================================
    echo   SUCCESS: Presentation Assistant pushed to GitHub!
    echo =======================================================
) else (
    echo.
    echo Push failed. Check your GitHub credentials or remote configuration:
    echo   git remote add origin https://github.com/emmabernal7/presentation-assistant.git
)

echo.
pause
