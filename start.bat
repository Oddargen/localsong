@echo off
setlocal EnableExtensions
title LocalSong
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [x] LocalSong is not installed yet. Run install.bat first.
    pause
    exit /b 1
)

if not exist "frontend\dist\index.html" (
    echo [!] The interface has not been built. Building it now...
    pushd frontend
    call npm run build
    popd
)

echo Starting LocalSong on http://127.0.0.1:8420
echo Close this window or press Ctrl+C to stop.
echo.

".venv\Scripts\python.exe" backend\run.py %*

if errorlevel 1 pause
