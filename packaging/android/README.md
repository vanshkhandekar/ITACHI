# ITACHI Android (0.5.1)

Lean WebView shell around the ITACHI server running on the user's PC.
No backend is bundled in the APK: on first launch the user enters the
PC's LAN address (`192.168.x.x:8765`), it is saved in
`SharedPreferences`, and the ITACHI PWA is loaded from there.
Cleartext HTTP is allowed for LAN use; microphone permission is
requested for voice input (`RECORD_AUDIO` + WebView
`RESOURCE_AUDIO_CAPTURE` grant); file chooser and downloads are wired;
a small gear button reopens the server-address setup; a main-frame
load error returns to setup with troubleshooting text.

- Package: `com.cyberfranky.itachi`, versionName `0.5.1` (501)
- minSdk 26, targetSdk 34, no AndroidX / no third-party dependencies
- Single `Activity` (`src/com/cyberfranky/itachi/MainActivity.java`)

## Build (no Gradle)

Needs JDK 17+ and Android SDK `build-tools;34.0.0` +
`platforms;android-34`:

```bash
export JAVA_HOME=/path/to/jdk17
export ANDROID_HOME=/path/to/android-sdk
./build-apk.sh   # -> ../../release/ITACHI-0.5.1-Android.apk
```

The APK is **debug-signed** (key generated into `build/debug.keystore`,
git-ignored) for personal sideloading — not a Play Store release.

## Server side (required for LAN use)

ITACHI binds `127.0.0.1` by default and refuses non-loopback binds
without a token. For phone access start it with:

```bash
VENOM_HOST=0.0.0.0 VENOM_AUTH_TOKEN=<strong-token> ./start.sh
```

The web UI prompts for the token on first API call (401) and keeps it
in `sessionStorage`. IP-literal Host headers are accepted when a
token is set and the bind is non-loopback, so no
`VENOM_ALLOWED_HOSTS` entry is needed for a raw LAN IP.

## Known limits

- Phone and PC must share a network (same Wi-Fi, or a VPN such as
  Tailscale). Never port-forward 8765 to the internet.
- Android/Chrome restrict microphone capture (`getUserMedia`) to
  secure contexts; over plain `http://192.168.x.x` voice input may be
  blocked despite the permission grant. Text use is unaffected.
- **Android runtime NOT TESTED** on a physical device as of 0.5.1
  packaging; the APK is build- and signature-verified only.

User-facing instructions: `ANDROID-INSTALL.txt` (also shipped in
`release/ITACHI-0.5.1-Android-PWA.zip`).
