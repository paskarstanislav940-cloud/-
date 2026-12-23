@echo off
setlocal
cd /d "%~dp0"
title Vacancy parser
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython

if not exist ".venv\Scripts\python.exe" (
    echo First run: preparing, this takes a few minutes...
    %PY% -m venv .venv || goto failed
)
fc /b requirements.txt ".venv\installed.txt" >nul 2>&1
if errorlevel 1 (
    echo Installing libraries...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto failed
    copy /y requirements.txt ".venv\installed.txt" >nul
)
if not exist ".env" copy ".env.example" ".env" >nul

".venv\Scripts\python.exe" vacancy_parser.py --open || goto failed
echo.
echo Done. You can close this window.
timeout /t 15
exit /b 0

:nopython
echo Python 3.10 or newer is not installed.
echo The download page will open now. Install Python, tick "Add Python to PATH",
echo then double-click START.bat again.
pause
start "" "https://www.python.org/downloads/"
exit /b 1

:failed
echo.
echo Something went wrong. Read the message above, details are in logs\parser.log
pause
exit /b 1
