#!/usr/bin/env bash
# ITACHI macOS package builder: ITACHI.app bundle + zip (unsigned).
# Usage: scripts/build_macos.sh [VERSION]   (default 0.5.1)
# Runs on Linux (cross-build); macOS runtime is NOT TESTED by this script.
# Companion: uses $COMPANION_BIN_DIR/itachi-companion-darwin-{amd64,arm64}
# if set, else companion-go/dist/, else cross-compiles if `go` is in PATH.
set -eu
V="${1:-0.5.1}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRATCH="${ITACHI_MAC_SCRATCH:-$ROOT/.macbuild}"
STAGE="$SCRATCH/ziproot"
APP="$STAGE/ITACHI.app"
REL="$ROOT/release"
mkdir -p "$REL"
rm -rf "$STAGE"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/app" \
         "$APP/Contents/Resources/companion-bin"
cd "$ROOT"

# Tracked source only — same staging rules as scripts/build_release.sh
git ls-files | grep -vE '^(screenshots|reports|spikes|release|data)/|\.mp4$|\.mp3$|COMPLETE_CODE|^update.json$' |
while read -r f; do
  mkdir -p "$APP/Contents/Resources/app/$(dirname "$f")"
  cp "$f" "$APP/Contents/Resources/app/$f"
done
# macOS launcher source also inside the bundle for reference
cp packaging/desktop/itachi-launcher-macos.sh \
   "$APP/Contents/Resources/app/packaging/desktop/itachi-launcher-macos.sh"
chmod +x "$APP/Contents/Resources/app/packaging/desktop/"*.sh 2>/dev/null || true

# Launcher = bundle executable
cp packaging/desktop/itachi-launcher-macos.sh "$APP/Contents/MacOS/ITACHI"
chmod +x "$APP/Contents/MacOS/ITACHI"

# Companion binaries (darwin amd64 + arm64)
for arch in amd64 arm64; do
  b="itachi-companion-darwin-$arch"
  if [ -n "${COMPANION_BIN_DIR:-}" ] && [ -f "$COMPANION_BIN_DIR/$b" ]; then
    cp "$COMPANION_BIN_DIR/$b" "$APP/Contents/Resources/companion-bin/$b"
  elif [ -f "companion-go/dist/$b" ]; then
    cp "companion-go/dist/$b" "$APP/Contents/Resources/companion-bin/$b"
  elif command -v go >/dev/null; then
    (cd companion-go && GOOS=darwin GOARCH=$arch CGO_ENABLED=0 \
      go build -trimpath -ldflags="-s -w" \
      -o "$APP/Contents/Resources/companion-bin/$b" .)
  else
    echo "WARN: $b missing (no prebuilt, no go in PATH) — bundle bina companion ke banega"
  fi
done
chmod +x "$APP/Contents/Resources/companion-bin/"* 2>/dev/null || true

# Icon (.icns from PNG via PIL; PNG fallback) + Info.plist (plistlib)
python3 - "$V" "$ROOT" "$APP" <<'PYEOF'
import plistlib, struct, sys
from io import BytesIO
from pathlib import Path
v, root, app = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
res = app / "Contents" / "Resources"
icon_file = "ITACHI.icns"
try:
    from PIL import Image
    src = Image.open(root / "packaging/desktop/itachi-512.png").convert("RGBA")
    # icns entry type -> pixel size (PNG-encoded entries, macOS 10.7+)
    entries = [("icp4", 16), ("icp5", 32), ("ic11", 32), ("ic12", 64),
               ("ic07", 128), ("ic13", 256), ("ic08", 256),
               ("ic14", 512), ("ic09", 512), ("ic10", 1024)]
    body = b""
    for typ, size in entries:
        img = src.resize((size, size), Image.LANCZOS)
        buf = BytesIO(); img.save(buf, "PNG"); data = buf.getvalue()
        body += typ.encode() + struct.pack(">I", len(data) + 8) + data
    (res / "ITACHI.icns").write_bytes(b"icns" + struct.pack(">I", len(body) + 8) + body)
    print("icns OK")
except Exception as e:
    print(f"icns FAIL ({e}) — PNG icon fallback")
    (res / "ITACHI.png").write_bytes((root / "packaging/desktop/itachi-512.png").read_bytes())
    icon_file = "ITACHI.png"

