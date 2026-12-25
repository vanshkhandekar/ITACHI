#!/bin/bash
# ITACHI macOS launcher — Contents/MacOS/ITACHI inside ITACHI.app.
# First run: python3 venv + pip setup in ~/Library/Application Support/ITACHI
# (app bundle stays read-only). Then: backend on 127.0.0.1:8765 + standalone
# app window (Chrome/Brave/Edge --app mode), else default browser.
# Bash 3.2 compatible (macOS system bash). Runtime NOT TESTED on macOS yet.
set -u
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CONTENTS_DIR="$(dirname "$SCRIPT_DIR")"
RESOURCES_DIR="$CONTENTS_DIR/Resources"
APP_DIR="$RESOURCES_DIR/app"
SUPPORT="$HOME/Library/Application Support/ITACHI"
VENV="$SUPPORT/venv"
DATA_DIR="${VENOM_DATA_DIR:-$SUPPORT/data}"
PORT="${VENOM_PORT:-8765}"
URL="http://127.0.0.1:$PORT"
PID_FILE="$SUPPORT/backend.pid"
LOG_FILE="$SUPPORT/itachi.log"
mkdir -p "$SUPPORT" "$DATA_DIR"

notify() {
  echo "ITACHI: $1"
  osascript -e "display notification \"$1\" with title \"ITACHI\"" >/dev/null 2>&1 || true
}
fatal() {
  echo "ITACHI ERROR: $1" >>"$LOG_FILE"
  osascript -e "display dialog \"$1\" with title \"ITACHI\" buttons {\"OK\"} default button \"OK\"" >/dev/null 2>&1 || echo "ITACHI: $1"
  exit 1
}
health() { curl -fs -m 2 "$URL/api/health" >/dev/null 2>&1 || curl -fs -m 2 "$URL/" >/dev/null 2>&1; }

if [ "${1:-}" = "--quit" ]; then
  [ -f "$PID_FILE" ] && kill "$(cat "$PID_FILE")" 2>/dev/null
  rm -f "$PID_FILE"
  pkill -f "browser-profile-mini" 2>/dev/null
  pkill -f "itachi-companion-darwin" 2>/dev/null
  echo "ITACHI band ho gaya."
  exit 0
fi
if [ "${1:-}" = "--status" ]; then
  curl -fs -m 2 "$URL/api/health" && echo " <- backend online" || echo "backend offline"
  pgrep -af itachi-companion-darwin || echo "companion offline"
  exit 0
fi

[ -d "$APP_DIR" ] || fatal "ITACHI app files missing inside the app bundle. ITACHI.app dobara copy karo."

# --- Find a usable Python >= 3.10 (GUI apps get a minimal PATH, and the
# macOS-bundled python3 is usually too old, so check known locations too).
find_python() {
  for cand in python3.13 python3.12 python3.11 python3.10 python3 \
      /opt/homebrew/bin/python3 /usr/local/bin/python3 \
      /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
      /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
      /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
      /Library/Frameworks/Python.framework/Versions/3.10/bin/python3; do
    p="$(command -v "$cand" 2>/dev/null || echo "$cand")"
    [ -x "$p" ] || continue
    if "$p" -c 'import sys, venv, ensurepip; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      echo "$p"; return 0
    fi
  done
  return 1
}

# --- First-run setup: venv + requirements (one time, needs internet).
# Marker sirf successful install ke baad banta hai — failed setup agli
# baar khud dobara try hoga (Linux/Windows launcher jaisa hi rule).
SETUP_MARKER="$VENV/.itachi-setup-ok"
if [ ! -f "$SETUP_MARKER" ]; then
  PY="$(find_python)" || fatal "Python 3.10+ nahi mila. python.org se Python install karo (ya: brew install python), phir ITACHI dobara kholo."
  notify "First-time setup chal raha hai (1-2 minute, internet chahiye)..."
  echo "setup start $(date) python=$PY" >>"$LOG_FILE"
  if [ ! -x "$VENV/bin/python" ]; then
    "$PY" -m venv "$VENV" >>"$LOG_FILE" 2>&1 || fatal "Python venv fail — log dekho: $LOG_FILE"
  fi
  ok=0
  for attempt in 1 2 3; do
    echo "pip install attempt $attempt/3 $(date)" >>"$LOG_FILE"
    if "$VENV/bin/pip" install -q --retries 5 --timeout 30 -r "$APP_DIR/requirements.txt" >>"$LOG_FILE" 2>&1; then
      ok=1; break
    fi
    sleep $((attempt * 5))
  done
  if [ "$ok" != "1" ]; then
    fatal "Requirements install fail (internet check karo) — ITACHI dobara kholne par setup phir try hoga. Log: $LOG_FILE"
  fi
  "$VENV/bin/playwright" install chromium >>"$LOG_FILE" 2>&1 || \
    echo "WARN: Chromium install fail — browser agent setup error dega, baaki ITACHI chalega." >>"$LOG_FILE"
  touch "$SETUP_MARKER"
  notify "Setup complete. ITACHI khul raha hai..."
