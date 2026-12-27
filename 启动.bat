@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
    goto check
)
python -c "import sys;assert sys.version_info >= (3,10);import PySide6.QtWidgets" >nul 2>&1
if not errorlevel 1 (
    set "PY=python"
    goto run
)
echo Creating a local Python environment...
py -3 -m venv .venv
if errorlevel 1 python -m venv .venv
if errorlevel 1 goto fail
set "PY=.venv\Scripts\python.exe"
:check
"%PY%" -c "import sys;assert sys.version_info >= (3,10)" || goto fail
"%PY%" -c "import PySide6.QtWidgets" >nul 2>&1
if errorlevel 1 (
    echo Installing PySide6 Essentials...
    "%PY%" -m pip install -r requirements.txt || goto fail
)
:run
"%PY%" main.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Startup failed. Check Python 3.10+ and see README.md.
pause
exit /b 1
