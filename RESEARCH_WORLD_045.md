# RESEARCH_WORLD_045 — Roamies + ULTRON + world survey for ITACHI 0.4.5

Date: 2026-12-25. Research only, no code changed.
Method: GitHub README/root-tree/AGENTS read live 2026-12-25 for the two named
repos; broader repos checked via GitHub search results (license + README
claims). README claims are **claims, not verified behaviour** — especially
ULTRON (2 commits, no releases). Our baseline read from `README.md`,
`GAP_MATRIX_045.md`, `static/app.js`, `static/mini.html`, `static/shell.*`.

**Licence rule used throughout:** ideas/patterns only, unless permissive
(MIT / Apache-2.0 / BSD) **and** attribution + licence notice kept. Copyleft
(AGPL/GPL) and non-commercial/custom licences = do not copy code, assets,
prompts, or UI text. Reimplement the idea in our own words/code.

---

## 1. KenKaiii/Roamies — deep dive

Repo: https://github.com/KenKaiii/Roamies — 692 stars, 196 forks, 298 commits,
58 releases at crawl time (2026-12-25). **Licence: AGPL-3.0** (copyleft +
network clause). Ideas only for ITACHI; copying code would force AGPL on
distribution/network use.

### Source tree / architecture (from root + AGENTS.md)
- Root: `.github/`, `docs/art/`, `showcase/`, `AGENTS.md`, `CONTRIBUTING.md`,
  `LICENSE`, `PRIVACY.md`, `SECURITY.md`, `THIRD_PARTY_NOTICES.md`.
- `showcase/tauri/src-tauri/` — Tauri 2 desktop shell in Rust; macOS Swift
  helpers built by `build.rs`; Windows helpers `voice-win` (Rust + Parakeet
  STT) and `hands-win` (Win32 + UI Automation + Windows OCR, same JSON
  commands as macOS `hands/main.swift`); Linux: `src/linux.rs` (X11 windows
  via XWayland on Wayland, click-through overlay by hit-rects reported from
  the page `host.js → set_hit_rects`, screenshot portal, AppImage updates),
  optional GTK layer-shell overlay host on Hyprland with X11 fallback after
  3 failures, `hands-linux/roamies-hands` Python helper (Hyprland only:
  AT-SPI + ydotool + wtype + wl-clipboard + grim/slurp).
- `showcase/tauri/sidecar/` — Node sidecar running the agent (gg-framework:
  gg-ai provider streaming, gg-agent tools, gg-core auth/model discovery,
  gg-engine web search/page reading/MCP). Tests cover reply stream, storage,
  pointing, safety, voice-model download.
- `showcase/roamies/` — shared browser JS: creatures, physics, rendering,
  expressions, speech bubbles, tool animations, sounds. (Secondary index
  describes: damped-spring squash/pop, face states blink/happy/surprised/
  dizzy/sleepy + look-target, JARVIS look = golden-spiral point-sphere
  ~520 points + voice reactivity + HUD readouts + thinking rings, WebGL
  ink3d for 3D cards, pen stroke trails, WebAudio chiptune SFX synth,
  streaming-markdown → dot-grid bubble layout. Treat file-level detail as
  index-reported, not line-verified.)
- Safety: every file/command/URL/app tool passes `sidecar/safety.mjs`
  (tested); hands helpers refuse a `HANDS_OFF` app list per-OS; file edits /
  commands / app control **off by default**, opt-in in Permissions.
- Updates: signature-checked in-app updates, fallback update feed branch;
  Windows installer unsigned (SmartScreen), Linux AppImage-only self-update.
- Privacy: no analytics; AI sign-ins in `~/.gg/auth.json` (shared with their
  GG Coder); voice keys in OS keychain/DPAPI/keyring; screenshots/messages
  go only to the chosen provider. `PRIVACY.md` lists what goes where.

