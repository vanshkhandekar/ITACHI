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
  pkill -f "browser-profile-mini" 2>/dev/null
  pkill -f "itachi-companion" 2>/dev/null; echo "ITACHI band ho gaya."; exit 0
fi
if [ "${1:-}" = "--status" ]; then
  curl -fs -m 2 "http://127.0.0.1:${VENOM_PORT:-8765}/api/health" && echo " <- backend online" || echo "backend offline"
  pgrep -af itachi-companion || echo "companion offline"; exit 0
fi
cd "$APP_DIR" || { echo "ITACHI app files missing at $APP_DIR — run install.sh again."; exit 1; }
if [ "${ITACHI_DRY_RUN:-0}" = "1" ]; then
  B=""; for b in brave brave-browser chromium chromium-browser google-chrome google-chrome-stable; do
    command -v "$b" >/dev/null && { B="$b"; break; }; done
  echo "DRY_RUN browser=${B:-xdg-open} url=$URL app_mode=$([ -n "$B" ] && echo yes || echo fallback) mini=$([ "${ITACHI_NO_MINI:-0}" = "1" ] && echo off || echo on) mini_url=$URL/mini desktop_icon=$HOME/Desktop/ITACHI.desktop"
  exit 0
fi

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

# Standalone app window — dedicated profile so process waits until close.
# Main window band -> chota floating Sharingan mini popup (/mini); mini eye
# click = main dobara, ✕ = tray me chhupo, ⏻ = pura band. KDE Wayland par
# always-on-top/position browser force nahi kar sakta (window rule se hoga).
BROWSER=""
for b in brave brave-browser chromium chromium-browser google-chrome google-chrome-stable; do
  command -v "$b" >/dev/null && { BROWSER="$b"; break; }
done
DATA_DIR="${VENOM_DATA_DIR:-$APP_DIR/data}"
if [ "${ITACHI_DRY_RUN:-0}" = "1" ]; then
  echo "DRY_RUN browser=${BROWSER:-xdg-open} url=$URL app_mode=$([ -n "$BROWSER" ] && echo yes || echo fallback) mini=$([ "${ITACHI_NO_MINI:-0}" = "1" ] && echo off || echo on) mini_url=$URL/mini desktop_icon=~/Desktop/ITACHI.desktop"
  exit 0
fi
if [ -z "$BROWSER" ]; then
  xdg-open "$URL" >/dev/null 2>&1
  notify "Brave/Chromium nahi mila, browser me khola. App window ke liye Brave install karo."
  exit 0
fi
while true; do
  "$BROWSER" --app="$URL" --class=ITACHI --user-data-dir="$APP_HOME/browser-profile" \
    --no-first-run --disable-extensions >/dev/null 2>&1
  # Window closed -> close-to-tray: backend+companion chalte rehte hain.
  if [ "${ITACHI_STOP_ON_CLOSE:-0}" = "1" ]; then
    [ "$STARTED" = "1" ] && [ -f "$PID_FILE" ] && kill "$(cat "$PID_FILE")" 2>/dev/null
    rm -f "$PID_FILE"; break
  fi
  [ "${ITACHI_NO_MINI:-0}" = "1" ] && break
  rm -f "$DATA_DIR/mini_reopen.flag" "$DATA_DIR/mini_quitall.flag"
  # Popup size/position from Settings (backend UI settings); fallback
  # bottom-right 200x250. Screen size via xrandr when available.
  MINI_GEOM="$(curl -fs -m 2 "$URL/api/settings/ui" 2>/dev/null | python3 -c '
import json,sys
try: ui=json.load(sys.stdin)
except Exception: ui={}
size={"small":(170,220),"medium":(200,250),"large":(260,320)}.get(ui.get("popup_size"),(200,250))
pos=ui.get("popup_position","bottom-right")
print(size[0],size[1],pos)' 2>/dev/null || echo "200 250 bottom-right")"
  read -r MINI_W MINI_H MINI_POS <<< "$MINI_GEOM"
  SCREEN_W=1920; SCREEN_H=1080
  if command -v xrandr >/dev/null 2>&1; then
    DIM="$(xrandr 2>/dev/null | awk '/\*/{print $1; exit}')"
    [ -n "$DIM" ] && SCREEN_W="${DIM%x*}" && SCREEN_H="${DIM#*x}"
  fi
  case "$MINI_POS" in
    bottom-left) MINI_X=20; MINI_Y=$((SCREEN_H-MINI_H-60));;
    top-right) MINI_X=$((SCREEN_W-MINI_W-20)); MINI_Y=40;;
    top-left) MINI_X=20; MINI_Y=40;;
    center) MINI_X=$(((SCREEN_W-MINI_W)/2)); MINI_Y=$(((SCREEN_H-MINI_H)/2));;
    *) MINI_X=$((SCREEN_W-MINI_W-20)); MINI_Y=$((SCREEN_H-MINI_H-60));;
  esac
  # Native floating eye (Go companion, X11/XWayland) preferred;
  # browser mini is only a fallback when no companion binary exists.
  COMPANION=""
  for c in "$APP_HOME/itachi-companion-go" "$(command -v itachi-companion-go 2>/dev/null)" "./companion-go/itachi-companion-go"; do
    [ -n "$c" ] && [ -x "$c" ] && COMPANION="$c" && break
  done
  if [ -n "$COMPANION" ]; then
    "$COMPANION" -floating-eye -eye-data-dir "$DATA_DIR" >/dev/null 2>&1
  else
    "$BROWSER" --app="$URL/mini" --class=ITACHI-mini \
      --user-data-dir="$APP_HOME/browser-profile-mini" \
      --window-size="$MINI_W,$MINI_H" --window-position="$MINI_X,$MINI_Y" \
      --no-first-run --disable-extensions >/dev/null 2>&1
  fi
  if [ -f "$DATA_DIR/mini_quitall.flag" ]; then
    rm -f "$DATA_DIR/mini_quitall.flag"
    [ -f "$PID_FILE" ] && kill "$(cat "$PID_FILE")" 2>/dev/null; rm -f "$PID_FILE"
    pkill -f "itachi-companion" 2>/dev/null
    break
  fi
  if [ -f "$DATA_DIR/mini_reopen.flag" ]; then
    rm -f "$DATA_DIR/mini_reopen.flag"
    health || { VENOM_PORT="$PORT" nohup .venv/bin/python -m app.main >>"$LOG_FILE" 2>&1 & echo $! > "$PID_FILE";
      for i in $(seq 1 60); do health && break; sleep 0.5; done; }
    continue
  fi
  break
done
