# ITACHI Android — STANDALONE (0.5.3)

**ITACHI — Created by Cyber Franky**
*Your Intelligence. Your Control. No Limits.*

The full ITACHI experience **on the phone itself** — futuristic
minimalist black-and-crimson UI, rotating Sharingan / Rinnegan eye,
voice-first chat, photo vision, deep phone controls, and SQLite
long-term memory — with **no PC, no server, and no same-Wi-Fi
connection needed**.

This is separate from `packaging/android/` (the PC-connect Remote
shell); both can be installed side by side
(`com.cyberfranky.itachi.standalone`).

> **Honest status — NOT TESTED on a physical phone yet.** 0.5.3 is
> documented and checked in automated / emulator-style environments.
> Install flow, microphone, overlay eye, accessibility actions, DND,
> brightness, alarms, camera vision, and OEM-skin behaviour on real
> hardware are **NOT TESTED** until physical validation is done.
> The full user guide is [docs/ANDROID.md](../../docs/ANDROID.md).

## Download

| Item | Link |
|---|---|
| **ITACHI 0.5.3 Android Standalone APK** | [ITACHI-0.5.3-Android-Standalone.apk](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.3/ITACHI-0.5.3-Android-Standalone.apk) |
| All releases | https://github.com/vanshkhandekar/ITACHI/releases |
| SHA-256 checksums (0.5.3) | *Placeholder — added to the v0.5.3 release assets when published.* |

The 0.5.3 link is the release-asset placeholder for this version; if it
returns "Not Found", the v0.5.3 release is not published yet. Only
install ITACHI from the official `vanshkhandekar/ITACHI` repository.
The APK is sideloaded/debug-signed for direct install, not a Play Store
build, so Android will show the usual unknown-apps / Play Protect
warnings.

## No local LLM — cloud by design

**ITACHI Android Standalone does not run a local LLM and does not
download a model to the phone. This is by design.**

- **Chat / reasoning:** cloud — your own **Groq** and/or **Gemini** key.
- **Photo vision:** cloud — your own **Gemini** key.
- **Spoken replies:** cloud — your own **Fish Audio** key (the only
  voice API), with the phone's built-in Android voice as fallback.
- **Speech recognition:** Android's speech recognition service.
- **Memory, settings, reminders, phone controls:** on-device
  (local storage / SQLite + Android system APIs).

A local model would cost gigabytes of storage, heavy RAM/CPU, slow
replies, and battery drain. ITACHI stays small and fast instead. The
honest trade-off: chat, vision, and Fish voice need internet and send
that request content to your chosen provider.

## Setup — step by step

1. **Download** `ITACHI-0.5.3-Android-Standalone.apk` from the link
   above (on the phone, or copy it over by USB/Drive/message).
2. **Tap the APK.** If Android blocks the install, tap **Settings** on
   the prompt and allow **Install unknown apps** for that browser or
   file manager, then go back and tap **Install**. If Play Protect
   warns, only choose **Install anyway** for the official release file.
   You can turn "Install unknown apps" off again afterwards.
3. **Open ITACHI** and allow **Notifications** when asked (reminders).
   The UI, eye, settings, and memory open without any key; chat needs
   a key.
4. **Add keys once** in **AI Model Manager / Providers & Models**
   (Groq and Gemini cards are pre-seeded — only the keys are missing):
   - **Groq:** free key from https://console.groq.com → API Keys →
     Create API Key. Paste on the Groq card → **Add key** → **Self-test**.
   - **Gemini:** free key from https://aistudio.google.com → Get API
     key. Paste on the Gemini card → **Add key** → **Self-test**.
     Required for photo vision.
   - **Fish Audio (optional voice):** key from https://fish.audio →
     paste in **Voice Studio**, preview free voices, pick the default
     (default: *neel*). Without it, the phone's Android voice speaks.