### Features / UI / popup / orb
- Always-on desktop companion beside the cursor; 8 animated "looks"
  (incl. a JARVIS glowing sphere that ripples as it speaks; some are fan
  tributes — IP risk we must not copy), each with own name/voice/animations;
  sizes Default / Small / Cursor (pixel pointer riding the mouse; no Cursor
  on Wayland).
- Reply placement setting: **Beside cursor** (default) / **Capsule** (top of
  screen) / **Notch** (Mac notch). Keep-replies-up toggle (manual dismiss).
- Panel (menu-bar/tray): Home (ask field, draft survives page switch, model
  picker, quick actions, recent activity, token usage expandable, reminder
  list with tick-off), Appearance, Model→Accounts, General, Listening,
  Abilities, Shortcuts, Permissions. Click model name anywhere to switch.
- Screen help: "Ask about an area" region select; circle-with-cursor while
  talking (mac/Win); **walkthrough mode** — marks next control, speaks step,
  waits for your click before next step (Wayland: steps auto-play).
- **Answer cards drawn beside your work**: chart/timeline/flowchart/3D model/
  quiz (answer + retry-missed on card), pin card, expand, ask for a change.
- Tool animations: each tool plays its own animation so you see what it does.

### Voice / wake
- No always-on wake word. **Hold-to-talk** global hotkey (⌃⌥ mac,
  Ctrl+Alt Win/Linux-X11; release to send), tap-to-type beside cursor,
  Esc stops reply. Wayland: bind CLI commands (`roamies --talk/--summon/
  --ask/--list/--panel`) in desktop keyboard settings — exactly the pattern
  ITACHI already documents for KDE.
- Live conversation (hands-free): say "let's talk", "bye"/Esc to stop.
- STT: macOS native (best 26+); Win/Linux local NVIDIA Parakeet TDT 0.6B
  ONNX (~670 MB one-time download, CC BY 4.0 model) — voice stays on PC.
  Mic picker in settings.
- TTS: text-only or voice+text; **Fish Audio** or Gemini voice with own key,
  or local VoiceStudio; per-look voices; panel shows voice model cost.

### PC control / memory / settings
- Opens apps/sites/files; click/type/scroll in other apps (UI Automation +
  OCR on Windows, accessibility on mac, Hyprland helper on Linux); borrows
  real cursor and returns it; excluded from screen capture on Windows.
- Memory: reviewable facts, forget individual facts; **Commitments** =
  reminders to the second + recurring; **Routines** = scheduled background
  agent work (last run / pause / run now); **Skills**: "remember how to do
  this" saves a workflow, install skill by name/GitHub/skills.sh, auto-learn
  toggle; **Connections**: add MCP app by asking ("Connect my Linear"),
  review connection + permissions.
- Models: Claude/ChatGPT sign-in, API keys, or local Ollama/LM Studio/
  OpenAI-compatible server (must answer before save; vision toggle);
  **Lite mode** for small models (chat/reminders/memory/web only, screen/
  draw/control/files/commands off); honest model-capability guidance
  (vision + tool-calling + GUI grounding + ≥32k context, ~13k is prompts/
  tools alone; warns if Ollama context too small; 0–1000 grid conversion
  for Qwen-VL family).

### Performance techniques visible / inferable
- Tauri (system webview, no bundled Chromium) + Rust shell + Node sidecar:
  small idle footprint vs Electron; native helpers for voice/hands so the
  webview never blocks on STT/OCR.
- Overlay click-through by **hit-rects** instead of cursor polling (Linux).
- Procedural canvas/WebGL rendering (point sphere, springs, dither) — no
  video/sprite-sheet assets; SFX synthesised with WebAudio, no audio files.
- Streaming replies + streaming markdown layout; local STT avoids round-trip.
- Honest degradation: Lite mode, per-OS capability matrix in README,
  fallback overlay host, `WEBKIT_DISABLE_DMABUF_RENDERER=1` troubleshooting.

