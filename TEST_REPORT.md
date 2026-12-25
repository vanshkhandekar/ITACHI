# ITACHI v1.1 — Test Report (2026-12-24)

> Product renamed V.E.N.O.M. → **ITACHI** on 2026-12-24 (internal codename
> `venom` unchanged). Reference-feature + HUD update section at the end.

Environment: build VM (Python 3.12.3, Playwright Chromium headless shell
161), preview server on 127.0.0.1:8765 with a throwaway demo DB (Groq
provider without key, Fish profile without key, 1 memory, 1 task — seeded
to show honest yellow/grey states). **No real API keys, no laptop, no
production, no Supabase touched.** Mocked tests are labelled MOCKED and
never counted as live verification. ZIP packaging was dropped by the user
("Zip nhi chahiye bs preview check Krna h") — preview screenshots are the
deliverable; `start.sh`/`start.bat` remain for later laptop testing.

## Summary

- Automated suite: **25/25 PASS** (`.venv/bin/python -m pytest tests/ -q`)
- UI nav verification: **28/28 PASS** (14 sections x desktop 1440x900 +
  mobile 390x844, headless Chromium click-through, 0 console errors)
- Screenshots: **12** in `screenshots/` (dashboard/chat/voice/agents/
  model-manager/voice-studio x desktop+mobile), real API states
- Live AI/voice: **BLOCKED** (no keys) · Laptop/Android/mic: **BLOCKED /
  NOT TESTED** (approval pending)

## Detailed results

| # | Test | Status | Evidence / actual result | Fix / retest |
|---|---|---|---|---|
| 1 | v1 regression suite | PASS | 12 original tests still green inside the 25 | — |
| 2 | Provider CRUD, masking, multi-key, custom URL/model | PASS | Full key never in responses; rotation order asserted | — |
| 3 | Chat no-provider | PASS | 503 setup guidance, no fake reply | — |
| 4 | Fallback + key rotation | PASS (mocked HTTP) | Primary 500 -> fallback answers; bad key rotates | Labelled mocked |
| 5 | Provider self-test no key | BLOCKED (by design) | Returns status BLOCKED + reason, no network call | Live run needs user Groq/Gemini key |
| 6 | Provider 401/429/timeout mapping | PASS (mocked transport) | invalid_key / rate_limited / timeout codes | Status-preservation bug found+fixed, retest PASS |
| 7 | Live Groq/Gemini/OpenAI/etc chat+streaming | BLOCKED | No keys available; old Gemini key must never be used | User enters new keys -> Self-test |
| 8 | Fish Audio TTS construction | PASS (mocked transport) | POST api.fish.audio/v1/tts, Bearer + model:s3-pro-free header, reference_id, prosody.speed, hinglish->hi | Docs verified docs.fish.audio 2026-12-24 |
| 9 | Fish discovery + usage | PASS (mocked) | GET /model items->_id/title; GET /wallet/self/api-credit credit parsed | Live BLOCKED (no key) |
| 10 | Fish 401/402/429 mapping | PASS (mocked) | invalid_key / insufficient_credit / rate_limited | — |
| 11 | Fish missing key | PASS | 503 missing_key on preview/test/stream; UI shows yellow BLOCKED badge | No silent fallback |
| 12 | Optional cloud TTS construction (ElevenLabs/Cartesia/Deepgram/OpenAI/Google/Azure) | PASS (mocked) | URL+auth header asserted per engine; Google base64 decoded | Live BLOCKED (no keys) |
| 13 | Model<->voice independence (incl. Fish profile) | PASS | Both directions asserted on agent + profile | — |
| 14 | STT no provider / Deepgram config | PASS | Honest 503 setup error; Deepgram path implemented | Live BLOCKED (no key/mic) |
| 15 | Browser agent real Playwright | PASS (real Chromium) | Open/click(expect_text)/type(verified)/fill-form+screenshot/tabs/download(11 bytes)/read/scroll on local test page; submit-without-confirm refused | Blob-download headless quirk found; HTTP download verified |
| 16 | Browser URL validation | PASS | javascript:/file-escape/ftp refused; https allowed | SSRF guard refined (fake-IP proxy) |
| 17 | 12 agents tools | PASS | Each agent real tool executed; traversal refused | Voice preview now real synthesis |
| 18 | Delegation main->system | PASS | Delegated result + audit log | Depth-guarded |
| 19 | Memory access rule deny | PASS | 403 when permissions.memory=deny | — |
| 20 | Automation due/recurring/cancel | PASS | Due runs, recurring reschedules, agent cancel_task | — |
| 21 | Permissions/emergency/cancel lifecycle | PASS | Destructive deny, high-impact confirm, emergency blocks, cancel 409 on repeat | — |
| 22 | Security headers/auth/rate-limit/SSRF/symlink | PASS | nosniff/DENY/no-CORS; 401->429 after 20 fails; private fetch refused; symlink escape 400 | Middleware patch initially missed; found by test, fixed, retest PASS |
| 23 | Companion 16 actions | PASS (mocked subprocess) | Command construction for all actions; KDE->spectacle/kdotool; allowlist+destructive refusals | Real Arch BLOCKED (laptop approval) |
| 24 | PWA manifest/SW/shell | PASS | standalone manifest, venom-v1.1 SW, viewport, Fish UI present | Physical install NOT TESTED |
| 25 | UI nav 14 sections x2 viewports | PASS | 28/28 active-section + heading correct, 0 console errors | Screenshots inspected visually |
| 26 | Server smoke (real boot) | PASS | health/status/dashboard 200; browser_open via API 1022ms first launch | Server stopped after |
| 27 | Secrets scan (project) | PASS | Grep patterns for gsk_/sk-/AIza/AKIA/private-keys/ghp_/emails/password-assignments: no matches outside known fake test fixtures; data/ empty | ZIP dropped by user; scan method in report |
| 28 | Android PWA install/mic/wake-word | NOT TESTED | Needs physical phone | Steps in companion/TEST_ON_LAPTOP.md |
| 29 | Real mic/Hindi/Hinglish speech, barge-in | NOT TESTED | Needs real mic/browser | UI wired; verify on phone/laptop |
| 30 | Edge-TTS live synthesis | PARTIAL | Code real; VM proxy breaks TLS (v1 finding); graceful error + fallback | Retest on laptop internet |
| 31 | Supabase sync | NOT TESTED | Adapter off/local-only by default | Needs user project keys |
| 32 | JARVIS merge | BLOCKED | Repo not provided | MERGE_GUIDE.md ready |

