@echo off
rem First run creates .venv and installs dependencies, later runs just start the app.
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv || python -m venv .venv || goto fail
)
.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt || goto fail
.venv\Scripts\python run.py %*
if errorlevel 1 goto fail
exit /b
:fail
echo.
echo Start failed, see the message above.
pause
