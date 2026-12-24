# ITACHI Unified Upgrade — Audit (Step 1)

Date: 2026-12-24 (Asia/Kolkata). Scope: audit + backup + research only.
No code changed, nothing pushed/deployed, laptop not touched.
**Note: the user's unified spec was truncated at section 14** — gaps below cover
the sections named in the Step 1+2 brief; anything after §14 is NOT audited
until the full spec is re-sent.

## Backup (pre-unified snapshot)

- Path: `~/workspace/venom-backups/itachi-pre-unified-2026-12-24.tar.gz`
- Size: 39,577,421 bytes (38 MiB), 185 entries
- SHA-256: `a78310b8d349d79268a6abb32adc1f3ea2ea4d50ced59c94238d3bf87ebbf8c6`
- Excluded: `.venv/`, `.pytest_cache/`, `__pycache__/`, release tarballs/zips,
  `companion-go/dist/` (binaries reproducible; release folders' non-tarball
  contents, screenshots, demo mp4/mp3 are included — hence 38 MiB).
- Git: **not a git repository** (`git status` → fatal). Tar is the only
  snapshot; no commit made. Recommend `git init` + first commit as an early
  unified step (user approval), since tarballs don't give diffs/rollback per change.

## Architecture summary (as found)

```
PWA dashboard static/ (index.html 553 + app.js 1742 + style.css 338 lines, 17 pages)
  └─ HTTP/SSE ─► FastAPI app/main.py (1166 lines, 73 routes, optional bearer auth)
       ├─ providers.py (312)  OpenAI-compat / Gemini native / Anthropic native,
       │                      multi-key rotation, provider fallback, streaming (SSE),
       │                      model discovery, self-test, health/latency recording
       ├─ presets.py (61)     Groq, Gemini, OpenAI, Anthropic, OpenRouter, DeepSeek,
       │                      Together, Cerebras, Ollama, LM Studio, custom; Fish voice preset
       ├─ agents.py (369)     12 seeded agents, keyword orchestrate (EN+Hinglish),
       │                      permission categories, emergency stop, delegation
       ├─ tools.py (686)      system info, jailed files, SSRF-guarded fetch, coding
       │                      edit/backup/rollback, terminal risk classifier (py mirror), OCR hook
       ├─ browser_agent.py (397) Playwright Chromium: open/click/type/tabs/forms/
       │                      downloads/screenshot/aria snapshot, verified actions
       ├─ computer_use.py (1017) plan→observe→act→verify loop, cu_tasks/cu_steps/
       │                      cu_confirmations, recovery, uncertain-step no-retry
       ├─ vision.py (268) + vision_ground.py (421) ask-first image analysis,
       │                      OCR/metadata fallback, honest BLOCKED without key
       ├─ voice.py (149) + voice_cloud.py (522) Fish Audio primary (one voice API
       │                      rule enforced in main.py `_fish_only`), other cloud engines
       │                      present in code, edge-tts/browser fallback, Whisper STT fwd
       ├─ automation.py (78) + planner.py (120) scheduled/recurring tasks, reminders,
       │                      day planner (rule-based + optional AI)
       ├─ doctor.py (211)     diagnostics 🟢🟡🔴⚪, no secret leakage
       ├─ db.py (246)         SQLite WAL, 14 tables, additive migrations, agent seed
       ├─ crypto.py (53)      Fernet-encrypted provider/voice keys, masked display
       └─ supabase_adapter.py (37) optional memory sync (off by default)
companion-go/ (~7.5k LOC Go) outbound-only long-poll client, tray, keyring token,
  AT-SPI (835) / UIA / X11 input / Wayland portal, PTY terminal + deterministic
  T0–T3 classifier (673), jailed files (748), resource caps, dedupe, self-update stub
companion/venom_companion.py  legacy Python companion (superseded by Go, still shipped)
spikes/  Phase-0 proofs: atspi, ocr, portal, ptyterm, uia, x11input
tests/   3 files, 62 test functions; THIS AUDIT re-ran: 59 passed, 2 skipped (54s)
companion-go/*_test.go  18 Go test functions (not re-run in this audit)
docs     15 root .md (README, ARCHITECTURE, TEST_REPORT, UNIVERSAL_COMPATIBILITY,
         COMPUTER_USE_GAP_ANALYSIS, ACCEPTANCE_CRITERIA, SPIKE_REPORT, …)
release/ itachi-companion 0.1.1 + 0.2.0 folders/tarballs; screenshots/ 24 PNGs
```

