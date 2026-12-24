@echo off
REM V.E.N.O.M. one-command startup (Windows)
cd /d %~dp0
if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv
)
echo Installing requirements...
.venv\Scripts\pip install -q -r requirements.txt
.venv\Scripts\playwright install chromium
echo.
echo   V.E.N.O.M. starting at http://127.0.0.1:8765
echo.
.venv\Scripts\python -m app.main
