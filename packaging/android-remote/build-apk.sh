#!/usr/bin/env bash
# Build the ITACHI Remote Android APK without Gradle.
# Needs: a JDK 17+ (JAVA_HOME or javac/keytool on PATH) and an Android SDK
# with build-tools 34.0.0 + platforms;android-34 (ANDROID_HOME or
# ANDROID_SDK_ROOT). Defaults fall back to ~/workspace/android-toolchain
# (jdk/ + sdk/) when present. Produces a debug-signed APK (sideload
# install; not a Play Store release build).
set -euo pipefail
cd "$(dirname "$0")"

VERSION="${VERSION:-0.5.10}"
VERSION_CODE="${VERSION_CODE:-591}"
TOOLCHAIN="${TOOLCHAIN:-$HOME/workspace/android-toolchain}"
if [ -z "${JAVA_HOME:-}" ] && [ -x "$TOOLCHAIN/jdk/bin/javac" ]; then
    JAVA_HOME="$TOOLCHAIN/jdk"
fi
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
if [ -z "$SDK" ]; then
    if [ -d "$TOOLCHAIN/sdk" ]; then SDK="$TOOLCHAIN/sdk";
    else SDK="$HOME/Android/Sdk"; fi
fi
BT="$SDK/build-tools/34.0.0"
PLATFORM="$SDK/platforms/android-34/android.jar"
JAVA_BIN="${JAVA_HOME:+$JAVA_HOME/bin/}"
# d8/apksigner launcher scripts exec plain `java`
[ -n "${JAVA_HOME:-}" ] && export PATH="$JAVA_HOME/bin:$PATH"
OUT_DIR="${OUT_DIR:-../../release}"
OUT="$OUT_DIR/ITACHI-$VERSION-Android-Remote.apk"
WORK="build"
KEYSTORE="${KEYSTORE:-$WORK/debug.keystore}"

for f in "$BT/aapt2" "$BT/d8" "$BT/zipalign" "$BT/apksigner" "$PLATFORM"; do
    [ -e "$f" ] || { echo "Missing: $f (install build-tools;34.0.0 and platforms;android-34)"; exit 1; }
done
command -v "${JAVA_BIN}javac" >/dev/null || { echo "javac not found; set JAVA_HOME"; exit 1; }

rm -rf "$WORK/classes" "$WORK/dex" "$WORK/compiled" "$WORK/gen"
mkdir -p "$WORK/classes" "$WORK/dex" "$WORK/compiled" "$WORK/gen" "$OUT_DIR"

# Resources + manifest -> unsigned APK skeleton (also generates R.java)
"$BT/aapt2" compile --dir res -o "$WORK/compiled/res.zip"
"$BT/aapt2" link -o "$WORK/unsigned.apk" -I "$PLATFORM" \
    --manifest AndroidManifest.xml --java "$WORK/gen" \
    --min-sdk-version 26 --target-sdk-version 34 \
    --version-code "$VERSION_CODE" --version-name "$VERSION" \
    "$WORK/compiled/res.zip"

# Java -> class files (Java 8 bytecode for d8)
find src "$WORK/gen" -name '*.java' > "$WORK/sources.txt"
"${JAVA_BIN}javac" -encoding UTF-8 -source 8 -target 8 -bootclasspath "$PLATFORM" \
    -d "$WORK/classes" @"$WORK/sources.txt" 2>/dev/null || \
"${JAVA_BIN}javac" -encoding UTF-8 --release 8 -classpath "$PLATFORM" \
    -d "$WORK/classes" @"$WORK/sources.txt"

# Class files -> dex
"$BT/d8" --release --min-api 26 --lib "$PLATFORM" \
    --output "$WORK/dex" $(find "$WORK/classes" -name '*.class')

# Add dex, align, sign (debug key, generated once and kept in build/)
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