Live-verified earlier today (per TEST_REPORT.md / MEMORY, not re-verified here):
Groq `openai/gpt-oss-120b`, Gemini `gemini-3-flash-preview`, Fish Audio Hindi
voice `s3-pro-free` — keys in Muse Secure Vault only; **dashboard on laptop
still has no keys entered**, laptop access revoked 2026-12-23, nothing deployed.

## Feature inventory

Legend: WORKING = code + tests/evidence in VM · PARTIAL = code exists but
unverified on real hardware / mocked / incomplete · BROKEN = known failing ·
MISSING = no code. "Working" never means laptop/phone-verified unless stated.

| # | Feature | Status | Evidence |
|---|---------|--------|----------|
| 1 | Provider CRUD + presets (11) + custom endpoint | WORKING | `app/main.py` providers routes, `app/presets.py`; tests PASS |
| 2 | Multi-key rotation + provider fallback + health | WORKING | `app/providers.py:48-150`; mocked-HTTP tests |
| 3 | Chat + SSE streaming (true stream OpenAI-compat only) | WORKING | `providers.py:151` (Gemini/Anthropic = one chunk, labelled) |
| 4 | Model discovery / test-connection / self-test | WORKING | `providers.py:194-312`; live Groq/Gemini PASS 2026-12-24 (vault keys) |
| 5 | Per-agent provider+model assignment, model⇄voice independence | WORKING | `db.py` agents FKs, `exclude_unset`; dedicated test |
| 6 | Fish Audio TTS (streaming, voices, preview, credit) | WORKING | `voice_cloud.py`; live PASS, `itachi-voice-test.mp3` (67 KB) |
| 7 | Other cloud TTS engines (ElevenLabs/Cartesia/…) | PARTIAL | code + mocked tests; blocked by Fish-only user rule in UI/API |
| 8 | Browser STT/TTS, mic level, barge-in, "Hey Itachi" wake (SpeechRecognition) | PARTIAL | `static/app.js:229-324`; real mic/phone NOT TESTED |
| 9 | Server STT (Groq/OpenAI Whisper forward, Deepgram) | PARTIAL | `voice.py:104-149`; mocked/honest-503 only, no live mic test |
| 10 | 12 agents + keyword orchestration + delegation | WORKING | `db.py` AGENT_SEED, `agents.py:349`; intent routing is regex, not LLM-planned |
| 11 | Memory CRUD/search/export/import | WORKING | `main.py:694-753`; plain SQLite LIKE search, no embeddings |
| 12 | Supabase memory sync | PARTIAL | `supabase_adapter.py`; NOT TESTED, off by default |
| 13 | Reminders / scheduled+recurring tasks / day planner | WORKING | `automation.py`, `planner.py`; no push/email/calendar delivery |
| 14 | Browser agent (Playwright, verified actions, SSRF guard) | WORKING | `browser_agent.py`; real Chromium tests on local pages |
| 15 | Coding tools (jailed read/edit/backup/rollback/run tests) | WORKING | `tools.py:378-641`; no repo-map, no git integration |
| 16 | Computer-use loop (plan/observe/act/verify/confirm/recover) | PARTIAL | `computer_use.py` + 21 tests; end-to-end on real desktop NOT TESTED |
| 17 | Go companion: pairing, long-poll, allowlisted actions, tray | PARTIAL | VM integration PASS, idle RSS 9.3 MB; KDE tray/keyring NOT TESTED |
| 18 | Go companion: AT-SPI / X11 input | WORKING (VM) | SPIKE_REPORT A/D PASS; KDE Wayland portal runtime NOT TESTED |
| 19 | Windows companion (UIA, input, adapter) | PARTIAL | cross-compiles+vets; runtime NOT TESTED (no Windows) |
| 20 | Terminal PTY + T0–T3 deterministic classifier | WORKING (VM) | `classifier.go`, spike E 42/42; mirrored in `tools.py:464-552` |
| 21 | Vision analysis (ask-first, OCR/metadata, BLOCKED honesty) | PARTIAL | `vision.py`; live vision-model description not yet run |
| 22 | Permissions (safe/system/files/network/media/high_impact/destructive) + emergency stop | WORKING | `agents.py:19-29,152-159`; category names ≠ unified spec (see gaps) |
| 23 | Doctor diagnostics, logs, action replay, dry-run device tasks | WORKING | `doctor.py`, `main.py:1109` replay; tests PASS |
| 24 | HUD dashboard: orb canvas, Deep Focus, 17 pages, PWA shell | WORKING (VM) | `static/`; 24 screenshots; phone install/perf NOT TESTED |
| 25 | Auth (optional bearer), security headers, rate limit, encrypted keys | WORKING | `main.py` middleware, `crypto.py`; single-user only, no accounts/roles |
| 26 | Installers (.deb built; NSIS/PKGBUILD/rpm/AppImage scripts) | PARTIAL | `companion-go/packaging/`; only .deb built+inspected in VM |
| 27 | Legacy Python companion | PARTIAL | `companion/`; duplicate of Go companion — retire or keep as fallback? |
| 28 | Edge-TTS live synthesis | BROKEN (VM) | TEST_REPORT #30: VM proxy breaks TLS; graceful fallback; laptop retest pending |
| 29 | Model profiles (named bundles: model+params+fallback+budget per task type) | MISSING | only per-provider params + per-agent assignment; no profile entity |
| 30 | Usage/cost/token accounting, budgets, rate-limit dashboard | MISSING | latency/health only; no token counts stored |
| 31 | Semantic memory (embeddings, auto-extraction, user profile graph) | MISSING | keyword search only; nothing auto-learned from chat |
| 32 | Calendar/email/messaging integrations (Gmail, WhatsApp, Telegram…) | MISSING | zero code (grep clean) |
| 33 | Cybersecurity engine (13 agents, sec tools, workflow, verification) | MISSING | only generic "security" agent = audit logs + emergency stop |
| 34 | Report generator (PDF/DOCX/HTML pentest or research reports) | MISSING | research saves text report to memory only |
| 35 | Skills/plugins system + MCP client/server | MISSING | tools hard-coded in `agents.py`/`tools.py`; no registry/discovery |
| 36 | Cross-device sync (phone↔laptop↔cloud state, multi-device) | MISSING | single SQLite + device task queue; no state sync/conflict handling |
| 37 | Low-spec modes (lite UI, animation/perf toggles, resource profiles) | MISSING | budgets measured (≤110 MB idle) but no user-facing modes; orb always animates (reduced-motion respected) |
| 38 | Offline wake word (openWakeWord) / offline TTS-STT | MISSING | wake = browser SpeechRecognition (cloud-backed in Chrome); Piper endpoint stub only (`voice_cloud.py:280`) |
| 39 | Multi-user / roles / audit-grade identity | MISSING | one optional shared bearer token |
| 40 | Self-update (companion + backend) | PARTIAL | `companion-go/update.go` (158 lines) present; no signed release channel verified |

