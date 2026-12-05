@echo off
setlocal EnableExtensions
title LocalSong updater
cd /d "%~dp0"

echo ============================================================
echo   LocalSong updater
echo   Updates code and dependencies. Your songs, lyrics, playlists
echo   and downloaded models are NOT touched.
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [x] LocalSong is not installed. Run install.bat first.
    pause
    exit /b 1
)

if exist ".git" (
    echo [..] Pulling the latest source
    where git >nul 2>nul && git pull --ff-only
    echo.
)

echo [..] Updating backend dependencies
".venv\Scripts\python.exe" -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
    echo [x] Dependency update failed.
    pause
    exit /b 1
)

echo [..] Updating interface dependencies
pushd frontend
call npm install --no-audit --no-fund
if errorlevel 1 (
    popd
    echo [x] npm install failed.
    pause
    exit /b 1
)
echo [..] Rebuilding the interface
call npm run build
if errorlevel 1 (
    popd
    echo [x] Build failed.
    pause
    exit /b 1
)
popd

echo [..] Applying database migrations ^(additive only^)
".venv\Scripts\python.exe" backend\manage.py init
echo.

echo [..] Verifying
".venv\Scripts\python.exe" backend\manage.py verify
echo.
echo Update complete. Start with start.bat.
pause
