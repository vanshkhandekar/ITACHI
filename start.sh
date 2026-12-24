#!/usr/bin/env bash
# ITACHI one-command startup (Linux/macOS). Creates venv if needed,
# installs requirements (retry ke saath), starts the server.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv
fi
# Marker sirf successful install ke baad — failed setup dobara try hoga
if [ ! -f .venv/.itachi-setup-ok ]; then
  echo "Installing requirements (internet chahiye)..."
  ok=0
  for attempt in 1 2 3; do
    echo "pip install attempt $attempt/3"
    if .venv/bin/pip install -q --retries 5 --timeout 30 -r requirements.txt; then
      ok=1; break
    fi
    sleep $((attempt * 5))
  done
  if [ "$ok" != "1" ]; then
    echo "ERROR: requirements install fail. Internet check karke ./start.sh dobara chalao — setup resume hoga."
    exit 1
  fi
  if [ ! -d "$HOME/.cache/ms-playwright" ]; then
    echo "Installing Playwright Chromium (browser agent)..."
    .venv/bin/playwright install chromium || echo "WARN: Chromium install failed - browser agent will report setup error; rest of ITACHI works."
  fi
  touch .venv/.itachi-setup-ok
fi
echo ""
echo "  ITACHI starting at http://127.0.0.1:${VENOM_PORT:-8765}"
echo "  First steps: AI Model Manager -> add Groq/Gemini key -> Self-test"
echo "               Voice Studio -> add Fish Audio key -> Test connection -> Preview"
echo ""
exec .venv/bin/python -m app.main
