@echo off
REM ITACHI Windows launcher — backend start + standalone app window (Edge/Chrome --app)
cd /d %~dp0
if not exist .venv\Scripts\python.exe (
  echo ITACHI first-time setup...
  python -m venv .venv
)
REM Marker only after successful install - failed setup retries
if not exist .venv\.itachi-setup-ok (
  echo Installing requirements, internet required...
  .venv\Scripts\pip install -q --retries 5 --timeout 30 -r requirements.txt
  if not exist .venv\Lib\site-packages\fastapi .venv\Scripts\pip install -q --retries 5 --timeout 30 -r requirements.txt
  if not exist .venv\Lib\site-packages\fastapi .venv\Scripts\pip install -q --retries 5 --timeout 30 -r requirements.txt
  if not exist .venv\Lib\site-packages\fastapi (
    echo ERROR: requirements install failed. Check internet and reopen ITACHI.
    pause
    exit /b 1
  )
  .venv\Scripts\playwright install chromium
  type nul > .venv\.itachi-setup-ok
)
start "ITACHI Backend" /min .venv\Scripts\python -m app.main
timeout /t 3 /nobreak >nul
set BROWSER=
for %%B in (msedge chrome brave) do (
  where %%B >nul 2>nul && set BROWSER=%%B
)
if defined BROWSER (
  start "" %BROWSER% --app=http://127.0.0.1:8765 --user-data-dir="%LOCALAPPDATA%\ITACHI\browser-profile" --no-first-run
) else (
  start http://127.0.0.1:8765
)