plist = {
    "CFBundleName": "ITACHI",
    "CFBundleDisplayName": "ITACHI",
    "CFBundleIdentifier": "com.cyberfranky.itachi",
    "CFBundleVersion": v,
    "CFBundleShortVersionString": v,
    "CFBundlePackageType": "APPL",
    "CFBundleExecutable": "ITACHI",
    "CFBundleIconFile": icon_file,
    "LSMinimumSystemVersion": "11.0",
    "NSHighResolutionCapable": True,
    "LSApplicationCategoryType": "public.app-category.utilities",
}
with open(app / "Contents" / "Info.plist", "wb") as fh:
    plistlib.dump(plist, fh)
print("Info.plist OK, icon =", icon_file)
PYEOF

cat > "$STAGE/README-MACOS.txt" <<EOF
ITACHI $V — macOS
==================
Your Intelligence. Your Control. No Limits.

INSTALL
-------
1. ITACHI.app ko Applications folder me drag karo (ya kahin bhi rakho).
2. Pehli baar: ITACHI.app par RIGHT-CLICK (ya Control-click) -> "Open"
   -> dialog me phir "Open". Ye isliye hai kyunki app unsigned hai
   (Apple Developer certificate nahi hai) — Gatekeeper pehli baar rokta hai.
   Agar macOS phir bhi roke ("damaged" / "unidentified developer"):
   System Settings -> Privacy & Security -> neeche "Open Anyway" dabao,
   ya Terminal me ye chalao:
       xattr -dr com.apple.quarantine /Applications/ITACHI.app
   phir app kholo. Ye sirf pehli baar karna padta hai.
3. Pehli launch par first-time setup chalega (1-2 minute, internet chahiye):
   Python venv + requirements ~/Library/Application Support/ITACHI me
   install hote hain. Notification aayegi jab setup complete hoga.

REQUIREMENTS
------------
- macOS 11 (Big Sur) ya naya. Intel aur Apple Silicon dono supported.
- Python 3.10 ya naya (python.org se install karo, ya: brew install python).
  macOS ke saath aane wala purana python3 kaafi nahi hai.
- App window ke liye Google Chrome, Brave, ya Microsoft Edge recommended.
  Inke bina ITACHI default browser me khulega.
- Internet sirf first-time setup ke liye; uske baad local chalta hai.

USE
---
- ITACHI kholo: backend 127.0.0.1:8765 par start hota hai aur standalone
  app window khulti hai. Main window band karne par chota Sharingan mini
  popup aata hai (eye click = main window, quit = pura band).
- Data (settings, keys, database): ~/Library/Application Support/ITACHI
- Log: ~/Library/Application Support/ITACHI/itachi.log
- Pura band karna ho to Terminal se:
      "/Applications/ITACHI.app/Contents/MacOS/ITACHI" --quit
  Status: wahi command --status ke saath.
- Pehle steps app ke andar: AI Model Manager -> Groq/Gemini key -> Self-test;
  Voice Studio -> Fish Audio key -> Test connection -> Preview.

COMPANION (optional)
--------------------
Tray companion dono architecture ke liye bundle me hai
(Contents/Resources/companion-bin/), lekin default OFF hai — pehle pair
karna padta hai (Dashboard -> Devices -> Pair device), phir:
    touch "\$HOME/Library/Application Support/ITACHI/companion-enabled"
Note: macOS par companion ke computer-use actions abhi unsupported hain
(terminal/file actions kaam karte hain); ye hissa NOT TESTED hai.

UNINSTALL
---------
ITACHI.app delete karo, aur data ke liye:
    rm -rf "\$HOME/Library/Application Support/ITACHI"

NOTE
----
Ye package Linux par cross-build hua hai aur unsigned hai. macOS par
runtime abhi NOT TESTED hai — pehli launch par kuch atke to log file
(uper diya path) check karo.
EOF

ZIP="$REL/ITACHI-$V-macOS.zip"
rm -f "$ZIP"
(cd "$STAGE" && zip -qr "$ZIP" ITACHI.app README-MACOS.txt)
echo "zip OK: $ZIP"
ls -lh "$ZIP"
sha256sum "$ZIP"
