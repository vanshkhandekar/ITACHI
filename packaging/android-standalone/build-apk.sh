#!/usr/bin/env bash
# Build the ITACHI Android STANDALONE APK without Gradle.
# The full ITACHI UI (../../static) is bundled into APK assets/www with
# local-core.js injected before app.js, so the phone runs ITACHI
# on-device — no PC, no server. Chat goes straight to Groq/Gemini
# with the user's own keys (Android Keystore-encrypted on the phone).
#
# Needs: JDK 17+ (JAVA_HOME) and Android SDK with build-tools 34.0.0 +
# platforms;android-34 (ANDROID_HOME). Produces a debug-signed APK
# (sideload install; not a Play Store release build).
set -euo pipefail
cd "$(dirname "$0")"

VERSION="${VERSION:-0.5.10}"
VERSION_CODE="${VERSION_CODE:-509}"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}"
BT="$SDK/build-tools/34.0.0"
PLATFORM="$SDK/platforms/android-34/android.jar"
JAVA_BIN="${JAVA_HOME:+$JAVA_HOME/bin/}"
[ -n "${JAVA_HOME:-}" ] && export PATH="$JAVA_HOME/bin:$PATH"
OUT_DIR="${OUT_DIR:-../../release}"
OUT="$OUT_DIR/ITACHI-$VERSION-Android-Standalone.apk"
WORK="build"
KEYSTORE="${KEYSTORE:-$WORK/debug.keystore}"
STATIC_DIR="../../static"

for f in "$BT/aapt2" "$BT/d8" "$BT/zipalign" "$BT/apksigner" "$PLATFORM"; do
    [ -e "$f" ] || { echo "Missing: $f (install build-tools;34.0.0 and platforms;android-34)"; exit 1; }
done
command -v "${JAVA_BIN}javac" >/dev/null || { echo "javac not found; set JAVA_HOME"; exit 1; }
[ -f "$STATIC_DIR/index.html" ] || { echo "Missing $STATIC_DIR/index.html"; exit 1; }
[ -f local-core.js ] || { echo "Missing local-core.js"; exit 1; }

rm -rf "$WORK/classes" "$WORK/dex" "$WORK/compiled" "$WORK/gen" "$WORK/assets"
mkdir -p "$WORK/classes" "$WORK/dex" "$WORK/compiled" "$WORK/gen" \
         "$WORK/assets/www" "$OUT_DIR"

# --- Bundle the same UI into assets/www -------------------------------
cp "$STATIC_DIR"/index.html "$STATIC_DIR"/mini.html \
   "$STATIC_DIR"/app.js "$STATIC_DIR"/shell.js \
   "$STATIC_DIR"/style.css "$STATIC_DIR"/shell.css \
   "$STATIC_DIR"/simple.js "$STATIC_DIR"/simple.css \
   "$STATIC_DIR"/icon.svg "$STATIC_DIR"/manifest.json \
   "$STATIC_DIR"/test-page.html "$WORK/assets/www/"
cp local-core.js "$WORK/assets/www/local-core.js"

# Rewrite server paths to relative asset paths + inject local-core.js
# before app.js (index) / before the inline script (mini).
python3 - "$WORK/assets/www" "$VERSION" <<'PYEOF'
import pathlib, sys
www = pathlib.Path(sys.argv[1])
version = sys.argv[2]
for name in ("index.html", "mini.html", "app.js", "shell.js",
             "style.css", "shell.css", "simple.js", "simple.css", "manifest.json"):
    p = www / name
    if not p.exists():
        continue
    t = p.read_text(encoding="utf-8")
    t = t.replace('location.origin + "/static/test-page.html"',
                  '"test-page.html"')
    t = t.replace("location.origin+'/static/test-page.html'",
                  "'test-page.html'")
    t = t.replace("/static/", "")
    t = t.replace('window.open("/mini"', 'window.open("mini.html"')
    t = t.replace('navigator.serviceWorker.register("sw.js")',
                  'Promise.reject(new Error("no service worker in APK"))')
    if name == "index.html":
        t = t.replace('<script src="app.js"></script>',
                      '<script src="local-core.js"></script>\n'
                      '<script src="app.js"></script>')
        t = t.replace(">0.5.1<", ">" + version + "<")
        t = t.replace('id="aboutVersion">0.5.1<',
                      'id="aboutVersion">' + version + '<')
    if name == "mini.html" and "local-core.js" not in t:
        # mini.html has one inline <script>; inject local-core before it
        idx = t.rfind("<script>")
        if idx >= 0:
            t = (t[:idx] + '<script src="local-core.js"></script>\n'
                 + t[idx:])
    p.write_text(t, encoding="utf-8")
print("assets prepared:", sorted(x.name for x in www.iterdir()))
PYEOF

# --- Resources + manifest + assets -> unsigned APK skeleton -----------
"$BT/aapt2" compile --dir res -o "$WORK/compiled/res.zip"
"$BT/aapt2" link -o "$WORK/unsigned.apk" -I "$PLATFORM" \
    --manifest AndroidManifest.xml --java "$WORK/gen" \
    -A "$WORK/assets" \
    --min-sdk-version 26 --target-sdk-version 34 \
    --version-code "$VERSION_CODE" --version-name "$VERSION" \
    "$WORK/compiled/res.zip"

# --- Java -> class files -> dex ---------------------------------------
find src "$WORK/gen" -name '*.java' > "$WORK/sources.txt"
"${JAVA_BIN}javac" -encoding UTF-8 -source 8 -target 8 \
    -bootclasspath "$PLATFORM" -d "$WORK/classes" @"$WORK/sources.txt" \
    2>/dev/null || \
"${JAVA_BIN}javac" -encoding UTF-8 --release 8 -classpath "$PLATFORM" \
    -d "$WORK/classes" @"$WORK/sources.txt"

"$BT/d8" --release --min-api 26 --lib "$PLATFORM" \
    --output "$WORK/dex" $(find "$WORK/classes" -name '*.class')

# --- Add dex, align, sign (debug key kept in build/) ------------------
cp "$WORK/unsigned.apk" "$WORK/with-dex.apk"
(cd "$WORK/dex" && zip -q ../with-dex.apk classes.dex)
"$BT/zipalign" -f 4 "$WORK/with-dex.apk" "$WORK/aligned.apk"
if [ ! -f "$KEYSTORE" ]; then
    "${JAVA_BIN}keytool" -genkeypair -keystore "$KEYSTORE" \
        -storepass android -keypass android -alias androiddebugkey \
        -keyalg RSA -keysize 2048 -validity 10000 \
        -dname "CN=ITACHI Debug, O=Cyber Franky, C=IN" >/dev/null 2>&1
fi
"$BT/apksigner" sign --ks "$KEYSTORE" --ks-pass pass:android \
    --key-pass pass:android --out "$OUT" "$WORK/aligned.apk"
"$BT/apksigner" verify --verbose "$OUT"
echo "Built: $OUT"
sha256sum "$OUT"
ls -lh "$OUT"