### What ITACHI should steal (ideas only, AGPL)
Capsule/beside-cursor reply placement for mini; pin/expand answer cards;
walkthrough wait-for-click; commitments vs routines split with run-now/
pause/last-run; forget-one-fact memory UI; Lite mode; model capability
check + context-size warning before save; HANDS_OFF deny-list; hit-rect
click-through (post-freeze, native shell); token/voice-cost visibility;
draft-survives-navigation; signed updates + fallback feed.

---

## 2. ProjectJarvisTech/ULTRON-main — deep dive

Repo: https://github.com/ProjectJarvisTech/ULTRON-main — 109 stars, 40 forks,
**2 commits, 0 releases**, created 2026-12-04. GitHub licence detection:
"Other (NOASSERTION)"; a third-party setup guide reports **CC BY-NC 4.0**
(non-commercial). Either way: **not permissive — ideas only, no code/assets/
prompt copying.** README is a large feature manifesto; with 2 commits and no
release, treat every capability as unverified claim. Its tree mirrors a
family of similar Gemini-Live PyQt HUD assistants (actions/core/dashboard/
gui/providers/ui.py), so originality/lineage is unclear — another reason to
copy nothing.

### Source tree (root + component index)
- Root: `ULTRON LOCAL/`, `actions/`, `agents/`, `config/`, `core/`,
  `dashboard/`, `gui/`, `memory/`, `plugins/`, `providers/`,
  `public/assets/ultron/`, `tests/`, `voice_tests/`, `main.py`, `ui.py`,
  `setup.py`, `requirements.txt`, `AGENTS.md`, `LICENSE`, `readme.md`.
- Indexed components: `providers/engine_pipeline.py` (STT→LLM→TTS pipeline,
  tool-schema budgeting), `providers/engine_gemini_ultron.py`,
  `providers/base.py|registry.py|schema.py|llm_openai.py`,
  `core/llm_client.py`, `core/gemini.py`, `core/ultron_voice.py`,
  `core/tasks/engine.py|store|brain.py|research.py|desktop.py`,
  `core/routines/engine.py`, `gui/window.py`, `actions/web_search.py`.
  Flow: HUD speak/type → `main.py` routes Gemini Live or local pipeline →
  tools (desktop/browser/file/research) → spoken + shown result; persistent
  memory/config; resumable background task engine; scheduled routines.

### Claimed features
- Voice: Gemini Live real-time audio, multilingual auto-adapt, hybrid
  voice+keyboard, wake word, push-to-talk, mic/speaker selection + mic test
  + live input monitor, echo protection, ElevenLabs/Piper/OS TTS, local
  Whisper STT, avatar lip-sync.
- Providers: Gemini Live, OpenAI-compatible, Ollama, LM Studio, llama.cpp,
  vLLM, Groq, DeepSeek, Mistral, xAI, OpenRouter, Together; STT/LLM/TTS
  chosen independently (same principle ITACHI already has: chat multi-API,
  voice one API — ours is stricter by user rule).
- Agents: plan→execute→verify multi-step, background agents with
  **checkpoints/resume after restart**, monitor/redirect/stop; deep research
  PLAN→INVESTIGATE→REVIEW→WRITE→VERIFY with citations/confidence; custom
  agents as Markdown files with per-agent instructions, tool permissions,
  execution budgets.
- Desktop: launch/close/focus apps, window management, shortcuts, mouse/
  keyboard, volume/brightness/Wi-Fi/power, shutdown/restart with confirm;
  browser automation; file read/summarize; **clipboard intelligence**
  (translate/summarize/explain/correct copied text).
- Vision: screen capture analysis in conversation, webcam, dynamic HUD
  content (search/news/research/video/images/structured data).
- HUD/UI: futuristic command centre, animated avatar (lip-sync, blink, eye
  movement, expressions, listening/thinking/speaking/idle states), 3D
  reactor core, live waveform, CPU/RAM/GPU/temp/network gauges, transcript,
  task/routine panels; customisation: assistant name, user name, voice,
  interface colour, HUD appearance, interaction controls.