fi

start_backend() {
  cd "$APP_DIR" || return 1
  VENOM_PORT="$PORT" VENOM_DATA_DIR="$DATA_DIR" nohup "$VENV/bin/python" -m app.main >>"$LOG_FILE" 2>&1 &
  echo $! >"$PID_FILE"
  i=0
  while [ "$i" -lt 60 ]; do health && return 0; sleep 0.5; i=$((i + 1)); done
  health
}

if ! health; then
  start_backend || fatal "Backend start nahi hua — log: $LOG_FILE"
fi

# Optional tray companion — sirf tab jab user ne pair karke opt-in kiya ho
# (touch "$SUPPORT/companion-enabled"); bina pairing companion start nahi hota.
case "$(uname -m)" in
  arm64) COMPANION="$RESOURCES_DIR/companion-bin/itachi-companion-darwin-arm64" ;;
  *)     COMPANION="$RESOURCES_DIR/companion-bin/itachi-companion-darwin-amd64" ;;
esac
if [ -f "$SUPPORT/companion-enabled" ] && [ ! -f "$SUPPORT/companion-disabled" ] && [ -x "$COMPANION" ]; then
  pgrep -f "itachi-companion-darwin" >/dev/null || nohup "$COMPANION" >>"$LOG_FILE" 2>&1 &
fi

# --- Standalone app window: Chrome/Brave/Edge/Chromium --app mode with a
# dedicated profile (no URL bar, no tabs). Nahi mila to default browser.
BROWSER=""
for app in \
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" \
  "/Applications/Chromium.app/Contents/MacOS/Chromium" \
  "$HOME/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  "$HOME/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
  "$HOME/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"; do
  [ -x "$app" ] && { BROWSER="$app"; break; }
done

if [ -z "$BROWSER" ]; then
  open "$URL"
  notify "Chrome/Brave/Edge nahi mila, default browser me khola. App window ke liye Chrome ya Brave install karo."
  exit 0
fi

# Main window band -> chota floating Sharingan mini popup (/mini); mini eye
# click = main dobara, quit-all = pura band (Linux launcher jaisa flow).
# Agar browser process turant return kar de (handoff), to mini nahi khulta —
# backend chalta rehta hai, ITACHI dobara kholne se window wapas aayegi.
while true; do
  START_TS="$(date +%s)"
  "$BROWSER" --app="$URL" --user-data-dir="$SUPPORT/browser-profile" \
    --no-first-run --disable-extensions >/dev/null 2>&1
  ELAPSED=$(( $(date +%s) - START_TS ))
  if [ "${ITACHI_STOP_ON_CLOSE:-0}" = "1" ]; then
    [ -f "$PID_FILE" ] && kill "$(cat "$PID_FILE")" 2>/dev/null
    rm -f "$PID_FILE"; break
  fi
  [ "${ITACHI_NO_MINI:-0}" = "1" ] && break
  [ "$ELAPSED" -lt 3 ] && break
  rm -f "$DATA_DIR/mini_reopen.flag" "$DATA_DIR/mini_quitall.flag"
  MINI_GEOM="$(curl -fs -m 2 "$URL/api/settings/ui" 2>/dev/null | "$VENV/bin/python" -c '
import json,sys
try: ui=json.load(sys.stdin)
except Exception: ui={}
size={"small":(170,220),"medium":(200,250),"large":(260,320)}.get(ui.get("popup_size"),(200,250))
print(size[0],size[1])' 2>/dev/null || echo "200 250")"
  MINI_W="$(echo "$MINI_GEOM" | awk '{print $1}')"; MINI_H="$(echo "$MINI_GEOM" | awk '{print $2}')"
  [ -n "$MINI_W" ] || MINI_W=200; [ -n "$MINI_H" ] || MINI_H=250
  "$BROWSER" --app="$URL/mini" \
    --user-data-dir="$SUPPORT/browser-profile-mini" \
    --window-size="$MINI_W,$MINI_H" \
    --no-first-run --disable-extensions >/dev/null 2>&1
  if [ -f "$DATA_DIR/mini_quitall.flag" ]; then
    rm -f "$DATA_DIR/mini_quitall.flag"
    [ -f "$PID_FILE" ] && kill "$(cat "$PID_FILE")" 2>/dev/null; rm -f "$PID_FILE"
    pkill -f "itachi-companion-darwin" 2>/dev/null
    break
  fi
  if [ -f "$DATA_DIR/mini_reopen.flag" ]; then
    rm -f "$DATA_DIR/mini_reopen.flag"
    health || start_backend || break
    continue
  fi
  break
done
