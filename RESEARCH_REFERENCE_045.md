# RESEARCH_REFERENCE_045 — ITACHI (techgptoffical) + inspirations

Research date: **2026-12-25 (IST)**. Research only, no code changes.
Method: GitHub API + shallow clone read as text (`/tmp/research045/ITACHI`,
`/tmp/research045/open-skydive`), README/docs/source inspection, web search.
Nothing from cloned repos was built, installed or executed.
Labels: **[V]** = verified in README/docs/source/API at research date.
**[I]** = inferred / design recommendation, not a claim about that project.
Star counts are a snapshot and will drift.

---

## 0. Executive summary

1. **[V] `techgptoffical/ITACHI` is a real, single-release Windows C#/.NET 10
   assistant, v0.9.0 (2026-12-21), MIT code licence** — not a Linux app.
   Its value for our Arch/KDE ITACHI is UX/animation/safety/settings design,
   not reusable Windows plumbing.
2. **[V] Its signature is not a normal window**: a small resting eye
   (bottom-right, r≈25px) that springs to a large centre-bottom eye when
   listening/thinking/speaking/deep, plus a full-screen glass "cockpit"
   HUD, floating glass panels, a bottom dock, captions beside/under the eye,
   and a typing strip. No system-tray icon was found in source.
3. **[V] Voice is Gemini Live first, fully-local second** (Silero VAD +
   GTCRN denoise + Zipformer keyword spotter for wake + Whisper
   large-v3-turbo STT + Kokoro TTS), Windows SAPI only as labelled fallback.
   English/Hindi/Hinglish. Wake words: "Itachi" **or** "Jarvis", off by default.
4. **[V] PC control is label/UI-Automation-first**, OCR second, real
   click/type last, with a Guardian permission layer, append-only
   hash-chained action history, approval hotkeys and `Ctrl+Alt+End`
   emergency stop. Deliberately **no** shell, send-mail, publish, spend or
   delete-files code path.
5. **[V] Correct OpenUltron is `codeWithNitish01/OpenUltron`**
   (Apache-2.0, ~3,958★ at check, Windows + Android, built on Stanford
   OpenJarvis). `Open-Ultron/OpenUltron` is a different, tiny MIT fork-like
   repo (13★, 3 commits) — do not cite it as "the" OpenUltron.
6. **[V] `Anil-matcha/open-skydive` is MIT, Python brain + SwiftUI macOS +
   Rust Windows/Linux clients**, a voice-and-screen computer-use agent
   (Dry-run / Background / Drive / Guide), not a general assistant with
   memory/day-planning. Note discrepancy in §2.9: the TECH GPT video says
   ITACHI was "built using OpenSkydive", while ITACHI's own
   `docs/THIRD_PARTY_LICENSES.md` credits only "OpenSky (MIT)" and
   "Roamies (AGPL-3.0): only general ideas, nothing copied" under
   "Projects read for ideas, no code used". Treat lineage as **unresolved**.
7. **[I] Best 0.4.5 borrowings** (ideas, original implementation):
   resting mini-eye ↔ expanded eye spring states, separate animation
   toggles for mini/main eye, Controls/preview panel, honest mic/core
   status pills, approval + emergency-stop hotkeys, dry-run/check-step
   PC actions, doctor diagnostics, follow-up listening window, and
   SOC-style severity colour discipline — without fake telemetry.

---

## 1. Source map + licences