- Routines: one-time/weekly/monthly/interval/startup/idle-triggered;
  **opening briefing** (time, previous session, news, configurable topics);
  context-aware check-ins, inactivity intervals, **quiet hours**; reminders
  via OS schedulers (Task Scheduler/LaunchAgents/systemd).
- Web: multi-mode search (general/news/technical/product price/compare),
  page reading, background topic monitoring.
- Remote: LAN dashboard, QR pairing, authenticated sessions, expiry,
  revocation, optional HTTPS.
- Plugins: drop-in Python modules, auto-discovery. Security claims:
  confirm sensitive ops, undo supported changes, process verification,
  tool-result verification, explicit failed/unverified reporting, untrusted
  tool results labelled, provider fallback/timeouts.

### Performance techniques (claimed/inferable)
- Gemini Live streaming audio (no STT→LLM→TTS serial latency) vs pipeline
  engine fallback; tool-schema budgeting (smaller prompts = faster/cheaper);
  background task engine off the conversation thread; checkpoints avoid
  re-doing work. No published FPS/RAM/latency numbers — nothing measured.

### What ITACHI should steal (ideas only)
Opening briefing; quiet hours + check-ins; clipboard actions; Markdown
agent definitions with budgets (we have agents/skills — add budget field);
task checkpoint/resume + redirect; research verify step with confidence;
mic test + live input level in settings; undo where supported; dynamic
content panel cards. Reject: Gemini Live as voice (user rule: Fish only),
avatar/lip-sync (identity is Sharingan eye), unverified autonomy claims.

---

## 3. Broader world survey (licence each)

| Repo | Licence | What it is | Take for ITACHI |
|---|---|---|---|
| open-jarvis/OpenJarvis (Stanford SAIL) | **Apache-2.0** | Local-first personal AI framework; energy/FLOPs/latency/$ as first-class eval constraints; scheduled/on-demand/continuous agents; morning digest spoken briefing; GUI + CLI | Cost/latency budget per agent; digest preset; trace-based learning loop idea. Permissive + attribution if code reused |
| codeWithNitish01/OpenUltron | **Apache-2.0** | Voice assistant Win/Android on OpenJarvis; Pilot PC/phone control, asks before risky; free keys or offline; local voice-ID enrolment (3 sentences, voiceprint stays on PC) | Voice-ID enrolment UX; risky-action ask pattern. Permissive + attribution |
| leon-ai/leon | **MIT** | Long-running personal assistant; layered memory (temp context, persistent facts/prefs, daily summaries, per-profile isolation), agent act-observe-recover, Aurora visual answers (charts/forms in chat), skills, local wake/ASR/TTS via Python TCP server (faster-whisper + openWakeWord) | Layered memory + daily summary; visual-answer components; per-profile isolation. Permissive + attribution |
| alimaandev/Friday | **MIT** | JARVIS-class desktop: Zen mode (monochrome orb+chat, toggle full dashboard), ambient widgets orbiting orb, 3D reactive orb, computer control, plugin marketplace, custom tool builder, local RAG + knowledge graph, blackout privacy (network blocked, local forced, PRIVATE seal on orb), single SSE replaces 18 polling loops, wake-word auto-renew + voice auto-recovery | Zen/focus orb mode; blackout/private seal; **SSE instead of polling**; voice recovery. Permissive + attribution |
| AnaaySampat/jarvis-windows | **MIT** | Tauri+React HUD, Python backend; local wake + Groq Whisper (cloud STT only, honestly stated), Ctrl+Space PTT, model auto-routing by benchmark + rate-limit fallback, browser/desktop autopilot with per-step verify, phone remote QR+PIN, phone can never touch keys/settings | Model auto-router; autopilot step-verify; phone permission ceiling. Permissive + attribution |
| Smokey9824/JARVIS-Desk | **MIT** | Windows HUD, offline wake, follow-up window (20s silence → back to waiting), barge-in, Fish Audio optional voice | Follow-up window tuning. Permissive + attribution |
| Dix01/JARVIS | check before reuse (not verified here) | React+Three.js holographic HUD, arc-reactor + reactive rings, boot sequence, mouse-parallax, media bay, semantic memory galaxy | Boot sequence, parallax — ideas only until licence verified |
| pipecat-ai/pipecat | **BSD-2-Clause** | Python real-time voice pipeline: frame processors, interruption frames with priority, Silero VAD + Smart Turn end-of-turn model (local ONNX), transport-agnostic | Turn-taking/interruption model; sentence-level TTS pipelining. Permissive + attribution; heavy dep — borrow pattern, not whole framework |
| dscripka/openWakeWord | **Apache-2.0 code; CC BY-NC-SA pretrained models** | Offline wake word, 80ms frames, shared embedding + tiny classifier heads, Silero VAD gate, synthetic-speech training | Future local wake; **model licence is non-commercial** — train own head or keep browser phrase. Code permissive + attribution |
| OpenVoiceOS (ovos-core etc.) | **Apache-2.0** (predominantly; exceptions listed) | Modular voice OS: listener/core/audio/messagebus, skills vs plugins split, HiveMind satellites | Skills-vs-plugins vocabulary; satellite idea. Permissive + attribution |
| arwes/arwes | **MIT** (unmaintained alpha) | Sci-fi UI framework: animated frames, glows, sound effects, cyberprep | Frame/boot animation ideas; do not adopt React dep. Permissive + attribution |
| GitSquared/edex-ui | **GPL-3.0** (archived 2021) | Sci-fi terminal + system/network monitor, themes, CSS injection, touch keyboard | Ideas only (copyleft): telemetry panels around centre, theme files |
| NuclearVenom/Pebble | check before reuse | Tauri always-on-top overlay, Alt+Space, rich blocks (LaTeX/charts/maps/3D) **lazy-loaded only when block type appears**, render cache, viewport gating | Lazy renderer loading — ideas only until licence verified |
| EricTechPro/jarvis | inherits Roamies AGPL (fork) | Roamies fork + second-brain grounding | Ideas only |

