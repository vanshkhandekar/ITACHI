# ITACHI 0.4.4 — Our Audit (for 0.4.5 planning)

Date: 2026-12-25. Scope: `~/workspace/venom` at tag `v0.4.4`.
Method: plain-text code/doc reading only in this audit session (an
execution-risk notice on repo tool output prohibited running
code/git/tests/builds inside the repo after the initial `git log/tags`
read). **No code was changed; this file is the only output.**
Therefore statuses below mean:

- **WORKING** = implemented end-to-end in code (UI → API → backend) **and**
  backed by prior automated/VM evidence in `TEST_REPORT.md` / screenshots /
  release artifacts. It does **not** mean physical-laptop PASS.
- **PARTIAL** = implemented but with a real gap, mock/simulated-only
  evidence, or a known limitation in code/docs.
- **MISSING** = no implementation found.

Physical validation (Arch/KDE Wayland laptop, Windows, Android, real
mic/speaker) remains the open gate for almost everything — see §5.

---

## 1. Version / git / release state

| Item | Evidence | Status |
|---|---|---|
| Git log (5 commits) | `e345745` 0.4.4 physical-test bugfix (desktop icon, Fish speak, rotating eye+toggles, mini popup); `e8aa22e` 0.4.3 pytest dev-only; `9b80356` 0.4.2 hardening; `6fdf28d` 0.4.1 pentest; `e46f2ff` 0.4.0 | WORKING |
| Git tags | `v0.4.0 v0.4.1 v0.4.2 v0.4.3 v0.4.4` (local only, no push evidence) | WORKING |
| Working tree | Only untracked `ITACHI_0.4.2_COMPLETE_CODE.txt` | PARTIAL (stale export, 1.9 MB, not 0.4.4) |
| Release artifacts 0.4.4 | `release/ITACHI-0.4.4-Linux-App.tar.gz`, `itachi_0.4.4_amd64.deb`, `ITACHI-0.4.4-x86_64.AppImage`, `ITACHI-0.4.4-Setup.exe`, `ITACHI-0.4.4-SHA256SUMS.txt` (4 hashes listed) | WORKING (built; install on user laptop NOT TESTED) |
| Version strings | UI `static/index.html` brand tag `0.4.4`; `scripts/build_release.sh` default `0.4.4`; **but `app/__init__.py` `__version__ = "1.1.0"`** (health API reports 1.1.0) and companion `Version = "0.2.0"` (`companion-go/main.go`) | PARTIAL (version drift, flagged since AUDIT_042 L1) |
| README currency | `README.md` ends at 0.4.3, says "tests/ — pytest suite (36 tests)", no 0.4.4 section | PARTIAL (stale docs) |
| Screenshots 0.4.4 | `screenshots/dashboard-044.png`, `mini-popup-044.png`, `mobile-044.png` (2026-12-25) | WORKING (VM evidence) |

## 2. Tests

- Test files (13): `tests/test_venom.py`, `test_reference_features.py`,
  `test_step3a_gateway.py`, `test_step3a_permissions_resources.py`,
  `test_step3a_personal.py`, `test_step3b_cyber.py`, `test_acceptance10.py`,
  `test_040_backend.py`, `test_040_platform.py`, `test_shell_ui.py`,
  `test_computer_use.py`, `test_pentest.py`, `test_042_security.py`.
  Plus Go tests in `companion-go/` (`*_test.go`, simulated-device harness).
- Documented progression in `TEST_REPORT.md`: 25 → 36 → 39 → 41 → 61 →
  90 → 107 → **118 passed** (Unified FINAL) → 0.4.0/0.4.1 additions.
  `AUDIT_042.md` baseline (parent-supplied, pre-0.4.2):
  **155 passed, 2 skipped, 1 failed**
  (`test_computer_use.py::test_coding_agent_seeded_bug_red_to_green`,
  analysed there as likely `.pyc` mtime/size flake, fix not confirmed).