| Project | URL | Licence [V] | Platform / stack [V] | Snapshot [V] |
|---|---|---|---|---|
| ITACHI (TECH GPT) | https://github.com/techgptoffical/ITACHI | **MIT** code; name + Sharingan/Mangekyō eye patterns **not** MIT (`NOTICE.md`) | Windows 10 2004+/11 x64, C#/.NET 10 | 86★, 40 forks, created 2026-12-21, v0.9.0 only release |
| ITACHI release | https://github.com/techgptoffical/ITACHI/releases/latest | MIT (see above) | `ITACHI-Setup-0.9.0.exe` ~94 MB, unsigned, no admin, ~300 MB install; source zip + `SHA256.txt` | 2026-12-21 |
| TECH GPT video | https://www.youtube.com/watch?v=leCUkApFzmo | Video, reference only | Demo: JARVIS-style PC control, Sharingan Mode | — |
| Open Skydive | https://github.com/Anil-matcha/open-skydive | **MIT** (keeps Freefall copyright notice) | Python brain; SwiftUI macOS 14+ Apple silicon; Rust Windows/Linux clients | 4,857★, 773 forks, latest v0.1.4 (2026-12-18): DMG/MSI/AppImage |
| OpenUltron (correct) | https://github.com/codeWithNitish01/OpenUltron | **Apache-2.0** (OpenJarvis derivative, NOTICE kept) | Windows 10/11 (Python/React) + Android test APK | 3,958★, 634 forks, pushed 2026-12-25; Android 1.0.6-test prerelease |
| Open-Ultron/OpenUltron (different) | https://github.com/Open-Ultron/OpenUltron | MIT | Python, WebGL2 orb HUD claim | 13★, 3 commits, 1 release — **not** the main project |
| Dix01/JARVIS | https://github.com/Dix01/JARVIS | MIT | Windows, Python/FastAPI + React/Three.js/Electron | 30★ |
| ilyeessgg-ux/jarvis | https://github.com/ilyeessgg-ux/jarvis | MIT | Windows, Python, tray + HUD | 2★ |
| Smokey9824/JARVIS-Desk | https://github.com/Smokey9824/JARVIS-Desk | MIT | Windows, Python | 5★ |
| AnaaySampat/jarvis-windows | https://github.com/AnaaySampat/jarvis-windows | MIT | Windows, Tauri+React HUD, Python backend | 5★ |
| ankitjha67/JARVIS | https://github.com/ankitjha67/JARVIS | **No licence detected by GitHub API** → all-rights-reserved by default [I]; ideas only, do not copy code | Windows + macOS beta + Android, Python/React/Kotlin | 107★ |
| Willie-Conway/SOC-Simulator | https://github.com/Willie-Conway/SOC-Simulator | MIT | React + Recharts SOC dashboard | 5★ |
| Mithleshrana450/cyberguard-ai | https://github.com/Mithleshrana450/cyberguard-ai | MIT | React + FastAPI SOC platform | 0★ |
| sarveshdabke/PhishGuard-AI | https://github.com/sarveshdabke/PhishGuard-AI | **No licence detected** → ideas only | React + FastAPI, SOC-style theming | 0★ |

Licence caution [V/I]: MIT/Apache allow code reuse with notice, but
**Naruto/Itachi name, Sharingan/Mangekyō artwork, Marvel JARVIS/Ultron
branding are separate IP** and are explicitly excluded in ITACHI's
`NOTICE.md`. Our project already uses the approved normal 3-tomoe eye by
user choice for personal use; do not present that pattern as MIT-licensed
or sell/brand it as original.

---

## 2. techgptoffical/ITACHI — deep inspection [V unless marked]

### 2.1 Identity, release, limits
- Tagline: "A personal AI assistant for Windows that you talk to or type to."
  Topics include `ai-assistant, claude, csharp, gemini, hindi, local-llm,
  openai, voice-assistant, windows`.
- Only release **v0.9.0, "first public version"** (2026-12-21):
  `ITACHI-Setup-0.9.0.exe` (93,955,072 B), `ITACHI-0.9.0-source.zip`
  (12,159,150 B), `SHA256.txt`. Unsigned installer → SmartScreen
  "More info → Run anyway" after checksum compare. No admin rights.
  Uninstall via Windows Settings → Apps; data kept unless ticked.
- README honesty: "early version made by one person with the help of AI.
  Expect rough edges." Developed/tested on **one Windows 11 PC**;
  Windows 10 supported by code, **not tested on a real one**. Offline
  AI/hearing need **NVIDIA GPU** + VC++ runtime; AMD/Intel unsupported
  there. Small/medium offline models offered but "no real testing; the
  large one has". Button-pressing "sometimes misses". FFmpeg needed for
  silence-cutting/subtitles, not included.