Pattern across winners: (1) summon anywhere (hotkey/capsule/mini), not a
window you visit; (2) state you can see (orb states, tool animations,
private seal); (3) memory you can inspect/forget; (4) permissions off by
default, verify after act; (5) streaming everything (tokens, TTS sentences,
SSE events); (6) honest capability matrix per OS/model.

---

## 4. ITACHI 0.4.5 baseline (what already exists — do not re-add)
Backend-served UI settings (main/mini anim separate, themes, font scale,
motion level, sound cues, recognition lang, follow-up seconds, address
term, daily AI cap), controls preview, in-window hotkeys + KDE global
binding documented, auto-speak consistency with real playback-end, follow-up
window, daily DB backup ×7, hash-chained audit, chat import, mini popup,
canvas Sharingan orb with real mic/TTS AnalyserNode amplitude + synthetic
fallback labelled, rAF pause on hidden + watchdog restart, DPR cap on live
background (1.25 mobile / 1.5 desktop), telemetry 15s, mini settings poll 3s.

Known perf smells in current code (read, not changed):
- `drawOrb` redraws everything every frame for up to 3 canvases + wave +
  live background: 46 particles, 72+48 tick strokes, 56 waveform bars,
  2 radial gradients per orb per frame, clip + bezier tomoe paths.
- `mini.html` redraws at full rAF even when animation toggle is off
  (angle frozen but `draw()` still runs every frame) + 72 tick strokes.
- Many `backdrop-filter: blur()` panels (shell/style) over animated
  background — expensive compositing on a slow laptop GPU.
- Polling: mini 3s, telemetry 15s, core-state 2s, pentest 1.5s, clock 1s.
- `analyserLevel` allocates a new bins array every frame; synthetic level
  maps arrays every frame (GC churn).

---

## 5. Prioritised feature list feasible for Python FastAPI + canvas UI