Counts: **WORKING 17 · PARTIAL 12 · BROKEN 1 · MISSING 10** (of 40 rows).

## UI / audio inspection notes

- 17 pages: dashboard(HUD), chat, voice, focus, vision, agents, models,
  studio, memory, automation, pc, computer-use, browser, files, system,
  security, settings (`static/index.html:21-37`). No pages yet for:
  cybersecurity, reports, skills/plugins, integrations, usage/cost.
- Orb: original canvas Sharingan-style drawing, state morphs
  idle/listening/thinking/speaking/focus, AnalyserNode-driven waves for mic +
  server TTS element; browser speechSynthesis has no stream → word-boundary
  pulse fallback (honest, `app.js:238-242`). `?orbstate=` preview uses
  simulated amplitude — dev/screenshot only, must never ship as "live".
- Audio: Fish streaming TTS wired to `<audio id=ttsAudio>`; mic test with
  level meter; interrupt/barge-in cancels synthesis. No audio device
  selection, no VAD/turn-taking, no echo cancellation handling, no
  always-listening service (wake only while tab open + recognition running).
- Honesty states are consistently surfaced (🟢🟡🔴⚪ badges, BLOCKED labels,
  "laptop disconnected" pill) — preserve this in unified UI.
- A11y/perf: reduced-motion static frame exists; no lite mode, no
  animation kill-switch, canvas rAF pauses when tab hidden. Mobile layout
  verified at 390×844 in VM only.

