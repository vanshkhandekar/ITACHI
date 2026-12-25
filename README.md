# ITACHI — personal AI operating system

**Your Intelligence. Your Control. No Limits.**

Voice-first personal AI operating system: configurable AI providers/models,
independent Voice Studio (Fish Audio — the one voice API), 12 tool-using agents, memory,
automation, ITACHI Vision, and an Arch Linux desktop companion — behind a
black + crimson HUD cockpit PWA dashboard with a canvas orb, Deep Focus mode
(crimson → gold), doctor diagnostics, dry-run PC actions, research with
sources, day planner and action replay.

> **Name note:** ITACHI is the product name (renamed 2026-12-24 from
> V.E.N.O.M. after studying the TECH GPT ITACHI / OpenSkydive reference —
> see `REFERENCE_ITACHI.md`; ideas adapted, no code/assets copied). The
> internal codename stays `venom`: folder, Python package, `VENOM_*` env
> vars and API paths are unchanged so the working backend does not break.
> Personal project name — if ever published/monetized, Itachi/Sharingan
> are third-party IP and a rename may be needed.

> **Honest status:** This is a merge-ready VENOM v1.1 core built in isolation.
> The existing JARVIS repository was not available in the build environment
> (no JARVIS code in the workspace; public GitHub only showed `resumegpt`),
> so **no existing JARVIS code was preserved or modified — because none was
> seen.** Interfaces match the described JARVIS stack (FastAPI/Python,
> Groq + Gemini first-class, optional Supabase, PWA, Arch companion) so it
> merges cleanly once the JARVIS repo/zip is provided. See `MERGE_GUIDE.md`.
> Nothing has been pushed, deployed, or connected to production.

## Run it locally (one command)

```bash
unzip venom-v1.1.zip -d ~/venom && cd ~/venom
./start.sh        # creates venv, installs deps + Chromium, starts server
# Windows: start.bat
```

Manual equivalent:

```bash
cd ~/venom
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium   # browser agent
.venv/bin/python -m app.main
```

Then open **http://127.0.0.1:8765** — dashboard + PWA (installable from the
browser menu). First steps:

1. **AI Model Manager** → pick Groq or Gemini preset → paste your new free
   API key → **Self-test** (connection + model + streaming in one click).
   Gemini preset defaults to `gemini-3-flash-preview` (live-verified
   2026-12-24 on a new-user key; `gemini-2.5-flash` 404s for new users,
   `gemini-flash-latest` may 503 under high demand — Groq is the fallback).
2. **Voice Studio** → **Fish Audio is the one voice API** (user rule: voice = ek hi API; browser voice is fallback only): paste Fish
   API key → **Test connection** (shows credit) → **Voices** to discover a
   `reference_id` (or paste one manually) → **Preview**. Mark Default.
   Browser/local voice is the automatic fallback. Model choice and voice
   choice are completely independent.
3. **Chat / Voice** → talk or type. Tool commands work even without a
   provider: `system status`, `remember: …`, paste a URL, `list files`.

Run tests:

```bash
cd ~/workspace/venom && .venv/bin/python -m pytest tests/ -q
```

## Next steps (keys + laptop)

**Keys status (2026-12-24):** Groq, Gemini and Fish Audio keys named
ITACHI are created and **live-verified PASS** from Muse (Groq
`openai/gpt-oss-120b`; Gemini `gemini-3-flash-preview`, 2.7s, old
`opensky` key deleted; Fish Hindi voice "Narration" on free
`s3-pro-free`, sample `itachi-voice-test.mp3`). Fish API balance is
unknown (balance check needs `billing:read` scope, 403) but the free
model works; no payment was added. Detail in `TEST_REPORT.md` L1–L6.
The keys live in Muse's Secure Vault for now — the laptop dashboard
still needs the same keys entered in Model Manager / Voice Studio,
then Self-test / Preview there. Do not claim the dashboard is
live-configured until that is done.

1. **Enter the keys in the dashboard** — exact Hinglish steps, signup
   URLs, free limits, which dashboard field/button to use, and error
   meanings: [`KEYS_GUIDE.md`](KEYS_GUIDE.md). Order: Groq + Gemini
   (chat, multiple APIs) → Fish Audio (the one voice API) → optional
   OpenRouter `:free` fallback. Keys go **only** into the dashboard /
   secure entry, never into chat. Copy a key from your own phone/laptop
   browser — a cloud browser's clipboard does not reach your phone.
