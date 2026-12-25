# Reference study — ITACHI / OpenSkydive → VENOM

Studied 2026-12-24 from the user-shared video and the two GitHub repos.
**Ideas adapted, no code or assets copied.** VENOM keeps its own branding
(black/charcoal + venom-green), its own architecture (FastAPI + PWA + Arch
companion) and its honest status-indicator rules.

## Sources

| Source | What it is | License / platform | Usable here? |
|---|---|---|---|
| YouTube: "I Built My Own JARVIS AI That Controls My PC!" — TECH GPT (`youtu.be/leCUkApFzmo`) | Demo of **ITACHI**, a voice PC-control assistant with a HUD cockpit UI, screen-watching mode, day planning, research with sources | Video (reference only) | Ideas only |
| `techgptoffical/ITACHI` (78★ at check) | The assistant from the video, built on OpenSkydive | MIT, **C# / .NET, Windows 10/11** | **No** — user is on Arch Linux; Windows code cannot run there. UI/UX ideas only |
| `Anil-matcha/open-skydive` (4,804★ at check) | Voice-and-screen agent framework ITACHI builds on | MIT, Python, **macOS-first** | Partially — Python ideas (doctor, dry-run, check-steps, replay) port cleanly; macOS screen/voice plumbing does not |

Star counts are as verified by the parent agent on 2026-12-24; they will drift.

## What the reference does (observed)

- **Glass cockpit HUD**: full-screen frame with glowing corner brackets,
  angled/clipped-corner glass panels, a large concentric "eye" orb in the
  centre whose rings rotate/pulse with assistant state, left system column
  (segmented meters, processor-core bars, voice panel with dotted waveform),
  right column (Today timeline, storage, accounts), top clock + honest
  status pills ("Microphone closed", "Core not running"), bottom circular
  dock navigation.
- **"Sharingan Mode"** screen-watching vision: the assistant looks at the
  screen and answers about it.
- **Natural voice** instead of robotic TTS; Hindi/Hinglish talk-or-type.
- **Day planning / reminders** as a first-class surface (Today timeline).
- **Research with sources + pictures** and a guided presentation.
- **Safety posture**: ask-first before irreversible actions, an action
  record, emergency stop.
- **Bring-your-own-AI**: Gemini / OpenAI / Claude / OpenRouter / Groq /
  OpenAI-compatible / local models.
- **OpenSkydive engineering**: `doctor` command (plain-words diagnostics),
  dry-run mode, `--check-steps` (verify each action), replay of past runs,
  demo mode without an API key.

## Adopted into VENOM (adapted, original implementation)

| Idea | VENOM implementation |
|---|---|
| HUD cockpit | Dashboard rebuilt as HUD: corner-bracket frame, clipped-corner glass panels, concentric-ring VENOM orb (SVG rings/ticks/arcs, state-driven speed/glow), left system panel with segmented meters from **real** `/api/status` (RAM/disk/CPU/network), per-core bars from real `/proc/stat`, voice panel with mic ring + dotted waveform tied to real listening/speaking state, right Today timeline from real automation tasks, storage from real disk data, integrations with honest empty states, top clock/date + status pills, bottom dock wired to real sections |
| Deep Focus | Fullscreen orb mode; theme shifts venom-green → deep green/purple-gold accent with smooth transition; talk-or-type; emergency stop always visible |
| Screen vision | **VENOM Vision** (our name/branding): explicit user trigger only, ask-first toggle, companion screenshot or uploaded image → vision-capable provider when a key exists; otherwise OCR (tesseract) + metadata + honest **BLOCKED**. Screenshot held in backend memory only, never stored by default, never continuous |
| Natural voice, Hindi/Hinglish | Already VENOM's direction: Fish Audio primary TTS, browser fallback, en/hi/hinglish profiles, talk-or-type everywhere |
| Day planning | Dashboard day-planner widget + Today timeline; rule-based plan labelled as such, AI-enhanced only when a provider is configured |
| Research with sources/pictures | Research agent returns source cards (URL, title, snippet, real `og:image` when the page provides one — never a fake image); sources saved into memory with the report |
| Ask-first + action record + emergency stop | Already present (permission categories, audit log, emergency stop); extended with **action replay**: filterable history with per-task step timeline (queued → running → verified/failed/cancelled) |
| Bring-your-own-AI | Already present (provider manager, custom endpoints, multiple keys, fallback) |
| `doctor` | `python -m app.doctor` + `GET /api/doctor` + Settings card: plain-words 🟢🟡🔴⚪ checks, no secret values, no paid API calls |
| Dry-run + check-steps | Device tasks accept `dry_run=true`: returns the planned action + how it would be verified, executes nothing, audit-logged as dry-run; companion re-checks dry-run locally (defense in depth) |
| Demo without key | Already VENOM behaviour: tool commands, browser voice and dashboard work with no provider; AI parts show honest BLOCKED/setup states |

