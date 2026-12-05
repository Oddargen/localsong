@echo off
setlocal EnableExtensions
title LocalSong installer
cd /d "%~dp0"

echo ============================================================
echo   LocalSong - offline AI music studio
echo   installer for Windows 10 / 11
echo ============================================================
echo.

REM ---------------------------------------------------------------- Python
set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
    where python >nul 2>nul
    if not errorlevel 1 set "PY=python"
)
if not defined PY (
    echo [x] Python 3.10 or newer was not found.
    echo     Install it from https://www.python.org/downloads/windows/
    echo     Tick "Add python.exe to PATH" during setup, then run install.bat again.
    goto :fail
)

%PY% -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)"
if errorlevel 1 (
    echo [x] Python 3.10 or newer is required. Found:
    %PY% --version
    goto :fail
)
echo [ok] Python 3.10+
%PY% --version

REM ----------------------------------------------------------- Disk space
for /f %%G in ('%PY% -c "import shutil;print(shutil.disk_usage('.').free//(1024**3))"') do set "FREE_GB=%%G"
echo [ok] Free disk space: %FREE_GB% GB
if %FREE_GB% LSS 8 (
    echo [x] At least 8 GB free is required for the runtime and one model.
    echo     Models themselves can be 2-30 GB each.
    goto :fail
)

REM --------------------------------------------------------------- FFmpeg
set "FFMPEG_OK=0"
where ffmpeg >nul 2>nul
if not errorlevel 1 set "FFMPEG_OK=1"
if exist "tools\ffmpeg\bin\ffmpeg.exe" set "FFMPEG_OK=1"
if "%FFMPEG_OK%"=="1" (
    echo [ok] FFmpeg found
) else (
    echo [!] FFmpeg was not found on PATH.
    echo     WAV generation, playback and waveforms work without it.
    echo     MP3/FLAC export, trimming and normalisation need FFmpeg:
    echo       winget install Gyan.FFmpeg
    echo     or download https://www.gyan.dev/ffmpeg/builds/ and unpack it to
    echo       tools\ffmpeg\  so that tools\ffmpeg\bin\ffmpeg.exe exists.
    echo.
)

REM --------------------------------------------------------- Python venv
if not exist ".venv\Scripts\python.exe" (
    echo [..] Creating virtual environment in .venv
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [x] Could not create the virtual environment.
        goto :fail
    )
) else (
    echo [ok] Virtual environment already exists
)

echo [..] Upgrading pip
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
if errorlevel 1 (
    echo [!] pip upgrade failed - continuing with the installed version.
)

echo [..] Installing backend dependencies ^(this can take a few minutes^)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [x] Dependency installation failed. Scroll up for the first error.
    goto :fail
)
echo [ok] Backend dependencies installed

REM ------------------------------------------------------------ Frontend
where npm >nul 2>nul
if errorlevel 1 (
    echo [x] Node.js / npm was not found.
    echo     Install Node.js 20+ from https://nodejs.org/ and run install.bat again.
    goto :fail
)
echo [..] Installing interface dependencies
pushd frontend
call npm install --no-audit --no-fund
if errorlevel 1 (
    popd
    echo [x] npm install failed.
    goto :fail
)
echo [..] Building the interface
call npm run build
if errorlevel 1 (
    popd
    echo [x] Interface build failed.
    goto :fail
)
popd
echo [ok] Interface built into frontend\dist

REM ------------------------------------------------------------- Config
if not exist ".env" (
    copy /y ".env.example" ".env" >nul
    for /f %%S in ('".venv\Scripts\python.exe" -c "import secrets;print(secrets.token_hex(32))"') do (
        ".venv\Scripts\python.exe" -c "import pathlib;p=pathlib.Path('.env');t=p.read_text(encoding='utf-8');p.write_text(t.replace('LOCALSONG_SECRET=', 'LOCALSONG_SECRET=%%S'), encoding='utf-8')"
    )
    echo [ok] Created .env with a local session secret
) else (
    echo [ok] .env already exists - left untouched
)

REM --------------------------------------------------------------- Setup
echo [..] Creating storage folders and database
".venv\Scripts\python.exe" backend\manage.py init
if errorlevel 1 goto :fail

echo.
echo [..] Checking AI backends
".venv\Scripts\python.exe" tools\install_backend.py --check
echo.

echo ------------------------------------------------------------
echo  Optional: install an AI runtime now?
echo   MusicGen (instrumental) needs PyTorch + Transformers (~2 GB).
echo   ACE-Step / HeartMuLa / YuE2 are installed from their official
echo   repositories, and their checkpoints are separate (~10-30 GB).
echo ------------------------------------------------------------
set "AI=N"
set /p AI=Install PyTorch + Transformers now? [y/N]:
if /i "%AI%"=="y" (
    ".venv\Scripts\python.exe" tools\install_backend.py --backend musicgen --yes
)

echo.
echo [..] Verifying the installation
".venv\Scripts\python.exe" backend\manage.py verify
echo.

echo ============================================================
echo   Installation finished
echo ============================================================
echo.
echo   Start LocalSong:      start.bat
echo   Stop LocalSong:       stop.bat
echo   Update code/deps:     update.bat
echo.
echo   First steps in the app:
echo     1. Open Models.
echo     2. Install a model runtime  ^(python tools\install_backend.py --backend acestep^)
echo     3. Download a checkpoint - LocalSong shows size, licence and
echo        hardware requirements before transferring anything.
echo     4. Go to Create and generate.
echo.
echo   No model weights were downloaded by this installer.
echo.
pause
exit /b 0

:fail
echo.
echo Installation stopped. Fix the problem above and run install.bat again.
pause
exit /b 1