2. **Run on the Arch laptop** — one-command setup, companion pairing,
   KDE Wayland tool checklist, doctor, stop/revoke steps:
   [`LAPTOP_SETUP.md`](LAPTOP_SETUP.md). Short version: copy the folder,
   `./start.sh`, open http://127.0.0.1:8765.

## Arch Linux companion (your laptop, only when you choose)

Dashboard → **Devices** → Pair device → copy the one-time token, then on the
laptop:

```bash
python3 companion/venom_companion.py --server http://<backend-host>:8765 --token <pairing-token>
```

Stdlib-only, allowlisted actions only (apps, volume, brightness, Wi-Fi/
Bluetooth, media, screenshot, files under home, processes, system stats),
each verified by re-reading state. No arbitrary shell — `run_command` is
deliberately not implemented in the companion and is permission-denied by
default on the backend.

## Configuration (env vars)

| Var | Default | Purpose |
|---|---|---|
| `VENOM_HOST` / `VENOM_PORT` | `127.0.0.1` / `8765` | Bind address |
| `VENOM_AUTH_TOKEN` | empty (off) | Bearer token for dashboard API. Set before LAN exposure; leave empty when merged behind JARVIS auth |
| `VENOM_SECRET_KEY` | generated `data/.secret_key` (0600) | Fernet key encrypting stored API keys |
| `VENOM_DB_PATH` / `VENOM_DATA_DIR` | `data/venom.db` | Local SQLite store |
| `VENOM_ALLOWED_DIR` | `workspace_files/` | Jail for file/coding/vision tools |
| `SUPABASE_URL` / `SUPABASE_KEY` | empty (local-only) | Optional memory sync to Supabase |

API keys are encrypted at rest (Fernet), masked in every API response
(`gsk…a1`), never logged, never sent to the frontend in full. Multiple keys
per provider rotate/fall back automatically; providers fall back in order.

## What's inside

- `app/` — FastAPI backend: `presets.py` (provider/voice registry),
  `providers.py` (OpenAI-compatible + Gemini + Anthropic clients, key
  rotation, streaming, connection/model tests), `voice.py` (edge-tts server
  TTS, Whisper STT forwarding), `agents.py` (12 agents, orchestrator,
  permissions), `tools.py`, `automation.py`, `db.py`, `crypto.py`,
  `supabase_adapter.py`, `main.py` (routes).
- `static/` — dashboard PWA (no decorative buttons; every control hits a
  real API or browser feature).
- `companion/venom_companion.py` — Arch desktop agent.
- `supabase/schema.sql` — Postgres schema for the JARVIS merge (not applied).
- `tests/` — pytest suite (36 tests).
- `app/doctor.py` — plain-words diagnostics (`python -m app.doctor`,
  `GET /api/doctor`, Settings card). `app/vision.py` — ITACHI Vision
  (explicit-trigger, ask-first, memory-only screenshots). `app/planner.py`
  — rule-based day planner (AI-enhanced only with a configured provider).
- Docs: `ARCHITECTURE.md`, `RESEARCH.md`, `MERGE_GUIDE.md`, `TEST_REPORT.md`,
  `UNIVERSAL_COMPATIBILITY_REPORT.md` (Windows/Linux + low-resource plan,
  research only, implementation awaiting approval),
  `COMPUTER_USE_GAP_ANALYSIS.md` (Advanced Computer Use Engine gap analysis
  + architecture proposal, approval pending — nothing implemented),
  `AUDIT_V1_1.md`, `SECURITY_AUDIT.md`, `REFERENCE_ITACHI.md`,
  `companion/TEST_ON_LAPTOP.md`,
  `screenshots/` (desktop+mobile UI preview, not in ZIP).

## Known limitations (v1.1, honest)

- **Live AI/voice keys verified, dashboard entry pending**: Groq,
  Gemini and Fish Audio keys live-tested PASS from Muse on 2026-12-24
  (`TEST_REPORT.md` L1–L6). The laptop dashboard itself is **not yet
  configured** — enter the same keys there and run Self-test / Test
  connection / Preview before calling the dashboard live.
- **Fish Audio controls**: speed + volume + language + reference_id are
  real API parameters. Pitch/stability are **not** Fish API parameters
  (removed from UI); emotion uses `[bracket]` tags in the text.