## Page-by-page UI status (14 sections)

| Page | Status | Notes |
|---|---|---|
| Main Dashboard | Working (API-wired) | Orb states, live cards, integrations with real dots |
| AI Chat | Working | Tool commands live; model chat BLOCKED without key (yellow badge) |
| Voice Assistant | Working UI + browser voice | Fish badge yellow BLOCKED (no key); mic/wake need real device |
| Agents | Working | 12 cards, model/voice assignment, run-first-tool |
| AI Model Manager | Working | CRUD/keys/self-test; Groq seeded without key = yellow |
| Voice Studio | Working | Fish primary; preview/test/voices real calls, BLOCKED without key |
| Memory Manager | Working | CRUD/search/export; Supabase yellow local-only |
| Automation Center | Working | Create/run-due/history |
| PC Control | Working UI, laptop BLOCKED | Red "Laptop not connected" empty state; pairing ready |
| Browser Agent | Working (real Playwright) | Verified actions + screenshot preview |
| File Management | Working | Jailed list/search/organise-plan/read |
| System Monitoring | Working | Real RAM/disk/CPU + logs, auto-refresh |
| Security Center | Working | Permissions, emergency stop, audit log |
| Settings & Integrations | Working | Real integration states + legend |

No decorative buttons: every control calls an API/browser feature or
shows a pending/disconnected state. UI-only element: orb animation
(state-driven by real chat/voice activity).

## Performance (VM, not the user's i7 laptop)

Method: fresh process timing + 20-request medians + ps RSS.

- Startup to /api/health: **1.26 s**
- Idle backend RSS: **61 MB**
- GET /api/health median **1.3 ms** · /api/status **1.5 ms** ·
  POST /api/orchestrate (system) **1.7 ms** · GET /api/agents **1.4 ms**
- Browser agent: first open (Chromium launch) **1022 ms**, click
  **416 ms**, screenshot **50 ms**, close **43 ms**
- AI/TTS/STT latency: BLOCKED (no keys) — self-test/preview report
  latency once keys are entered.

## Blocked / unblock steps

1. **Groq/Gemini live test** — user enters new keys in AI Model Manager
   -> Self-test. Old Gemini key never used.
2. **Fish Audio live synthesis** — user enters Fish key in Voice Studio
   -> Test connection -> Voices -> Preview.
3. **Arch companion** — laptop approval, then companion/TEST_ON_LAPTOP.md.
4. **Android/mic** — physical phone test per same guide.
5. **JARVIS merge** — repo/zip from user; MERGE_GUIDE.md.

## Reference features + ITACHI HUD update (2026-12-24, later same day)

