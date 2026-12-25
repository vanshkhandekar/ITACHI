<p align="center"><img src="docs/assets/banner.png" alt="ITACHI — Created by Cyber Franky" width="100%"></p>

<h1 align="center">ITACHI</h1>
<h3 align="center">Created by Cyber Franky</h3>
<p align="center"><b>Your Intelligence. Your Control. No Limits.</b></p>
<p align="center">A voice-first personal AI operating system for your PC — talk to it, and it does the work.</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-0.5.1-crimson">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS%20%7C%20Android-black">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-purple">
  <img alt="Tests" src="https://img.shields.io/badge/tests-~400%20passing-brightgreen">
</p>

<p align="center"><img src="docs/assets/demo.gif" alt="ITACHI demo" width="640"></p>

---

## What is ITACHI?

ITACHI is a downloadable desktop AI assistant with a tactical black-and-crimson
HUD interface, a rotating Sharingan / Rinnegan eye core, and full voice control.
Say **"Itachi activate"** and it listens. Say **"Itachi deactivate"** and it
sleeps. Everything — apps, files, browser, system settings, security audits,
reminders, code — can be driven by voice, hands-free.

> **Honest status:** ITACHI is a personal project by Cyber Franky, actively
> developed and tested in automated environments. Physical validation on real
> hardware (microphone, wake word, Windows runtime) is ongoing — see
> [Roadmap](#roadmap). Itachi / Sharingan / Rinnegan are third-party IP; this
> is a fan-made personal project, not affiliated with the rights holders.

## Screenshots

| Dashboard | Rinnegan mode |
|---|---|
| ![Dashboard](docs/assets/dashboard.png) | ![Rinnegan](docs/assets/rinnegan.png) |

| Mini popup eye | Settings & customization |
|---|---|
| ![Mini popup](docs/assets/mini-popup.png) | ![Settings](docs/assets/settings.png) |

| Website Pentest | Mobile |
|---|---|
| ![Pentest](docs/assets/pentest.png) | ![Mobile](docs/assets/mobile.png) |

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

One-click downloads (latest release):

| Platform | Download | Install |
|---|---|---|
| Linux | [AppImage](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.1/ITACHI-0.5.1-x86_64.AppImage) | `chmod +x` once, double-click |
| Windows | [Setup.exe](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.1/ITACHI-0.5.1-Setup.exe) | Double-click, desktop icon appears |
| macOS | [ITACHI.app zip](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.1/ITACHI-0.5.1-macOS.zip) | Unzip, drag to Applications, right-click → Open |
| Android (Standalone) | [APK](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.2/ITACHI-0.5.2-Android-Standalone.apk) | Tap to install — full ITACHI on the phone, no PC needed |
| Android (Remote) | [APK](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.2/ITACHI-0.5.2-Android-Remote.apk) | Tap to install — control your laptop from the phone |

Portable/alternate builds: [Windows zip](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.1/ITACHI-0.5.1-Windows-Portable.zip) ·
[Linux .deb](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.1/itachi_0.5.1_amd64.deb) ·
[Android PWA guide](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.1/ITACHI-0.5.1-Android-PWA.zip) ·
[SHA-256 checksums (desktop)](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.1/ITACHI-0.5.1-SHA256SUMS.txt) ·
[SHA-256 checksums (Android)](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.2/ITACHI-0.5.2-SHA256SUMS.txt)

> Windows/macOS/Android builds are unsigned (SmartScreen: *More info → Run
> anyway*; Gatekeeper: right-click → *Open*) and their runtime on real
> devices is still being validated — no fake claims. First launch on
> desktop needs Python 3.10+ and internet for one-time setup.

### Linux (Arch / Ubuntu / Debian / Fedora)
1. Download `ITACHI-0.5.1-x86_64.AppImage` from
   [Releases](https://github.com/vanshkhandekar/ITACHI/releases/latest)
2. One-time permission, then double-click:
   ```bash
   chmod +x ITACHI-0.5.1-x86_64.AppImage
   ```
3. Double-click the file — it installs itself, creates a desktop icon,
   and opens its own app window (no browser URL needed).
4. Add your keys: Model Manager (Groq / Gemini) and Voice Studio
   (Fish Audio). Keys stay on your machine, encrypted at rest.

A `.deb` package and a Linux tarball are also attached to each release.

### Windows
Download `ITACHI-0.5.1-Setup.exe` and double-click. It installs to your
user folder, creates Desktop and Start Menu icons, registers an
uninstaller, and launches ITACHI. Your data and API keys are preserved
on reinstall. Unsigned build: SmartScreen may warn — *More info → Run
anyway*. A portable zip is also attached to the release.

### macOS
Download `ITACHI-0.5.1-macOS.zip`, unzip, drag `ITACHI.app` to
Applications, then right-click → *Open* the first time (unsigned app,
Gatekeeper). Intel and Apple Silicon companion binaries are included.

### Android
Two APKs, both installable side by side:

- **ITACHI Standalone** (`ITACHI-0.5.2-Android-Standalone.apk`) — the full
  ITACHI on your phone, no PC needed: same HUD UI, Sharingan/Rinnegan eye,
  customize/presets, chat via your own Groq/Gemini keys, Fish Audio voice
  (phone voice fallback), floating eye popup, memory, reminders and a light
  security check. Keys are stored encrypted in the Android Keystore.
- **ITACHI Remote** (`ITACHI-0.5.2-Android-Remote.apk`) — control your
  laptop from the phone: connect with your PC's ITACHI address + token
  (same Wi-Fi), then voice commands, eye switch, apps/files/system,
  screenshot, pentest and emergency stop, all from the phone.

Or open the dashboard in your phone browser and "Add to Home screen"
for the PWA.

## Updates

ITACHI updates itself from this repository's
[Releases](https://github.com/vanshkhandekar/ITACHI/releases):
Settings → About → **Check for updates** → **Download & install update**.
Downloads are SHA-256 verified, a rollback backup is kept, and your data,
keys and settings are never touched. See [UPDATE.md](UPDATE.md).

## Architecture

```
Desktop app window (HUD UI) ── FastAPI backend (Python)
Mini eye popup                 Agents · Memory · Automation
System tray                    Cybersecurity engine · Updater
Go companion (PC control) ◄── outbound-only, token auth
Chat AI: Groq / Gemini / …     Voice: Fish Audio (one API)
```

Details: [ARCHITECTURE.md](ARCHITECTURE.md) ·
[docs/](docs/) · [VALIDATION_CHECKLIST.md](VALIDATION_CHECKLIST.md)

## Security

- Backend binds to `127.0.0.1`; non-loopback without a token refuses to start
- API keys encrypted at rest, masked in UI, never committed to this repo
- Companion: outbound-only connection, no listening port, no arbitrary shell
- Pentest: authorized targets only, SSRF/DNS/TLS protections, safe probes
- Emergency stop by button or voice, full action history

## Roadmap

- [x] Voice-first assistant with activation states and A-to-Z commands
- [x] Website Pentest with honest findings and reports
- [x] UI customization, eye styles, mini popup, presets
- [x] In-tool updates from GitHub Releases, data preserved
- [ ] Physical validation: Arch/KDE laptop mic, wake word, tray, popup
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

## License

[MIT](LICENSE) © Cyber Franky. Fan-made personal project; Itachi,
Sharingan and Rinnegan belong to their respective rights holders.

---

<p align="center"><b>ITACHI — Created by Cyber Franky</b><br>
Your Intelligence. Your Control. No Limits.</p>
