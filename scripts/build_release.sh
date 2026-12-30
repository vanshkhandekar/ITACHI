#!/usr/bin/env bash
# ITACHI release builder: tar.gz + .deb + AppImage + Windows Setup.exe
# Usage: scripts/build_release.sh [VERSION]   (default 0.4.6)
set -u
V="${1:-0.4.6}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="/tmp/itachi-stage/ITACHI-$V-Linux-App"
REL="$ROOT/release"
mkdir -p "$REL" /tmp/itachi-stage
rm -rf "$STAGE"; mkdir -p "$STAGE/companion-bin"
cd "$ROOT"
# Tracked source only (no data/secrets/.venv/screenshots)
git ls-files | grep -vE '^(screenshots|reports|spikes|release|data)/|\.mp4$|\.mp3$|COMPLETE_CODE|^update.json$' |
while read -r f; do mkdir -p "$STAGE/$(dirname "$f")"; cp "$f" "$STAGE/$f"; done
for b in itachi-companion-linux-amd64 itachi-companion-linux-arm64 itachi-companion-windows-amd64.exe; do
  [ -f "companion-go/dist/$b" ] && cp "companion-go/dist/$b" "$STAGE/companion-bin/"
done
chmod +x "$STAGE/packaging/desktop/"*.sh "$STAGE/companion-bin/"* 2>/dev/null
cp "$STAGE/packaging/desktop/install.sh" "$STAGE/install.sh"; chmod +x "$STAGE/install.sh"
echo "== tar.gz =="
tar -czf "$REL/ITACHI-$V-Linux-App.tar.gz" -C /tmp/itachi-stage "ITACHI-$V-Linux-App" && echo "tar OK"
echo "== deb =="
DEB=/tmp/itachi-deb; rm -rf "$DEB"
mkdir -p "$DEB/DEBIAN" "$DEB/usr/bin" "$DEB/usr/share/itachi" \
  "$DEB/usr/share/applications" "$DEB/usr/share/icons/hicolor/512x512/apps"
cp -r "$STAGE/." "$DEB/usr/share/itachi/"
cat > "$DEB/usr/bin/itachi" <<'EOS'
#!/usr/bin/env bash
# First run: per-user install (desktop+menu icon), phir launch
[ -x "$HOME/.local/bin/itachi" ] || (cd /usr/share/itachi && ./install.sh >/dev/null 2>&1)
exec "$HOME/.local/bin/itachi" "$@"
EOS
chmod +x "$DEB/usr/bin/itachi"
cat > "$DEB/usr/share/applications/itachi.desktop" <<'EOS'
[Desktop Entry]
Type=Application
Name=ITACHI
Comment=Your Intelligence. Your Control. No Limits.
Exec=/usr/bin/itachi
Icon=itachi
Terminal=false
Categories=Utility;Development;
StartupWMClass=ITACHI
EOS
cp packaging/desktop/itachi-512.png "$DEB/usr/share/icons/hicolor/512x512/apps/itachi.png"
cat > "$DEB/DEBIAN/control" <<EOS
Package: itachi
Version: $V
Section: utils
Priority: optional
Architecture: amd64
Depends: python3 (>= 3.10), python3-venv, curl
Maintainer: ITACHI Project
Description: ITACHI personal AI assistant
 First launch sets up per-user environment, desktop icon included.
EOS
chmod -R a+rX "$DEB"; chmod 755 "$DEB/DEBIAN"; dpkg-deb --build --root-owner-group "$DEB" "$REL/itachi_${V}_amd64.deb" >/dev/null && echo "deb OK" || echo "deb FAIL"
echo "== AppImage =="
APP=/tmp/itachi-appdir; rm -rf "$APP"
mkdir -p "$APP/usr/share/itachi"
cp -r "$STAGE/." "$APP/usr/share/itachi/"
cp packaging/desktop/AppRun "$APP/AppRun"; chmod +x "$APP/AppRun"
cp packaging/desktop/itachi-512.png "$APP/itachi.png"
cat > "$APP/itachi.desktop" <<'EOS'
[Desktop Entry]
Type=Application
Name=ITACHI
Comment=Your Intelligence. Your Control. No Limits.
Exec=AppRun
Icon=itachi
Terminal=false
Categories=Utility;Development;
StartupWMClass=ITACHI
EOS
AIT=/tmp/appimagetool-x86_64.AppImage
if [ ! -x "$AIT" ]; then
  curl -fsSL -o "$AIT" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage && chmod +x "$AIT"
fi
if [ -x "$AIT" ]; then
  chmod -R a+rX "$APP"; ARCH=x86_64 "$AIT" --appimage-extract-and-run "$APP" "$REL/ITACHI-$V-x86_64.AppImage" >/tmp/appimage-build.log 2>&1 \
    && echo "AppImage OK" || { echo "AppImage FAIL"; tail -5 /tmp/appimage-build.log; }
else echo "AppImage SKIP: appimagetool download fail"; fi
echo "== Windows Setup.exe =="
NSI=/tmp/itachi-$V.nsi
sed -e "s/0\.[0-9]*\.[0-9]*/$V/g" -e "s|/tmp/itachi-stage/ITACHI-$V-Linux-App|/tmp/itachi-stage/ITACHI-$V-Linux-App|" \
  packaging/desktop/itachi-setup.nsi > "$NSI"
if command -v makensis >/dev/null; then
  makensis "$NSI" >/tmp/nsis-build.log 2>&1 && echo "exe OK" || { echo "exe FAIL"; tail -5 /tmp/nsis-build.log; }
elif [ -x /tmp/nsis/makensis ]; then
  NSISDIR=/tmp/nsis-root/usr/share/nsis /tmp/nsis/makensis "$NSI" >/tmp/nsis-build.log 2>&1 && echo "exe OK" || { echo "exe FAIL"; tail -5 /tmp/nsis-build.log; }
else echo "exe SKIP: makensis not available"; fi
cd "$REL" && sha256sum "ITACHI-$V-Linux-App.tar.gz" "itachi_${V}_amd64.deb" \
  "ITACHI-$V-x86_64.AppImage" "ITACHI-$V-Setup.exe" 2>/dev/null > "ITACHI-$V-SHA256SUMS.txt"
ls -lh "$REL" | grep "$V"
# Update manifest for the in-tool updater (upload with the release)
python3 - "$V" "$REL" <<'PYEOF'
import hashlib, json, sys
from pathlib import Path
v, rel = sys.argv[1], Path(sys.argv[2])
def sha(name):
    p = rel / name
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""
manifest = {
    "version": v,
    "notes": f"ITACHI {v}",
    "package_url": f"https://github.com/vanshkhandekar/ITACHI/releases/download/v{v}/ITACHI-{v}-Linux-App.tar.gz",
    "sha256": sha(f"ITACHI-{v}-Linux-App.tar.gz"),
    "appimage_url": f"https://github.com/vanshkhandekar/ITACHI/releases/download/v{v}/ITACHI-{v}-x86_64.AppImage",
    "appimage_sha256": sha(f"ITACHI-{v}-x86_64.AppImage"),
    "android_url": "", "android_sha256": "",
}
(rel / "update.json").write_text(json.dumps(manifest, indent=2))
print("update.json OK")
PYEOF
