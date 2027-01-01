<p align="center"><img src="docs/assets/banner.png" alt="ITACHI — Created by Cyber Franky" width="100%"></p>

<h1 align="center">ITACHI</h1>
<h3 align="center">Created by Cyber Franky</h3>
<p align="center"><b>Your Intelligence. Your Control. No Limits.</b></p>
<p align="center">A voice-first personal AI operating system for your PC and Android phone — talk to it, and it does the work.</p>
<p align="center"><b>New in 0.8.4: daily lab round 9 — OAuth redirect_uri parser-differential bypass (userinfo/suffix-host tricks vs naive substring allowlists, code/token delivered to attacker host, baseline-rejected proof) + SSRF redirect-to-internal bypass (direct internal fetch blocked, redirector bounce returns internal marker/flag), endpoints /api/pentest-pro/lab/oauth-redirect-bypass and /ssrf-redirect-bypass; validated on LOCAL 127.0.0.1 vulnerable+clean labs only (clean = zero false positives), real TryHackMe/Hack The Box engine proof still pending. Earlier 0.8.3: daily lab round 8 — JWT kid header injection (kid path traversal to /dev/null, empty-key forged admin token, baseline-rejected proof) + CRLF response-header injection (canary Set-Cookie split proof), endpoints /api/pentest-pro/lab/jwt-kid-injection and /crlf-header-injection; validated on LOCAL 127.0.0.1 vulnerable+clean labs only (clean = zero false positives), real TryHackMe/Hack The Box engine proof still pending. Earlier 0.8.2: Mangekyou Sharingan geometry corrected to the owner reference — long sharp sickle blades reaching the disc edge, fat merged centre, red centre dot with no black ring, thin inner ring, bright-red disc with 3D depth (radial iris shading, blade shadow/bevel, glass gloss, rim shadow; geometry unchanged). Earlier 0.8.1: Mangekyou redrawn as clean exact vector geometry (scripts/make_mangekyou.py, static/assets/mangekyou.svg) — one connected black three-blade pinwheel at exact 120-degree rotations, flat crimson disc, thin inner ring, small red centre dot; readable at floating-widget size, same artwork across dashboard hero, sidebar, favicon, README and native floating eye. Earlier 0.8.0: Unified UI + Mangekyou identity across dashboard hero, sidebar branding, favicon and the native floating desktop eye (same artwork embedded in Go companion, hover glow, drag, click-restore, right-click menu); layer-wise animation (idle breathing glow, listening pulse rings, thinking tick-ring/light-sweep, speaking light pulses, error amber ring) instead of whole-eye spinner rotation; 13-item sidebar, cinematic black/crimson dashboard with real CPU/RAM/provider state. Earlier 0.7.2: Final Production — provider-failure classification (quota vs rate-limit vs invalid key, secret-redacted), DB backup restore verification (integrity + restore + row-count match, corrupted rejected untouched), lab benchmark tiers beginner→expert (SIM reasoning coverage, not real-lab proof), perf measured VM startup 1.79s idle RAM 69MB. Earlier 0.7.1: Final Master Mission — hardcore lab mode (attack-surface, hypotheses skipping tried approaches, progressive hints, evidence-gated confirmation, docs/FINAL_*.md). Earlier 0.7.0: full feature completion (docs/FEATURE_COMPLETION_070.md) — lab round 7 stored/reflected/blind XSS distinction + WebSocket authz, backend wake-phrase gate, agent run verification, backup bundle SHA-256 integrity (tamper rejected). Earlier 0.6.5: Sprint A audit docs (docs/BASELINE_AUDIT.md, docs/FEATURE_PARITY_MATRIX.md), dead-control audit clean (100/100 handlers wired), lab checks round 6 — CSV injection, MFA logic, subdomain takeover. Earlier 0.6.4: 25MB request-body limit, CI release-gate+secret scan, feature matrix + measured perf (docs/FEATURE_MATRIX_064.md). Earlier 0.6.3: release-truth gate — canonical VERSION source, generated RELEASE_STATUS.md, honest platform table, scope expiry/metadata tests. Earlier 0.6.2: professional design tokens, eye animation lifecycle (hidden stops loop), mini-window state contract, truthful feature-status API, deny-by-default scope authorization. Linux desktop release; Android/Windows packages lag older versions (see release notes). Earlier 0.5.16: lab gaps round 3 — downloadable archive unzip + JSON/config parse (in-memory, zip-slip flagged, secrets redacted), image OCR OSINT in scan, LLM prompt-injection canary check, reverse-proxy 502/503/504 retry with session preserved, VPN IP/CIDR scope + direct (no env-proxy) pentest traffic. ITACHI engine itself run via API against local lab: archive/OCR/LLM findings + flags captured. Plus 0.5.15: TryHackMe lab gaps round 2 — IDOR id enumeration + data extraction, case-variant registration bypass, SIEM log parsing (brute-force burst, SQLi/XSS/traversal in logs), API TRACE/debug-endpoint misconfig, dependency-confusion scan, token/secret leak scan (redacted), User-Agent access bypass, lab lifecycle state save/resume (secrets scrubbed). Local-lab equivalents all solved. Plus 0.5.14: Pentest Pro — 22-phase methodology, exploit verification (no proof = not confirmed), browser DAST (Playwright login crawl), SAST secrets/taint, wildcard subdomain enum, optional nmap/nuclei/ffuf/sqlmap orchestration, CVE lookup, resumable scans, chat during scan, severity filter, branded PDF, hard-lab benchmark scorecard. Plus TryHackMe gaps: form auto-discovery, JS endpoint extraction, register→login→cookie flow, Jinja cycler SSTI + pickle payload generators, weak-key response-length brute, isadmin priv-param fuzz, flag regex. OWASP Insecure Data + Broken Access lab equivalents solved 100%. Research/gap matrix: docs/RESEARCH_PENTEST_0514.md. Plus 0.5.13: HTB lab-ops gaps fixed — cookie jar persist per target + POST JSON reuse, CRUD API PUT/DELETE workflow, MySQL client session + query parsing, interactive telnet/SSH prompt handling, SQLi specific-user verify, target spawn/expiry lifecycle, flag extraction (lab-validated). Plus 0.5.12: Pentesting Technique Library + self-learning — lab learnings (TryHackMe/Hack The Box) as reusable techniques (OSINT, enumeration, SMB/SSH, directory discovery, command injection, LFI/SSTI, priv-esc checklist, weak-crypto, IDOR/access control), engine gap probes added after running ITACHI itself against local labs, scan outcomes recorded so useful techniques rank higher next time, bug-bounty + lab report formats. Authorized scope only. Plus 0.5.11: Authenticated Bug Bounty Mode — program scope import, login/session import (Cookie/HAR/Burp, encrypted, never in reports), two test accounts A/B, authenticated crawl and logic tests (IDOR, access control, CSRF, JWT, CORS, GraphQL, SQLi/XSS, price tamper) with bug-bounty-style CVSS report. Lab-validated, see docs/BUG_BOUNTY_LAB_MATRIX.md. Plus updater redirect fix — Download & install follows GitHub 302 redirects safely. On 0.5.9 or older download 0.5.10 once manually, then in-app updates work. Plus simple navigation — only Home, Chat, Voice, Tools, Settings in the sidebar; everything advanced lives in Tools, Settings has API Keys / Voice / Appearance / Phone-PC / About & Updates / Advanced tabs with search. No feature, customization or eye style was removed. Plus Fish Audio scope fix</b> — voice preview/self-test no longer call a scope-limited Fish key invalid. Preview uses the TTS endpoint (reference_id + s3-pro-free); a 403 now explains the missing permission. <b>Fish key setup:</b> create/edit the key on <b>fish.audio</b> (not fish.ai) and enable <b>Text to Speech (tts:write)</b> + <b>Voice Models read (models:read)</b>, or use a Classic key. billing:read is optional (warning only). Plus every platform on one version, Calendar/Email connect, Colab Auto brain. Android Standalone full ITACHI on your phone, no PC needed. <a href="docs/ANDROID.md">Android guide</a></p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-0.8.4-crimson">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS%20%7C%20Android-black">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-purple">
  <img alt="Tests" src="https://img.shields.io/badge/tests-see%20RELEASE_STATUS.md-brightgreen">
