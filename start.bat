@echo off
chcp 65001 >nul
cd /d "%~dp0"
title GitHub collector
py -3 -c "import sys" >nul 2>nul && (
  py -3 start.py
  goto end
)
python -c "import sys" >nul 2>nul && (
  python start.py
  goto end
)
echo Python is not installed. Opening the download page...
echo During setup tick "Add python.exe to PATH", then run start.bat again.
start "" https://www.python.org/downloads/
:end
pause
