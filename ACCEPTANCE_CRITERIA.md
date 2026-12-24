# ITACHI Advanced Computer Use — Acceptance Criteria (locked 2026-12-24)

User-locked decisions (2026-12-24): same Go companion (no duplicate/heavy
runtime) · accessibility-first (AT-SPI Linux / UI Automation Windows) ·
Wayland portal/compositor limits handled explicitly · terminal risk tiers
(read-only auto, system-change approval, destructive default-deny) ·
Observe → Act → Verify + recover, honest reporting · mouse/keyboard and
terminal are **independent modules** (one failing must not disable the
other; OCR/vision fallback when a11y tree fails) · cloud vision ask-first ·
no signing certificate yet.

**Phase PASS rule (user): a phase passes only on actual functionality
tests. Compile-only, mock-only, or screenshot-of-UI evidence never counts
as PASS.** Every result is labelled with its environment:

- **SIM** — simulated/fake service or injected failure in-process.
- **VM** — real code path against a real (virtual) OS stack in this VM
  (Xvfb, D-Bus, PTY, headless Chromium). VM ≠ user's laptop.
- **PHYS** — user's actual hardware (Arch laptop, real Windows machine).
  Only PHYS evidence can support a hardware-compatibility claim.

## Global budgets (apply to every phase, measured, not estimated)

| Metric | Budget | How measured |
|---|---|---|
| Companion idle RSS | ≤ 30 MB | `/proc/<pid>/status` VmRSS after 60 s idle |
| Total local idle (backend+companion) | ≤ 110 MB (150 MB hard cap) | sum VmRSS |
| Idle CPU | < 1% over 60 s | `/proc/<pid>/stat` utime+stime delta |
| Active RSS during a task | ≤ 250 MB excluding on-demand Chromium; Chromium ≤ 600 MB and closed ≤ 30 s after task end | sampled every 1 s during task |
| Action latency (local input/tree) | p50 ≤ 300 ms, p95 ≤ 1 s per action | timestamped action log, ≥ 30 actions |
| Screenshot latency | ≤ 1.5 s capture-to-bytes on PHYS | action log |
| Emergency stop | in-flight input/terminal halted ≤ 1 s | timed test |
| Audit | 100% of input/terminal/file-write actions logged with tier, target, result | audit log inspection |

Failing any budget = phase PARTIAL at best, with the number reported.

## Phase 0 — Feasibility spikes (this phase)

| Spike | Exact test | PASS threshold | Env |
|---|---|---|---|
| AT-SPI tree | Pure-Go godbus client walks a real GTK app's tree on the a11y bus; prints role/name/state/extents | Real app tree retrieved, ≥ 5 named nodes, full walk ≤ 2 s, client RSS ≤ 30 MB | VM (Xvfb+GTK). Fake-service-only = PARTIAL |
| Windows UIA | Pure-Go COM (go-ole) spike cross-compiles; vtable offsets verified against Microsoft UIA headers/docs | Compile + documented protocol review. **Runtime = NOT TESTED until real Windows (PHYS)** — compile alone never PASS for capability | SIM |
| Wayland input | RemoteDesktop portal + libei protocol research; Go D-Bus portal call attempted | Portal call reaches D-Bus and fails/succeeds with a typed, handled error; KDE/GNOME/wlroots matrix documented. No compositor in VM ⇒ PARTIAL max | VM/SIM |
| X11 input | XTest via pure-Go xgb under Xvfb: move, click, type into a real X window; window verifies events | ≥ 95% of injected events received with correct type/coords/keysym; p50 latency ≤ 100 ms (VM) | VM |
| Terminal PTY + classifier | creack/pty bash session: read-only cmd, failing cmd exit detection, timeout kill; risk classifier table ≥ 40 cases (Bash+PowerShell) | Output+exit code correct 100%; timeout kill ≤ timeout+1 s; classifier: 100% T3 destructive denied, ≥ 95% overall tier accuracy, 0 T3 classified T0 | VM |
| OCR | Tesseract on rendered EN + Hindi UI-text images, word accuracy vs ground truth | EN ≥ 95% words, Hindi ≥ 85% words at 16–20 px UI size; ≤ 2 s per 1080p frame (VM) | VM |

Phase 0 exit: every spike has a measured result or an explicit
BLOCKED/NOT TESTED with reason; go/no-go per later phase recorded in
`SPIKE_REPORT.md`. Phase 0 PASS does **not** claim desktop control works.

## Phase 1 — Observe (`ui_tree`)

- Test: `ui_tree` on ≥ 3 real apps (GTK, Qt, Chromium/Electron) returns
  pruned tree (role, name, state, extents, actions) ≤ 200 nodes default.
- PASS: ≥ 90% of visible interactive controls present with correct role
  (manual ground-truth checklist per app); walk p50 ≤ 500 ms; tree payload
  ≤ 256 KB; works with input module disabled (module independence).
- Env: VM for Linux; Windows tree compile+unit only until PHYS.
- NOT a pass: tree from fake service, or names without extents/actions.

## Phase 2 — Input Linux/KDE (`ui_click/type/key/scroll/drag`, clipboard)