</p>

<p align="center"><img src="docs/assets/demo.gif" alt="ITACHI demo" width="640"></p>

<p align="center"><img src="static/assets/mangekyou.png" alt="ITACHI Mangekyou Sharingan" width="220"></p>
<p align="center"><i>The redesigned Mangekyou Sharingan — dashboard, sidebar and floating desktop eye share this artwork.</i></p>

---

## What is ITACHI?

ITACHI is a downloadable AI assistant for desktop and Android with a tactical
black-and-crimson HUD interface, a rotating Sharingan / Rinnegan eye core, and
full voice control. Say **"Itachi activate"** and it listens. Say **"Itachi
deactivate"** and it sleeps. On desktop, everything — apps, files, browser,
system settings, security audits, reminders, code — can be driven by voice,
hands-free. On Android, the **Android Standalone** app (package version lags desktop; check release assets) runs the full ITACHI on
the phone itself: voice chat, photo vision, deep phone controls, and
long-term memory, with no PC or server needed.

> **No local LLM — cloud by design.** ITACHI does not run or download a
> local model on your phone or PC. Chat runs in the cloud on your own
> **Groq / Gemini** keys, photo vision on **Gemini**, and spoken voice on
> **Fish Audio** (the only voice API; phone voice is the Android fallback).
> Memory, settings, reminders, and phone controls stay on the device. A
> local model would cost gigabytes of storage, heavy RAM/CPU, slow replies,
> and battery drain — ITACHI stays small and fast instead. The honest
> trade-off: chat, vision, and Fish voice need internet.