- **Other cloud TTS removed from UI** (user rule 2026-12-24: voice =
  ek hi API, Fish Audio). Backend code dormant, not an option.
- **STT**: browser speech recognition only (needs Chrome/Android + mic
  permission); no separate voice APIs.
- **Wake word** "Hey Itachi" (legacy alias "Hey Venom" also recognised)
  is in-browser continuous recognition, not an always-on background daemon.
- **ITACHI Vision** AI description needs a vision-capable provider key
  (BLOCKED without one; OCR/metadata still real). Companion screenshots
  transfer to backend memory only and expire in 10 minutes.
- **Companion on real Arch/KDE** and **physical Android PWA/mic** are
  NOT TESTED yet — see `companion/TEST_ON_LAPTOP.md`.
- **Vision OCR** needs `tesseract` (`sudo pacman -S tesseract`).
- **Computer Use (0.2.0)**: AT-SPI observe/input, terminal tiers,
  file write/trash-restore, execution loop, OCR grounding — VM-verified
  per `TEST_REPORT.md`; Windows/KDE Wayland runtime NOT TESTED,
  Phase 8 hardware pending laptop permission. Coding agent edits with
  backup+diff+rollback in jailed workspace. **Streaming** is true token streaming for
  OpenAI-compatible providers; Gemini/Anthropic return one chunk.
- **Auth** is a single optional bearer token (no user accounts) — by
  design for the JARVIS merge. Set `VENOM_AUTH_TOKEN` before LAN exposure.

## Cybersecurity, reports, orchestration, skills (Step 3b)

- **Cybersecurity page**: register authorized targets (scope allowlist
  enforced outside the LLM; passive by default, active probes need
  explicit approval), run 13 specialist agents (headers/cookies/CORS/
  TLS/secrets/dependencies/config/cloud/mobile static checks),
  verify/retest findings, approve remediation plans, generate
  professional HTML+PDF reports into `reports/`. External tools
  (nmap, nuclei, …) are detect/health/version only — never
  auto-installed; install needs typed approval.
- **Orchestration page**: unified personal+cyber agent registry,
  hybrid-audit pipeline (recon → web/code → verify → your approval →
  report) with live progress, cancel/retry/reassign.
- **Skills page**: declarative, versioned, permission-scoped skills;
  install local packages or paste a manifest (code/shell refused),
  grant permissions explicitly, MCP-compatible tool listing, save a
  finished run as a draft skill for review.

## Unified FINAL (2026-12-24) — acceptance 1-10 + release 0.3.0

Master-prompt §19 workflows are automated in `tests/test_acceptance10.py`
(11 tests incl. cross-device/PWA): browser open+title, seeded-bug
fix+diff+green tests, CPU/RAM report (backend + real companion binary
paired idle 10.3 MB vs ≤15 MB budget), reminder→notification, authorized
local-lab assessment with scope refused pre-network, verify→approved
fix→retest FIXED→PDF, fallback provider (mocked transport, identical
context), Hindi/English Fish construction + browser voice wiring
(mocked; live synthesis/mic/wake-word device NOT TESTED), multi-agent
live progress, cancel-verified-stopped. Full results with
unit/integration/VM/hardware/code-only/not-tested/blocked labels:
`TEST_REPORT.md` → Unified FINAL. Full regression: **118 passed**
(107 pre-existing + 11 acceptance). `go test` not run — no Go toolchain
in the VM (companion binary measured instead; Go suites passed in the
0.2.0 phase).

Release package: `release/itachi-unified-0.3.0.tar.gz` (+ `.sha256`
sidecar; `SHA256SUMS` inside) — backend, static PWA, companion
binaries/source, docs, tests, sample report; excludes `.venv`, data,
secrets, caches. Secrets scan clean. Local only: nothing pushed,
deployed, or connected to the laptop.

Remaining (honest): hardware Phase 8 on the real laptop, wake-word
device + true VAD, external tool install execution, external MCP
client, calendar/email integration, Windows/Wayland runtime, physical
Android, live provider/Fish checks with dashboard keys.