- **Gap:** no test file/section was added for 0.4.3/0.4.4 changes
  (all `tests/*.py` timestamps 2026-12-24; `TEST_REPORT.md` ends at 0.4.1).
  Mini popup, eye toggles, Fish auto-speak routing, desktop-icon install
  have screenshot/code evidence only, no automated regression test found.
  Status: **PARTIAL**.

## 3. Feature audit

### 3.1 UI shell, pages, themes, customisation

| Feature | Status | Evidence / gap |
|---|---|---|
| 21 pages (Dashboard, Chat, Voice, Deep Focus, Vision, Agents, Models, Voice Studio, Memory, Automation, PC Control, Computer Use, Browser, Files, System, Security, Cyber, Pentest, Orchestration, Skills, Settings) | WORKING | `static/index.html` nav + sections; `static/app.js` `pageLoaders`; `static/shell.js` `PAGES` |
| Collapsible sidebar, mobile drawer, context panel, Ctrl+K palette, multi-tab chat (pin/rename/duplicate/restore/export), intent chips, attachments | WORKING | `static/shell.js`, `static/shell.css`; layout/tabs persisted in `localStorage` (`itachi_layout_v1`, `itachi_tabs_v1`) |
| Theme picker (light/dark/accent/font-size) | **MISSING** | Fixed black+crimson identity: `static/style.css` `:root` vars + `static/shell.css` crimson overrides. No theme setting anywhere in Settings page. (Note: `style.css` header/vars still say venom-green/purple; crimson comes from later overrides — fragile layering.) |
| Deep Focus gold theme | WORKING | Gold HUD + bigger orb + tomoe spin-up, same approved 3-tomoe eye (Mangekyo removed per user) — `static/app.js` `drawOrb(gold)`, `REFERENCE_ITACHI.md` |
| Live background customisation | WORKING | Settings → Live background: Animation On/Off + Intensity Dim/Normal/Strong, persisted `itachi_bg` (`static/index.html` settings, `app.js` `applyBgSettings`/`drawLiveBg`) |
| Mode selector Personal/Cyber/Hybrid | WORKING | Sidebar + topbar workspace select → `POST /api/gateway/mode` (`app.js` `setActiveMode`, `shell.js` `applyWorkspace`) |
| Resource mode Low/Balanced/Advanced | WORKING | Sidebar + Settings select → `PUT /api/resources/mode`; backend caps enforced (`app/resources.py`, `app.js` `setResourceMode`) |
| UI language setting | **MISSING** | Mixed English/Hinglish hardcoded; speech recognition hardcoded `hi-IN` (`app.js` `makeRecognition`) |
| Reduced-motion | PARTIAL | Orb/bg respect it per docs/code comments; no in-app toggle |

### 3.2 Eye animation + toggles (0.4.4 headline)

| Feature | Status | Evidence / gap |
|---|---|---|
| Main Sharingan eye rotating (idle ~0.55 rad/s, thinking 2.6, speaking 1.0, listening 0.40, focus ≥1.15) | WORKING (code+VM shots) | `static/app.js` `orbLoop` integrated `eyeAngle`, spin-blur ghosts, pupil spring, rAF watchdog + visibility restart |
| Main eye animation toggle | WORKING | Settings checkbox `#eyeAnimToggle` → `setEyeAnim()` → `localStorage itachi_eye_anim`; off = static eye (`drawStaticEye`), loop cancelled |
| Popup (mini) eye animation toggle, separate | WORKING | Settings `#miniAnimToggle` → `setMiniAnim()` → `localStorage itachi_mini_anim` (default ON); `static/mini.html` reads it + `storage` event live-updates; off = static mini eye, angle frozen |
| Toggle persistence across app windows | PARTIAL | Both are browser `localStorage` — main window and mini use **different browser profiles** (`browser-profile` vs `browser-profile-mini` in launcher), so the mini toggle set in main window may not reach the mini profile's storage. Storage-event sync only works same-origin same-profile. Needs physical check. |
| Eye state waves (listening/speaking amplitude) | PARTIAL | Real mic/TTS `AnalyserNode` where a stream exists; synthetic envelope for `speechSynthesis` (honestly labelled in code) |

### 3.3 Voice: Fish auto-speak, wake word, STT