5. **Grant only the permissions you want** (table below). Each one
   unlocks one feature; denying it does not break chat.
6. **Talk or type.** Try "Itachi, briefing sunao", "Itachi, activate
   Rinnegan", or "Itachi, yaad rakhna meri favourite colour crimson hai".

Never share API keys in chats, screenshots, or issues. Keys are masked
in the UI after saving; rotate a key on the provider site if it leaks.

## Features (0.5.3)

- **Futuristic minimalist UI + eye:** black-and-crimson HUD, rotating
  Sharingan / Rinnegan eye with transformation glow, voice eye-switch,
  separate animation toggles for main window and floating mini-eye
  popup, customization/presets, Reset to Default, real phone telemetry
  (battery/storage/RAM where Android exposes it — never fake numbers).
- **Voice:** Android speech recognition (Hinglish-friendly input),
  activation flow ("Itachi activate" / "Itachi deactivate"), Fish Audio
  spoken replies with Android-voice fallback, text replies always shown.
- **Chat:** Groq + Gemini with multiple keys, per-agent models,
  automatic provider fallback, streaming where supported, honest errors
  (no key / bad key / offline / quota) instead of fake replies.
- **Vision — photo "ye kya hai":** attach or take a photo and ask
  *"Itachi, ye kya hai?"*; Gemini vision answers in the cloud using
  your Gemini key. Without a Gemini key, vision is honestly blocked.
  **The image is never stored by ITACHI** — it is used for that one
  request only (see Privacy).
- **Deep phone integration:** Do Not Disturb, brightness, volume,
  flashlight/torch, alarms, reminders, floating mini eye, and
  accessibility **global actions** (Back, Home, Recents, notifications
  shade, Quick Settings, lock screen, screenshot where Android supports
  them). Each control needs its matching permission and fails honestly
  with instructions when it is missing. Accessibility is used for
  global actions only — not reading screen content, not tapping/typing
  in other apps in 0.5.3.
- **Long-term memory (SQLite):** facts, preferences, tasks, and
  conversation recall in a local SQLite database on the phone. Ask
  "yaad rakhna …" to store and "maine kya bola tha …?" to recall.
  Memory never syncs to a PC or server; relevant snippets are included
  as context in cloud chat requests. Never store secrets in memory.
- **Reminders / briefing:** real Android alarms + notifications
  (exact when allowed, re-armed after reboot), planner briefing from
  local data.
- **Website security check (light):** HTTPS/TLS reachability +
  security-headers check from the phone; PARTIAL verdict with no
  invented score when headers cannot be read.
- **Honest PC-only limits:** PC control / companion, Computer Use,
  Playwright browser agent, PC file jail, full cybersecurity tooling,
  calendar/email, and Supabase sync need the desktop build (or Remote).
  On Standalone they answer with a clear message instead of faking it.

## Permissions — honest table

Requested only when the matching feature is used. Change any choice in
Android Settings → Apps → ITACHI → Permissions, or Special app access
for the special ones.

| Permission | Why | If denied |
|---|---|---|
| Microphone (`RECORD_AUDIO`) | Voice input / speech recognition | No voice input; typing works |
| Notifications (`POST_NOTIFICATIONS`) | Reminder/alarm notifications | Reminders may be silent/invisible |
| Display over other apps (`SYSTEM_ALERT_WINDOW`) | Floating mini-eye popup | No floating eye; in-app UI fine |
| Accessibility service | Global actions: Back, Home, Recents, shade, Quick Settings, lock, screenshot (supported versions) | No voice global actions. Only you can enable it: Settings → Accessibility → Installed apps → ITACHI |
| Do Not Disturb access | DND on/off by voice | DND commands fail with instructions |
| Write system settings (`WRITE_SETTINGS`) | Brightness by voice | Brightness commands fail with instructions |
| Camera (`CAMERA`) | Photo capture for vision; torch on phones that gate flash behind camera | No in-app capture / possibly no torch; image attach may still work |
| Internet / network state | Groq/Gemini/Fish cloud calls, update check | No cloud replies/vision/voice; local features work |
| Exact alarms (`SCHEDULE_EXACT_ALARM`) | Precise reminder/alarm timing | Reminders can be delayed by battery rules |
| Run at boot (`RECEIVE_BOOT_COMPLETED`) | Re-arm reminders after reboot | Pre-reboot reminders may not fire; some OEM skins also need Autostart |