## 0.4.0 Final Completion (2026-12-24)
Professional shell (collapsible sidebar, top bar, context panel, mobile drawer,
Ctrl+K command palette), multi-tab conversations with context isolation,
composer quick-action chips + attachments, files workspace API, usage dashboard
API + budgets, provider circuit breaker + contract tests (MOCKED transport),
voice VAD/simulated harness, security hardening (rate limit, redaction,
diagnostic bundle, data export/delete), platform CI configs, simulated-device
companion tests, onboarding/install docs. Release: release/itachi-unified-0.4.0.tar.gz.
Hardware gates unchanged: laptop/Windows/Wayland/mic/wake-word NOT TESTED.

## 0.4.1 One-Click Website Pentest (2026-12-24, final feature)
Dashboard sidebar "Website Pentest": paste URL -> START SECURITY AUDIT.
Per-domain ownership confirmation + persisted scope allowlist, enforced
deterministically outside the LLM; passive default, active/intrusive
probes separate explicit approval, rate-limited (max 5 rps), destructive/
data-mod/brute-force/DoS/real-user-data disabled. Reuses the 13 cyber
agents; adds safe SQLi/XSS/CSRF/SSRF/redirect probes, IDOR labelled
UNVERIFIED without two test accounts, DNS/port/config/outdated checks,
verification re-probe, security score + verdict + OWASP mapping, live
agent progress with pause/resume/cancel, automatic HTML+PDF report.
After this: feature freeze, physical validation focus.

## 0.4.2 Final Hardening + Signature UI (2026-12-24)
Security: SSRF/DNS-rebinding defence with IP pinning + Host/SNI, TLS verify by
default, false-positive downgrades (XSS/SSRF/IDOR/API/CSRF), non-loopback auth
fail-closed, persisted scan jobs + restart recovery, concurrency/budgets,
coverage-aware score (never GOOD on incomplete coverage), test credentials
never stored. Localhost/lab scanning needs VENOM_ALLOW_LOCAL_LAB_TARGETS=1
(explicit opt-in; metadata ranges always blocked). UI: tactical command-center
polish, AI core states, telemetry, tactical pentest layout, mobile drawer fix.
Audit: AUDIT_042.md. Hardware (laptop/Windows/Android/mic/wake-word/live keys)
still NOT TESTED — physical validation next. Feature freeze after this.

## 0.4.3 Bugfix (2026-12-24, physical-test finding)
- pytest dev-only hai: runtime `requirements.txt` se hataya, `requirements-dev.txt` me gaya.
  Pehli baar Arch laptop par pip index se pytest na milne par poora setup fail ho gaya tha.
- Launcher/start scripts: pip install 3 attempts retry, setup marker sirf success ke
  baad — aadha/failed install agli baar khud resume hota hai, clear error message.
- AppImage har run par app files sync karta hai (data/venv/keys preserve), taaki naya
  AppImage purane failed install ko khud theek kar de.

## 0.4.4 Bugfix (2026-12-25, physical-test findings)
- Desktop icon double-click install (chmod once, phir icon se launch),
  mini Sharingan popup on close, rotating eye + separate main/popup
  animation toggles, Fish voice auto-speak for replies.

## 0.4.5 Research bundle (2026-12-25)
Reference research (`RESEARCH_REFERENCE_045.md`, ideas only — no copied
code/assets) + our audit (`AUDIT_OURS_045.md`) → gap matrix
`GAP_MATRIX_045.md`. Approved black/crimson Sharingan UI/eye unchanged.
- **Backend-served UI settings** `GET/PUT /api/settings/ui` (DB): main/mini
  eye animation (separate), theme (crimson default/OLED/dim/high-contrast/
  gold/cyan accent, CSS vars), font scale, motion level (full/less/off),
  sound cues, recognition language (hi-IN/en-IN/en-US), follow-up seconds,
  address term/user name, daily AI cap. Mini popup polls it — fixes the
  cross-browser-profile toggle bug.
- **Controls preview** in Settings: eye-state preview buttons
  (idle/listening/thinking/speaking) + sound-cue preview. Sound cues are
  original WebAudio synth (listen/done/error), toggleable.
- **Hotkeys** (app window focused): Ctrl+Alt+V talk, Ctrl+Alt+Space type,
  Ctrl+Alt+H dashboard, Ctrl+Alt+X stop speaking, Ctrl+Alt+End emergency,
  Y/N approve/deny when an approval is pending. Global hotkey = KDE
  Shortcuts binding for the `itachi` command (documented in Settings).
