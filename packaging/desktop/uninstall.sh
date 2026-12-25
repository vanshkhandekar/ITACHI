#!/usr/bin/env bash
# ITACHI uninstaller — app + menu entry + icon hatata hai.
# Data/keys default me rehte hain; sab delete: ./uninstall.sh --purge
set -u
[ -f "$HOME/.local/share/itachi/backend.pid" ] && kill "$(cat "$HOME/.local/share/itachi/backend.pid")" 2>/dev/null || true
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
pkill -f "browser-profile-mini" 2>/dev/null || true
rm -f "$HOME/.local/bin/itachi" \
      "$DESKTOP_DIR/ITACHI.desktop" "$HOME/Desktop/ITACHI.desktop" \
      "$HOME/.local/share/applications/itachi.desktop" \
      "$HOME/.local/share/icons/hicolor/512x512/apps/itachi.png" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/itachi.svg"
if [ "${1:-}" = "--purge" ]; then
  rm -rf "$HOME/.local/share/itachi"
  echo "ITACHI pura delete ho gaya (data samet)."
else
  rm -rf "$HOME/.local/share/itachi/app" "$HOME/.local/share/itachi/browser-profile" "$HOME/.local/share/itachi/browser-profile-mini"
  echo "ITACHI uninstall ho gaya. Data/keys ~/.local/share/itachi me bache hain (--purge se sab delete)."
fi
command -v update-desktop-database >/dev/null && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
