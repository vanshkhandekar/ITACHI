# ITACHI Remote — Android APK (phone → laptop full control)

Second Android app beside the plain WebView shell in `../android/`:
a **native remote-control panel** for the ITACHI server running on your
own laptop. Package `com.cyberfranky.itachi.remote`, label
**ITACHI Remote**, version 0.5.2. No third-party libraries, no Gradle.

## What it does

- **Connect** — laptop address + auth token, or paste the pairing line
  from the laptop UI (`http://192.168.1.5:8765 --token …`; also accepts
  `?token=` URLs and `{"url":…,"token":…}` JSON). QR scanning is **not**
  included: it would need a third-party library, so pairing is
  paste-based. Connection is tested against `GET /api/health`.
- **Secure token storage** — AES-256-GCM encrypted preferences; the key
  lives in the Android Keystore and never leaves the phone.
- **Auth on every request** — the native API client sends
  `Authorization: Bearer <token>` on all calls. The full PC UI runs in a
  WebView with the token injected into `sessionStorage["venom_token"]`,
  exactly where `static/app.js` reads it, so page fetches are
  authenticated too.
- **Voice commands** — Android speech recognition →
  `POST /api/voice/command` (confirmation dialog when the laptop asks,
  chat fallback when it is not a command, spoken replies via phone TTS).
- **Chat** — `POST /api/chat`.
- **Eye switch** — Sharingan / Rinnegan + main/popup animation toggles
  via `PUT /api/settings/ui`.
- **Deep Focus** — on/off via voice-command route, shown in Full PC UI.
- **Popup eye** — show/hide laptop mini window, quit ITACHI on laptop
  (`/api/mini/*`).
- **Emergency stop** — big red button →
  `POST /api/computer-use/emergency-stop`.
- **Screenshot + Vision** — companion `screenshot` device task
  (`return_base64`), then `POST /api/vision/analyze-task` with
  ask-first confirmation. Honest note: the laptop keeps the image in
  memory only and does not serve the raw picture back, so the phone
  shows ITACHI Vision's description of the screen, not the image.
- **Apps / Files / System** — device tasks: open/close app, list/search
  files, system stats, processes, Wi-Fi status, notify, volume
  (`/api/device-tasks`, permission confirmations honoured).
- **Computer Use** — send a goal (`POST /api/computer-use/tasks`),
  task status, approve/deny pending confirmations from the phone.
- **Pentest** — start a scan for an authorized target
  (`POST /api/pentest/start`, ownership confirmation required) and
  check scan status.
- **Settings** — speak-replies toggle, remote/pairing status, laptop
  system status, change connection, forget laptop + token.

## Requirements

- ITACHI running on the laptop, reachable from the phone: same Wi-Fi
  (laptop LAN address, port 8765) or Tailscale/VPN. Never expose the
  laptop to the public internet without an auth token.
- Companion paired on the laptop for screenshot / apps / files /
  computer-use actions (laptop ITACHI → Devices).
- Android 8.0+ (minSdk 26).

## Build

```bash
# JDK 17+ and Android SDK build-tools 34.0.0 + platforms;android-34
./build-apk.sh
# -> ../../release/ITACHI-0.5.2-Android-Remote.apk (debug-signed)
```

The script falls back to `~/workspace/android-toolchain/{jdk,sdk}` when
`JAVA_HOME` / `ANDROID_HOME` are unset.

## Status

Built and signature-verified in CI-less local build; **physical-device
install/control NOT TESTED** yet. Sideload install (debug-signed, not
Play Store). See `ANDROID-REMOTE-INSTALL.txt`.