Accessibility is powerful: enable it only for the official APK, only if
you want voice global actions, and turn it off any time. Its 0.5.3
behaviour is NOT TESTED on physical hardware yet.

## Voice command examples (Hinglish)

- "Itachi activate" / "Itachi deactivate"
- "Itachi, activate Rinnegan" / "Sharingan activate kar do"
- "Itachi, popup on kar do" / "mini eye band kar do"
- "Itachi, aaj ka briefing sunao" / "system status batao"
- "Itachi, yaad rakhna meri favourite colour crimson hai"
- "Itachi, maine kal kya bola tha project ke baare me?"
- "Itachi, ye kya hai?" *(with a photo)*
- "Itachi, is photo me kya dikh raha hai?"
- "Itachi, DND on kar do" / "DND off kar do"
- "Itachi, brightness kam kar do" / "brightness full kar do"
- "Itachi, volume badha do" / "volume mute kar do"
- "Itachi, torch on kar do" / "flashlight band kar do"
- "Itachi, kal subah 7 baje ka alarm laga do"
- "Itachi, 10 minute me paani peene ka reminder laga do"
- "Itachi, back jao" / "home screen kholo" / "recent apps dikhao"
- "Itachi, notification shade kholo" / "screenshot le lo"
- "Itachi, quiet mode on kar do" / "tum kya kya kar sakte ho?"

## How it works

- The desktop UI (`static/`) is bundled into the APK (`assets/www`),
  with `local-core.js` injected before `app.js`.
- `local-core.js` answers `/api/*` calls **on-device**: health/status
  (real phone RAM/storage/battery), settings + UI customization,
  SQLite-backed memory and conversation recall, tasks/reminders,
  planner briefing, agents, providers (masked keys), gateway modes,
  usage, update check (GitHub Releases), backup bundle, phone controls,
  and voice commands (eye switch, animation, popup, remember, reminder,
  briefing, DND, brightness, volume, torch, alarm, global actions, …).
- **Chat** goes straight from the phone to your provider: Groq and
  Gemini are pre-seeded — paste your free keys and press **Self-test**.
  Fallback chain, streaming (SSE for OpenAI-compatible providers),
  Hinglish persona (Cyber Franky), and saved-memory context included.
  No local LLM is bundled or downloaded.
- **Vision** sends the attached/captured image to Gemini for that one
  request; the image is not persisted by ITACHI.
- **Voice:** mic uses Android speech recognition; replies speak with
  Fish Audio (default voice *neel*) when a Fish key is saved, otherwise
  the phone's Android voice. One voice API rule kept: Fish only, and
  voice selection is independent of chat-model selection.
- **Reminders** are real Android alarms + notifications (exact when
  allowed, re-armed after reboot).
- **Mini eye:** in-app popup plus optional floating overlay eye
  (drag to move, tap to open ITACHI, long-press to dismiss).

Security note: the bundled page runs with
`allowUniversalAccessFromFileURLs` so it can call provider APIs
directly from the `file://` origin. Only the APK's own bundled UI is
loaded in the WebView; external links open in the phone browser.

## Privacy

- **No ITACHI server or account.** Cloud requests go directly from the
  phone to Groq / Gemini / Fish Audio with your own keys, under those
  providers' policies.
- **Keys:** stored encrypted with an Android Keystore AES-256-GCM key —
  never in WebView storage, never in logs, masked in UI, sent only to
  their own provider when you chat / use vision / speak.