### P0 — performance / lag-free (do first, invisible but felt)
1. **Pre-render static orb layers to offscreen sprites** (tick rings, iris
   disc, tomoe pattern, glow) once per size/theme; per frame only
   `drawImage` with rotation + dynamic bars/ripples/particles. MDN/web.dev:
   pre-render + batch calls + avoid shadowBlur/state churn. Expected: most
   of the 200+ strokes/frame gone.
2. **Draw only visible canvases** (IntersectionObserver + active-tab check):
   dashboard orb XOR voice orb XOR focus orb, not all three; wave only when
   voice panel visible. Mini: if anim off, draw once and stop rAF entirely.
3. **Adaptive FPS**: idle 30fps (or 20 on battery/`hardwareConcurrency` low),
   listening/speaking/thinking 60; frame-time EMA auto-degrades particle/
   tick counts; `motion_level=less` already exists — wire it to fps+counts.
4. **Cache gradients & paths**: gradient objects keyed by radius/theme
   (recreate only on resize/state), `Path2D` for tomoe/ticks reused with
   transforms; reuse typed arrays for bins (no per-frame allocation).
5. **Cap DPR for orb canvases** like live-bg already does (≤1.5, mini ≤1.25);
   integer-coordinate `drawImage`; `getContext('2d',{alpha:false})` where
   background is opaque.
6. **Cut backdrop-filter**: blur only topbar/sidebar, remove from cards over
   animated bg (use translucent solid); `will-change` only on the 2-3
   animated HUD layers, removed when motion off.
7. **SSE event stream** (`/api/events`) replacing mini 3s poll + core-state
   2s + telemetry poll (Friday pattern: 1 SSE vs 18 loops): settings change,
   state, telemetry tick, approval pending pushed instantly; keep poll as
   fallback with backoff. FastAPI `StreamingResponse`, no new deps.
8. **Sentence-streamed TTS**: split streamed LLM tokens into sentences,
   synth Fish per sentence, play queue gaplessly (Pipecat pattern) — first
   audio in ~1 sentence instead of full reply; barge-in cancels queue.
9. **Tool-schema budgeting + prompt trimming** per agent (ULTRON pipeline
   idea): send only relevant tools; measure tokens/latency per turn and show
   in usage (Roamies token panel). Cache provider model lists.
10. **Startup laziness**: defer pentest/cyber/voice-studio JS init until tab
    opened (Pebble lazy-block pattern); service-worker precache shell only.

### P1 — high-value UX (small, fits current stack)
11. **Reply placement for mini**: Capsule (top-centre slim bar) / Mini eye /
    Beside-cursor not possible in browser — offer Capsule + Eye + Hidden,
    keep-replies-up toggle (Roamies). Pure CSS/JS + settings field.
12. **Answer cards**: chart/table/timeline/quiz rendered as pinned,
    expandable cards beside chat (canvas/SVG, no lib); pin survives tab
    switch; "change this card" re-asks with card context (Roamies/Leon Aurora).
13. **Commitments vs Routines UI**: reminders tick-off list (Today/Later),
    routines with last-run/pause/run-now (Roamies) on existing automation.
14. **Memory inspector**: list facts, forget-one, source/date, assumed vs
    confirmed (Roamies/Leon layered memory + daily summary card).
15. **Opening briefing + quiet hours + check-ins** (ULTRON/OpenJarvis):
    time, yesterday summary, reminders, news topics; quiet hours suppress
    check-ins/sound; all opt-in, local schedule in FastAPI.
16. **Clipboard actions** (ULTRON): paste/selected text → translate/
    summarize/explain/fix buttons in composer; no background clipboard read.
17. **Mic test + live level meter + speaker test** in Voice Studio
    (ULTRON); honest STT/TTS provider pills already exist — add levels.
18. **Tool activity animation labels**: each tool shows named state on orb/
    mini ("Searching…", "Opening app…") with elapsed + cancel (Roamies tool
    animations, text version — cheap, no new art).
