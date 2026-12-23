@echo off
rem Double-click to start. The first run installs everything that is missing.
setlocal
cd /d "%~dp0"
title Narezka 9:16

if exist bin\ffmpeg.exe goto have_ffmpeg
where ffmpeg >nul 2>nul && goto have_ffmpeg
echo Installing FFmpeg, one time only...
winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
call :refresh_path
where ffmpeg >nul 2>nul || goto no_ffmpeg
:have_ffmpeg

if exist .venv\Scripts\python.exe goto have_venv
call :find_python
if defined PY goto make_venv
echo Installing Python, one time only...
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
call :refresh_path
call :find_python
if not defined PY goto no_python
:make_venv
%PY% -m venv .venv || goto fail
:have_venv

fc /b requirements.txt .venv\installed.txt >nul 2>nul && goto start
echo Installing packages, one time only...
.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.txt || goto fail
copy /y requirements.txt .venv\installed.txt >nul
if exist .venv\shortcut.txt goto start
echo done> .venv\shortcut.txt
set "APP_DIR=%CD%"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Narezka 9x16.lnk');$s.TargetPath=$env:APP_DIR+'\run.bat';$s.WorkingDirectory=$env:APP_DIR;$s.WindowStyle=7;$s.Save()"

:start
.venv\Scripts\python.exe run.py %*
if errorlevel 1 goto fail
exit /b 0

:find_python
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "PY=py -3"
if defined PY exit /b 0
python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "PY=python"
exit /b 0

:refresh_path
for /f "usebackq delims=" %%p in (`powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')"`) do set "PATH=%%p;%PATH%"
exit /b 0

:no_ffmpeg
echo FFmpeg was not found. Put ffmpeg.exe and ffprobe.exe into the bin folder and run again.
goto fail
:no_python
echo Python 3.10+ was not found. Install it from python.org and run again.
:fail
echo.
echo Start failed, see the message above.
pause
exit /b 1
