# ITACHI Android — STANDALONE (0.5.2)

The full ITACHI experience **on the phone itself** — same UI, same
Sharingan eye, same Cyber Franky branding as the PC build, but **no PC
and no server needed**. This is separate from `packaging/android/`
(the PC-connect shell); both can be installed side by side
(`com.cyberfranky.itachi.standalone`).

## How it works

- The exact PC UI (`static/`) is bundled into the APK
  (`assets/www`), with `local-core.js` injected before `app.js`.
- `local-core.js` answers every `/api/*` call **on-device**:
  health/status (real phone RAM/storage/battery), settings + UI
  customization, memory, tasks/reminders, planner briefing, agents,
  providers (masked keys), gateway modes, usage, update check
  (GitHub manifest), backup bundle, voice commands (eye switch,
  animation, popup, remember, reminder, briefing, …).
- **Chat** goes straight from the phone to your provider:
  Groq `openai/gpt-oss-120b` and Gemini `gemini-3-flash-preview`
  are pre-seeded — just paste your free keys in
  *Providers & Models* and press **Self-test**. Fallback chain,
  streaming (SSE for OpenAI-compatible), Hinglish persona
  (Cyber Franky) and saved-memory context included.
- **Keys** are stored encrypted with an Android Keystore
  AES-256-GCM key — never in WebView storage, never in logs.
- **Voice**: mic uses Android speech recognition (hi-IN default);
  replies speak with Fish Audio `s3-pro-free` (default voice
  *neel*) when a Fish key is saved, otherwise the phone's own
  Android voice. One voice API rule kept: Fish only.
- **Reminders** are real Android alarms + notifications
  (exact when allowed, re-armed after reboot).
- **Mini eye**: in-app popup window, plus an optional floating
  overlay eye (needs "Display over other apps"; drag to move,
  tap to open ITACHI, long-press to dismiss).
- **Website Pentest (light)**: HTTPS/TLS reachability + security
  headers check from the phone. If headers aren't readable, the
  verdict says PARTIAL and no score is invented.
- **Vision**: attach an image; analysed with your Gemini key when
  saved, honest BLOCKED otherwise.

## Honest limits (phone ≠ PC)

PC-only features answer with a clear message instead of faking:
laptop companion / PC control, Computer Use screen control,
Playwright browser agent, PC file jail, full cybersecurity tooling,
calendar/email integrations, Supabase sync. Data (memory, tasks,
settings, conversations) lives only on this phone — use
Settings → backup bundle export to move it.

Security note: the bundled page runs with
`allowUniversalAccessFromFileURLs` so it can call provider APIs
directly from the `file://` origin. Only the APK's own bundled UI
is loaded in the WebView; external links open in the phone browser.
The APK is debug-signed for sideloading (not a Play Store build).

## Build

```bash
export JAVA_HOME=~/workspace/android-toolchain/jdk
export ANDROID_HOME=~/workspace/android-toolchain/sdk
./build-apk.sh
# -> ../../release/ITACHI-0.5.2-Android-Standalone.apk
```

Needs JDK 17+ and Android SDK build-tools 34.0.0 + android-34.
No Gradle.

## Install

See `ANDROID-STANDALONE-INSTALL.txt`. Short version: copy the APK
to the phone, tap it, allow "install unknown apps" for your file
manager, open ITACHI, paste Groq/Gemini keys, Self-test, talk.
