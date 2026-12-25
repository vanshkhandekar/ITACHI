#!/usr/bin/env bash
# ITACHI installer (Arch/Ubuntu/Debian/Fedora, per-user, no sudo)
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"
# Works from package root (./install.sh) and from packaging/desktop/
if [ ! -d "$SRC/app" ] && [ -d "$SRC/../../app" ]; then
  SRC="$(cd "$SRC/../.." && pwd)"
fi
APP_HOME="$HOME/.local/share/itachi"
echo "Installing ITACHI -> $APP_HOME"
mkdir -p "$APP_HOME/app" "$HOME/.local/bin" \
  "$HOME/.local/share/applications" \
  "$HOME/.local/share/icons/hicolor/512x512/apps" \
  "$HOME/.local/share/icons/hicolor/scalable/apps"
# App files (preserve existing data/venv/keys on reinstall)
for d in app static companion scripts supabase; do
  [ -d "$SRC/$d" ] && cp -r "$SRC/$d" "$APP_HOME/app/"
done
for f in requirements.txt start.sh KEYS_GUIDE.md LAPTOP_SETUP.md VALIDATION_CHECKLIST.md README.md; do
  [ -f "$SRC/$f" ] && cp "$SRC/$f" "$APP_HOME/app/"
done
[ -f "$SRC/companion-bin/itachi-companion-linux-amd64" ] && \
  cp "$SRC/companion-bin/itachi-companion-linux-amd64" "$APP_HOME/itachi-companion" && \
  chmod +x "$APP_HOME/itachi-companion"
cp "$SRC/packaging/desktop/itachi-launcher.sh" "$HOME/.local/bin/itachi"
cp "$SRC/packaging/desktop/uninstall.sh" "$APP_HOME/uninstall.sh"
chmod +x "$HOME/.local/bin/itachi" "$APP_HOME/uninstall.sh"
cp "$SRC/packaging/desktop/itachi-512.png" "$HOME/.local/share/icons/hicolor/512x512/apps/itachi.png"
cp "$SRC/static/icon.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/itachi.svg" 2>/dev/null || true
ICON_PATH="$HOME/.local/share/icons/hicolor/512x512/apps/itachi.png"
cat > "$HOME/.local/share/applications/itachi.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=ITACHI
Comment=Your Intelligence. Your Control. No Limits.
Exec=$HOME/.local/bin/itachi
Icon=$ICON_PATH
Terminal=false
Categories=Utility;Development;
StartupWMClass=ITACHI
EOF
chmod +x "$HOME/.local/share/applications/itachi.desktop"
# Desktop icon (double-click launch, no terminal needed again)
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
[ -n "$DESKTOP_DIR" ] || DESKTOP_DIR="$HOME/Desktop"
mkdir -p "$DESKTOP_DIR"
cp "$HOME/.local/share/applications/itachi.desktop" "$DESKTOP_DIR/ITACHI.desktop"
chmod +x "$DESKTOP_DIR/ITACHI.desktop"
command -v gio >/dev/null && gio set "$DESKTOP_DIR/ITACHI.desktop" metadata::trusted true 2>/dev/null || true
command -v update-desktop-database >/dev/null && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -f "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
echo ""
echo "  ITACHI installed."
echo "  A desktop ITACHI icon was created — double-click to open."
  echo "  ITACHI is also in your app menu."
echo "  First launch setup takes 1-2 minutes (internet required)."
echo "  You can also run: itachi"