| Feature | Status | Evidence / gap |
|---|---|---|
| Fish Audio = one voice API; profiles = reference_id + speed/lang/model (s3-pro / s3-pro-free), default profile | WORKING | `app/presets.py` `VOICE_PRESETS` (Fish only), Voice Studio in `index.html`, `app/voice_cloud.py`; live-verified 2026-12-24 from vault key (`TEST_REPORT.md` L4, `itachi-voice-test.mp3`) |
| **Auto-speak replies via Fish (0.4.4 fix)** | WORKING (code) / PARTIAL (physical) | `static/app.js` `speak()`: default profile → `POST /api/voice/tts` → play blob; no profile → browser TTS; Fish failure → toast + browser fallback (never silent). Chat checkbox `#speakReplies` **checked by default**; `shell.js` `finishSend()` speaks on success. Physical laptop speak NOT TESTED (this was the user's reported bug). |
| Auto-speak consistency | PARTIAL | Dashboard/Deep Focus `talkOrType()` speaks **regardless** of the Speak-replies checkbox, and sets orb idle on a 1.6 s timer that can fight real playback state. Tool-route replies there don't speak at all. |
| Voice preview / test connection / voice discovery | WORKING | Voice Studio buttons → `/api/voice/tts`, profile preview; `previewServer()` shows `x-itachi-tts-engine` |
| Barge-in / interrupt | PARTIAL | `stopSpeaking()` cancels synthesis + pauses Fish audio + invalidates in-flight fetch (`speakSeq`); mic start stops speech. Real-device barge-in NOT TESTED; no true VAD endpointing (browser decides utterance end) |
| Wake word "Hey Itachi" (+ legacy "Hey Venom") | PARTIAL | `app.js` `toggleWake()`: in-browser continuous `SpeechRecognition`, regex match, command after phrase sent to chat. **Not** an always-on background daemon, not offline, needs Chrome/Brave + mic permission + window open. Offline wake word / speaker lock: **MISSING** (noted as future candidate in `REFERENCE_ITACHI.md`) |
| STT | PARTIAL | Browser speech recognition only (`hi-IN`); no server STT in normal flow. Hindi/English/Hinglish on real mic NOT TESTED |
| Pitch/stability controls | MISSING (by API reality) | Not Fish parameters; removed from UI, emotion via `[bracket]` tags — honestly documented |
| Follow-up without wake word | MISSING | Listed as future candidate only |

### 3.4 Hotkeys, tray, mini popup, desktop install

| Feature | Status | Evidence / gap |
|---|---|---|
| Ctrl+Alt+V talk, Ctrl+Alt+End emergency stop | PARTIAL | `static/app.js` tail keydown handler — **only while app window focused**; code comment itself says global needs KDE Shortcuts binding to `itachi` command. No installer-created global shortcut |
| Ctrl+K / Ctrl+T / Ctrl+B / Ctrl+. / Esc / Enter send | WORKING | `static/shell.js` keydown wiring |
| System tray (main app) | PARTIAL | Main app has **no tray**; mini popup is the close-to-background substitute. Go companion has tray (`companion-go/tray.go`: Open dashboard / Pause / Emergency stop / Quit, pure-Go systray) but tray rendering on KDE/Windows NOT TESTED (VM had no tray host) |
| Mini Sharingan popup on close | WORKING (code+VM shot) / PARTIAL (physical) | Launcher loop: main window close → `--app=/mini` 200×250 at hardcoded `--window-position=1700,740`; eye click → `/api/mini/reopen` flag → main relaunches; 🎤 → reopen + auto-listen (`itachi_mini_voice`); ✕ → `/api/mini/close`, backend keeps running; ⏻ → `/api/mini/quit-all` stops backend+companion. Endpoints in `app/main.py` mini section; page `static/mini.html` |
| Mini popup gaps | PARTIAL | Position hardcoded (off-screen risk on small displays); always-on-top not forceable on KDE Wayland (launcher comment admits; needs window rule); ✕ leaves backend running with no visible icon except desktop icon relaunch; `ITACHI_NO_MINI=1` / `ITACHI_STOP_ON_CLOSE=1` env opt-outs exist but no Settings UI for them |
| Desktop icon double-click install | WORKING (code) / PARTIAL (physical) | `packaging/desktop/install.sh`: per-user install to `~/.local/share/itachi`, menu `.desktop` + Desktop `ITACHI.desktop`, `gio set metadata::trusted true`, icon cache update, preserves data/venv/keys on reinstall. AppImage `AppRun` re-syncs files every run. `.deb` first run does per-user install. Still needs one `chmod +x` on AppImage/tarball script (user's exact ask was chmod once → double-click after; that part is met in design, physical retest pending) |
| Launcher | WORKING | `packaging/desktop/itachi-launcher.sh`: first-run venv+deps with 3 retries + success-only marker, backend start/health wait, Brave/Chromium `--app` window, `--quit`/`--status`/`--dry-run` (`ITACHI_DRY_RUN`) |
| Uninstall | WORKING (code) | `packaging/desktop/uninstall.sh` copied into install home; companion uninstall scripts in `companion-go/packaging/` |
| Autostart at login | PARTIAL | Companion flag `--autostart enable|disable` only; no UI toggle; main app autostart MISSING |
| In-app update checker / signed updates | MISSING | Companion has checksum-verified apply/rollback mechanism (`companion-go/update.go`, unsigned manifest); no update server, no code signing (SmartScreen warning expected on Windows) |

### 3.5 Providers / models

| Feature | Status | Evidence / gap |
|---|---|---|
| Presets: Groq, Gemini, OpenAI, Anthropic, OpenRouter, DeepSeek, Together, Cerebras, Ollama, LM Studio, Custom | WORKING | `app/presets.py` `PROVIDER_PRESETS` with researched free-tier notes; Groq default `openai/gpt-oss-120b`, Gemini `gemini-3-flash-preview` (both live-verified 2026-12-24, vault keys) |
| Multiple providers + multiple keys, rotation, fallback order, primary | WORKING | `app/providers.py` key rotation + `ordered_providers`; keys Fernet-encrypted, masked (`app/crypto.py`) |
| Gateway profiles Personal/Cyber/Hybrid/Custom, credential reference (no secret copy), auto/manual selection, routing toggles, data-sharing per provider | WORKING | `app/gateway.py`, Model Manager gateway card in `index.html`/`app.js` `loadGateway` |
| Per-agent model assignment; per-tab model override | PARTIAL | Assignment real (`PUT /api/gateway/agents/{id}/model`); per-tab override in `shell.js` mutates the **global** agent assignment on send (leaks across tabs — AUDIT_042 M6) |
| Self-test / health check / fetch models | WORKING | Provider cards + `POST /api/gateway/health-check`; live dashboard entry on laptop still pending (user step) |
| Usage tokens/latency/cost | PARTIAL | Real usage stored; cost unknown until user enters pricing (never invented); streaming tokens estimated + labelled |
| Streaming chat | PARTIAL | True token streaming for OpenAI-compatible; Gemini/Anthropic one chunk (labelled) |
| Circuit breaker / budgets | PARTIAL | Breaker tested (mocked transport); budgets alert-only, not enforced (AUDIT_042 M6) |
| Temperature/max-tokens/timeout/retries per provider | WORKING | Provider form fields in `index.html`, `ProviderIn` in `app/main.py` |

### 3.6 Agents, orchestration, skills

| Feature | Status | Evidence / gap |
|---|---|---|
| 12 personal agents with real tools + orchestrator tool-routing (works without provider) | WORKING | `app/agents.py`, `app/tools.py`; chat tool commands (`system status`, `remember:`, URL) |
| Agent model+voice assignment independent | WORKING | Agents page + gateway assignment; model⇄voice independence tested |
| Orchestration: hybrid audit pipeline, live progress, cancel/retry/reassign, approval checkpoints, parallel caps | WORKING (VM) | `app/orchestration.py`, Orchestration page; daemon-thread runs orphaned on restart (AUDIT_042 M1, partially mitigated for pentest in 0.4.2) |
| Skills: declarative manifests, disabled-by-default, permission grants, MCP tools/list+call, save-run-as-draft | PARTIAL | `app/skills.py`, Skills page; external MCP client **MISSING** (honestly labelled); skill update retains grants (AUDIT_042 H14) |
| LLM-planned multi-step personal tasks | PARTIAL | Keyword/tool routing + computer-use planner; not a general LLM planner with durable checkpoint/resume |

### 3.7 Cyber / pentest / reports

| Feature | Status | Evidence / gap |
|---|---|---|
| Cybersecurity engine: registered targets, scope allowlist enforced outside LLM pre-network, passive default, active approval | WORKING (VM lab) | `app/cyber.py` (13 specialist agents), Cyber page; clean-server zero false CONFIRMED + vulnerable-server findings in tests |
| One-click Website Pentest: ownership confirm per domain, persisted allowlist, rate ≤5 rps, pause/resume/cancel, live agents, score/verdict, OWASP map | WORKING (VM lab) / PARTIAL (real world) | `app/pentest.py`, Pentest page; real internet target NOT TESTED |
| Safe probes SQLi/XSS/CSRF/SSRF/redirect | PARTIAL | 0.4.2 downgraded XSS/SSRF reflection over-claims (AUDIT_042 H6); still detection-only, no exploitation (by design) |
| IDOR | PARTIAL | UNVERIFIED without two accounts; with accounts still manual-verify only, no cross-account request (AUDIT_042 §1). Test-account credentials no longer stored (`app/pentest.py` comment) |
| External tools (nmap/nuclei/…) | PARTIAL | Detect/health/version only; install approval-gated, execution NOT TESTED, never auto-installed |
| Verification / remediation approval / apply / retest / regression | WORKING (VM) | `app/cyber.py` + Cyber page |
| Reports HTML + PDF | WORKING | `app/reports.py` stdlib PDF writer, download endpoints, `reports/` contains many generated pairs incl. 2026-12-25 runs. Gaps: latin-1 PDF (Hindi text mangled), reports written to repo-root `reports/` not data dir, second-resolution filenames (AUDIT_042 M18) |
| Score honesty | PARTIAL | Coverage-aware after 0.4.2 (never GOOD on incomplete coverage, `app/reports.py` passes `complete: False`); per-run vs historical findings pollution was flagged in AUDIT_042 H7 — recheck in 0.4.5 |

### 3.8 Memory, automation, files, vision, planner

| Feature | Status | Evidence / gap |
|---|---|---|
| Memory CRUD/search/export, pin, retention/expiry, extraction modes (off/explicit/approved candidates), custom instructions, conversation search | WORKING | `app/personal.py`, Memory page |
| Semantic memory / embeddings | **MISSING** | LIKE search only (`app/agents.py` `_memory_search`) |
| Supabase sync | PARTIAL | Adapter present, off/local-only by default, NOT TESTED (`app/supabase_adapter.py`) |
| Automation: reminders, recurring (interval minutes), lists/priority, snooze/complete/cancel, dashboard notifications | WORKING | `app/automation.py` background loop, Automation page |
| Automation actions breadth | PARTIAL | Only 3 actions: `reminder`, `system_report`, `fetch_url`. No cron expressions, no agent/PC-action scheduling, no OS push notification from automation (companion `notify` action exists but automation doesn't use it) |
| Files workspace: jailed list/search/organise-plan, upload + PDF/DOCX/XLSX/PPTX extraction, chat attachments | PARTIAL | `app/backend040.py`, Files page, `shell.js` attachments; binary attachment content extraction limits labelled in UI; upload read-before-size-check DoS flagged AUDIT_042 H12 |
| ITACHI Vision: explicit-trigger screenshot/image, ask-first, OCR + metadata, AI description with vision provider | PARTIAL | `app/vision.py`, Vision page; AI description BLOCKED without vision-capable key; companion screenshot needs paired laptop |
| Day planner / Today timeline | WORKING | `app/planner.py` rule-based, AI-enhanced only with provider (honest BLOCKED label) |
| Calendar / email integration | **MISSING** (status only) | `app/personal.py` honest disconnected/awaiting status; no data read |

### 3.9 PC control companion + computer use

| Feature | Status | Evidence / gap |
|---|---|---|
| Go companion: pairing, outbound long-poll, allowlisted actions, dry-run, dedupe, reconnect/backoff, token keyring-first, emergency stop | WORKING (VM) | `companion-go/` (`main.go`, `client.go`, `modules.go`, `tray.go`…); idle ~9–12 MB VM measured vs ≤15 MB target |
| Input module (AT-SPI observe, ui_click/type/key, mouse, clipboard) + terminal module (tier T0–T3) + files (backup/trash/restore), default OFF, independent | PARTIAL | VM X11/GTK PASS; **KDE Wayland portal runtime NOT TESTED**, Windows UIA runtime NOT TESTED. Known audit items: `term_write` unclassified in Go, classifier divergence backend vs Go, password-field values in ui_tree (AUDIT_042 H8/H9/H15) — verify fixed or still open in 0.4.5 |
| Python companion (legacy) | PARTIAL | `companion/venom_companion.py` kept; Go is the primary. Two companions = maintenance/confusion risk |
| Computer Use loop plan→observe→act→verify→recover, confirmations, action history, restart recovery | PARTIAL | `app/computer_use.py`; SIM/VM evidence; real VS Code end-to-end on laptop (Phase 8) BLOCKED/NOT TESTED |
| Permissions READ/CONTROL/MODIFY/ELEVATED/DESTRUCTIVE + session grants + emergency stop | WORKING | `app/permissions.py`, Security Center; session grants in-memory, shared default session (AUDIT_042 M8) |
| Doctor diagnostics | WORKING | `app/doctor.py`, Settings card, `GET /api/doctor` |
| Action replay | WORKING | Security Center replay + `/api/replay` |

### 3.10 Browser agent

| Feature | Status | Evidence / gap |
|---|---|---|
| Playwright Chromium: open/click/type/scroll/tabs/screenshot/read/form/download, verified steps, submit confirmation, domain allowlist env | WORKING (VM real Chromium) | `app/browser_agent.py`, Browser page; acceptance test 1 PASS in VM |
| Real user browser / logged-in profile | **MISSING** (by design) | Isolated context, headless by default (`VENOM_BROWSER_HEADLESS=1`); not the user's Brave profile/cookies. Redirect/subresource SSRF recheck gap AUDIT_042 H4 |
| Research with sources (fetch + og:image + save to memory) | WORKING | Browser page research card, `app/tools.py` fetch; SSRF strict mode off by default (AUDIT_042 H3) |

### 3.11 Security / platform

| Feature | Status | Evidence / gap |
|---|---|---|
| Auth: loopback-only without token, non-loopback bind fail-closed, Host/Origin checks, rate limits, security headers | WORKING (0.4.2 hardening) | `app/main.py` `security_middleware`, `app/config.py` `validate_bind_safety` |
| Keys encrypted at rest, masked, never echoed | WORKING | `app/crypto.py` Fernet |
| PWA installable, service worker | PARTIAL | `static/manifest.json`, `static/sw.js`; SW cache name/version + shell file list staleness flagged AUDIT_042 M12; physical Android install/mic NOT TESTED |
| CI (linux/windows/macos × py3.11/3.12 + Go cross-compile) | PARTIAL | `.github/workflows/` implemented, **not run on GitHub** (no push) = implemented, not CI-verified; no dependency scanning/lint/coverage gate |
| Deps pinned / lockfile / LICENSE | **MISSING** | `requirements.txt` all `>=` unpinned (pytest correctly moved to `requirements-dev.txt` in 0.4.3); no LICENSE/NOTICE in repo root listing |

## 4. Settings inventory (what user can actually customise today)

- **Appearance:** live background on/off + intensity; main eye animation
  on/off; mini eye animation on/off; sidebar collapsed; context panel;
  Deep Focus (gold). No theme/accent/font/language picker.
- **Chat:** speak replies on/off (default on); agent per tab; model
  override per tab; workspace mode; intent chips.
- **Voice:** Fish profile name/reference_id/language/model/speed/emotion/
  default; preview. No wake-word phrase/sensitivity, no hotkey rebinding.
- **Models:** provider CRUD, keys, temperature, max tokens, fallback
  order, primary/enabled, scope, data-sharing; gateway profiles/members/
  routing toggles; pricing; resource mode.
- **Memory:** extraction mode, auto-expire days, custom instructions.
- **Automation:** task action/due/interval/list/priority/notify.
- **Security:** permission categories (v2 + legacy), session grants,
  emergency stop; cyber target active approval; pentest rate + active/
  intrusive approvals.
- **Env-only (no UI):** `VENOM_HOST/PORT/AUTH_TOKEN/SECRET_KEY/DB_PATH/
  DATA_DIR/ALLOWED_DIR`, `SUPABASE_URL/KEY`, `VENOM_BROWSER_*`,
  `VENOM_ALLOW_LOCAL_LAB_TARGETS`, `ITACHI_NO_MINI`,
  `ITACHI_STOP_ON_CLOSE`, companion `--enable-input/--enable-terminal/
  --low-resource/--battery-saver/--autostart`.

## 5. Known NOT TESTED (do not claim PASS)

From `TEST_REPORT.md`, `GAP_MATRIX_040.md`, `VALIDATION_CHECKLIST.md`,
`README.md`, `AUDIT_042.md` — still open at 0.4.4:

1. **Physical Arch/KDE Wayland laptop:** install (AppImage/deb/tar),
   desktop-icon double-click, first-run setup, dashboard key entry +
   Self-test, Fish Preview + auto-speak in real chat, eye rotation
   visibility, mini popup position/always-on-top/reopen/quit, tray icon,
   companion pairing, Wayland portal input consent, VS Code end-to-end
   (Phase 8), idle RAM/CPU on the slow laptop, sleep/resume, battery.
   (User's 0.4.3/0.4.4 bug reports came from this lane; fixes are
   code-complete, retest pending.)
2. **Windows:** Setup.exe install, companion UIA/input/terminal, tray,
   SmartScreen (unsigned), idle RAM.
3. **Android phone:** PWA install, mic, wake word, layout/perf.
4. **Voice hardware:** real mic Hindi/English/Hinglish, wake-word
   reliability, barge-in, Fish latency in dashboard, speaker output.
5. **Live keys in dashboard** (Groq/Gemini/Fish verified from vault only);
   live fallback with dashboard keys; vision description with real key.
6. **Cyber real-world:** internet target scan, authenticated/IDOR
   cross-account, external tool install execution.
7. **Integrations:** Supabase sync, calendar/email (not implemented),
   external MCP client (not implemented), JARVIS merge (repo not provided).
8. **CI on GitHub** (never pushed/run), signed binaries, update server.
9. **0.4.4-specific:** no automated tests for mini/eye toggles/Fish
   auto-speak/desktop icon; mini-toggle cross-profile storage (see 3.2).

## 6. Top gaps for 0.4.5 (suggested order)

1. Physical retest loop for 0.4.4 fixes + add automated tests for
   mini endpoints, eye/mini toggles, Fish speak routing.
2. Fix version drift (`app/__init__.py` 1.1.0 → 0.4.x), README 0.4.4
   section, TEST_REPORT 0.4.2–0.4.4 sections.
3. Mini toggle cross-profile persistence (serve toggle state from
   backend instead of localStorage); mini position relative to screen
   size; Settings UI for mini on/off + stop-on-close.
4. Auto-speak consistency (respect checkbox everywhere, real
   speaking-state end instead of 1.6 s timer).
5. Global hotkey via installer-created KDE shortcut (or document +
   one-click setup); tray for main app or honest mini-only story.
6. Theme/accent picker + UI language + recognition language setting
   (customisation the user keeps asking around).
7. Close AUDIT_042 leftovers not yet verified fixed: ui_tree password
   redaction, term_write classification, classifier unification,
   upload/archive caps, per-tab model override leak, SW cache versioning.
8. Automation breadth (agent/PC actions, OS notification), calendar/email
   decision, embeddings decision — only if user reopens feature freeze.
