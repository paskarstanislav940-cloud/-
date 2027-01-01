@echo off
chcp 65001 >nul
cd /d "%~dp0"
title YouTube scraper

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY (
    python --version >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo Python is not installed. Opening the download page...
    echo IMPORTANT: tick "Add python.exe to PATH" in the installer, then run start.bat again.
    start "" https://www.python.org/downloads/
    pause
    exit /b 1
)

%PY% -c "import requests" >nul 2>&1
if errorlevel 1 (
    echo First run: installing the "requests" library...
    %PY% -m pip install --user --disable-pip-version-check -r requirements.txt
    if errorlevel 1 (
        echo Installation failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
)

%PY% youtube_scraper.py --ua
echo.
pause