- **Auto-speak consistency**: speak-replies respected on dashboard/Deep
  Focus/tool replies too; speaking state ends on real playback end
  (no 1.6s timer). **Follow-up window**: after TTS ends, re-listen for
  `followup_seconds` (0 = off, default).
- **Daily AI cap enforced** (default 200/day, 0 = unlimited): honest 429
  on chat/stream when reached; `GET /api/usage/daily`.
- **Daily DB backup** on startup, rotation keeps 7, `POST /api/backup/now`.
- **Hash-chained audit history** (append-only), `GET /api/history/verify`.
- **Chat import** `POST /api/import/chat`: JSON/text file → memory entries
  (1 MB cap), saved as assumed/untrusted, injection-looking entries flagged.
- Version drift fixed: app/UI/build all report 0.4.5.
- Demo video: `release/demo-045.mp4`. Screenshots: `screenshots/*-045.png`.
- NOT TESTED: physical Arch/KDE laptop retest (install double-click, real
  mic/speaker Fish speak, mini always-on-top), Windows, Android.
- **Full customization panel** (live preview, backend-persisted): accent
  color picker, glow intensity, eye size/speed, background style
  (moon/grid/plain) + intensity, panel transparency/blur, font size,
  sidebar width/collapsed, popup size/position (launcher reads backend
  settings for mini window geometry), layout density, Lite mode, quiet
  hours, opening briefing. Presets: Default ITACHI / OLED Stealth /
  Gold Focus / Cyan Cyber / Minimal-Less Motion + Reset to Default.
- **Performance** (world research `RESEARCH_WORLD_045.md`; Roamies AGPL +
  ULTRON CC BY-NC = ideas only, nothing copied): tick-ring sprites +
  gradient cache, draw only visible canvas, mini stops rAF when animation
  off, adaptive FPS (idle 30 / active 60), backdrop-filter rationed via
  panel-blur/Lite mode. Mic/speaker test, clipboard paste/copy actions.

## 0.4.6 Hardcore self-test bugfix (2026-12-25)
Approved black/crimson Sharingan UI/eye unchanged. Fixes:
- **Pentest authorization = exact origin** `scheme://host:port`: a
  confirmed `https://host:443` no longer authorizes `http://host:80` or
  `https://host:8443`; different port/scheme needs fresh ownership
  confirmation, legacy host-only rows authorize nothing, and active
  scans no longer widen scope to common ports on the host. Cyber scope
  gate also refuses scheme downgrade/redirect across origins.
- **`/api/chat` + `/api/chat/stream` intercept tool commands** exactly
  like `/api/orchestrate` (`system status`, `remember: …`, URL fetch,
  `list files`, tasks): they work with no AI provider configured and do
  not consume the daily AI cap, as the setup guidance always promised.
- **TTS preview / mic errors are never silent**: preview has a 60s
  abort, empty-audio and `play()`-rejection handling with error toast +
  label reset (no stuck "Synthesising…"); mic start/error/end always
  reset "Listening…", fatal mic errors toast and stop wake mode instead
  of restart-looping.
- **Malformed `NO_PROXY` no longer breaks providers/Fish**: bracketed
  IPv6 entries (`[::1]`) are sanitized for httpx (`app/http_client.py`,
  used by provider/Fish/voice/tools/Supabase clients); garbage proxy
  env falls back to a direct connection instead of crashing.
- **`POST /api/settings/ui/reset`** resets all UI settings to defaults
  (Settings → Reset uses it).
- Empty/whitespace memory title is rejected `400` (create + update).

## 0.4.7–0.5.1 (2026-12-25)
- 0.4.7 Rinnegan eye style option; 0.4.8 vibrant glowing Rinnegan,
  neel default voice, English UI + "ITACHI — Created by Cyber Franky"
  branding, wallpapers + custom upload.
- 0.4.9 voice/text eye switch ("Itachi activate Rinnegan").
- 0.5.0 complete voice access A-to-Z, activation OFF/SLEEP/LISTENING,
  persona, course/life helpers, transformation FX, free Fish voices.
- 0.5.1 deep-completion audit fix pass: scheduled execution, time
  validation, question/negation guards, pentest blocked-no-score,
  Fish-only preview, popup/topbar/mini/clarification/multi-command
  fixes, English UI, installer fixes. Demo: release/demo-051.mp4.
  NOT TESTED: physical laptop/Windows/Android (see coverage matrix).