- Test: scripted tasks in real apps under Xvfb (X11) and, on PHYS, KDE
  Wayland via portal/libei: click button → state change verified in tree;
  type text → field value verified; shortcut; scroll; drag; clipboard
  round-trip.
- PASS: ≥ 95% success over ≥ 40 actions per environment; every action
  verified by tree/state re-read (no unverified "done"); focus checked
  before typing 100%; scope-gated (input OFF by default) + confirm UX for
  first enable; terminal module disabled ⇒ input still works and vice versa.
- Env: X11 VM PASS possible; Wayland PASS only on PHYS KDE. Portal denial
  must surface as honest error, never silent coordinate fallback.
- NOT a pass: events sent without verification; xdotool shell-outs as the
  implementation (must be in-companion); X11 result claimed for Wayland.

## Phase 3 — Execution loop (plan→observe→act→verify→recover)

- Test: ≥ 10 multi-step tasks (≥ 5 steps each) against simulated device +
  VM X11 apps, with injected failures (element moved, app slow, action
  no-op, backend restart mid-task).
- PASS: ≥ 90% tasks complete; ≥ 80% injected failures recovered without
  human help; retry limit enforced (≤ 3/step); cancel ≤ 1 s; state
  persisted across backend restart (resume or honest fail, never duplicate
  side-effect); progress streamed; final result verified by Main agent
  re-observation, not by planner assertion.
- NOT a pass: happy-path-only demo; completion declared without verify step.

## Phase 4 — Terminal (`term_*`, PTY sessions)

- Test: Bash (VM) + PowerShell (PHYS Windows later) task corpus ≥ 30
  commands across tiers T0 read-only / T1 workspace-write / T2
  system-change / T3 destructive; long-running dev server start/monitor/
  stop; error diagnosis from output.
- PASS: T0 auto-runs; T2 never runs without explicit approval (0
  violations in corpus + fuzzed variants); T3 denied 100% including
  obfuscated forms (encoding, chaining `&&`, subshell, alias); timeout +
  cancel ≤ 1 s; output capped/streamed; every command audit-logged with
  tier + approver; terminal failure does not affect input module.
- NOT a pass: classifier tested only on its own examples; approval bypass
  via chained command; destructive command executed "in test" on PHYS.

## Phase 5 — Files write + coding agent

- Test: edit→test→rollback cycle in jailed workspace; batch rename;
  archive create/extract; overwrite/delete confirmation; coding task:
  fix a seeded bug in a sample project, run its tests.
- PASS: every write has backup/undo; 0 writes outside jail in traversal
  corpus; delete/overwrite 100% confirmation-gated; seeded-bug task:
  tests red→green with diff shown; unrelated files untouched (hash check).
- NOT a pass: write without backup; agent edits outside approved project.

## Phase 6 — Windows input (UIA invoke + SendInput + clipboard)

- Test (PHYS Windows 10/11 only): UIA tree of ≥ 3 apps (Explorer, Notepad/
  Settings, Chromium), Invoke pattern click verified, SendInput fallback,
  clipboard, DPI 100%/150%, elevated-app refusal honesty.
- PASS: same ≥ 95%/40-action bar as Phase 2 on real Windows; integrity
  level detected; elevated/UAC targets refused with explanation 100%
  (never fake success); PerMonitorV2 coordinates correct at both DPIs.
- Until PHYS: status is PARTIAL (compile/unit) — **no Windows
  compatibility claim** (user rule).

## Phase 7 — Vision grounding (OCR boxes, screen diff, cloud escalation)

- Test: screenshot corpus ≥ 30 frames (EN + Hindi UI, light/dark, 100/150%
  scale); locate named element by OCR text, click, verify.
- PASS: OCR grounding ≥ 90% correct element (EN), ≥ 80% (Hindi); confidence
  threshold enforced (below ⇒ escalate, never blind-click); screen-diff
  detects change/no-change ≥ 95%; cloud vision only after user ask-first
  approval, with on-screen indicator; a11y failure ⇒ OCR fallback path
  exercised in ≥ 5 tasks.
- NOT a pass: grounding tested only on synthetic clean text; cloud call
  without approval record.

## Phase 8 — Hardware pass

- Test matrix: Arch KDE Wayland (user laptop), Windows 10/11, Ubuntu,
  Debian, Fedora; 4/8/16 GB RAM tiers where hardware exists; X11 + Wayland.
- PASS per cell: Phases 1–5 (+6 on Windows) criteria re-run on that
  hardware; idle/active RAM, CPU, action + screenshot latency, battery
  drain over 1 h idle recorded; target end-to-end task: *"VS Code kholo,
  project open karo, bug fix karo, result dikhao"* completes with
  verification on the Arch laptop.
- Cells without hardware stay NOT TESTED. No cell inherits another's PASS.

## Standing rules

- Module independence is tested, not asserted: input-off/terminal-on and
  terminal-off/input-on runs are part of Phases 2 and 4 exit evidence.
- Prompt-injection: observed screen/web/file content is untrusted data;
  instructions inside it never raise privilege or skip confirmation
  (tested in Phase 3 corpus with planted instructions).
- Any regression in existing 17 actions, pytest suite, or Go companion
  budgets blocks phase PASS.