## Rejected / not copied, and why

- **ITACHI code (C#/.NET, Windows)** — cannot run on the user's Arch Linux;
  VENOM's companion is Python/stdlib and allowlist-based.
- **Sharingan eye artwork / Naruto branding** — copyrighted franchise
  imagery; VENOM uses its own orb identity. The *layout language* (rings,
  ticks, arcs, clipped panels) is generic HUD vocabulary, re-drawn from
  scratch in CSS/SVG.
- **Continuous screen watching** — privacy: VENOM Vision is explicit-trigger
  only, ask-first, memory-only. No background screen upload, ever.
- **macOS-first screen/voice plumbing (OpenSkydive)** — wrong platform;
  VENOM uses KDE/Wayland-aware companion tools (spectacle/kdotool/wpctl).
- **Fake/demo data in panels** — the reference shows some placeholder-looking
  values; VENOM panels show real backend data or honest ⚪/empty states
  (e.g. network rate is ⚪ until a second sample exists, GPU is not shown
  because the backend cannot measure it).

## UI / animation analysis (from repo screenshots, parent-inspected)

Anatomy observed in `cockpit.jpg` / `deep-focus.jpg` (docs/images):

- Full-screen HUD frame: glowing corner brackets and edge lines, thin
  technical connector lines from panels toward the centre orb.
- Centre orb: multiple concentric rings with tick marks and arc segments
  around an iris; idle vs thinking changes ring speed and glow; Deep Focus
  shifts the whole theme (blue → gold in ITACHI) with an ornate inner
  pattern and orbiting arcs.
- Panels: angled/clipped (octagonal) corners, thin glowing borders, small
  caps headers with an underline accent, close buttons.
- Left: System Status with segmented dotted meters (CPU/RAM/GPU/disk,
  network up/down), "Processor Cores" 3D bar skyline (height = load,
  depth = history), Voice Assistant panel (mic ring, dotted waveform,
  state text, hotkey hints).
- Right: Today timeline (hour rail, glowing now-marker, task blocks),
  Storage 3D pillars per drive, Accounts panel with an honest
  "core hasn't reported yet" empty state.
- Top centre: clock/date in a clipped pill. Top corners: honest status
  pills. Bottom centre: circular dock buttons with labels, active item
  glowing/underlined.
- Animation language: slow ring rotation, pulsing glow, scanning arcs,
  panel fade/slide-in, waveform dots while listening/speaking, smooth
  theme-colour transition in focus mode.

VENOM adaptation keeps this *language* with VENOM identity: venom-green
(+ purple secondary) instead of blue/gold, an orb (not an eye/Sharingan),
real data in every meter, `prefers-reduced-motion` respected, CSS
transform/opacity animations, rAF only for orb/waveform and paused when the
tab is hidden, and a simplified stacked mobile layout with bottom dock and
no horizontal overflow.

## Eye animation inspiration (2026-12-24, user-approved, MIT)

Inspected `techgptoffical/ITACHI` (MIT) `src/Itachi.Spatial/Oculus.cs`,
`Motion.cs`, `Fx.hlsl` (iris/voice shaders) and `assets/cues.json` for
animation technique/parameters only. No code or image assets copied; our
eye is original canvas drawing. Adapted ideas/parameters:

- Tomoe proportions from their `marks()` distance field: head orbit ~.575
  of iris, head radius ~.128, tail sweeping ~.74 rad behind the head with
  outward-bowing centre-line and tapering thickness — reimplemented as
  overlapping discs along a polar curve in `drawSharingan`.
- State pupil spring targets from `Oculus.Set` (listening dilates .44,
  thinking constricts .28, speaking .34, idle .36) with a spring integrator
  (w=13, damping .7, cf. `Motion.Spring`).
- Spin-up with motion-blur ghosts + exp-decay glow flash (cf. their deepen
  spin `7/3 * run^2.2`, blur derivative, `exp(-t/.22)` flash, cue timeline
  unlock/spin/peak in `cues.json`); smootherstep easing (cf. `Mo.Ease`).
- Voice bars newest-at-bottom with age fade (cf. `ps_voice` history bars),
  driven by our real mic/TTS AnalyserNode bins where a stream exists.

Ours: crimson-always iris (theirs is blue→red only in Deep), canvas 2D
instead of HLSL distance fields, ripple rings + circular waveform +
dotted voice-panel waveform sharing one amplitude source, synthetic
envelope fallback for speechSynthesis (no stream), `?orbstate=` preview.

## Eye anatomy (deep research 2026-12-24, user: "eye thik se nhi bna")

Researched Itachi eye references (image search: three-tomoe Sharingan and
Itachi Mangekyo patterns) after the user rejected the previous eye.
Findings, measured against iris radius R:

**Three-tomoe Sharingan**
- Iris is **flat saturated crimson** — minimal gradient, darker only at the
  very edge; no vignette, no texture rings.
- **Thick black outer rim** around the iris.
- **Medium black pupil** at centre, radius ≈ .185R (diameter ≈ 18% of iris
  diameter). No dominating white highlight (tiny or none — menacing, not cute).
- A **thin black ring at ≈ .57R** around the pupil.
- **Three large bold tomoe** spaced 120°, one near the top. Their round
  heads (radius ≈ .205R, diameter ≈ 20% of iris diameter) sit **on** the
  ring — the ring passes through the tomoe heads.
- Tomoe tails taper to a point and curve tangentially counter-clockwise,
  narrow (not leaf/tadpole shaped): outer edge convex, inner edge concave.

Previous faults fixed: tomoe too small (.135R) with no connecting ring,
iris dark-gradient/vignetted with texture rings, pupil too small with a
big cute highlight, Mangekyo blades straight/thin like fan blades.

**Itachi Mangekyo — REMOVED per user decision (2026-12-24)**
User approved the 3-tomoe eye ("Ye acha hai"), rejected the Mangekyo
("Ye bekar"), then confirmed "YHI rkh" (keep this one). Mangekyo morph
pattern was removed entirely: Deep Focus keeps the gold HUD theme, bigger
orb, waves and tomoe spin-up, but the eye pattern is the approved
3-tomoe Sharingan everywhere. Researched Mangekyo anatomy (for record):
three long scythe blades to ~.92–.97R, thin ring ~.70–.75R behind
blades, small red centre ~.12–.14R — not implemented, by user choice.

**Chosen proportions (implemented, shared `tomoePath`/`drawTomoeRing`)**

| Element | Value |
|---|---|
| Iris | flat `#e81424 → #d9041d`, edge `#a80316/#7a0211`, red disc .945R inside black rim |
| Pupil | .185R nominal (spring .166–.187R by state), highlight .018R @ 50% |
| Tomoe ring | .57R, line ≈ .14 × head radius |
| Tomoe head | .205R radius, heads centred on the ring |
| Tomoe tail | bezier comma, tip 2.0 head-radii tangentially, narrow taper |
| Deep Focus eye | same approved 3-tomoe pattern, gold HUD, tomoe spin-up ≥1.15 rad/s |
| Background moon | same tomoe geometry, rings at .52/.80 of moon radius, heads .078/.088 |

Drawing is original canvas code matching the iconic pattern the user
requested for his personal project; no copyrighted image is embedded.
Applied everywhere: dashboard orb, Deep Focus, voice-page mini-orb,
background moon tomoe rings, PWA `icon.svg`, sidebar logo.

## User rules (2026-12-24): research-first, multi-API chat, one voice API

1. **"Pura sb kuch research krke bnaya kr"** — research first, always:
   before building/changing any feature, research official docs/references/
   best practice, note findings here or in the relevant doc, then implement.
   No guessing shapes, APIs or parameters.
2. **Chat AI = multiple APIs by need** — many providers + many keys
   (rotation), per-agent provider/model assignment, fallback chain.
3. **Voice = ek hi API (Fish Audio)** — other cloud TTS providers
   (ElevenLabs/Cartesia/Deepgram/OpenAI/Google/Azure/custom) removed from
   Voice Studio UI and profile creation (API refuses non-Fish profiles);
   backend code dormant, not presented as options. Voice profiles =
   different Fish voices (`reference_id`) + speed/language under one Fish
   key. Browser voice = automatic fallback only, clearly labelled.
   STT = browser speech recognition only.

### Free chat-API research (2026-12-24, verify at signup — limits change)

| Provider | Free? | Models / limits at research date | Card |
|---|---|---|---|
| Groq | Yes, permanent free plan | `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`; ~10 RPM / 100 RPD / 8K TPM / 200K TPD per model (cut from 30/1000 in Dec 2026). Llama left free plan Aug 2026 — old `llama-3.3-70b-versatile` default was stale, preset updated | No |
| Gemini (AI Studio) | Yes | Default `gemini-3-flash-preview` — live-verified 2026-12-24 on a new-user key (200, 2.7s). `gemini-2.5-flash` = 404 "no longer available to new users" on new keys; `gemini-flash-latest` can 503 under high demand → keep Groq fallback. Limits per project, shown only in AI Studio; free-tier content may improve Google products | No |
| OpenRouter | Yes (`:free` models) | 20 RPM / 50 RPD; 1,000 RPD after $10 lifetime credits; free roster rotates — fetch models, pick a `:free` ID | No (for 50 RPD) |
| Cerebras | **No permanent free** | $5 trial credit / 30 days, payment method required, ~5 RPM trial | Yes |

Recommendation for the user: get **Groq + Gemini** free keys first (no card),
add OpenRouter `:free` as fallback; assign per agent in Agents page
(e.g. main = Gemini Flash, coding/research = Groq gpt-oss-120b,
fast replies = gpt-oss-20b), fallback order Groq → Gemini → OpenRouter.

## 0.4.4 repo research (ideas only, no code/assets copied)
- techgptoffical/ITACHI (MIT, Windows C#): voice/text, Ctrl+Alt+V talk,
  Ctrl+Alt+End stop, mini eye overlay, label-based UI control, Hinglish.
  Ours already: companion UI control, Hinglish, mini popup (0.4.4).
  Added idea: Ctrl+Alt+V / Ctrl+Alt+End hotkeys in app window.
- OpenUltron (MIT/Apache): floating orb, offline wake word, speaker lock.
  Ours: browser wake phrase; offline wake/speaker-lock NOT added (heavy,
  freeze) — future candidate.
- GLaSSIST / linux-jarvis / softfall: tray + overlay + wake/hotkey,
  follow-up without wake word, instant local commands. Ours: tray
  companion + tool routing instant commands already; follow-up window
  future candidate.