- Open issues at check include Linux support requests (#1, #2 — Arch/XFCE
  user asking for Linux build / Whisper+Piper / XDG paths) and API-key /
  settings discoverability problems (#3, #7). [I] Lesson: settings entry
  point and key errors must be obvious; "type `settings`" alone failed
  some users.

### 2.2 Source tree / architecture
```
src/Itachi.Spatial   V2 screen: cockpit, eye (Oculus.cs), panels, dock,
                     typing strip, sounds, hotkeys  (always running)
src/Itachi.Shell     V1 screen: thin top line + Aperture iris (old look,
                     only if started) — docs/DESIGN_SYSTEM.md describes V1
src/Itachi.Service   Core: memory, planning, Guardian, voice, models,
                     connectors (always; started by overlay)
src/Itachi.Control   Settings window (WPF, only while open)
src/Itachi.Cli       itachi-cli + MCP server for other assistants
src/Itachi.Hands     PC control: UI Automation, OCR sight, pointer/keys
src/Itachi.Core      Guardian, Mind (intents/awareness), Planning,
                     Store (SQLite), Sound synth, named-pipe Wire
src/Itachi.Setup     Installer logic
cloud/               Cloudflare Worker + D1 mailbox + phone PWA (encrypted)
extension/           Chrome "Save to ITACHI" prototype (unpacked, manual)
assets/              cues.json, Anek+Oxanium fonts (OFL), icon,
                     15 V1 sounds + 18 V2 sounds (all generated, original)
docs/                ARCHITECTURE, DESIGN_SYSTEM, INTEGRATIONS, SECURITY,
                     THIRD_PARTY_LICENSES, images (cockpit/deep-focus/…)
tests/               Itachi.Tests + Live/MindLab/Practice/VoiceLab harnesses
```
- Processes talk over a **named pipe only the user's Windows account can
  open; no network port**. Overlay/core survive each other and reconnect.
  Local model processes are in a Windows job that ends with the core.
- Request flow: typed/voice/phone/timer → Router (split multi-requests;
  known command runs directly, usually <50 ms, no model) → Cortex
  (local Gemma 4 12B or allowed cloud) picks tools → Guardian
  allow/ask/refuse, **written to history before acting** → action →
  result **checked by reading back**; over-claiming answers corrected →
  shown + spoken; "done" tone only for a checked result.
- Data: one folder (`%LOCALAPPDATA%\Itachi`, or `data/` beside source):
  one SQLite DB, DPAPI-encrypted credentials, fetched images, logs,
  daily backup ×7. Delete folder = full reset. Action history is
  **append-only + hash-chained** (each line fingerprints the previous).

### 2.3 Features (user-facing)
- Talk or type in **English, Hindi, Hinglish**; answer to name or stay
  silent until keypress.
- **Day planning** around deadlines + reminders; Today timeline panel;
  briefing at work-start, note 10 min earlier; discipline modes (below).
- **Memory**: "remember that…", search/change/forget in Settings,
  confirmed vs assumed facts (outside text saved only as "assumed").
- **Research + explain**: sources, pictures with credit/licence,
  guided-tour explainer panel with tabs/cards, "N of M sources agree".
  Sources: Wikipedia/Wikidata/Wikimedia Commons/Openverse, Google News,
  arXiv, GitHub, Hacker News (per SECURITY.md data-flow table).
- **PC work**: open apps/files, find files, media + volume control,
  press/type/scroll in other windows, arrange windows, screen look
  (Windows OCR, no screenshot upload), own animated cursor + target marks.
- **Creator-flavoured tools** [V in Tools.cs/settings]: video project
  pipeline (`video_plan`, upload cadence, topics for ideas, recording
  folders), subtitles/silence-cut (FFmpeg), sponsorship sheet + Gmail
  sponsorship/deadline recognition, YouTube channel public figures.
- **Connectors** (all opt-in, user does OAuth/key steps):
  Gmail (read; drafts only if enabled; **cannot send/delete**),
  Calendar (read only), Drive (find by name, not contents),
  Sheets (one self-created sponsorship sheet only),
  YouTube (public figures/uploads only), GitHub fine-grained read-only
  token (assigned issues/PRs), phone via own Cloudflare Worker
  (encrypted mailbox; phone can add/finish tasks + notes, **cannot**
  command the PC), MCP for Claude Desktop/Code (read plan/memory,
  add tasks only), browser "Save to ITACHI" prototype.
  Explicitly not built: vidIQ, YouTube Studio private analytics,
  Instagram/WhatsApp/Discord/Notion.
- **Import** earlier ChatGPT/Claude/Gemini exports via `itachi-cli import`.

### 2.4 Providers / models
Cloud (Settings → AI, paste key, Enter; key checked, model suggested,
user can change; daily request cap, default 200):
| Provider [V] | Notes |
|---|---|
| Google Gemini | Free tier; **also gives natural voice** (Gemini Live); free-tier data may improve Google products |
| OpenAI (ChatGPT) | Paid by use; ChatGPT subscription ≠ API |
| Anthropic (Claude) | Paid by use; Claude subscription ≠ API |
| OpenRouter | `:free` models free, rest paid |
| Groq | Free tier, fast |
| Custom OpenAI-format | Ollama (`localhost:11434/v1`), LM Studio (`:1234/v1`), any compatible server |
- Privacy gate: mail/memory/earlier chats kept from online AI unless
  "Let the online AI see private things" is on. "Ask first: This PC /
  Online AI" routing choice. Usage page shows what was sent this month
  (not charges).
- Offline (Settings → Offline, in-app download, SHA-256 pinned):
  llama.cpp + **Gemma 4 12B / E4B / E2B** (large/medium/small) or own
  `.gguf` path; whisper.cpp + **Whisper large-v3-turbo**;
  **Kokoro 82M** voice. Eco/Balanced/Performance GPU profiles,
  "free GPU after N minutes", pause offline AI while rendering/recording,
  games/recordings always get GPU back.

### 2.5 Voice: wake, STT, TTS, conversation
- Order [V]: **Gemini Live** (native audio WebSocket, prebuilt voice name
  configurable, default `Charon` in code; session resumption ~110 min;
  input+output transcription; tool calls routed back through Guardian;
  yes/no approvals taken from user's transcribed words, never the model)
  → **local chain** (Silero VAD, GTCRN denoise, Whisper large-v3-turbo
  STT with English/Hindi auto-detect + custom vocabulary prompt,
  Kokoro TTS) → **Windows voice**, labelled fallback on screen.
- **Wake word**: sherpa-onnx Zipformer keyword spotter (GigaSpeech 3.3M),
  listens for **"Itachi" or "Jarvis"** on-device; off by default; mic
  stays open while on; tuned easily-woken (TV/other talk can trigger);
  on wake, ~1.6 s pre-roll audio goes to Google if Gemini voice is used.
  Mic indicator dot beside eye + "Microphone open/closed" cockpit pill.
- Kokoro voices in Settings: English George/Lewis/Daniel/Michael/Emma/
  Heart; Hindi Omega/Psi/Alpha/Beta; local speed (1 = normal);
  pronunciations dictionary (`word=how it sounds`); "words I should know"
  mishearing list.
- Conversation tuning: silence-to-end-turn seconds, keep-listening-after-
  answer seconds (follow-up window), "I use headphones" (barge-in by
  speaking), speak-answers-aloud Yes/No, voice service Gemini-first vs
  only-this-PC, mute everything, separate Voice/Interface/Start-up
  volume sliders (0–1).
- [I] No Fish Audio / ElevenLabs / Cartesia option — voice choice is
  Gemini-vs-local only. Our user's rule (one voice API = Fish) is a
  different, already-locked choice; borrow the *fallback labelling* and
  *follow-up/barge-in tuning*, not the provider list.

### 2.6 Eye, popup/mini mode, cockpit, panels, dock
- **Resting mini eye [V]**: `Rest = (workRight-62, bottom-42, r=25)` —
  small eye bottom-right while you work. **Front eye**: centre-bottom,
  r=72 normal active, r=112 Deep, r=205 while Deep transition runs.
  Cockpit eye sits in a dial. Springs (position/radius/pupil/voice/
  ignition/work/look) drive all movement; gaze follows cursor when
  active, resets at rest; pupil dilates listening (.44), constricts
  thinking (.28), speaking .34, idle .36.
- **States**: Ambient / Listening / Thinking / Speaking + Deep overlay.
  Normal eye = blue iris in rings of light; **Deep = red flood, three
  marks spin into three-bladed wheel** (Sharingan→Mangekyō-like) **only
  while long reasoning really runs**; after ~20 s held/ambient it
  "parks" (holds still) to save cost. Original alternative: gold
  12-line pattern, called "deep focus" (Settings → Behaviour).
- **No tray icon [V]**: no `NotifyIcon`/`Shell_NotifyIcon` in source.
  Presence = resting eye + hotkeys + Start-with-Windows option.
  Exit is via Controls panel "Close" / dock Close (cockpit) with
  shutdown animation (eye flies to bottom-centre, shrinks, sound).
  [I] This is exactly the user's 2026-12-25 ask shape: close → small
  rotating Sharingan popup; ITACHI proves the pattern, but ours needs
  an explicit tray/popup because a web/PWA window closing ≠ overlay.
- **Cockpit HUD [V]**: full-screen edge structure/visor frame, top-centre
  clock/date/name plate, honest status tags (mic open/closed or
  `Say "Jarvis"`, battery %/charging or core connected/not running),
  dial with hour/minute ticks around eye, left panels (System vitals,
  Processor Cores 3D history bars, Voice), right panels (Today,
  Storage drive pillars, Accounts), bottom dock. Left alone 30 s →
  motion stops, only readings update. "Dark visor" dim toggle +
  backdrop-luminance adaptation.
- **Panels [V]**: Today, Knowledge, Explainer (Guide), Answer, Approval,
  Computer task (Steps), System, Research, Controls, Vitals, Cores,
  Storage, Voice, Accounts. Glass, chamfered corners, rail flies out
  from eye then sheet runs out (panel cue: lock .28 s, glass .56 s,
  end 1.3 s), staggered row reveals, close ✕ appears after focus/age,
  panels draggable and **positions remembered** (`spatial.json`),
  stacking avoids moved panels.
- **Dock [V]**: Talk, Type, Today, System, Storage, Accounts,
  Sharingan/Deep focus, Controls, Close — circular icon buttons,
  hover lift, active underline/glow, staggered entrance.
- **Controls (Review) panel [V]** — a built-in preview/customise surface:
  Show a window (Today/Knowledge/Task/Research/System/Close all);
  Preview states (Startup/Listening/Speaking/Working/Sharingan);
  Typography A Futuristic / B Cinematic / C Optical;
  Sounds (play each cue); Voice and motion (Hear "Jarvis", Less motion,
  Dark visor, Mute, Close). [I] Excellent pattern for our animation
  toggles: preview + toggle in one place, state shown lit/unlit.
- **Captions [V]**: heard text (mist) + said/step text (ice), side
  capsules beside eye normally, under dial in cockpit, truncated with
  ellipsis, fade after ambient. Typing strip: 640px glass bar above eye
  / under dial, 4 lines, history 30, paste support, Esc closes,
  focus-loss closes, keyboard taken only on demand.
- **Own cursor/marks [V]**: separate pointer ring, target brackets,
  scan line for "look", label chip; colour lerps cyan→crimson with Deep.

### 2.7 Animations, themes, customisation
- **Cue timeline [V]** (`assets/cues.json`, same table drives picture +
  sound): boot cage .46/.64/.80, gimbal 1.02/1.18, lens 1.40,
  ignite 1.72, travel 2.30, dock 2.92 (≈3.4 s startup, any key/click
  skips, core already running); deepen unlock .16, cage .66/.92/1.18,
  spin 1.95, peak 3.05, end 3.9; relax lock .62/end .9.
  Spin `7/3·run^2.2` with motion-blur ghosts, exp-decay flashes,
  knock impulses as parts seat, shockwave ring at peak, flare streak.
- **Motion levels (V1 design doc)**: Ambient / Response (.2–.5 s) /
  Working / Cinematic. **Less motion** setting + Windows animation-off
  → fades. Start-up sequence Full/Off. Idle = nothing redraws.
- **Themes [V]**: no theme picker / accent colour picker found.
  Fixed palette: cyan/ice/mist on near-black glass, amber = attention,
  green = checked result only; Deep floods crimson (or gold in Original
  mode, shader `accent()` lerps cyan→crimson/gold). Dark visor dim is
  the only brightness toggle. Typography 3 options (Oxanium display +
  Anek Latin/Devanagari body; Hindi always Anek). "Sir" address
  changeable in Settings; humour toggle (≤1/day, never serious).
- **Sounds [V]**: 18 V2 generated cues (startup, wake, listen, reveal,
  advanced/Sharingan, shift, task, tick, done, warning, dismiss,
  shutdown, panel, lattice, cursor, relax, activate, research) via
  XAudio2, slight pitch variation on short cues, mute + volumes.
  Optional user-supplied `data/voice/mangekyo.wav` on eye change
  (none included; rights are user's problem). Author admits sounds
  were not listened to — judge by ear.
- **Customisation summary [V]**: eye pattern (Sharingan/Original),
  typography A/B/C, less motion, startup on/off, dark visor, volumes,
  mute, wake on/off, voice service + voices + speed, address name,
  humour, autonomy level, discipline level, GPU profile, panel
  positions. **Not** customisable: colours, eye size/position, hotkeys,
  assistant name/wake word text, tray behaviour (no tray).

### 2.8 Settings (complete page map) [V]
Settings window (WPF, 1160×800, dark title bar, left nav) pages:
**Start** (3-step onboarding: AI key → about you → how to call me),
**You** (call-you name, what you do, city, humour, favourite YouTube
channel, searchable folders, recording folders), **AI** (provider, key,
model picker, private-data gate, daily cap), **Offline** (pieces
installed, size, own .gguf, GPU profile/release/pause-while-rendering),
**Voice** (service, Gemini key/voice, local EN/HI voices, speed, wake,
headphones, silence/follow-up seconds, vocabulary, pronunciations,
volumes, mute), **Connections** (Google ID/secret + Gmail drafts +
sponsorship sheet, GitHub token, phone node + QR, MCP other assistants),
**Permissions** (autonomy Observer/Balanced/Autonomous + per-action
Always/Never + per-app/site allowances), **Memory** (search/change/
forget, earlier conversations), **Day** (work start/end, home-from,
upload cadence, idea topics, discipline Off/Gentle/Contextual/Enforced
+ pausable apps), **Behaviour** (startup sequence, deep eye pattern,
less motion, start with Windows, core memory use), **History**
(action record), **Usage** (sent this month), **About** (version, data
folder, guides, licences, fan-project notice).

### 2.9 Hotkeys, PC control, safety
Hotkeys [V] (all `Ctrl+Alt+…`, MOD_NOREPEAT, conflict logged):
`V` talk toggle, `Space` type (`I` fallback if taken), `H` cockpit,
`X` dismiss + stop speaking, `Y`/`N` approve/deny when asked,
`End` emergency stop until "resume", `P` registered in V2 (purpose not
documented in README [V-code only]). Say "stop" anytime.
- **Hands order [V]**: UI Automation element's own action → verified
  real click → OCR-found text target; re-check target immediately
  before acting; verify effect after; yield if user touches mouse/keys;
  <15 presses/request for no-ask pressing; buy/pay/send/post/publish/
  upload/delete/install/transfer labels always ask; protected apps
  (consent, credential broker, logon, 1Password/Bitwarden/KeePass,
  Windows Security, anti-cheat, lock app) pointed at, never pressed;
  games: notice + go quiet, never hook/inject/type; never own buttons,
  sign-in screen, admin prompts or approval shortcuts.
- **Guardian tiers [V]**: Read (runs) / Undoable (runs; Observer only
  suggests) / Consequential click-type-close (runs if user's own words
  asked, else ask / allowed-app) / Irreversible (ask every time).
  Outside text (mail/web/window/calendar/import) = untrusted: then
  consequential actions need approval, URLs must be exact-given,
  facts saved as assumed. No shell/send/publish/spend/delete code path.
- **Privacy [V]**: no account, no tracking; keys DPAPI-encrypted, sent
  only to own service; mic closed unless hotkey/wake; window titles
  in-memory only; no screenshot upload; overlay hides + local model
  leaves GPU while recorder runs; full what-leaves-PC table in
  SECURITY.md. Known limits: runs as user (other user software can read
  DB), phone key in pairing QR/browser storage, no independent review.

---

## 3. Anil-matcha/open-skydive [V]

- **What**: voice-and-screen computer-use agent. Screenshot stream
  (change-gated, downscaled) + request → planner model writes one
  command/line → each line safety-gated → local executor → fresh frame.
  Commands: move/click/double/drag/scroll/type/press/wait/open/say/done
  + element-by-number + Guide drawing. Plain requests ("scroll down")
  skip the model.
- **Modes**: Dry-run (default CLI; shows, sends nothing), Background
  (acts in another app, your pointer untouched), Drive (real mouse/keys),
  Guide (points/explains, never acts). `--check-steps` verifies each
  action before continuing; `doctor` plain-words diagnostics; `replay`
  timing table; `fake:` demo provider never acts.
- **Providers**: `chatgpt:` via signed-in Codex CLI, `claudecode:` via
  Claude Code CLI (tools disabled, credentials never read, no key),
  API keys OpenAI/Anthropic/Gemini/OpenRouter/DeepSeek, local
  Ollama/LM Studio/vLLM/rapid-mlx/OpenAI-compatible. Separate safety
  decider: Gemini Decisions (sees frame) or Nemotron local text-only
  risk score. MCP server (`openskydive_act/click/type_text/press/
  scroll/drag`) through same gate.
- **Voice**: hold Control+Space, speak, release (push-to-talk, **no wake
  word**). On-device STT models parakeet:v3 / canary:180m-flash /
  whisper:small / whisper:turbo (~250 MB–1.1 GB, SHA-256 pinned);
  `--speak` system TTS. No assistant persona/memory/day plan.
- **Safety**: Esc×2 stop, touching mouse/keys pauses, ask before
  send/delete/pay/credentials, dangerous shell text refused, password
  fields never read/sent, no telemetry, JSONL run logs local,
  per-app private memory notes (macOS Settings / Windows CLI).
- **Platform truth**: macOS DMG is primary (14+, Apple silicon, not
  notarized per README despite v0.1.0 release note claiming notarized
  first build — conflicting claims, verify before repeating);
  v0.1.4 adds Windows MSI + Linux AppImage (Rust clients). Linux exists
  here, unlike ITACHI — but screen/voice plumbing is still
  platform-specific. **Licence MIT.**
- [I] Borrow: doctor, dry-run default, check-steps, replay, Guide mode,
  element-numbering, Esc×2 + touch-to-pause. Do not borrow: screenshot-
  streaming-to-cloud as default (our Vision is explicit-trigger only).

## 4. OpenUltron — correct repo [V]

`codeWithNitish01/OpenUltron`, **Apache-2.0**, built on Stanford
OpenJarvis (agent/memory/skills/eval from OpenJarvis; Ultron adds voice
layer). Windows 10/11 + Android (1.0.6 test APK, Pilot needs Android 11+).
- **PC**: offline "Ultron" wake word + STT, **Voice ID** (learns your
  voice on-PC, ignores TV/strangers), deep metallic TTS, floating
  **neural orb** + full-screen HUD, **humanoid Sentinel hologram**
  ("humanoid mode"), orb/humanoid looks in **7 colours**, Pilot drives
  apps/websites with own red cursor reusing open windows/tabs
  (Esc×2 / move mouse stops; asks before post/send/buy/delete),
  instant commands ~0.1 s no-AI (time/volume/media/brightness/lock/open),
  reminders + morning brief, Gmail read/draft never send, Calendar,
  webcam vision + palm-to-stop, "what's on my screen" with **local**
  model (screenshot stays), PC care (status/app usage/startup/close
  apps/clear temp), browser/files/clipboard, Telegram voice-note in/out,
  English/Hindi/Brazilian Portuguese, Ollama offline, free NVIDIA
  Nemotron/OpenRouter via OmniRoute router or direct Gemini/OpenAI/
  Claude/GLM keys.
- **Android**: tap-to-talk (no wake yet), instant commands offline
  (alarm/timer/flashlight/volume/music/calls/open apps/settings),
  Pilot taps/types with STOP bar, refuses banking/payment/password
  apps, camera translate/ask/calories (front/back/both), memory
  (never passwords/codes/cards), three brains (linked PC / free keys /
  on-phone Gemma 2.5 GB airplane-mode), Keystore-encrypted keys,
  in-app updates, per-topic Settings pages, orb look picker.
- **PC+phone**: QR link over Tailscale, shared history/tools/voice,
  phone continues alone when PC off, syncs later.
- Honesty note in README: only Calculator Pilot run is recorded demo;
  other Pilot lines are examples; success depends on app + model.
- [I] Borrow: Voice ID concept (future, heavy — not 0.4.5 freeze),
  7-colour orb picker as theme model, instant-command tier, palm/stop
  gestures, per-topic settings. Do not borrow branding (Ultron/Marvel).

## 5. JARVIS-style assistants (pattern survey) [V]

| Repo | Distinctive verified features | Licence |
|---|---|---|
| Dix01/JARVIS | Full-screen holographic HUD, arc-reactor core, voice-reactive orb, boot sequence, live terminal; wake "Hey JARVIS", Whisper STT, British-butler TTS, barge-in, time-aware greetings; webcam vision, FLUX image + TRELLIS/Hunyuan 3D gen on own GPU, 80+ tools, agent swarm, SAFE/CAUTION/DANGEROUS tiers + denylist + backups; any OpenAI-compatible model; Windows + NVIDIA recommended | MIT |
| ilyeessgg-ux/jarvis | **Tray-first**: starts in background tray, "Hey Jarvis" (openWakeWord `hey_jarvis_v0.1`, adjustable sensitivity) opens HUD + chime; edge-tts `en-GB-RyanNeural` + SAPI fallback; OpenRouter tools; PC control (apps/URLs/folders/volume/media/screenshot/clipboard/window/lock/power); `Ctrl+Alt+J` push-to-talk; HUD localhost:7777 | MIT |
| Smokey9824/JARVIS-Desk | Name-gated speech ("Jarvis, …", rest ignored; follow-ups nameless for 20 s), typing always works; free Gemini/Groq key or Ollama, Groq Whisper STT, optional Fish Audio voice or Windows voice; setup wizard; per-user installer, no admin; news/weather/reminders/memory/screen-look | MIT |
| AnaaySampat/jarvis-windows | Tauri+React HUD (system/power/agenda left, orb centre, weather/network right); local wake + Groq Whisper, `Ctrl+Space` PTT, Gemini Live full-duplex; **Auto model router** ranks Groq/Gemini/OpenRouter/NVIDIA/Mistral/Claude/OpenAI/Grok/Llama by benchmark + fallback; browser autopilot in own signed-in Chrome (own tabs) with Agent Activity screenshots; desktop UIA off-until-armed; phone remote QR+PIN/WebRTC over Tailscale, hand gestures preview, WhatsApp, MCP, connectors, Wake-on-LAN, TV cast | MIT |
| ankitjha67/JARVIS | 316 tools/81 modules, India-first providers per category (weather/AQI/news/maps/health/smart-home…), 6-step onboarding (name assistant → privacy → provider → theme), **rename propagates to wake word**, Desk day screen (Home/Life/Comms/Work/You), wake listener survives window close **and full quit** (~460 MB, own tray icon, toggleable), Core-as-avatar, undo stack, outcome verification, Android companion | **None detected** |

Common JARVIS grammar [I]: wake name + chime → orb/HUD opens → listening
ripple → thinking rings → speaking pulse; follow-up window without
re-waking; tray residence; global PTT hotkey; honest subsystem panels;
tool tiers + approvals; memory; British-butler or deep-metallic voice
persona. Differentiators worth stealing: name-gating + 20 s follow-up
(JARVIS-Desk), tray+wake-open (ilyeessgg), Auto-router + activity panel
(AnaaySampat), onboarding theme/name choice (ankitjha67), boot sequence
+ terminal/mission log (Dix01).

## 6. Cyber-security / SOC dashboards (design inspiration) [V + I]

- **Willie-Conway/SOC-Simulator (MIT)**: 7 modules (Dashboard, alerts,
  investigation playbooks with terminal execution, global attack map,
  CVE intel, incident heatmap, gamified missions); palette deep black
  `#04090f`, cyan `#00b8d9`, green `#00c875`, red `#f0324b`,
  orange `#f5841f`, purple `#9b6dff`; Rajdhani headers / JetBrains Mono
  terminal / Orbitron logo; binary-rain login; React+Recharts+Leaflet.
- **Mithleshrana450/cyberguard-ai (MIT)**: SOC + threat-intel SaaS look
  (Linear/Vercel/CrowdStrike/Grafana-inspired), **7 appearance modes**
  (Dark/Light/System/Dim/High-Contrast/Terminal/OLED Black via CSS
  variables, zero-flash persistence), Inter tabular-nums + JetBrains
  Mono, radial posture-score gauge, 24H/7D/30D trends, severity
  distribution, staged scanner pipeline, JSON/CSV export.
- **sarveshdabke/PhishGuard-AI (no licence)**: one codebase, 3 themes —
  Light professional / Dark animated-grid / Cyberpunk HUD (red/neon,
  clipped corners, glow, scanning-network animation); tabbed
  investigation (Overview/Headers/URLs/Attachments/IOCs/MITRE/AI verdict);
  deterministic score separated from AI verdict.
- Transferable patterns [I]: severity colour = meaning only
  (red critical / orange warn / green verified / cyan live — same
  discipline ITACHI uses); KPI tiles with tabular numerals + sparklines;
  live event feed / mission log with mono timestamps; radial gauge for
  one headline score; heatmap/timeline for day view; terminal drawer;
  theme engine via CSS variables incl. OLED-black + high-contrast +
  reduced-motion; clipped-corner glass panels; scanline/grid backdrop
  at low opacity. **Anti-pattern**: fake alerts/maps/threat data —
  our panels must show real system/agent state or honest empty state,
  exactly as ITACHI's "real state only" principle states.

## 7. Comparison matrix [V/I]

| Capability | ITACHI 0.9.0 | Open Skydive | OpenUltron | Ours (0.4.x, per local docs) |
|---|---|---|---|---|
| Platform | Win10/11 only | macOS + Win/Linux clients | Win + Android | Arch/KDE + PWA [V-local] |
| Presence | Resting mini eye, no tray | App window / CLI | Floating orb + HUD | Main window + mini popup + tray companion [V-local] |
| Wake word | Itachi/Jarvis, local KWS, off default | None (hold-to-talk) | Ultron + Voice ID | Browser wake phrase [V-local] |
| STT/TTS | Gemini Live → Whisper/Kokoro → SAPI | Local STT models / system TTS | Offline STT, metallic TTS | Browser STT; Fish Audio TTS + browser fallback [V-local] |
| Providers | Gemini/OpenAI/Claude/OpenRouter/Groq/custom/offline Gemma | Codex/Claude CLI, 5 APIs, local, demo | Nemotron/OmniRoute, direct keys, Ollama/Gemma | Multi-API chat, per-agent, fallback [V-local] |
| PC control | UIA→OCR→click, Guardian, hash history | Screenshot planner, 4 modes, MCP | Pilot cursor/touch, asks first | Companion allowlist + dry-run [V-local] |
| Memory/day | Yes, first-class | App notes only | Yes + brief | Yes [V-local] |
| Themes | Fixed cyan→crimson/gold, dark visor, type A/B/C | Light/dark logo only | Orb/humanoid × 7 colours | Black/crimson Sharingan HUD [V-local] |
| Animation control | Less motion, startup off, preview panel | — | Look picker | Separate mini/main toggles ordered 2026-12-25 [V-local] |
| Licence | MIT (eye/name excluded) | MIT | Apache-2.0 | — |

## 8. Recommendations for 0.4.5 [I — ideas only, original implementation]

Priority order, respecting feature-freeze/stability + user orders
(double-click install, small rotating Sharingan close-popup, current UI
kept, separate popup/main animation toggles, voice must actually speak):

1. **Mini-eye state machine**: rest (small, slow rotate) → listening
   (dilate + ripple) → thinking (constrict + faster spin) → speaking
   (voice bars) → deep (spin-up + flash), spring transitions, park
   after idle, `prefers-reduced-motion` + per-surface toggles
   (popup on/off, main on/off) in a Controls-style preview panel.
2. **Honest status pills**: mic open/closed, core connected, voice
   provider actually in use (Fish vs browser fallback labelled),
   wake on/off — never decorative.
3. **Hotkeys in app window**: talk toggle, type, dismiss/stop-speaking,
   approve/deny, emergency stop + resume (document conflicts).
4. **Follow-up window + barge-in settings**: silence seconds,
   keep-listening seconds, headphones toggle; name-gating option.
5. **PC-action safety**: dry-run preview, check-step verify, approval
   for consequential labels, append-only action history, touch-to-pause.
6. **Doctor + plain-words errors**: key/model/mic/voice checks with
   fix steps; settings discoverable by button + hotkey, not only by
   typing "settings" (ITACHI issue #7 lesson).
7. **Theme discipline**: keep current UI; add only OLED/dim/high-contrast
   variants via CSS variables if cheap; severity colours keep meaning.
8. **Defer** (heavy, post-freeze): offline wake KWS, Voice ID,
   screenshot-planner Pilot, humanoid look, phone Pilot.

## 9. Verified vs inferred — explicit boundary

- Verified: everything in §§1–6 marked [V] from README/docs/source/API
  read 2026-12-25. ITACHI source was read, **not run**; Windows behaviour
  (installer, hotkeys, eye rendering, voice quality, button-pressing
  success) is **NOT TESTED** by us.
- Inferred: licence consequence of "no licence detected", lineage
  discrepancy interpretation, all §8 recommendations, SOC transfer
  patterns, and any mapping to our 0.4.5.
- Unresolved: ITACHI↔OpenSkydive code lineage (video vs third-party
  doc conflict); Open Skydive notarization claim conflict; ITACHI
  `Ctrl+Alt+P` purpose; real Windows 10 / AMD / Intel behaviour.