- **Images:** never stored by ITACHI; sent to Gemini for the single
  vision request. Do not send IDs, documents, or private photos to
  cloud vision unless you accept that processing.
- **Memory:** SQLite on this phone only; not synced anywhere. Relevant
  snippets ride along as chat context to your provider. Do not store
  passwords, OTPs, PINs, or banking details.
- **Microphone:** Android speech recognition may be processed by
  Google's service depending on phone/settings. ITACHI sends reply text
  to Fish Audio for spoken replies.
- **Uninstall** removes app data, including keys and memory
  (`allowBackup=false`). Export a backup first if you want to keep it.

## Updates

Settings → About → **Check for updates** reads the official GitHub
Releases. To update, download the new Standalone APK and install it
**over** the existing app — do not uninstall first, so keys, memory,
settings, and reminders are preserved. Verify the release SHA-256
checksum when published. A signature-mismatch refusal means stop and
check the APK source; do not force-install with third-party tools.

## Troubleshooting

- **Install blocked / "App not installed":** allow Install unknown apps
  for the exact browser/file manager used; re-download from the
  official release; check free storage. Signature mismatch with an old
  install: back up, uninstall old, install fresh (deletes local data).
- **Self-test fails / no chat:** key pasted completely, internet on,
  provider quota not exhausted, key still active on the provider site.
- **Text-only replies:** add a Fish key in Voice Studio; otherwise
  check Android TTS, media volume, silent/DND mode.
- **Mic not hearing:** allow Microphone permission; close other mic
  apps; recognition quality varies by phone (NOT TESTED physically).
- **Vision blocked:** add a Gemini key (Groq alone cannot do vision)
  and allow Camera for in-app capture, or attach an existing image.
- **No floating eye:** allow Display over other apps (+ Autostart on
  some OEM skins), then run the popup command again.
- **DND / brightness fails:** grant DND access / Modify system
  settings; disable auto-brightness if the value snaps back.
- **Global actions do nothing:** enable the ITACHI accessibility
  service manually; screenshot/lock actions vary by Android version.
- **Reminder late/missing:** allow Notifications + exact alarms,
  exempt ITACHI from battery optimization, allow Autostart where the
  OEM requires it. Keep the clock app as backup for critical alarms
  until physical validation is done.
- **Torch fails:** allow Camera permission; close other camera apps.
- **Download link 404:** v0.5.3 release not published yet — check the
  official Releases page; never use third-party APK sites.

## Honest limits (phone ≠ PC, and NOT TESTED)

PC-only features answer with a clear message instead of faking:
laptop companion / PC control, Computer Use screen control,
Playwright browser agent, PC file jail, full cybersecurity tooling,
calendar/email integrations, Supabase sync. Data (memory, tasks,
settings, conversations) lives only on this phone — use the backup
bundle export to move it.

Physical validation for 0.5.3 is pending: real-phone install, mic and
activation flow, Fish playback, overlay, accessibility actions, DND,
brightness, volume, torch, alarms across reboot, camera vision, long
SQLite recall, battery use, and OEM differences are all **NOT TESTED**
on hardware. Automated checks do not replace that.

## Build

```bash
export JAVA_HOME=~/workspace/android-toolchain/jdk
export ANDROID_HOME=~/workspace/android-toolchain/sdk
./build-apk.sh
# -> ../../release/ITACHI-0.5.3-Android-Standalone.apk
```

Needs JDK 17+ and Android SDK build-tools 34.0.0 + android-34.
No Gradle.

## Install (short version)

Copy the APK to the phone, tap it, allow "Install unknown apps" for
your file manager/browser, open ITACHI, paste Groq/Gemini keys
(Fish optional for voice), Self-test, talk. Full guide:
[docs/ANDROID.md](../../docs/ANDROID.md) and
`ANDROID-STANDALONE-INSTALL.txt` in this folder.
