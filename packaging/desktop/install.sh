#!/usr/bin/env bash
# ITACHI 0.4.4 installer (Arch/Ubuntu/Debian/Fedora, per-user, no sudo)
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"
APP_HOME="$HOME/.local/share/itachi"
echo "ITACHI install ho raha hai -> $APP_HOME"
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
# Desktop icon (double-click launch, terminal dobara nahi chalana padega)
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
[ -n "$DESKTOP_DIR" ] || DESKTOP_DIR="$HOME/Desktop"
mkdir -p "$DESKTOP_DIR"
cp "$HOME/.local/share/applications/itachi.desktop" "$DESKTOP_DIR/ITACHI.desktop"
chmod +x "$DESKTOP_DIR/ITACHI.desktop"
command -v gio >/dev/null && gio set "$DESKTOP_DIR/ITACHI.desktop" metadata::trusted true 2>/dev/null || true
command -v update-desktop-database >/dev/null && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -f "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
echo ""
echo "  ITACHI install ho gaya 🔴"
echo "  Desktop par ITACHI icon ban gaya hai — double-click karke kholo."
  echo "  App menu me bhi 'ITACHI' milega."
echo "  Pehli baar setup me 1-2 minute lagega (internet chahiye)."
echo "  Terminal se bhi chalega: itachi"
