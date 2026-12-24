#!/usr/bin/env bash
# ITACHI desktop launcher — starts backend, opens standalone app window
# (Brave/Chromium --app mode: no URL bar, no tabs), stops backend on close.
set -u
APP_HOME="${ITACHI_HOME:-$HOME/.local/share/itachi}"
APP_DIR="$APP_HOME/app"
PORT="${VENOM_PORT:-8765}"
URL="http://127.0.0.1:$PORT"
PID_FILE="$APP_HOME/backend.pid"
LOG_FILE="$APP_HOME/itachi.log"
mkdir -p "$APP_HOME"
if [ "${1:-}" = "--quit" ]; then
  [ -f "$PID_FILE" ] && kill "$(cat "$PID_FILE")" 2>/dev/null; rm -f "$PID_FILE"
  pkill -f "itachi-companion" 2>/dev/null; echo "ITACHI band ho gaya."; exit 0
fi
if [ "${1:-}" = "--status" ]; then
  curl -fs -m 2 "http://127.0.0.1:${VENOM_PORT:-8765}/api/health" && echo " <- backend online" || echo "backend offline"
  pgrep -af itachi-companion || echo "companion offline"; exit 0
fi
cd "$APP_DIR" || { echo "ITACHI app files missing at $APP_DIR — run install.sh again."; exit 1; }

notify() { command -v notify-send >/dev/null && notify-send -i itachi "ITACHI" "$1" || echo "ITACHI: $1"; }
health() { curl -fs -m 2 "$URL/api/health" >/dev/null 2>&1 || curl -fs -m 2 "$URL/" >/dev/null 2>&1; }

# First-run setup: venv + requirements (one time, needs internet).
# Marker file sirf successful install ke baad banta hai — aadha/failed
# install agli baar khud dobara try hoga (0.4.3 physical-test bugfix).
SETUP_MARKER=".venv/.itachi-setup-ok"
if [ ! -f "$SETUP_MARKER" ]; then
  notify "First-time setup chal raha hai (1-2 minute, internet chahiye)..."
  if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv >>"$LOG_FILE" 2>&1 || { notify "Python venv fail — python3 install karo, phir ITACHI dobara kholo"; exit 1; }
  fi
  ok=0
  for attempt in 1 2 3; do
    echo "pip install attempt $attempt/3 $(date)" >>"$LOG_FILE"
    if .venv/bin/pip install -q --retries 5 --timeout 30 -r requirements.txt >>"$LOG_FILE" 2>&1; then
      ok=1; break
    fi
    sleep $((attempt * 5))
  done
  if [ "$ok" != "1" ]; then
    notify "Requirements install fail (internet check karo) — ITACHI dobara kholne par phir try hoga. Log: $LOG_FILE"
    echo "ERROR: requirements install 3 attempts ke baad fail. Internet check karke ITACHI dobara kholo — setup khud resume hoga." >>"$LOG_FILE"
    exit 1
  fi
  .venv/bin/playwright install chromium >>"$LOG_FILE" 2>&1 || \
    echo "WARN: Chromium install fail — browser agent setup error dega, baaki ITACHI chalega." >>"$LOG_FILE"
  touch "$SETUP_MARKER"
fi

STARTED=0
if ! health; then
  VENOM_PORT="$PORT" nohup .venv/bin/python -m app.main >>"$LOG_FILE" 2>&1 &
  echo $! > "$PID_FILE"; STARTED=1
  for i in $(seq 1 60); do health && break; sleep 0.5; done
  health || { notify "Backend start nahi hua — log: $LOG_FILE"; exit 1; }
fi

# Optional tray companion (only if user enabled it once)
if [ ! -f "$APP_HOME/companion-disabled" ] && [ -x "$APP_HOME/itachi-companion" ]; then
  pgrep -f "itachi-companion" >/dev/null || nohup "$APP_HOME/itachi-companion" >>"$LOG_FILE" 2>&1 &
fi

# Standalone app window — dedicated profile so process waits until close
BROWSER=""
for b in brave brave-browser chromium chromium-browser google-chrome google-chrome-stable; do
  command -v "$b" >/dev/null && { BROWSER="$b"; break; }
done
if [ "${ITACHI_DRY_RUN:-0}" = "1" ]; then
  echo "DRY_RUN browser=${BROWSER:-xdg-open} url=$URL app_mode=$([ -n "$BROWSER" ] && echo yes || echo fallback)"
  exit 0
fi
if [ -n "$BROWSER" ]; then
  "$BROWSER" --app="$URL" --class=ITACHI --user-data-dir="$APP_HOME/browser-profile" \
    --no-first-run --disable-extensions >/dev/null 2>&1
else
  xdg-open "$URL" >/dev/null 2>&1
  notify "Brave/Chromium nahi mila, browser me khola. App window ke liye Brave install karo."
  exit 0
fi

# Window closed -> close-to-tray default: backend+companion chalte rehte hain,
# icon click se turant wapas khulta hai. Pura band: itachi --quit
# (purana behaviour chahiye to ITACHI_STOP_ON_CLOSE=1)
if [ "$STARTED" = "1" ] && [ "${ITACHI_STOP_ON_CLOSE:-0}" = "1" ]; then
  [ -f "$PID_FILE" ] && kill "$(cat "$PID_FILE")" 2>/dev/null
  rm -f "$PID_FILE"
fi
