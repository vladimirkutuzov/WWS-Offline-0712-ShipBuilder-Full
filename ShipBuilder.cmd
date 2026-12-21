@echo off
title WWS 0.7.12 ShipBuilder
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
if not exist "tools\python2-2.7.18\tools\python.exe" (
    echo [ERROR] Bundled Python 2.7.18 not found in tools\python2-2.7.18\tools\python.exe
    pause
    exit /b 1
)
"tools\python2-2.7.18\tools\python.exe" -B "tools\ship_builder\app.py" %*
if errorlevel 1 (
    echo.
    echo ShipBuilder exited with an error.
    pause
)
