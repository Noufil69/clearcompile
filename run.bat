@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run setup.bat first.
  pause
  exit /b 1
)
echo Starting ClearCompile at http://127.0.0.1:8000  (close this window to stop)
start "" http://127.0.0.1:8000
.venv\Scripts\python.exe -m uvicorn server.app:app --port 8000
pause
