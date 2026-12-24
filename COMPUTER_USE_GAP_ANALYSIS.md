# ITACHI — Advanced Computer Use Engine: Gap Analysis + Architecture Proposal

Date: 2026-12-24 · Status: **GAP ANALYSIS + PROPOSAL ONLY — no implementation.**
Nothing in this document is built yet. Existing Go companion, dashboard,
agents and website workflow are untouched. No laptop access used, nothing
pushed/deployed. Implementation starts only after user approval (§8 gates).

Grounding read for this analysis: `README.md`, `ARCHITECTURE.md`,
`UNIVERSAL_COMPATIBILITY_REPORT.md`, `companion-go/README.md` + adapter
action registry, `app/agents.py`, `app/tools.py`, `app/browser_agent.py`,
`app/vision.py`, `app/planner.py`, `app/db.py` (agent seed), `TEST_REPORT.md`.
Official/primary sources are cited inline and listed in §9.

---

## 1. Capability matrix — requested vs existing

Legend: **EXISTS** = working today (VM-verified unless noted) ·
**PARTIAL** = real foundation, major pieces missing · **MISSING** = not present.

| # | Requested capability | State | Evidence in current code |
|---|---|---|---|
| 1a | Windows desktop control (UI Automation, window mgmt, mouse/keyboard, PowerShell, app control, screenshot/OCR) | **PARTIAL** (compile-only) | `companion-go/adapter_windows.go`: fixed PowerShell/Win32 scripts for open/close app, window list, volume media-keys, WMI brightness, wifi/bluetooth status, screenshot (GDI), autostart. **No UIA tree, no mouse/keyboard injection, no general PowerShell.** Cross-compiles + vets; **NOT TESTED on real Windows** (TEST_REPORT G6). |
| 1b | Linux desktop control (AT-SPI, X11, Wayland, window mgmt, mouse/keyboard, terminal, apps) | **PARTIAL** | `adapter_linux.go`: distro detection (Arch/Ubuntu/Debian/Fedora), KDE Wayland (spectacle/kdotool) vs X11 (wmctrl), wpctl/pactl, brightnessctl, nmcli, bluetoothctl, playerctl, notify-send. **No AT-SPI tree, no mouse/keyboard injection, no terminal.** VM-tested headless only; Arch laptop BLOCKED (no access). |
| 2 | Visual computer intelligence (screenshot analysis, UI element detection, a11y tree, OCR, text selection, coordinate fallback, screen diff, visual verification) | **PARTIAL** | Screenshot action exists both OSes. `app/vision.py`: explicit-trigger analysis, cloud vision provider (Gemini) when key configured, else Tesseract OCR (if installed) + metadata + honest BLOCKED; memory-only stash, 10-min expiry. **Missing: element detection/grounding, a11y tree, OCR bounding boxes wired to clicking, screen-state diff, verify-after-act loop.** |
| 3 | Complete mouse + keyboard (click/double/right/drag/scroll/move, typing, shortcuts, combos, selection, clipboard, window switching) | **MISSING** | Zero input injection anywhere. `window` action lists/focuses only. No clipboard read/write. This is the single biggest functional gap. |
| 4 | Terminal intelligence (PowerShell/cmd/Bash/Zsh, execute, output, error diagnosis, installs, dev servers, processes, scripts, long tasks, risk tiers, timeout/cancel, verification) | **MISSING** (deliberately) | `run_command` exists in `tools.DEVICE_ACTIONS` as `destructive`/deny-by-default and is **not implemented** in either companion. Backend `tools.run_check` runs only allowlisted compile/test checks in the jailed dir. No shell session, no streaming output, no risk classifier beyond `DESTRUCTIVE_PATTERNS` regex. |
| 5 | File + application management (CRUD/organize/search/open/install/uninstall/archives/content search/batch; confirm delete/overwrite/system install) | **PARTIAL** | Companion: `list_files`, `search_files` (home-jailed), `open_app`/`close_app` (allowlisted apps). Backend jailed tools: `list_files`, `search_files`, `search_text` (content), `read_file`, `organize_plan` (plan only, executes nothing). **Missing: write/edit/move/delete, archives, batch ops, install/uninstall, overwrite/delete confirmation flow for files.** |
| 6 | Browser control (Playwright: navigate/click/type/forms/tabs/downloads/screenshot/DOM/research/multi-step; respect auth/anti-abuse) | **EXISTS** (backend-side) | `app/browser_agent.py`: real Chromium, open/click (selector or text)/type/scroll/tabs/screenshot/read/fill-form (submit needs `confirmed=true`)/download, SSRF guard, post-action verification, on-demand launch. Caveats: runs where backend runs (not yet on user's laptop browser/profile), no aria-snapshot grounding yet, no persistent logged-in profile design. |
| 7 | Autonomous task execution loop (understand→plan→observe→act→verify→recover→complete; decomposition, progress, cancel, retry limits, persistence, human intervention) | **PARTIAL** | Pieces exist: `agents.orchestrate` keyword routing (EN+Hinglish) to single tools, `planner.py` day-plan (rule-based labelled, AI optional), device-task queue `queued→running→done/failed/cancelled` + cancel + audit, dry-run plans with verification text (`describe_device_action`), automation scheduler. **Missing: the loop itself — no LLM planner producing multi-step plans, no observe/verify/recover cycle, no persisted execution state machine, no retry policy, no progress stream for a running task.** |
| 8 | Coding/development agent (inspect, understand, create/edit, deps, tests, debug, start apps, build, reports; isolated workspace + backups) | **PARTIAL** (read-only) | Coding agent tools: `list_files`, `search_files`, `read_file`, `run_check` (allowlisted checks) in `VENOM_ALLOWED_DIR` jail. **Missing: write/edit files, dependency install, dev-server management, build, git awareness, backup/rollback of edits.** |
| 9 | Advanced system control (volume/brightness/wifi/bluetooth/display/apps/processes/CPU/RAM/disk/battery/notifications/power; confirm disruptive) | **PARTIAL** (strongest area) | Exists: volume, brightness, wifi/bluetooth status+toggle (Linux; Windows toggle honestly refuses), media, processes, `system_stats` (CPU/RAM/disk/battery + companion resources), notify, open/close app. Permission categories + `high_impact` confirm already gate wifi/bluetooth. **Missing: display config, disk management, power actions (sleep/shutdown — currently destructive-denied), per-process kill.** |
| 10 | Multi-agent coordination (12 agents: planner/research/coding/files/system/security/main verify; low-memory sequencing) | **PARTIAL** | 12 agents seeded (`db.AGENT_SEED`: main, voice, computer, browser, research, coding, vision, files, memory, automation, system, security), per-agent tools + model/voice, `delegate` action, audit log, companion max-concurrent + low-resource sequential mode. **Missing: planner agent as execution planner (planner.py is day-planning), security review step in a pipeline, main-agent final verification, agent-to-agent handoff protocol for a shared task.** |
| 11 | Universal resource management (lightweight Go companion, no heavy UI, no mandatory local LLM, on-demand screenshot/browser, limits, battery-aware, idle shutdown; budgets) | **EXISTS** | Go companion idle 9.3 MB RSS / 0.0% CPU (VM), total ≈71 MB vs ≤110 MB budget; low-resource/battery modes; on-demand Playwright; cloud-first Groq/Gemini/Fish; local LLM optional preset only. New features must be budgeted against this (§4.8). |
| 12 | Security + user control (permissions, risk classification, destructive confirmation, credential handling, audit, emergency stop, cancel, least privilege, prompt-injection protection, no bypass) | **PARTIAL** | Exists: permission categories (safe/system/files/network/media auto, high_impact confirm, destructive deny), companion allowlist re-check + home jail, emergency stop (tray + backend), cancel, audit log, token in OS keyring, outbound-only, HTTPS non-loopback, dry-run. **Missing: risk tiers for terminal/input (doesn't exist yet), prompt-injection defenses for screen/web content (nothing treats observed content as untrusted data yet), per-app/per-site permission scopes, confirmation UX for input/terminal actions.** |

**Summary count:** EXISTS 2 (browser, resources) · PARTIAL 8 · MISSING 2
(mouse/keyboard, terminal) — and the two missing ones are the core of
"computer operator", plus the autonomous loop that ties everything together.

---

## 2. Gap analysis vs the existing 17 PC actions

Current companion actions (`companion-go/adapter.go`, parity with Python 16
+ `notify`): `environment, system_stats, processes, open_app, close_app,
window, volume, brightness, wifi_status, wifi_toggle, bluetooth_status,
bluetooth_toggle, media, screenshot, list_files, search_files, notify`.
Backend mirror: `tools.DEVICE_ACTIONS` (+ `run_command` deny-only).

What these 17 are: **observe + coarse system toggles.** They can see the
machine and flip settings, but they cannot *operate* software. Precisely:

| Operator need | Covered by 17? | Gap |
|---|---|---|
| See screen | `screenshot` ✅ | No element tree/OCR boxes returned with it; image goes to vision agent only on explicit trigger |
| Know what's open | `window`, `processes`, `environment` ✅ | No per-window element tree, no focus guarantee before typing |
| Launch/close apps | `open_app`, `close_app` ⚠️ allowlist only | Arbitrary app launch, install/uninstall missing |
| Click/type/scroll/drag | ❌ | Entire input layer missing (both OSes) |
| Clipboard | ❌ | No read/write |
| Terminal/commands | ❌ (deny by design) | Whole subsystem + risk model missing |
| File write/edit/delete/move/archive | ❌ | Read/list/search only |
| Settings beyond vol/bright/wifi/bt | ❌ | Display, power, disk, defaults missing |
| Verify an action worked | ⚠️ partial | State re-read for toggles (`DEVICE_VERIFICATION`); no visual/element verification |
| Multi-step task | ❌ | One action per device task; no plan/loop |

Design consequence: the 17 stay as the **safe observation/settings layer**.
Computer Use adds three new action families to the same companion (no
duplicate companion): `ui_*` (tree + input), `term_*` (terminal sessions),
`file_*` write family — each behind its own permission scope (§4.6), so a
user can enable observation without enabling typing, etc.

---

## 3. Research findings that shape the design (official/primary sources)

### 3.1 Windows — UI Automation + SendInput, UIPI is a hard wall
- UIA is a COM client/provider API exposing semantic control patterns
  (Invoke, Value, Selection, Toggle…) and physical-pixel bounding
  rectangles; correct coordinates need PerMonitorV2 DPI awareness.
- **UIPI/UAC:** a medium-integrity process cannot drive elevated (high-IL)
  windows. `uiAccess=true` in the manifest additionally requires a trusted
  code-signing certificate and install in a protected directory, and even
  then only helps when launched by an administrator-group user; the UAC
  consent desktop (SYSTEM IL) is never reachable. Our binary is currently
  **unsigned** (SmartScreen warning disclosed) — so elevated-app control is
  out of scope until/unless signing exists, and UAC prompts must always be
  handed to the user. Sources: Microsoft Learn UI Access + UIA security
  overview (§9).
- Mouse/keyboard fallback: `SendInput` (normalized 0–65535 absolute coords).
  Go access via `golang.org/x/sys/windows` + syscall COM for UIA — no CGO
  needed in principle, keeping static cross-compile; UIA COM bindings in Go
  are thin/young, so a small hand-written COM wrapper is likely (estimate).

### 3.2 Linux — AT-SPI2 tree everywhere; input is compositor-split
- **AT-SPI2** (`org.a11y.atspi.*` over a dedicated D-Bus) is the one
  cross-desktop element tree: Accessible (role/name/state), Component
  (extents, GrabFocus), Action (DoAction — can click without input
  emulation), Text/EditableText, Value. Coverage: Qt good (KDE), GTK4
  reasonable, GTK3 weaker, Chromium/Electron spotty (needs
  `--force-renderer-accessibility`), Java poor. Tree can lag UI by
  ~100–500 ms. Go D-Bus via `godbus/dbus` (pure Go).
- **X11:** XTEST injects device-level input with no permission model at all
  (any client can snoop/inject — a security fact to disclose, not fix).
  Keycode-based; off-layout unicode needs temporary keymap remap (xdotool
  approach). XTEST under XWayland reaches only X11 clients.
- **Wayland:** by design a client cannot type into another window. Sanctioned
  paths, in preference order:
  1. **xdg-desktop-portal RemoteDesktop + libei** — consent dialog once,
     restore token after; Mutter 45+ and KWin Plasma 6 support it;
     wlroots portal backend does not (Screenshot/ScreenCast only).
     `NotifyKeyboardKeysym` is the cross-desktop unicode typing path.
  2. **KDE-private `org.kde.KWin.EIS.RemoteDesktop`** D-Bus → libei fd, no
     portal dialog (session-bus access only) — best UX on the user's Arch
     KDE, but private API, KDE-only.
  3. **`/dev/uinput` (ydotool model)** — works on every compositor, but
     needs root or `input`-group/udev `uaccess` rule (one-time sudo +
     relogin), a persistent daemon holding the virtual device, raw evdev
     keycodes (layout-blind, unreliable unicode), custom layouts not
     recognized. This is a privilege escalation surface: anything that can
     write uinput can type into a sudo prompt. **Last resort, opt-in only.**
  4. Clipboard: background set/restore works on KDE/wlroots
     (ext-data-control), **impossible natively on GNOME** (portal Clipboard
     riding a RemoteDesktop session, or XWayland bridge).
- Window management: KDE via kdotool/KWin scripting, X11 via wmctrl/EWMH,
  GNOME Wayland largely refuses (no foreign-toplevel; Shell Eval locked).

### 3.3 Browser — Playwright aria snapshots are the grounding layer
Playwright locators auto-wait/retry; `ariaSnapshot()` (v1.49+) returns the
accessibility tree as YAML (roles, names, states), with an AI mode carrying
element refs. Existing browser agent already verifies post-action; adding
aria-snapshot observation + `getByRole` actions upgrades it from
selector-guessing to the same accessibility-first ladder as desktop.
Chromium cost is the resource elephant: on-demand only, idle-close timer.

### 3.4 OCR — Tesseract local first, cloud vision as escalation
Tesseract (Apache-2.0, offline) is strong on clean on-screen text, weak on
complex layout/handwriting/skew; wants ≥300 dpi-equivalent, correct
page-segmentation mode, dark-on-light. It returns word boxes + confidence
(`image_to_data`/TSV) — enough for text-target clicking when confidence is
high. Cloud vision (Gemini, already keyed) understands layout/icons but
costs latency, quota, and sends screen pixels off-device — escalation only,
with the existing ask-first vision rule preserved. Hindi/Hinglish UI text:
Tesseract needs `hin` traineddata; accuracy NOT TESTED — must measure.

### 3.5 Prompt injection — assume it succeeds, bound the blast radius
OWASP LLM01 and vendor guidance agree: no reliable prevention; observed
screen/web/file content is untrusted data in the same token stream as
instructions. Load-bearing controls are architectural: least privilege,
deterministic checks outside the model, confirmation gates on state-changing
actions, breaking the "lethal trifecta" (private data + untrusted content +
external communication in one autonomous session), audit + kill switch.
Classifiers/delimiters only lower probability. Design in §4.7 follows this.

### 3.6 Terminal risk classification — no standard; tier by effect
No official standard exists. Proposed tiers (§4.5) follow the pattern used
by coding agents: read-only allowlist → workspace-write → system-change →
destructive/never, classified deterministically (argv parsing + pattern
rules) *before* the model sees output, never by the model alone. Shell
metacharacters, pipes to shell, credential paths, and network egress are
escalation triggers. PowerShell needs its own rule set (aliases, `-EncodedCommand`,
`Invoke-Expression`, download cradles) — a Bash rule set does not transfer.

---

## 4. Proposed architecture

### 4.1 Where each piece lives

```
Cloud / backend (FastAPI, existing)                User laptop
┌─────────────────────────────────────┐   ┌──────────────────────────────┐
│ Planner (LLM, Groq/Gemini)          │   │ Go companion (existing,      │
│ Execution loop + persistence (NEW)   │   │ extended — no duplicate)     │
│  understand→plan→observe→act→       │   │  ├─ 17 actions (existing)    │
│  verify→recover, retry/cancel       │   │  ├─ ui_*  tree+input (NEW)   │
│ Security reviewer (rules + agent)   │   │  ├─ term_* sessions (NEW)    │
│ Browser agent (Playwright, exists)  │   │  ├─ file_* write fam. (NEW)  │
│ Vision/OCR escalation (exists+)     │   │  └─ resource mgr (existing)  │
│ 12 agents, memory, audit (existing) │   │ Outbound-only long-poll,     │
└───────────────▲─────────────────────┘   │ keyring token, no ports      │
                └── HTTPS device tasks ───┴──────────────────────────────┘
```

- **Companion = hands + eyes only.** It executes typed, schema-validated
  actions and returns observations (tree snapshots, screenshots, terminal
  output). It contains **no LLM, no planner, no policy decisions** beyond
  local allowlist/scope re-checks (defense in depth, as today).
- **Backend = brain + policy.** Planning, loop state, risk classification,
  confirmation UX, audit, multi-agent coordination. Reasoning stays cloud
  (Groq/Gemini), preserving the lightweight-companion budget.
- **Browser agent stays backend-side** initially; a laptop-profile mode
  (drive user's real browser via CDP attach) is a later, separately-gated
  decision (§8) because it touches logged-in sessions.

### 4.2 Accessibility-first interaction ladder

Every UI action resolves its target down this ladder, stopping at the first
rung that yields a confident target; the rung used is recorded in audit:

1. **Semantic action** — UIA Invoke/Value pattern (Win), AT-SPI
   `Action.DoAction`/`EditableText` (Linux), Playwright `getByRole`
   (browser). No cursor movement; most reliable; works when window is
   partially occluded.
2. **Element coordinates** — bounding rect from UIA/AT-SPI/aria snapshot →
   click center via SendInput / libei / XTEST.
3. **OCR text target** — Tesseract word boxes, confidence ≥ threshold
   (proposed 80), unique match required; ambiguous match ⇒ ask/escalate.
4. **Cloud-vision grounding** — screenshot + question to Gemini vision,
   returns coordinates; user-visible "screen sent to cloud" indicator;
   only when rungs 1–3 fail or element is icon-only.
5. **Blind coordinates** — only from an explicit user instruction or a
   verified prior observation; never model-guessed silently.

Observation format (companion → backend): pruned tree (role, name, state,
rect, action names; depth/node caps, focused-window-first), optional
screenshot (on demand, downscaled, memory-only by default as today),
focused app/window title. Pruning is a resource *and* injection control:
less untrusted text reaches the model.

### 4.3 Execution loop (backend, new module)

State machine persisted in SQLite (new tables `exec_tasks`, `exec_steps`;
Supabase-mirrorable later):

`UNDERSTAND → PLAN → [OBSERVE → ACT → VERIFY]+ → COMPLETE | FAILED | NEEDS_USER`

- **Plan**: planner LLM emits structured steps (tool + params + expected
  observation), validated against schemas and permission scopes before any
  execution; plan shown in dashboard, editable/cancellable.
- **Observe**: fresh tree/screenshot/terminal state before each act —
  never act on stale observation older than a set TTL.
- **Act**: one device/browser/file action per step, idempotency key per
  step (extends companion dedupe), timeout per step.
- **Verify**: deterministic check where possible (element state, file
  exists, exit code, text present); vision verify only as fallback.
  Unverified ≠ success — step marked PARTIAL and surfaced.
- **Recover**: bounded retries (proposed: 2 per step, 1 replan per task),
  alternate ladder rung on failure, then NEEDS_USER with a plain-language
  blocker — never silent loop, never retry destructive steps.
- **Cancel/emergency stop**: existing paths extended to the loop; cancel
  stops between steps and kills in-flight terminal session.
- **Progress**: SSE stream to dashboard (existing SSE infra), step timeline
  = action replay extended.
- **Concurrency**: one executing task per device by default; agent
  parallelism only for read-only research; low-resource mode forces
  sequential (existing resource manager signals).

### 4.4 Desktop adapters (companion, new `ui_*` family)

Proposed actions (each scope-gated, §4.6): `ui_tree` (snapshot),
`ui_invoke` (semantic action), `ui_click` (button/count/coords-or-element),
`ui_drag`, `ui_scroll`, `ui_type` (text, unicode path per OS), `ui_key`
(chord), `ui_clipboard_get/set`, `ui_focus_window`.

- **Windows**: UIA via COM (`IUIAutomation`), SendInput fallback,
  PerMonitorV2 DPI, clipboard via Win32. Elevated windows: detect IL
  mismatch → honest NEEDS_USER ("ye app admin mode me hai"), never bypass.
- **Linux X11**: AT-SPI tree + XTEST input + X selections clipboard.
- **Linux Wayland KDE** (user's Arch): AT-SPI tree + KWin EIS/libei input
  (portal RemoteDesktop as portable fallback), ext-data-control clipboard,
  kdotool windows.
- **Linux Wayland GNOME**: AT-SPI + portal RemoteDesktop/libei (consent +
  restore token), clipboard via portal session, window control limited —
  honest refusals.
- **uinput/ydotool**: optional fallback module, off by default, explicit
  opt-in with sudo/udev setup explained; never silently installed.

Go dependency risk: UIA COM and libei bindings in pure Go are immature.
Options: hand-written syscall/COM wrappers (keeps CGO=0 static build) or
small helper subprocesses. This is the top implementation unknown and must
be spiked first (§6 Phase 0).

### 4.5 Terminal intelligence (`term_*` family) + risk tiers

Companion manages PTY sessions (ConPTY on Windows, PTY on Linux): start
shell (PowerShell/cmd/Bash/Zsh detected), send input, stream output with
caps, resize, kill; long-running tasks monitored with output tail +
exit detection; dev servers as named sessions with port/health check.

Every command is classified **deterministically in backend + re-checked in
companion** before execution:

| Tier | Examples | Policy |
|---|---|---|
| T0 read-only | `ls/dir`, `git status`, `cat` (non-secret paths), `--version` | Auto, audit |
| T1 workspace-write | edit/build/test inside approved workspace, `git commit` (no push) | Auto within workspace scope, audit, backup snapshot first |
| T2 system-change | package install, service start/stop, settings, network fetch+execute, anything with `sudo`/admin, writes outside workspace | Explicit user confirmation showing exact command + effect |
| T3 destructive | `rm -rf`, format, disk/partition, credential access, disabling security, `curl \| sh` | Deny by default; user must run it themselves or grant one-time typed confirmation (decision §8) |

Escalation triggers: shell metacharacter chaining into unknown commands,
encoded/obfuscated payloads, secret-path access (`~/.ssh`, keyrings,
browser profiles), egress to unknown hosts, privilege escalation.
Timeouts + output caps + cancellation on every command; error diagnosis =
exit code + stderr tail to planner, with retry only for T0/T1.

### 4.6 Permission model (extends existing categories)

Existing categories stay; new **scopes** gate the new families, each
independently toggleable in dashboard, default OFF for input/terminal:

`observe` (tree/screenshot/stats — on), `ui_input`, `clipboard_read`,
`clipboard_write`, `terminal_t0_t1`, `terminal_t2` (confirm each),
`file_write` (workspace), `file_delete` (confirm each), `app_install`
(confirm each), `browser_profile` (future). Per-app denylist (banking,
password managers) and per-site browser rules. Confirmation UX: dashboard
card + tray notification showing exact action/command, target app/window,
and ladder rung; approve once / approve for this task / deny. Voice
confirmation only for T0/T1-equivalent, never T2/T3.

### 4.7 Prompt-injection protection

- Observed content (tree names, OCR, web text, file content, terminal
  output) is wrapped as **untrusted data** with source labels; planner
  system prompt + structured step schema constrain outputs to known tools.
- **Deterministic gate outside the model**: every step re-validated against
  scope, risk tier, app/site denylist, and the user's original instruction
  scope (a step that sends data externally or touches credentials always
  confirms, whoever suggested it).
- **Break the trifecta**: research/browser-reading steps run without
  file/terminal scopes; a task that both reads untrusted content and can
  exfiltrate requires confirmation at the boundary.
- Secrets never enter model context: companion redacts known secret
  patterns from observations; clipboard read is scope-gated + confirmed.
- Full audit + emergency stop already exist; add injection-suspicion flag
  in step timeline when observed text contains instruction-like content.

### 4.8 Resource budget impact (estimates — labelled, to be measured)

Approved budgets: companion idle ≤30 MB (hard 50), total local idle
≤110 MB, idle CPU <1%. Estimates for new pieces (active-use only; idle
must stay ~zero — workers spawn per task and exit, as today):

| Feature | Idle Δ | Active Δ (estimate) | Notes |
|---|---|---|---|
| AT-SPI/UIA tree snapshot | 0 | +5–20 MB transient, 50–500 ms | Pruned tree; D-Bus/COM calls |
| Input injection (libei/XTEST/SendInput) | 0 | negligible | Event writes |
| Screenshot + downscale | 0 | +10–30 MB transient | Existing action |
| Tesseract OCR (subprocess) | 0 | +50–200 MB, 0.5–3 s/page | On-demand only; cap image size; NOT resident |
| Terminal PTY session | 0 | shell's own footprint | Output caps prevent ballooning |
| Playwright Chromium | 0 (closed) | +200–500 MB while open | Biggest cost; idle-close timer; low-resource mode warns |
| Execution loop (backend) | ~0 | backend CPU per step | Cloud LLM latency dominates (Groq ~1 s, Gemini ~3 s measured) |

Risk: OCR + Chromium + backend together can breach low-end comfort —
resource manager must serialize heavy workers on ≤8 GB machines.

### 4.9 Security risks (named)

1. **Input injection = full user impersonation.** Anything that can type
   can approve dialogs, send messages, run commands in a focused terminal.
   Mitigations: scope default-off, focus verification before typing,
   denylist apps, confirmation for send/submit-class actions.
2. **uinput fallback** grants kernel-level input to whoever holds the
   socket — opt-in only, socket 0600, documented as equivalent to root-ish.
3. **Terminal T2/T3** is remote code execution by design; tiering +
   confirmation + audit are the only controls. Token theft = PC takeover:
   keyring storage + revocation + outbound-only already mitigate.
4. **Screen content to cloud vision** leaks whatever is on screen;
   ask-first + indicator + region crop; never in background.
5. **Clipboard** routinely holds passwords; read scope separate + confirm.
6. **Unsigned Windows binary**: SmartScreen friction now; UIAccess/elevated
   control impossible without signing — do not promise it.
7. **Prompt injection** via screen/web/files (§4.7) — residual risk remains
   even with all controls; user must understand confirmation cards matter.

---

## 5. Honest constraints — what cannot be promised

- **Wayland input is consent-based and compositor-specific.** No universal
  silent injection exists; GNOME needs portal consent, wlroots lacks the
  RemoteDesktop portal, KDE's best path is a private API. Any "works on all
  Linux" claim would be false.
- **Windows elevated apps + UAC prompts are unreachable** for an unsigned,
  medium-IL companion (UIPI). User must click those themselves. Signing
  certificate = cost + identity verification (decision §8).
- **AT-SPI/UIA coverage is app-dependent.** Electron/Chromium/Java/canvas
  apps may expose empty trees → ladder falls to OCR/vision with lower
  reliability. Games/GL surfaces may screenshot black.
- **OCR accuracy** on small UI text, dark themes, Hindi/Hinglish, icons:
  unmeasured. Confidence gating + unique-match rule will sometimes refuse
  and ask — that is correct behaviour, not a bug.
- **Coordinate clicking is fragile** under scaling/multi-monitor/DPI;
  PerMonitorV2 + physical-pixel discipline required; still last resort.
- **No hardware truth yet:** Windows adapter, KDE Wayland input, tray,
  keyring, battery — all NOT TESTED on physical machines. VM/simulated
  tests prove logic, not compatibility.
- **Cloud latency/quota:** multi-step tasks = many Groq/Gemini calls;
  free-tier rate limits (Groq ~10 RPM class) cap step rate; Fish voice
  unaffected. Local LLM remains optional, never required.
- **Anti-abuse:** browser automation must respect site terms, CAPTCHAs are
  handed to the user, no credential stuffing/scraping evasion — by policy.

---

## 6. Phased implementation plan (after approval only)

| Phase | Scope | Depends on | Exit evidence |
|---|---|---|---|
| **0. Spikes** | Pure-Go UIA COM read-tree spike; AT-SPI tree via godbus spike; libei input spike (KDE portal + KWin EIS); measure tree latency/size | — | Spike report: feasible in CGO=0 Go or helper needed; numbers |
| **1. Observe** | `ui_tree` both OSes + observation pruning + dashboard tree viewer; Playwright aria-snapshot observation | Phase 0 | Tree snapshots from real apps in VM (Linux) / compile+unit (Windows) |
| **2. Input (Linux first)** | `ui_click/type/key/scroll/drag`, clipboard; X11 XTEST + KDE Wayland libei; focus verification; scope gating + confirm UX | Phase 1 | VM X11 tests; KDE path code-complete, hardware NOT TESTED until laptop |
| **3. Execution loop** | Planner steps schema, persisted state machine, verify/recover, SSE progress, cancel; wire 12 agents (planner/security/main-verify roles) | Phase 1 (can parallel Phase 2) | Simulated-device end-to-end tasks with injected failures; recovery rate measured |
| **4. Terminal** | PTY sessions, risk tiers T0–T3, confirmation cards, output streaming/caps, dev-server sessions | Phase 3 policy gate | Tier classifier test corpus (Bash + PowerShell cases), VM shell tasks |
| **5. Files write + coding** | `file_*` write family with backups/undo, archives, batch; coding agent edit/test/build in workspace jail | Phase 4 | Edit→test→rollback cycle in VM |
| **6. Windows input** | UIA invoke + SendInput + clipboard; IL detection + honest refusal; DPI discipline | Phase 0 spike | Compile/vet + unit; **hardware pass pending Windows machine** |
| **7. Vision grounding** | OCR boxes + confidence click, screen diff, cloud-vision coordinate escalation with indicator | Phase 2 | Grounding accuracy on screenshot corpus (EN + Hindi UI) |
| **8. Hardware pass** | Arch laptop (KDE Wayland) real test; Windows 10/11; Ubuntu/Debian/Fedora; 4/8/16 GB; battery | User laptop access + Windows machine | Test matrix §7 filled with measured PASS/FAIL |

Priority rationale: observation before input (can't act safely blind),
Linux/KDE before Windows (user's actual laptop is Arch KDE; Windows has no
test machine yet), loop before terminal (policy gate must exist before the
most dangerous capability), terminal before coding-write (same gate).

## 7. Test matrix + metrics

Labels: **SIM** = simulated/mocked · **VM** = this VM · **PHYS** = physical
hardware. No row may be reported above its label.

| Target | Observe | Input | Terminal | Status today |
|---|---|---|---|---|
| Arch KDE Wayland (user laptop) | PHYS | PHYS | PHYS | **BLOCKED** — access not granted |
| Ubuntu GNOME Wayland | VM/PHYS | portal consent | VM | NOT TESTED |
| Debian (GNOME/XFCE) | VM | X11/portal | VM | NOT TESTED |
| Fedora KDE/GNOME | VM | libei/portal | VM | NOT TESTED |
| X11 session (any distro) | VM | XTEST | VM | NOT TESTED (VM has no desktop) |
| Windows 10 | compile | compile | compile | **NOT TESTED** — no machine |
| Windows 11 | compile | compile | compile | **NOT TESTED** — no machine |
| 4 GB / 8 GB / 16 GB tiers | — | — | — | NOT TESTED (VM is not low-end) |

Metrics to measure per phase: idle/active RAM + CPU vs budgets, action
latency (observe/act/verify separately), screenshot latency, tree snapshot
size/latency, OCR grounding accuracy, task completion rate on a fixed task
suite, recovery rate after injected failure, confirmation-card rate
(approval fatigue), injection-test pass rate on a red-team corpus.

## 8. Approval gates — decisions needed from user

1. **Overall go/no-go** on this architecture + phase order (Linux/KDE first).
2. **Terminal power level:** T3 fully denied (user runs destructive commands
   himself) vs one-time typed confirmation. Recommendation: deny.
3. **uinput fallback:** allow opt-in ydotool-style setup (sudo/udev) for
   compositors where portal/libei fails, or portal-only? Recommendation:
   portal/libei only first; uinput as later explicit opt-in.
4. **Cloud vision grounding:** allow screenshot→Gemini coordinate escalation
   with indicator, or local-OCR-only? Recommendation: allow, ask-first.
5. **Browser profile:** backend isolated Chromium (current) vs attach to
   user's logged-in browser later. Recommendation: isolated now, decide
   later separately.
6. **Windows signing:** pay for code-signing cert (SmartScreen + future
   UIAccess) or stay unsigned/personal-use? Recommendation: unsigned for
   now, revisit if Windows becomes primary.
7. **Default scopes:** input/terminal default OFF with per-task enable —
   confirm this friction level is acceptable.
8. **Laptop access timing** for Phase 8 hardware pass (existing gate,
   unchanged — nothing here accesses the laptop).

## 9. Sources (researched 2026-12-24)

- Microsoft Learn — Enable UI Access to automate elevated applications:
  https://learn.microsoft.com/en-us/power-automate/desktop-flows/how-to/enable-ui-access
- Microsoft — UI Automation security overview (UIPI, uiAccess, signing):
  https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/desktop-src/WinAuto/uiauto-securityoverview.md
- AT-SPI2 / Linux a11y + KDE Wayland primitives research:
  https://github.com/atassis/kde-mcp/blob/HEAD/docs/research/wayland-kde-primitives.md
- Linux input landscape (XTEST, libei, portal, clipboard by compositor):
  https://github.com/mikeallisonjs/cadent/blob/HEAD/docs/research/linux-input.md
- ydotool (uinput daemon, root requirement, layout limits):
  https://github.com/ReimuNotMoe/ydotool
- Playwright Locator / ariaSnapshot:
  https://playwright.dev/docs/api/class-locator ·
  https://playwright.dev/dotnet/docs/aria-snapshots
- Tesseract quality guidance (DPI, binarisation, PSM):
  https://tesseract-ocr.github.io/tessdoc/ImproveQuality.html
- Prompt-injection defenses (OWASP LLM01 line, trifecta, gates):
  https://futurecraft.pro/blog/prompt-injection-defense/ ·
  https://crawlfolio.com/prompt-injection-browser-agents/

Internal: `UNIVERSAL_COMPATIBILITY_REPORT.md` (budgets, companion design),
`TEST_REPORT.md` G1–G9 (Go companion VM evidence), `ARCHITECTURE.md`
(permissions, registries), `companion-go/README.md` (17 actions).


## Implementation status (2026-12-24, companion 0.2.0)

Phases 1-5+7 implemented and VM-tested; Phase 6 Windows code-only.
Verdicts vs ACCEPTANCE_CRITERIA: P1 PARTIAL (GTK only), P2 PARTIAL
(X11 bar met, Wayland NOT TESTED), P3 PARTIAL (SIM/VM loop), P4 PASS
VM Bash, P5 PASS VM, P6 PARTIAL code-only, P7 PARTIAL (Chromium
screenshots, OCR worst-case latency flagged), P8 BLOCKED on laptop
permission. Detail: TEST_REPORT.md Computer Use section.