Reference: TECH GPT ITACHI video + `techgptoffical/ITACHI` (C#/Windows) +
`Anil-matcha/open-skydive` (Python/macOS-first) — ideas adapted, no code or
assets copied; full analysis in `REFERENCE_ITACHI.md`. Product renamed to
ITACHI (black/charcoal + crimson, gold Deep Focus); internal folder/package/
`VENOM_*` env/API paths unchanged.

| # | Test | Status | Evidence / actual result | Fix / retest |
|---|---|---|---|---|
| R1 | Full suite after rename + features | PASS | **36/36 PASS** (25 previous + 11 new in `tests/test_reference_features.py`), 30.3s | Manifest assertion updated to ITACHI; TTS header renamed `x-itachi-tts-engine` in code+test+JS |
| R2 | Doctor endpoint + CLI module | PASS | All checks present with 🟢🟡🔴⚪; fake seeded key never in output; summary counts | Live Fish/provider verification intentionally not done by doctor (no credit spend) |
| R3 | Dry-run device task lifecycle | PASS | High-impact `wifi_toggle` planned without confirmation, status `dry_run`, plan has verification method, companion poll never receives it, cancel → 409, audit-logged DRY-RUN, destructive `run_command` dry-run → 403 | Companion-side dry-run also unit-tested (executes nothing) |
| R4 | ITACHI Vision without key | PASS (BLOCKED state) | Ask-first without confirmation → 409 needs_confirmation; confirmed upload → real PNG metadata (6×5), `status=BLOCKED`, analysis null, `stored=false`; analyze-task missing screenshot → 404 BLOCKED | Live vision description BLOCKED until user adds vision-capable provider key |
| R5 | Research sources extraction | PASS (mocked HTTP) | og:description snippet + og:image resolved to absolute URL; source card data returned; memory report contains `Sources:` + URL | Live fetch of a real article NOT TESTED in this update (fetch path itself previously verified) |
| R6 | Day planner logic + endpoints | PASS | Overdue first, today/flagged-memory/undated ordering, done/random excluded; `/api/planner/plan` with AI requested + no key → AI `BLOCKED`, rule-based plan still returned | AI-enhanced plan BLOCKED until provider key |
| R7 | Action replay timeline + filters | PASS | queued → running → done steps with timestamps, verified flag, dry-run step, status filter, log source filter | — |
| R8 | Per-core CPU + network shape | PASS | `/proc/stat` per-core busy % within 0–100; network totals + rate (null on first sample, honest) | GPU not measured — shown ⚪ in UI, never faked |
| R9 | HUD UI + nav verification | PASS | **16/16 sections × desktop 1440×900 + mobile 390×844**, 0 console errors, no horizontal overflow after fixes | Overflow fixes: table scroll, grid min-width, `overflow-x:clip`; integrations badge squeeze fixed |
| R10 | Screenshots retaken | PASS | 16 PNGs in `screenshots/`: dashboard/chat/voice/agents/model-manager/voice-studio/focus/vision × desktop+mobile, honest seeded states (Groq no key 🟡, Fish no key 🟡, laptop 🔴) | Dashboard + focus + mobile dashboard visually inspected |
| R11 | Canvas orb animation | PARTIAL | 60fps rAF loop, state morphs, particles, reduced-motion static frame, tab-hidden pause — code + screenshots verified; frame-rate on user's phone/laptop NOT TESTED | Physical-device perf test pending |
| R12 | Live AI / Fish / vision description | BLOCKED | No keys (by design; user enters in dashboard later) | Self-test / Fish preview / Vision analyse after keys |
| R13 | Arch companion, Android PWA, real mic/wake word | BLOCKED / NOT TESTED | Laptop approval + physical phone pending; companion dry-run/screenshot-base64 code unit-tested only | `companion/TEST_ON_LAPTOP.md` steps when approved |

## Live API key verification (2026-12-24, afternoon IST)

Keys were created by the user/assistant flow and stored in Muse's Secure
Vault custom connectors (values never in chat, files or this report) and
live-tested from Muse. This proves the APIs and keys work. It does **not**
mean the ITACHI dashboard on the user's laptop is configured yet — the same
keys still need to be entered in its Model Manager / Voice Studio (see
`KEYS_GUIDE.md`), after which dashboard Self-test / Preview must be run.
Earlier BLOCKED rows above (7, 9, 12 live parts, R12) are superseded for
Groq/Gemini/Fish by this section.

| # | Test | Status | Evidence / actual result | Fix / retest |
|---|---|---|---|---|
| L1 | Live Groq chat (`custom.groq`) | PASS | Key named ITACHI (never expires). `GET /openai/v1/models` 200 in 586ms, 11 models incl. `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, whisper-large-v3/turbo. Chat with `openai/gpt-oss-120b` replied in 930ms (Hinglish intro, truncated by max_tokens/reasoning). Requests need `User-Agent: itachi/1.0` header or Groq returns 403. First paste was invalid (401), re-paste fixed it | Dashboard Self-test after laptop key entry |
| L2 | Live Gemini chat (`custom.gemini`) | PASS | Key named ITACHI created 2026-12-24. `GET /v1beta/models` 200. `gemini-flash-latest` gave 503 high demand; `gemini-2.5-flash` gave 404 "no longer available to new users"; `gemini-3-flash-preview` generateContent 200 in 2.7s with Hinglish intro. Preset default updated to `gemini-3-flash-preview` | Dashboard Self-test after laptop key entry |
| L3 | Old Gemini key rotation | PASS | Old `opensky` key (Dec 23, 2026, previously pasted in chat) deleted in Google AI Studio 2026-12-24 after new ITACHI key worked. Jarvis and other keys untouched | — |
| L4 | Live Fish Audio TTS (`custom.fishaudio`) | PASS | `GET /model?language=hi` 200, Hindi voices listed. Hindi voice "Narration" reference_id `0de8162a9e384545a0106046b57488a7`. `POST /v1/tts` model header `s3-pro-free` returned 200 audio/mpeg in 11.8s, 67,427 bytes, 4.2s mp3 saved at `itachi-voice-test.mp3` ("Namaste bhai, main ITACHI hoon..."). Free model worked with $0 API balance shown in developer overview | Voice Studio Preview after laptop key entry; pick final voice with user |
| L5 | Fish API balance check | BLOCKED (scope) | `GET /wallet/self/api-credit` returned 403 `api_key_scope_forbidden`, required scope `billing:read` which the scoped key does not carry. Balance therefore unknown; not needed while `s3-pro-free` works. No payment/card added, no plan/credits purchased. Free plan shows 8,000 app credits (separate from API credit) | Only if paid `s3-pro` is wanted later: add billing scope / top up with user approval |
| L6 | Fish key copy flow | PASS (after fix) | `custom.fish-audio` connector was registered with wrong placement (`x-goog-api-key` carried over) so Fish saw no Bearer header (401 missing key); superseded by `custom.fishaudio` with `bearer_header`. Cloud-browser clipboard does not reach the user's phone, so pastes were invalid until the user created/copied the key in his own phone browser | Do not use `custom.fish-audio`; copy keys from own device browser |

Still BLOCKED / NOT TESTED after this update: ITACHI dashboard live
configuration on laptop (keys not yet entered there), Arch companion on
real laptop, physical Android PWA/mic/wake-word, real mic/TTS amplitude
waves on user devices, Supabase sync, JARVIS merge (needs repo).

## Go lightweight companion (2026-12-24, website design approved)

Architecture approved by user 2026-12-24 (`UNIVERSAL_COMPATIBILITY_REPORT.md`);
website design approved same day, then Go companion implemented in
`companion-go/` (Python companion kept). Backend additive changes only:
long-poll `GET /api/companion/poll?wait=N` (max 30 s, default 0 = original
behaviour) and `notify` device action (17 total; Python parity added).
No deploy/push/production change. VM measurements only — **Windows and
low-end hardware NOT TESTED, no compatibility claim.**

| # | Test | Status | Evidence / actual result | Fix / retest |
|---|---|---|---|---|
| G1 | Go unit tests + vet | PASS | `go vet` linux + `GOOS=windows go vet` clean; 7 tests PASS (allowlist/destructive refusals, dry-run, home jail incl. absolute-path escape, config HTTPS/loopback validation, resource caps, token fallback 0600, self-RSS) | — |
| G2 | Cross-compile | PASS | CGO_ENABLED=0 static: linux/amd64 9.19 MB, linux/arm64 8.52 MB, windows/amd64 PE32+ 7.62 MB (`companion-go/dist/`, SHA256SUMS.txt) | Windows run NOT TESTED (no Windows machine) |
| G3 | Integration vs local backend (VM) | PASS | Pair via stdin → token stored (file-fallback-0600 labelled; VM has no Secret Service) → headless long-poll → `system_stats` done in 0.26 s incl. `companion_resources`, `environment` done (distro ubuntu detected), `list_files` done, `notify` failed honestly (notify-send absent), cancel queued task stays cancelled after companion poll, cancel done task → 409, SIGTERM clean exit 0 | Keyring path needs desktop Secret Service / Windows Credential Manager test |
| G4 | Idle resource benchmark (VM) | PASS (budget) | Companion idle RSS **9.3 MB** (budget ≤30, hard cap 50), idle CPU **0.0 %** over 10 s long-poll, backend 61.9 MB, total ≈71 MB (budget ≤110). Startup: backend health 1.28 s; companion polling immediately | Real 4/8/16 GB + Windows + battery: NOT TESTED |
| G5 | Tray app | PARTIAL | gogpu/systray v0.4.3 pure-Go (zero CGO) menu wired (dashboard/pause/emergency-stop/quit), headless fallback flag + auto-fallback log; VM has no tray host so tray rendering NOT TESTED | KDE/GNOME/Windows tray visual test on hardware |
| G6 | Windows adapter | NOT TESTED | Build-tagged adapter cross-compiles + vets (apps/files/stats/processes/window-list/volume media-keys/WMI brightness/wifi+bluetooth status/media/screenshot/notify-honest-refusal/autostart HKCU); wifi/bluetooth toggle refuse honestly (admin/WinRT) | Real Windows 10/11 hardware pass required before any claim |
| G7 | Installers | PARTIAL | `.deb` BUILT in VM (3.21 MB, dpkg-deb info verified); NSIS script + Arch PKGBUILD + rpm/AppImage scripts ready but tools absent / NOT TESTED (labelled in script output) | Build+install test on Windows/Arch/Fedora |
| G8 | Existing pytest suite | PASS | 39/39 PASS after backend additive changes (long-poll wait, notify action, action count 17) | — |
| G9 | Security properties | PASS (VM) | No listening port (outbound-only client), token never argv/logged, HTTPS required non-loopback, destructive/allowlist refusals in companion, home jail, emergency stop local+backend | Token-in-keyring + TLS remote-backend test on hardware |

## Reliability + security verification (2026-12-24, companion 0.1.1)

Full detail: `RELIABILITY_SECURITY_REPORT.md`. VM only — Windows/low-end
NOT TESTED, no compatibility claim. Release package
`release/itachi-companion-0.1.1.tar.gz` (13.7 MB, secrets-scanned).
Go tests 12/12, pytest 41/41.

| # | Test | Status | Evidence |
|---|---|---|---|
| R1 | Automatic reconnect | PASS (VM) | Backend restart during 7.8 s outage; companion survived, next task done 0.81 s |
| R2 | Network failure recovery | PASS (VM) | Backoff 1→2→4 s (cap 60 s), 45 s timeout > 25 s long-poll, reset on success |
| R3 | Session expiration | PASS (VM) | New `token_expires_at`; expired → 401 "expired — re-pair", 30-day token 200; UI default expiry not wired (PARTIAL product) |
| R4 | Token revocation | PASS (VM) | Delete device → 401; companion auth backoff 30 s→60 s→5 min cap, no storm |
| R5 | Emergency stop | PASS (VM) | SIGUSR1 + backend flag; queued task not executed; tray visual NOT TESTED; in-flight cooperative only |
| R6 | Crash recovery | PASS (VM) | kill -9 → restart → task done 0.41 s; stale-running requeue 180 s; systemd unit reviewed NOT TESTED |
| R7 | Duplicate prevention | PASS (VM) | Persisted dedupe cache; replay suppressed; duplicate complete ignored |
| R8 | Unauthorized rejection | PASS (VM) | Bad token 401, run_command 403, traversal jailed, destructive 403, high-impact unconfirmed 403 |
| R9 | Signed binary | PARTIAL | No cert — unsigned, disclosed; SHA-256 manifest verify + tamper test PASS; Authenticode/cosign plan in report |
| R10 | Update + rollback | PASS (local) | Checksum-verified apply, .bak rollback, corrupt rejected, downgrade refused; no update server |
| R11 | Install/uninstall | PARTIAL | install.sh/uninstall.sh sandbox PASS; .deb built+extract PASS; dpkg -i, NSIS, PKGBUILD, rpm/AppImage NOT TESTED |
| R12 | Active resource use | PASS (VM) | Idle 9.0 MB; 10-task burst peak 10.6 MB, 0.82 s, CPU 0.01 s; budgets ≤30/50 MB |

## Advanced Computer Use Phases 1-7 (2026-12-24, companion 0.2.0)

User-approved architecture + 5 extra conditions (emergency stop one
click/voice, timestamped action history, task recovery, file
overwrite-approval + trash/restore, per-module resource measurement).
Phase PASS = actual functionality test only (`ACCEPTANCE_CRITERIA.md`).
VM/SIM evidence only — **Windows and KDE Wayland runtime NOT TESTED,
never PASS on code/protocol alone; Phase 8 hardware pending laptop
permission.** Release: `release/itachi-companion-0.2.0.tar.gz`
(11.4 MB, secrets-scanned, SHA256SUMS + manifest).

| Phase | Status | Measured evidence (VM) |
|---|---|---|
| 1 Observe | PARTIAL | AT-SPI real GTK tree 74 nodes, walk 47-132ms, 16.2KB, roles/states/extents/actions/value; browser aria snapshot PASS real Chromium 68ms. PARTIAL: criteria want GTK+Qt+Chromium desktop apps, only GTK in VM |
| 2 Input Linux | PARTIAL | X11/Xvfb 48/48 actions (100%, bar 95%/40), p50 153ms p95 193ms; ui_click verified by state re-read, ui_type value read-back, clipboard round-trip, window_switch. Scroll/drag injected but unverified. Wayland portal coded, runtime NOT TESTED |
| 3 Execution loop | PARTIAL | Persisted plan-observe-act-verify-recover; 10/10 SIM multi-step tasks, recovery >=8/10 injected failures, retry cap 3, cancel/emergency <1s timed, restart recovery no duplicate side-effect, confirmations + prompt-injection gate tested, real local+browser steps VM. Real X11-app loop tasks await PHYS/companion pairing |
| 4 Terminal | PASS (VM Bash) | Classifier 103/103, T3 denied 43/43, T3-as-T0=0; real PTY T0/T1 auto, T2 approval-gated, T3 denied even approved, timeout kill 1.00s, sessions, output cap. PowerShell runtime NOT TESTED |
| 5 Files+coding | PASS (VM) | Companion file_* backup/overwrite-confirm/trash+file_restore/archive/search/batch/traversal-refused; backend coding edit+diff+rollback, seeded bug red->green, unrelated hash unchanged |
| 6 Windows | PARTIAL (code-only) | UIA tree/Invoke/SendInput/clipboard coded, GOOS=windows vet clean, 7.9-8.2MB cross-compile. Runtime NOT TESTED, no claim |
| 7 Vision grounding | PARTIAL | Real Chromium screenshots EN 20/20, Hindi 9/10, screen-diff 30/30, confidence gate + cloud ask-first; worst-case OCR locate 5.7s exceeds 2s budget on hard frames (flagged). Not real desktop-app corpus |
| 8 Hardware | BLOCKED | Awaits laptop access permission; VS Code end-to-end target task PHYS only |

Extra conditions: emergency stop dashboard button + voice phrases
(stop/ruk jao/band karo) halt loop+device+terminal <1s tested mid-task
(companion term halt ~0.5ms); action history API+dashboard with
timestamps (typed content redacted); task recovery persisted, uncertain
side-effect step -> needs_human never duplicated; overwrite approval +
trash/restore round-trip tested; resources per module: companion idle
12.2-12.4MB any module combo (9.3MB benchmark +~3MB new code, budget
<=30MB), CPU 0 ticks/5s idle; backend loop delta 0MB, OCR child peak
39MB transient, Chromium 415MB active / 0 after close.
Suites: go test PASS + vet linux/windows; pytest 61 passed.
Module independence tested both ways; input/terminal default OFF.

## Unified Step 3a (2026-12-24): model gateway/profiles, personal AI controls, permission categories, resource modes

Master prompt §15-20 applied (mode selector, live progress, agent
activity, resource monitor, every button real). Testing labels per §17:
**unit / integration / VM / hardware / code-only / not tested / blocked**
— VM results are never presented as hardware validation. Provider HTTP
in gateway tests is mocked at `providers._chat_once` (labelled mocked);
routing, profiles, usage, permissions and resource logic are the real
code paths through the real FastAPI app (integration). Go companion
untouched this step (no `go test` run — go toolchain not in VM PATH;
companion binary idle re-measured instead).

| Item | Status | Label | Evidence |
|---|---|---|---|
| a1 Profiles Personal/Cyber/Hybrid/Custom + mode selector | PASS | integration + VM (Chromium) | Builtins seeded, custom CRUD, `POST /api/gateway/mode` switches active profile; sidebar selector exercised in Playwright run, 0 console errors |
| a2 Credential assigned to multiple profiles, no secret copy | PASS | integration | Same `key_id` referenced by 2 profiles; `provider_keys` row count stays 1; secret absent from all profile payloads; cross-provider key_id refused 400 |
| a3 Per-agent model assignment incl. cyber placeholders | PASS (assignment) / NOT TESTED (cyber execution) | integration; cyber engine = later phase | Registry lists 12 active + 6 placeholder agents labelled "cannot run yet"; assignment stored + resolve chain honours it |
| a4 Auto/manual selection, primary/fallback | PASS | integration (mocked provider HTTP) | Manual tries primary+fallbacks only (member never called); auto orders role→health→latency |
| a5 Disabled provider never routed | PASS | integration | Disabled primary never attempted (call log), fallback answers, skip reason reported; all-disabled → honest 503, zero calls |
| a6 Fallback preserves task context | PASS | integration | Primary and fallback receive byte-identical message lists incl. history |
| a7 Rate-limit handling + retry backoff | PASS | integration (injected sleep recorder) | 429 → cooldown honours Retry-After, auto routing deprioritises, all-cooling-down waits capped then retries and recovers; exponential backoff 0.5·2^n cap 8s in provider retries |
| a8 Usage stats tokens/latency/cost | PASS | integration | Provider-reported tokens stored; estimated tokens labelled `estimated`; cost NULL until pricing configured, then exact ($0.004 for 1000@2 + 500@4 per 1M); per-provider aggregates + avg latency |
| a9 Routing toggles + per-provider data-sharing | PASS | integration | Cyber profile excludes personal-scope provider until `use_personal_in_cyber` on; `data_sharing=off` strips custom-instructions/memory context, conversation preserved |
| a10 Provider health check | PASS | integration (mocked model-list) | Enabled providers really checked (parallelism = resource cap), disabled reported never called |
| b1 Memory inspect/edit/delete + retention | PASS | integration | GET/PUT/DELETE by id; expiry removes expired+aged, pinned survives; retention runs in automation loop |
| b2 Extraction only explicit/approved | PASS | integration | off saves nothing; explicit saves only "remember…" phrases; approved queues candidates, approve saves / reject discards; chat hook follows policy |
| b3 Reminders/tasks/scheduler + delivery | PASS | integration | Lists/priority/snooze/complete/cancel; due reminder creates unread dashboard notification with body; cancelled task never runs/notifies |
| b4 Custom instructions storage + injection | PASS | integration | Injected into chat system context when enabled, absent when disabled, stripped for data-sharing-off providers |
| b5 Conversation history search | PASS | integration | `/api/conversations/search` + `?q=` find by content, empty result honest |
| b6 Calendar/email | PARTIAL (honest status only) | code-only / not tested | `disconnected` when unconfigured, `awaiting_implementation` if env present; no data read, nothing faked — real integration is a later phase |
| c1 READ/CONTROL/MODIFY/ELEVATED/DESTRUCTIVE deterministic | PASS | unit + integration | Mapping from legacy categories and T0-T3 verified incl. real classifier output; decisions outside LLM |
| c2 Configurable approvals, no repeated READ/CONTROL approval | PASS | integration | CONTROL=confirm asks once, then session grant; revoke re-asks; open_app/screenshot need no approval by default |
| c3 ELEVATED explicit, DESTRUCTIVE deny/typed | PASS | integration | wifi_toggle asks every time (session grant refused for ELEVATED); run_command denied by default, typed `CONFIRM` exact-phrase only when configured; terminal T3 denied even with typed confirmation |
| c4 Migration preserves existing settings | PASS | integration | Legacy high_impact=deny/files_write=auto derive ELEVATED=deny/MODIFY=auto; legacy setting untouched and synced both ways |
| d1 Resource modes wired to caps + browser/OCR gating | PASS | integration + unit | Low: 1 agent/1 chat, browser_open refused honestly (status still works), OCR gated with note; Balanced 2/2; Advanced 4/4; gate cap enforced under contention |
| d2 Backend idle/active RAM/CPU + startup measured | PASS | VM measured | Startup wall 2554 ms (backend-reported 1046 ms import→lifespan); idle RSS 63.1 MB, idle CPU 0.2%; active burst 120 requests/0.65 s all 200, peak RSS 65.0 MB, CPU 79.6% of one core during burst |
| d3 Companion idle (unchanged) | PASS | VM measured | Existing 0.2.0 binary paired to VM backend headless: idle RSS 10.1 MB external (9.0 MB self-reported), CPU 0.0% over 5 s — within ≤15 MB budget. Laptop hardware NOT TESTED |
| UI: gateway/memory/security/settings/dashboard additions | PASS | VM (Playwright Chromium) | 6 screenshots `screenshots/step3a-*.png`, **zero console errors/pageerrors** across dashboard/models/memory/automation/security/settings + mode/resource button exercise; black/crimson theme, eye, audio preserved |
| Full regression suite | PASS | integration + VM | **90 passed** (61 pre-existing incl. 2 OCR tests now running because tesseract is present in VM + 29 new Step 3a tests), 146.97 s. Slow tests: OCR grounding corpus 85.9 s, companion mocked-subprocess 30.9 s (pre-existing platform-cache sensitivity; fails standalone, passes in suite — not a Step 3a change) |
| Final acceptance tests 1-10 (§19) | NOT TESTED (later phase, by design) | — | APIs designed testable: fallback provider (a5/a6), reminder→notification (b3), cancel background task (task/device/CU cancel endpoints), CPU/RAM report (`/api/resources`, `/api/activity`, system agent) |

Known limitations (honest): cyber agents are assignment-ready
placeholders, not a running engine; calendar/email are status-only;
cost needs user-entered pricing (no invented price table); session
grants are in-memory (backend restart re-asks, fail-safe); profile with
members tries only its members (empty profile = legacy chain);
streaming usage tokens are estimated (providers don't report usage on
the stream path) and labelled as such.

## Unified Step 3b (2026-12-24) — cyber + reports + orchestration + skills

Labels: VM = tested in this VM · CODE-ONLY = implemented, not exercised ·
NOT TESTED = no suitable environment · BLOCKED = external gate.

| Item | Result | Evidence |
|---|---|---|
| 13 cyber agents registry, model-assignable via gateway | PASS (VM) | `tests/test_step3b_cyber.py::test_registry_13_agents_model_assignable`; gateway registry lists 13 cyber agents |
| Scope enforcement before network call | PASS (VM) | out-of-scope host/port refused, target server hit-count unchanged; non-loopback without authorization refused |
| Passive default / active approval gate | PASS (VM) | active probes REFUSED without `allow_active`, run with it |
| Vulnerable local server findings | PASS (VM) | missing CSP/headers, cookie flags, CORS+credentials, error disclosure, exposed .env (CRITICAL, values redacted), directory listing, version disclosure — all CONFIRMED with CVSS/CWE |
| Clean local server | PASS (VM) | zero false CONFIRMED findings |
| TLS cert/version | PASS (VM) | real self-signed HTTPS server: version, expiry, self-signed detected |
| Secret/dependency/config/cloud/mobile scans | PASS (VM) | fixture repo; secrets redacted; dep heuristics UNVERIFIED without DB, CVE match with local DB |
| Verification / remediation approval / apply / retest / regression | PASS (VM) | apply refused pre-approval; approved local fix applied with backup; retest FIXED; reintroduced → REGRESSION |
| External tools detect/health/version (11) | PASS (VM) | detect list; install gate 403 without approval — install NOT executed in tests |
| Report HTML + PDF | PASS (VM) | HTML parses, all sections present, no secret leakage; PDF %PDF header, pages, EOF. Sample in `reports/` |
| Orchestration hybrid audit E2E | PASS (VM) | recon→parallel web/API/code→verify→approval checkpoint→remediation→report, shared context, progress=1 |
| Parallel caps / cancel / retry / reassign | PASS (VM) | Balanced cap 2 measured (peak=2); cancel, fail→reassign→retry→done |
| Skills install/run/denial/escape/MCP/draft | PASS (VM) | disabled-by-default, permission denial, path escape refused, malicious manifests refused, MCP list/call, draft approve flow |
| Dashboard cyber/orchestration/skills pages | PASS (VM) | Chromium screenshots `screenshots/step3b-*.png`, zero console errors |
| Full pytest suite | PASS (VM) | 107 passed (90 baseline + 17 new Step 3b), 153.69s |
| Windows / KDE Wayland runtime | NOT TESTED | no Windows/Wayland hardware in VM |
| External tool install execution | CODE-ONLY | approval-gated; deliberately not executed in tests |
| External MCP client | NOT TESTED / not implemented | MCP-compatible listing/call only, labelled in UI/API |
| Companion idle ≤15 MB | unchanged | Go companion untouched in 3b (9.3 MB measured earlier) |

## Unified FINAL phase (2026-12-24) — §19 acceptance tests 1-10

Automated suite: `tests/test_acceptance10.py` (11 tests: §19 tests 1-10 +
cross-device/PWA). Labels per §17: **unit / integration / VM / hardware /
code-only / not tested / blocked**. VM results are never hardware
validation. No push/deploy/laptop; Windows, KDE Wayland, wake-word device
and physical Android are **NOT TESTED** (no such hardware in VM, laptop
access not granted). Live provider/Fish synthesis is **NOT TESTED** (no
user keys in the VM dashboard) — mocked transports are labelled and only
prove request construction/routing, never live answers/audio.

| # | §19 test | Result | Label | Evidence (measured in VM) |
|---|---|---|---|---|
| 1 | Chrome kholo, website open karo | PASS (VM) / NOT TESTED (real Chrome/laptop) | VM (Playwright Chromium) + integration | Chromium opened real local HTTP page, title `ITACHI Acceptance Site` read back, HTTP 200, status verified, browser closed clean |
| 2 | Project bug find/fix + tests | PASS | VM + integration | Seeded bug (`a-b`) reproduced red via coding agent `run_tests`, `edit_file` fix with backup + unified diff shown (`-return a - b` / `+return a + b`), re-run green `1 passed` |
| 3 | CPU/RAM usage batao | PASS | VM measured | Backend RSS 76.0 MB, CPU 0.0% idle delta; real Go companion binary paired to real uvicorn backend, idle RSS 10.3 MB (budget ≤15 target / ≤30 hard), polled backend (`last_seen_at` set); system RAM/cores/load from `/proc` via `/api/resources` |
| 4 | Reminder (kal assignment) | PASS | integration | Due reminder ran → `done`, unread dashboard notification delivered with task body, run_count=1 |
| 5 | Authorized website security assessment | PASS | VM (local lab) | Registered loopback target; out-of-scope host/port refused **before** any network call (server hit-count unchanged); passive `cyber-web` produced 10 findings (CSP/headers, cookie flags, CORS+credentials, version disclosure) |
| 6 | Verify findings, fixes, PDF report | PASS | VM + integration | `config-debug` finding verified → CONFIRMED; apply refused pre-approval; approved local fix applied with `.itachi-bak` backup; retest → FIXED; PDF generated (4,221 bytes, `%PDF`/`%%EOF`/page objects parse) + HTML report |
| 7 | Primary unavailable, fallback use karo | PARTIAL | integration, mocked transport; live = NOT TESTED | Primary 500 → fallback answered, `fallbacks_tried` recorded, primary/fallback received byte-identical context incl. history. Live Groq/Gemini NOT TESTED — no keys in VM dashboard |
| 8 | Hindi/English natural voice conversation | PARTIAL | integration mocked transport + code-only wiring; hardware NOT TESTED | Fish construction for hinglish→`hi` and en→`en` (POST `/v1/tts`, `model: s3-pro-free`, Bearer auth, `reference_id`), mock latency 1.6 ms (not live latency); missing key → honest `missing_key`, no fake audio; browser STT/TTS/barge-in interrupt/wake-phrase/mic-analyser wiring asserted in `static/app.js`. Real mic/speaker, wake-word device, live Fish synthesis NOT TESTED |
| 9 | Complex task, multiple agents, live progress | PASS | VM (real threads) | 3-step run (main→system→main): mid-run status `running`, progress strictly between 0 and 1, step logs + `/api/activity` observable; final `done`, progress=1, shared context carried |
| 10 | Background task cancel + verify stopped | PASS | VM + integration | Orchestration cancelled mid-sleep → `cancelled`, dependent step cancelled, zero side effects after re-check; cancelled reminder never fired/notified after due time |
| XD | Cross-device / PWA | PASS (metadata/API) / NOT TESTED (physical Android) | integration + code-only | Manifest (name/display standalone/start_url/icons/theme), SW keeps `/api/` network-only, pairing token shown once + hash never listed, bad companion token 401, cloud-vs-local (Supabase local-only) and laptop online/offline surfaced in UI/API |

### Voice (final-phase review)
Preserved as-is: Fish Audio is the one voice API, browser voice fallback
only, model⇄voice independence unchanged. VM-measurable latency is only
the mocked construction path (1.6 ms) — live TTS/STT latency is NOT
TESTED without a dashboard key + real mic/speaker. Interrupt/barge-in:
`toggleMic` and wake-phrase match call `stopSpeaking()` (cancels
`speechSynthesis` + pauses server-TTS audio) — code-reviewed + wiring
asserted, hardware NOT TESTED. VAD: mic `AnalyserNode` level metering
exists; there is **no true voice-activity endpointing** (browser
SpeechRecognition decides utterance end) — honest gap, not claimed.
Wake word: browser continuous recognition matching `hey itachi|venom`
(code-only); offline/device wake-word NOT TESTED.

### Release package
`release/itachi-unified-0.3.0.tar.gz` — backend (`app/`), `static/`,
companion binaries (linux-amd64/arm64, windows-amd64) + companion source,
docs, tests, sample report. Excludes `.venv`, `data/`, secrets, caches,
`__pycache__`, screenshots/media. `SHA256SUMS` inside the package;
secrets scan clean (only labelled fake test keys + the AWS-docs example
fixture key, which findings redact). Tarball size + SHA-256 are in the sidecar
`release/itachi-unified-0.3.0.tar.gz.sha256` (a tarball cannot contain
its own hash). Nothing pushed or deployed.

### Remaining (honest, not done)
Hardware Phase 8 (laptop permission + VS Code end-to-end on real Arch),
wake-word on a real device + true VAD endpointing, external security
tools install execution (approval-gated, never auto-installed), external
MCP client (MCP-compatible listing/call only), calendar/email real
integration (honest status only), Windows UIA + KDE Wayland runtime,
physical Android PWA/mic, live provider/Fish verification with user keys
entered in the dashboard.

Final regression: **118 passed** (107 pre-existing + 11 acceptance),
170.49 s, `.venv/bin/python -m pytest tests/ -q`. `go test`: NOT RUN —
no Go toolchain in VM PATH (companion binary idle-measured in T3
instead; Go suites last passed in the 0.2.0 phase).

## 0.4.0 Final Completion (2026-12-24)
Labels: REAL / AUTOMATED / MOCKED / PARTIAL / NOT TESTED — never merged.
- Shell/tabs/command palette/composer chips/attachments UI: AUTOMATED+VM Chromium PASS (12 shell tests, zero console errors desktop+mobile, XSS probe safe); streaming vs real provider NOT TESTED (no dashboard key in VM), feedback local-only PARTIAL.
- Backend files/usage/tabs/voice-harness/security: AUTOMATED PASS (12 new tests); provider fallback/contract MOCKED transport (429/timeout/down/disabled/all-down/circuit breaker), live-key fallback NOT TESTED in dashboard.
- Files: PDF page-aware via pypdf (added requirements), DOCX/XLSX/PPTX stdlib, OCR hook; summarize extractive PARTIAL.
- Voice: VAD/simulated session/interrupt/language-detect AUTOMATED; mic/speaker/wake-word hardware NOT TESTED.
- Simulated companion device: 4/4 PASS SIMULATED (go vet clean); Windows UIA/KDE Wayland/tray/keyring runtime NOT TESTED.
- CI workflows implemented (linux/windows/macos) NOT run on GitHub (no push) = IMPLEMENTED not AUTOMATED-in-CI.
- Backup/restore script 6/6 PASS synthetic; backend startup 1.38s idle RSS 64.3MB CPU 0.2% VM measured.
- Research addendum RESEARCH_040.md; gap matrix GAP_MATRIX_040.md; onboarding/install docs.

## 0.4.1 One-Click Website Pentest (2026-12-24)
- AUTOMATED VM PASS (tests/test_pentest.py, 6 tests): authorization gate,
  one-click E2E on local vulnerable server (XSS CONFIRMED, SQLi LIKELY,
  CSRF/open-redirect/exposed .env/CORS/API findings, IDOR UNVERIFIED,
  score+verdict, HTML+PDF report download), clean server zero false
  CONFIRMED high/critical, passive-default intrusive skip, out-of-scope
  refusal pre-network, pause/resume/cancel, rate-limit spacing measured.
- UI: Chromium desktop+mobile PASS, zero console errors
  (screenshots/pentest-desktop.png, pentest-mobile.png).
- NOT TESTED: real internet target, authenticated/IDOR cross-account,
  physical laptop/Windows/Android. Automated != real-world pentest.

## 0.4.5 Research + Customization + Performance (2026-12-25)
Labels: AUTOMATED / VM Chromium / MOCKED / NOT TESTED — never merged.
- AUTOMATED: full pytest **190 passed, 2 skipped** (75s), incl. new
  tests/test_045.py (10 tests: UI settings roundtrip/validation/clamps,
  customization fields + reset-default equality, daily cap 429 on
  chat+stream, backup rotation keeps 7, hash-chain verify + tamper
  detection, chat import JSON/text/injection-flag/oversize, mini
  endpoints, controls/customize markers, version 0.4.5 everywhere).
- VM Chromium (Playwright, zero console errors desktop+mobile):
  dashboard/settings-controls/settings-customize/cyan-preset/gold/
  speaking-preview/voice-speaking/pentest/mini/mobile screenshots
  (screenshots/*-045.png); eye rotation frame-diff YAVG 2.56 (rotating),
  mini diff on 5.19 / off 0.0 (static when toggle off, backend-polled);
  preset cyan accent persisted #22d3ee, default preset restored crimson;
  hotkeys Ctrl+Alt+H/Space verified; demo video release/demo-045.mp4
  83.3s playable.
- MOCKED voice: Fish profile + /api/voice/tts intercepted with WAV —
  speak() → speaking state → real audio ended → idle; speak-replies OFF
  → zero TTS calls from dashboard talkOrType. Real Fish/mic/speaker on
  physical laptop NOT TESTED.
- FPS (VM headless software rendering, raw rAF cap ~16-36 varying):
  idle moon 17, active moon 17, idle plain 23, mini ~51. After perf pass
  (visible-canvas only, tick sprites, gradient cache, adaptive FPS,
  backdrop-blur ration, bg DPR cap 1) idle moon rose 9 → 17 in same VM.
  Physical Arch/KDE laptop FPS NOT TESTED.
- NOT TESTED: physical laptop install double-click/eye/voice/mini
  always-on-top, Windows Setup.exe install, Android PWA/mic, KDE global
  hotkey binding, launcher popup geometry on real display.

## 0.4.6 Hardcore self-test bugfix (2026-12-25)
Labels: AUTOMATED / NOT TESTED — never merged.
- AUTOMATED: full pytest **203 passed** (139s), incl. new
  tests/test_046.py (11 tests): pentest origin scoping E2E on two local
  servers (same host, different port + different scheme both require
  fresh confirmation; legacy host-only row authorizes nothing; active
  scope does not widen to common ports; revoke-by-origin API),
  origin canonicalization + cyber scheme-scope refusal, /api/chat tool
  command with no provider (`system status`, `remember:`), tool bypass
  of daily AI cap while AI chat still 429s, /api/chat/stream tool SSE,
  TTS-preview/mic error-wiring static checks (AbortController, awaited
  play(), toast + label reset, startRecognition, fatal wake stop),
  malformed NO_PROXY `[::1]` provider/Fish client construction +
  garbage-proxy direct fallback, settings UI reset endpoint + UI use,
  empty memory title 400 create/update, version 0.4.6.
- NOT TESTED: physical Arch/KDE laptop (real mic permission denial,
  Fish preview failure, double-click install of 0.4.6 packages),
  Windows Setup.exe install, Android. Automated != physical.
