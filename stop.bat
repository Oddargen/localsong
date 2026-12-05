@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "PIDFILE=data\localsong.pid"

if not exist "%PIDFILE%" (
    echo LocalSong does not appear to be running ^(no PID file^).
    echo If the window is still open, close it or press Ctrl+C there.
    pause
    exit /b 0
)

set /p PID=<"%PIDFILE%"
if "%PID%"=="" (
    echo The PID file is empty. Delete %PIDFILE% and stop the window manually.
    pause
    exit /b 1
)

echo Stopping LocalSong ^(PID %PID%^)...
taskkill /PID %PID% /T /F >nul 2>nul
if errorlevel 1 (
    echo Process %PID% was not running. Cleaning up.
) else (
    echo [ok] LocalSong stopped
)
del "%PIDFILE%" >nul 2>nul
timeout /t 1 >nul
exit /b 0