> **Honest status:** ITACHI is a personal project by Cyber Franky, actively
> developed and tested in automated environments. Physical validation on real
> hardware (microphone, wake word, Windows runtime, and the 0.5.4 Android
> Standalone app on a real phone) is ongoing — Android 0.5.4 is **NOT TESTED
> on a physical phone yet**; see [docs/ANDROID.md](docs/ANDROID.md) and
> [Roadmap](#roadmap). Itachi / Sharingan / Rinnegan are third-party IP; this
> is a fan-made personal project, not affiliated with the rights holders.

## Screenshots

| Dashboard | Rinnegan mode |
|---|---|
| ![Dashboard](docs/assets/dashboard.png) | ![Rinnegan](docs/assets/rinnegan.png) |

| Mini popup eye | Settings & customization |
|---|---|
| ![Mini popup](docs/assets/mini-popup.png) | ![Settings](docs/assets/settings.png) |

| Website Pentest | Android Standalone |
|---|---|
| ![Pentest](docs/assets/pentest.png) | ![Android Standalone](docs/assets/android-standalone.png) |

| Android Phone Control | Android Vision |
|---|---|---|
| ![Phone Control](docs/assets/android-phone-control.png) | ![Vision](docs/assets/android-vision.png) |

| Android Offline Utilities & Themes | Android Dashboard 0.5.4 |
|---|---|
| ![Utilities](docs/assets/android-utilities.png) | ![Dashboard](docs/assets/android-054-dashboard.png) |



## Features

### Voice — real, hands-free
- **Activation state machine:** OFF / SLEEP (only hears "Itachi activate") /
  LISTENING continuous conversation with barge-in (interrupt it mid-sentence)
- **One voice API:** Fish Audio text-to-speech with free-voice picker —
  preview voices and select your default (default: *neel*)
- **Multiple chat AIs:** Groq, Gemini and other providers, multiple keys,
  per-agent models, automatic fallback
- Speaks your name, adapts tone to your mood, remembers conversations,
  asks when unsure instead of guessing, apologizes and fixes mistakes

### Voice commands (A to Z)
Apps and VS Code projects, files, browser, terminal (risk-tiered T0–T3),
volume / brightness / Wi-Fi / Bluetooth, screenshot and photo vision,
clipboard, media, reminders, memory, briefings, translation, read-aloud,
game / work / quiet modes, UI and eye-style switching
("Itachi, activate Rinnegan"), security scans, form filling (submit only
with your approval), shopping comparison, code writing and running,
course help, expense tracking, health reminders — and multi-command
sentences ("open VS Code and play music").

### Android Standalone (older 0.5.15 APK; features since 0.5.4) — full ITACHI on the phone
- **No PC, no server, no local LLM:** chat via your Groq/Gemini keys,
  vision via Gemini, voice via Fish Audio (Android voice fallback) —
  cloud by design, keys added once and stored encrypted on the phone
- **Vision:** attach or take a photo and ask *"Itachi, ye kya hai?"* —
  Gemini analyses it in the cloud; **the image is never stored** by ITACHI
- **Deep phone integration:** Do Not Disturb, brightness, volume,
  flashlight, alarms, reminders, floating mini eye, and accessibility
  global actions (Back, Home, Recents, notifications shade, Quick
  Settings, lock screen, screenshot where Android supports them) —
  each behind its own honest permission, failing clearly if denied
- **Long-term memory:** SQLite memory + conversation recall on the phone
  only — "yaad rakhna …" to store, "maine kya bola tha …?" to recall
- **Futuristic minimalist UI:** black-and-crimson HUD, rotating
  Sharingan / Rinnegan eye, separate main/popup animation toggles,
  customization and presets, real phone telemetry — never fake numbers
- **Permissions done right (Android 13+):** notifications, mic, camera,
  Bluetooth, overlay, exact alarm, DND and battery access each get a clear
  rationale first, then the system dialog or the exact settings screen —
  denied permissions fail honestly, never crash the app
- **Battery-friendly:** no wake-lock, no foreground service; the floating
  eye pauses on screen-off / battery saver / Doze, reminders use exact
  alarms when allowed and honest inexact fallback otherwise
- **System toggles:** flashlight, DND, Wi-Fi and Bluetooth by voice or tap
  (Android restricts direct Wi-Fi/Bluetooth switching on newer versions —
  ITACHI opens the system panel and says so, never fakes success)
- **Floating eye button:** draggable over every app, snaps to the edge,
  tap to open ITACHI, long-press to talk, drag to the bottom to hide
- **Offline utilities (no internet, no key):** calculator
  ("calculate 20 percent of 150"), unit converter ("convert 5 km to
  miles"), notes and reminders/tasks in SQLite on the phone
- **Red/black themes:** Crimson Dark, OLED Black, Blood Red, Midnight Red,
  Dim Dark, High Contrast Dark + crimson loading glow — the approved
  Sharingan eye never changes with the theme
- Full setup, permissions table, Hinglish voice examples, privacy and
  troubleshooting: **[docs/ANDROID.md](docs/ANDROID.md)**.
  Physical-phone validation is **NOT TESTED** yet — no fake claims

### Cybersecurity
- **One-click Website Pentest:** enter a URL, press START SECURITY AUDIT —
  13 coordinated agents, live progress, HTML + PDF report with score,
  CVSS / CWE / OWASP mapping
- SSRF / DNS-rebinding protection, TLS verification, false-positive control
  (reflected XSS is never "confirmed" without execution proof)
- Authorization allowlist, passive by default, rate-limited, destructive
  actions disabled, scope enforced outside the LLM

### Interface & customization
- Rotating Sharingan / Rinnegan eye with transformation glow effect,
  separate animation toggles for main window and mini popup
- Mini floating eye popup when the main window closes — click to reopen
- Full UI customization: accent, glow, wallpaper (built-in + your upload),
  eye size/speed, panel blur, fonts, sidebar, density — with presets
  (Default ITACHI, OLED Stealth, Gold Focus, Cyan Cyber, Minimal)
  and one-click Reset to Default
- Live telemetry from real system data — never fake numbers

### System
- **In-tool updates:** Settings → About → Check for updates. Your API keys,
  settings and memories are preserved across updates (verified by test)
- Lightweight Go companion for PC control (idle ~10 MB RAM), tray icon,
  emergency stop, hash-chained action history
- Backup / restore, voice shortcuts, scheduled voice tasks, routine learning
- Permission tiers: READ / CONTROL / MODIFY / ELEVATED / DESTRUCTIVE —
  destructive actions always ask first

## Install

Current release: **0.8.4 (Linux only)**. See [RELEASE_STATUS.md](RELEASE_STATUS.md)
for the generated, honest platform table. Older Windows/macOS/Android
artifacts below are **not current** and are labelled with their real version.

| Platform | Latest artifact | Status |
|---|---|---|
| Linux x86_64 | [.deb](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.8.4/itachi_0.8.4_amd64.deb) · [tar.gz](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.8.4/ITACHI-0.8.4-Linux-App.tar.gz) | Current (AppImage/.deb/tar.gz built 0.8.4); automated tests PASS, physical laptop NOT TESTED |
| Windows | [0.5.8 Setup.exe (older)](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.8/ITACHI-0.5.8-Setup.exe) | NOT built for 0.8.4 (no makensis in build env); physical NOT TESTED |
| macOS | [0.5.8 zip (older)](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.8/ITACHI-0.5.8-macOS.zip) | NOT built for 0.8.4; unsigned; physical NOT TESTED |
| Android Standalone | [0.5.15 APK (older)](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.15/ITACHI-0.5.15-Android-Standalone.apk) | NOT built for 0.8.4 (no Android SDK); physical phone NOT TESTED |
| Android Remote | [0.5.15 APK (older)](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.15/ITACHI-0.5.15-Android-Remote.apk) | NOT built for 0.8.4; physical phone NOT TESTED |

> Never install ITACHI APKs from third-party sites — only from
> [Releases](https://github.com/vanshkhandekar/ITACHI/releases) here.

> Windows/macOS/Android builds are unsigned (SmartScreen: *More info → Run
> anyway*; Gatekeeper: right-click → *Open*) and their runtime on real
> devices is still being validated — no fake claims. First launch on
> desktop needs Python 3.10+ and internet for one-time setup.

### Linux (Arch / Ubuntu / Debian / Fedora)
1. Download `ITACHI-0.8.4-Linux-App.tar.gz` (or the `.deb`) from
   [Releases](https://github.com/vanshkhandekar/ITACHI/releases/latest).
   AppImage ITACHI-0.8.4-x86_64.AppImage also in release; existing
   installs update in-tool from the tar package.
2. Extract and run the installer once:
   ```bash
   tar -xzf ITACHI-0.8.4-Linux-App.tar.gz
   cd ITACHI-0.8.4-Linux-App && ./install.sh
   ```
3. It creates a desktop icon and opens its own app window
   (no browser URL needed).
4. Add your keys: Model Manager (Groq / Gemini) and Voice Studio
   (Fish Audio). Keys stay on your machine, encrypted at rest.

A `.deb` package and a Linux tarball are also attached to each release.

### Windows
Download the older `ITACHI-0.5.8-Setup.exe` (Windows not built for 0.6.4) and double-click. It installs to your
user folder, creates Desktop and Start Menu icons, registers an
uninstaller, and launches ITACHI. Your data and API keys are preserved
on reinstall. Unsigned build: SmartScreen may warn — *More info → Run
anyway*. A portable zip is also attached to the release.

### macOS
Download the older `ITACHI-0.5.8-macOS.zip` (macOS not built for 0.6.4), unzip, drag `ITACHI.app` to
Applications, then right-click → *Open* the first time (unsigned app,
Gatekeeper). Intel and Apple Silicon companion binaries are included.

### Android

Two APKs, both installable side by side. Full Standalone guide:
**[docs/ANDROID.md](docs/ANDROID.md)**.

- **ITACHI Standalone 0.5.15 (older)** (`ITACHI-0.5.15-Android-Standalone.apk`) —
  the full ITACHI on your phone, no PC needed, **no local LLM** (cloud
  Groq/Gemini chat, Gemini vision, Fish Audio voice by design):
  futuristic minimalist HUD, Sharingan/Rinnegan eye, photo vision
  ("ye kya hai", image never stored), deep phone integration
  (DND / brightness / volume / flashlight / alarm / reminders /
  accessibility global actions), SQLite long-term memory + conversation
  recall, floating mini eye, customize/presets, and a light security
  check. Keys are stored encrypted in the Android Keystore.
  **NOT TESTED on a physical phone yet.**
- **ITACHI Remote** (`ITACHI-0.5.15-Android-Remote.apk`) — control your
  laptop from the phone: connect with your PC's ITACHI address + token
  (same Wi-Fi), then voice commands, eye switch, apps/files/system,
  screenshot, pentest and emergency stop, all from the phone.

**Standalone setup, step by step:**

1. Download `ITACHI-0.5.15-Android-Standalone.apk` from the table above
   (on the phone, or copy it over by USB/Drive/message).
2. Tap the APK. If Android blocks it, tap **Settings** on the prompt and
   allow **Install unknown apps** for that browser/file manager, then
   tap **Install**. Only continue past Play Protect warnings for the
   official release file. You can turn "Install unknown apps" off again
   afterwards.
3. Open ITACHI and allow **Notifications** when asked (for reminders).
4. Add your free keys **once** in AI Model Manager / Providers & Models:
   **Groq** (console.groq.com → API Keys) and **Gemini**
   (aistudio.google.com → Get API key; required for vision) — paste each
   key on its card, **Add key**, then **Self-test**. Optional voice:
   paste a **Fish Audio** key in Voice Studio and pick a free voice
   (default *neel*); without it, the phone's Android voice speaks.
5. Grant only the permissions you want (table below), then talk or type:
   "Itachi, briefing sunao" · "Itachi, activate Rinnegan" ·
   "Itachi, yaad rakhna meri favourite colour crimson hai".

**Permissions — honest table** (each unlocks one feature; denying it
does not break chat):

| Permission | Why | If denied |
|---|---|---|
| Microphone | Voice input | Typing only |
| Notifications | Reminder/alarm notifications | Reminders may be silent/invisible |
| Display over other apps (overlay) | Floating mini-eye popup | No floating eye |
| Accessibility service | Global actions: Back, Home, Recents, shade, Quick Settings, lock, screenshot (supported versions) | No voice global actions; only you can enable it in Android Accessibility settings |
| Do Not Disturb access | DND on/off by voice | DND commands fail with instructions |
| Write system settings | Brightness by voice | Brightness commands fail with instructions |
| Camera | Photo capture for vision; torch on some phones | No in-app capture / possibly no torch |
| Internet | Groq/Gemini/Fish cloud calls, update check | No cloud replies/vision/voice; local features work |
| Exact alarms / run at boot | Precise reminders, re-armed after reboot | Reminders can be delayed or lost after reboot |

**Voice examples (Hinglish):** "Itachi, ye kya hai?" (with a photo) ·
"Itachi, DND on kar do" · "brightness kam kar do" · "volume badha do" ·
"torch on kar do" · "kal subah 7 baje ka alarm laga do" ·
"10 minute me paani peene ka reminder laga do" · "back jao" ·
"home screen kholo" · "maine kal kya bola tha project ke baare me?"

**Privacy:** no ITACHI server or account; keys encrypted in the Android
Keystore and sent only to their own provider; vision images are never
stored by ITACHI (sent to Gemini for that one request); memory and
conversation recall stay in SQLite on the phone. Never store passwords,
OTPs, or banking details in memory.

**Updates:** Settings → About → Check for updates reads official GitHub
Releases; install the new Standalone APK **over** the existing app (do
not uninstall first) to keep keys, memory, and settings. Verify the
release SHA-256 checksum when published.

Or open the dashboard in your phone browser and "Add to Home screen"
for the PWA.

## Updates

ITACHI updates itself from this repository's
[Releases](https://github.com/vanshkhandekar/ITACHI/releases):
Settings → About → **Check for updates** → **Download & install update**.
Downloads are SHA-256 verified, a rollback backup is kept, and your data,
keys and settings are never touched. See [UPDATE.md](UPDATE.md). On Android
Standalone, install the new APK over the existing app to preserve keys,
SQLite memory, and settings — see [docs/ANDROID.md](docs/ANDROID.md#updates).

## Architecture

```
Desktop app window (HUD UI) ── FastAPI backend (Python)
Mini eye popup                 Agents · Memory · Automation
System tray                    Cybersecurity engine · Updater
Go companion (PC control) ◄── outbound-only, token auth
Chat AI: Groq / Gemini / …     Voice: Fish Audio (one API)
Android Standalone: same UI on-phone, cloud AI (no local LLM),
  SQLite memory, Android system APIs for phone controls
```

Details: [ARCHITECTURE.md](ARCHITECTURE.md) ·
[docs/ANDROID.md](docs/ANDROID.md) · [docs/](docs/) ·
[VALIDATION_CHECKLIST.md](VALIDATION_CHECKLIST.md)

## Security

- Backend binds to `127.0.0.1`; non-loopback without a token refuses to start
- API keys encrypted at rest, masked in UI, never committed to this repo
- Companion: outbound-only connection, no listening port, no arbitrary shell
- Pentest: authorized targets only, SSRF/DNS/TLS protections, safe probes
- Emergency stop by button or voice, full action history
- Android Standalone: keys encrypted in the Android Keystore, vision
  images never stored, SQLite memory on-device only, feature-scoped
  permissions (mic / notifications / overlay / accessibility / DND /
  write-settings / camera) — see [docs/ANDROID.md](docs/ANDROID.md#privacy)

## Roadmap

- [x] Voice-first assistant with activation states and A-to-Z commands
- [x] Website Pentest with honest findings and reports
- [x] UI customization, eye styles, mini popup, presets
- [x] In-tool updates from GitHub Releases, data preserved
- [ ] Physical validation: Arch/KDE laptop mic, wake word, tray, popup
- [x] Android Standalone 0.5.3: vision, deep phone integration, SQLite memory (documented/built)
- [x] Android Standalone 0.5.10: Android 13+ permissions, battery optimization, system toggles, floating eye FAB, offline calculator/converter/notes, red/black themes, SQLite reminders (documented/built)
- [ ] Physical validation: Android Standalone 0.5.10 on a real phone (NOT TESTED yet)
- [x] Windows / macOS / Android one-click packages (runtime validation on real devices pending)
- [ ] Android PWA notifications
- [ ] Go companion hardening items

## FAQ

**Is it free?** Yes. ITACHI itself is free; chat/voice providers have free
tiers (Groq, Gemini, Fish Audio free model).

**Where do my API keys go?** Only on your machine, encrypted. They are
never uploaded to this repo and survive updates.

**Does it listen all the time?** Only in SLEEP mode for the activation
phrase, and you can fully disable the microphone in settings.

**Can it do my course/exam for me?** It will navigate, read, summarize and
practice with you. Graded exams/certifications are yours to take — ITACHI
prepares you, it does not impersonate you.

**Does Android Standalone run a local AI model?** No — by design there is
no local LLM. Chat is cloud Groq/Gemini, vision is cloud Gemini, voice is
cloud Fish Audio (Android voice fallback), all with your own free keys
added once. Memory, reminders, and phone controls run on the phone.

**Where does my Android data live?** Keys encrypted in the Android
Keystore; memory/conversation recall in SQLite on the phone only; vision
images are never stored by ITACHI. Uninstalling removes local data.

**Android troubleshooting?** Install blocks, Self-test failures, mic,
vision, overlay, DND/brightness, accessibility actions, reminders, and
torch are covered in [docs/ANDROID.md](docs/ANDROID.md#troubleshooting).

## License

[MIT](LICENSE) © Cyber Franky. Fan-made personal project; Itachi,
Sharingan and Rinnegan belong to their respective rights holders.

---

<p align="center"><b>ITACHI — Created by Cyber Franky</b><br>
Your Intelligence. Your Control. No Limits.</p>