19. **Lite mode + model capability check** (Roamies): per-model toggles
    (vision/tools/screen off), context-size warning, provider must answer
    self-test before save (we have self-test — make it gating, with override).
20. **Blackout/private seal** (Friday): one toggle blocks network tools +
    cloud providers, PRIVATE badge on orb/mini; honest because enforced in
    backend gateway, not just UI.
21. **Draft + state survival**: composer draft, scroll, open card survive
    tab/page switch (Roamies Home draft).
22. **Walkthrough mode (lite)**: step card + highlight ring on our own UI
    elements, wait-for-click next step (Roamies) — for onboarding/settings
    help inside ITACHI first; other-apps pointing stays companion/AT-SPI.

### P2 — nice, post-0.4.5 / needs decision
23. Ask-about-area: region screenshot via companion → vision model → card.
24. Skills: "remember how to do this" workflow capture; MCP connection
    review UI (permissions per connection) — backend exists in part.
25. Task checkpoint/resume + redirect for background agents; research
    VERIFY step with confidence + citations panel.
26. Phone remote ceiling: paired phone can ask/run read-only, never keys/
    settings (jarvis-windows); QR+PIN pairing, session expiry/revoke.
27. Boot sequence (short, skippable, motion-off aware) + mouse-parallax
    depth on dashboard only, transform-only (compositor-friendly).
28. Local wake word via openWakeWord pattern — train own "Itachi" head
    (pretrained models CC BY-NC-SA); measure CPU on slow laptop first.
29. Voice-ID enrolment (OpenUltron pattern) — local voiceprint, opt-in.
30. Signed update check + fallback feed (Roamies) for AppImage.

### Reject / defer (with reason)
- Gemini Live voice, ElevenLabs/multi-TTS picker — user rule: Fish only.
- Avatar/lip-sync/humanoid looks, fan-tribute characters — Sharingan
  identity approved; IP risk.
- Tauri/Rust rewrite, Three.js orb, React HUD — heavy, slow laptop, canvas
  already good; revisit only if native overlay (click-through hit-rects,
  beside-cursor) becomes a user-ordered feature.
- Local LLM/STT downloads (Parakeet 670MB, Whisper, Ollama) — slow PC rule;
  cloud + browser only.
- Copying any Roamies (AGPL), ULTRON (CC BY-NC/custom), eDEX (GPL) code,
  assets, or prompt text. Permissive reuse (MIT/Apache/BSD above) only with
  attribution + licence notice in a THIRD_PARTY_NOTICES file.

---

## 6. Lag-free checklist for implementation (canvas + FastAPI)
- One rAF loop total; dt-clamped (already), integrated angles (already —
  no jumps on speed change); pause on hidden (already) + occluded/mini-off.
- Sprites > strokes; Path2D > rebuilt beziers; batch by style; no
  shadowBlur (already none); gradients cached; typed arrays reused.
- Transform/opacity-only CSS animation; backdrop-filter rationed;
  `content-visibility:auto` for long lists (history/reports).
- Streaming: LLM tokens → sentence TTS queue; SSE for state; HTTP keep-alive;
  gzip/brotli static; cache headers + SW precache; no polling <5s.
- Backend: async everywhere, tool calls off request path with job IDs,
  per-agent token/latency budget + circuit breaker (exists — surface it),
  SQLite WAL (exists), indexes on memory/history search.
- Measure: frame-time p95 + long-task count in a hidden perf overlay
  (Ctrl+Alt+P), idle CPU/RAM of backend+mini recorded per release;
  PASS only on the physical Arch laptop, not VM.

## Sources
- https://github.com/KenKaiii/Roamies (+ AGENTS.md, README live 2026-12-25)
- https://github.com/ProjectJarvisTech/ULTRON-main (README/tree live 2026-12-25)
- World survey repos as tabled in §3 (GitHub licence + README via search,
  2026-12-25); canvas guidance: web.dev canvas performance, MDN Optimizing
  canvas. Star/commit counts are crawl-time snapshots, not guarantees.