## Gaps vs unified spec (sections named in brief)

1. **Model gateway / profiles** — Gateway core exists (rotation, fallback,
   streaming, health) but: no named profiles, no per-task routing policy
   (cheap/fast/smart/private), no token/cost accounting or budget caps, no
   caching, no structured-output/tool-calling abstraction (chat is text-only;
   tools are regex-routed, models never emit tool calls), Gemini/Anthropic
   streaming is fake-chunked. Biggest architectural gap: **no LLM tool-calling
   loop** — orchestration is keyword matching (`agents.py:320-369`).
2. **Personal AI memory / reminders** — CRUD memory + reminders work; missing
   auto-extraction from conversation, semantic recall, user-profile facts
   with provenance/confidence, reminder delivery channels (push/email/
   messaging), calendar awareness, snooze/recurrence UX beyond interval.
3. **Cybersecurity engine (13 agents + tools + workflow + verification)** —
   entirely MISSING. No sec agents, no tool wrappers (nmap etc.), no scope/
   authorization model, no findings store, no verification (re-test) loop.
   Must be authorized-target-only by design (scope allowlist, proof-before-
   report) — see RESEARCH_UNIFIED.md verdicts (Strix/Shannon/PentAGI/HexStrike).
4. **Report generator** — MISSING. No PDF/DOCX/HTML export, no templates,
   no evidence embedding (screenshots/logs), no severity scoring (CVSS).
5. **Orchestration** — Single-level delegation + CU step loop exist; missing
   durable multi-agent workflows (checkpoint/resume across restarts for
   general tasks — CU tasks have it, chat/agent tasks don't), parallel
   fan-out, human-approval nodes as first-class, run history/tracing UI.
6. **Skills / plugins / MCP** — MISSING entirely. Tools are compiled-in;
   no manifest, sandbox, permission declaration, install/enable lifecycle,
   no MCP client (can't consume external tool servers) or server (can't
   expose ITACHI tools). Security model for third-party skills undefined.
7. **Cross-device** — Device pairing + task queue exist; missing state sync
   (memory/tasks/settings), phone companion app (PWA only), presence,
   handoff (start on phone, continue on laptop), offline queueing semantics.
8. **Low-spec modes** — Budgets proven in VM (companion 9.3 MB idle, backend
   ~62 MB) but no modes: no lite UI, no model-size guardrails, no
   "cloud-only / hybrid / offline" profile switch, no battery saver.
   Windows + 4 GB hardware still NOT TESTED.
9. **Voice** — Fish-only rule enforced; missing offline wake word, VAD,
   full-duplex/barge-in with server TTS, voice cloning management UX,
   per-agent voice actually speaking agent replies end-to-end on hardware.
10. **Permission categories READ/CONTROL/MODIFY/ELEVATED/DESTRUCTIVE** —
    Current: `safe/system/files/network/media` (auto), `high_impact`
    (confirm), `destructive` (deny) in backend + T0–T3 in terminal
    classifier. Mapping is close but not 1:1: no READ vs CONTROL split
    (e.g. screenshot vs click), no ELEVATED (sudo/admin) concept — T2
    "system change" conflates MODIFY+ELEVATED. Unified step must rename/
    remap in both Python and Go, migrate stored settings, keep
    destructive=deny and emergency-stop semantics.
11. **Spec truncated at §14** — sections after 14 unknown; re-audit delta
    when full spec arrives. Do not build §15+ features on guesses.

## Risks / preserve list

- Preserve: Fish-only voice rule, model⇄voice independence, honest
  BLOCKED/NOT TESTED states, destructive-deny, emergency stop, jailed files,
  SSRF guards, encrypted keys, outbound-only companion, idle budgets.
- Duplicate terminal classifier (Python mirror + Go) — divergence risk;
  unified step should single-source or add cross-language parity tests.
- Legacy Python companion duplicates Go companion — decide retire vs fallback.
- No git repo = weak rollback; tar backup above is the pre-unified baseline.
- ITACHI/Sharingan naming = third-party IP if ever published/monetized
  (already noted in README).
