@echo off
cd /d "%~dp0"
echo === ClearCompile setup ===
if not exist .venv\Scripts\python.exe python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
echo.
echo === Running tests ===
.venv\Scripts\python.exe -m pytest -q
echo.
echo Setup finished. Double-click run.bat to start the app.
pause
