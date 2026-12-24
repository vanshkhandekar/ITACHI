#!/usr/bin/env bash
# ITACHI one-command startup (Linux/macOS). Creates venv if needed,
# installs requirements, starts the server, prints the URL.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv
fi
echo "Installing requirements..."
.venv/bin/pip install -q -r requirements.txt
if [ ! -d "$HOME/.cache/ms-playwright" ]; then
  echo "Installing Playwright Chromium (browser agent)..."
  .venv/bin/playwright install chromium || echo "WARN: Chromium install failed - browser agent will report setup error; rest of ITACHI works."
fi
echo ""
echo "  ITACHI starting at http://127.0.0.1:${VENOM_PORT:-8765}"
echo "  First steps: AI Model Manager -> add Groq/Gemini key -> Self-test"
echo "               Voice Studio -> add Fish Audio key -> Test connection -> Preview"
echo ""
exec .venv/bin/python -m app.main
