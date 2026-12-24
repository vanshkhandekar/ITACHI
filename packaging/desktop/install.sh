#!/usr/bin/env bash
# ITACHI 0.4.3 installer (Arch/Ubuntu/Debian/Fedora, per-user, no sudo)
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
cat > "$HOME/.local/share/applications/itachi.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=ITACHI
Comment=Your Intelligence. Your Control. No Limits.
Exec=$HOME/.local/bin/itachi
Icon=itachi
Terminal=false
Categories=Utility;Development;
StartupWMClass=ITACHI
EOF
chmod +x "$HOME/.local/share/applications/itachi.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -f "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
echo ""
echo "  ITACHI install ho gaya 🔴"
echo "  Ab app menu me 'ITACHI' search karke click karo."
echo "  Pehli baar setup me 1-2 minute lagega (internet chahiye)."
echo "  Terminal se bhi chalega: itachi"
