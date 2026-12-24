#!/usr/bin/env bash
# ITACHI Companion user-local uninstall (Linux). Removes binary, autostart
# entry and systemd user unit. Config/token removal is asked, not silent.
set -eu
DEST="${ITACHI_INSTALL_DIR:-$HOME/.local/bin}"
if [ -x "$DEST/itachi-companion" ]; then
  "$DEST/itachi-companion" --autostart disable || true
  "$DEST/itachi-companion" --unpair || true
fi
rm -f "$DEST/itachi-companion" "$DEST/itachi-companion.bak"
rm -f "$HOME/.config/autostart/itachi-companion.desktop"
if command -v systemctl >/dev/null 2>&1; then
  systemctl --user disable --now itachi-companion.service 2>/dev/null || true
  rm -f "$HOME/.config/systemd/user/itachi-companion.service"
  systemctl --user daemon-reload 2>/dev/null || true
fi
echo "Binary + autostart removed."
echo "Config left at ~/.config/itachi-companion (delete manually for full removal:"
echo "  rm -rf ~/.config/itachi-companion)"
