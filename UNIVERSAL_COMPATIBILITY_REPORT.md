# ITACHI — Universal Compatibility & Resource Optimization Report

Date: 2026-12-24 · Status: **architecture APPROVED by user 2026-12-24;
website design approved same day; Go companion implemented** in
`companion-go/` (see §12). Nothing pushed or deployed. Windows/low-end
compatibility remains **NOT TESTED** until the hardware pass.

Requirement (user, 2026-12-24): ITACHI must run on ordinary/low-end laptops,
Windows + Linux, maximum AI capability with minimum local resources.
Targets below are **engineering budgets, not measured results**, except where
a row says MEASURED with method. Every test row is PASS / FAIL / PARTIAL /
BLOCKED / NOT TESTED — nothing is dressed up.

---

## 1. Where ITACHI stands today (grounding)

- Backend: FastAPI/Python (`app/`), SQLite, Fernet-encrypted keys, 12 agents,
  provider registry (Groq/Gemini primary, others optional), Fish Audio = the
  one voice API, Playwright browser agent on demand. Dashboard = static PWA
  (`static/`), no build step, no Electron.
- Companion: `companion/venom_companion.py` — Python **stdlib only**, 372
  lines, 16 allowlisted actions, polls backend every 3 s with a device
  pairing token, destructive-pattern refusal, no arbitrary shell, home-dir
  file jail, KDE Wayland detection (spectacle/kdotool) vs X11 (wmctrl/grim).
- Already cloud-first in spirit: reasoning/TTS are API calls; no local LLM is
  required (Ollama/LM Studio presets exist but optional). Nothing heavy runs
  in background except a 30 s automation check and companion polling.
- Gaps vs this requirement: companion is Arch/Linux-only and terminal-run
  (no tray, no installer, no autostart, token passed on command line);
  polling loop instead of push/long-poll; no Windows adapter; no
  low-resource/battery modes; no resource dashboard; backend assumed local.

### Measured today (VM, 4 vCPU / 8 GB — NOT the user's laptop, NOT low-end)

Method: fresh processes, `/proc/<pid>/status` VmRSS, utime+stime over 10 s
idle windows, 2026-12-24.

| Component | Startup | Idle RSS | Idle CPU (10 s) | Status |
|---|---|---|---|---|
| FastAPI backend (`app.main`, temp data dir) | 1.90 s to `/api/health` (earlier run: 1.26 s) | **61 MB** (62,784 kB) | 0.20 % | MEASURED (VM) |
| Python companion (poll 3 s, auth-failing server = worst-case error loop) | `--detect` run 0.10 s | **23 MB** (23,540 kB) | 0.00 % | MEASURED (VM) |
| Backend + companion combined idle | — | **≈85 MB** | ≈0.2 % | MEASURED (VM) |

So the current stack already fits the 100–150 MB idle budget **in this VM**.
That proves nothing about a 4 GB Windows laptop — see test matrix (§9).

---

## 2. Recommended architecture

```
┌──────────────────────────── Cloud (default) ───────────────────────────┐
│  ITACHI backend (FastAPI, unchanged)                                    │
│  Groq + Gemini reasoning/research/planning · Fish Audio voice          │
│  multi-agent orchestration · memory · automation · audit               │
└───────────────▲──────────────────────────────────▲─────────────────────┘
        HTTPS + device token (outbound only)   HTTPS (browser/PWA)
┌───────────────┴───────────────┐   ┌──────────────┴─────────────────────┐
│ Local companion (NEW, Go)     │   │ Dashboard = existing PWA in the    │
│ tray icon only, NO window,    │   │ user's browser. No bundled         │
│ NO webview, NO local API port │   │ Chromium/webview shell by default. │
│ OS adapters (Win/Linux)       │   └────────────────────────────────────┘
│ allowlist + confirm + audit   │
└───────────────────────────────┘
   Optional: backend also runnable locally (today's mode) for
   offline/hybrid; local LLM (Ollama) optional, never required.
```

Decisions and why:

1. **Cloud-first intelligence stays.** Groq/Gemini primary, Fish voice,
   orchestration server-side. The laptop never needs a GPU or a downloaded
   model. Local LLM = optional preset only, off by default, never
   auto-downloaded.
2. **Companion = small native tray binary, window-less.** The single biggest
   RAM decision: a webview shell (Tauri/Wails/Electron) costs more idle RAM
   than everything else combined (see §3). ITACHI already has a dashboard —
   the PWA in the user's existing browser. The companion only needs a tray
   icon + menu (Open dashboard / Pause / Emergency stop / Quit), so it
   should not carry a renderer at all.
3. **Companion language: Go** (reasoning in §3). Single static binary,
   trivial cross-compilation, mature D-Bus + keyring libraries, no runtime
   install for the user, ~10–15 MB binary, idle RSS target ≤30 MB.
4. **Outbound-only communication.** Companion dials out to the backend over
   HTTPS with its pairing token; it opens **no listening port**. Replace
   3 s polling with long-poll (server holds request ≤60 s) or SSE/WebSocket
   with reconnect backoff — near-zero idle CPU/network, instant task pickup.
   Local-backend mode keeps working over `127.0.0.1` (loopback only).
5. **Adaptive execution modes** (config + auto-detect, §6): Cloud / Local /
   Hybrid / Offline-basic. Low-RAM or battery ⇒ sequential agents, capped
   concurrency, vision throttled, workers shut down when idle.
6. **OS adapters behind one interface** (§5). Unsupported operation ⇒ clear
   explanation in UI/result, never fake success (already the house rule).

What does **not** change: branding, dashboard design, agents, provider/voice
registries, permission categories, audit log, no-arbitrary-shell rule.

---

## 3. Technology choices: Go vs Rust (and why not a webview shell)

| Option | Binary size (typical) | Idle RAM | Tray | Cross-compile | Verdict |
|---|---|---|---|---|---|
| **Go + fyne.io/systray** | ~10–15 MB single binary | target ≤30 MB (to verify) | Win/mac/Linux via D-Bus SNI on Linux; **requires cgo** on macOS/Linux | Easy for pure-Go parts; cgo complicates Linux/mac builds | **Recommended core** |
| Go + gogpu/systray | similar | similar | Pure Go, zero cgo, Win `Shell_NotifyIconW`, Linux SNI | Easiest | Promising but young (v0.1.0, 2026) — evaluate, don't bet yet |
| Rust + tray-icon (Tauri team) | ~2–6 MB | target ≤20 MB | Win/mac/Linux; Linux default GTK3+AppIndicator, or `ksni` D-Bus backend without GTK | Harder (per-target toolchains, glibc floor) | Strong alternative |
| Tauri 2 shell (Rust + system webview) | installer ~3–10 MB | empty app ≈95 MB Linux, **≈313 MB Windows** (WebView2 processes) in public CI benchmark | built-in | CI matrix per OS | **Not now** — breaks RAM budget on Windows; revisit only if a native window is ever required |
| Wails (Go + system webview) | ~9–15 MB | empty app ≈100 MB macOS, ≈323 MB Windows, ≈360 MB Linux in same benchmark | via systray libs | cgo/webview deps per OS | **Not now** — same webview RAM problem |
| Electron | 80–200 MB+ installer | 150–400 MB typical | built-in | easy | Rejected — opposite of this requirement |
| Keep Python companion + PyInstaller | 15–40 MB, slower start | 23 MB measured (interpreter) | no native tray without extra deps | per-OS builds, AV false-positives common | Fallback only; fine for Arch today, weak for Windows distribution |

Sources: Tauri/Wails/Electron size+memory figures are from the public
Elanis web-to-desktop empty-app CI benchmark as reported 2026 (empty window =
runtime floor, not a product forecast; Windows webview numbers include
WebView2 child processes). fyne.io/systray: cross-platform, D-Bus
StatusNotifier on Linux, cgo required. tray-icon: Windows/macOS/Linux,
AppIndicator (GTK3) default or KSNI backend. Links in §11.

**Why Go over Rust for this companion:** the companion is mostly I/O glue
(HTTP long-poll, D-Bus, registry, subprocess adapters, JSON) — Go's stdlib +
`godbus/dbus` + `zalando/go-keyring` cover it with far less code and faster
iteration, and one `GOOS=windows go build` produces the Windows binary from
any machine. Rust wins on binary size and idle RAM (~10 MB), which matters
less than shipping correctness here; if Go idle RSS misses budget on real
hardware, Rust+tray-icon(ksni) is the documented fallback. Either way the
**protocol** (pairing, long-poll, task/result JSON, allowlist) stays identical
to today's Python companion, so the backend doesn't change.

**Fyne/Wails full-UI toolkits: not needed.** No companion window = no UI
toolkit. Tray menu only.

---

## 4. Resource budgets (targets to verify on real hardware)

| Metric | Budget | Notes |
|---|---|---|
| Companion idle RAM | ≤30 MB (hard cap 50 MB) | tray + long-poll only |
| Companion idle CPU | <1 % (goal ~0 %) | no polling loops; long-poll/SSE; no timers <60 s |
| Backend idle RAM (if run locally) | ≤80 MB | measured 61 MB in VM |
| **Total local idle (companion + local backend)** | **≤110 MB, must stay <150 MB** | cloud mode: companion only, ≤30 MB |
| Dashboard | user's browser tab | no extra process shipped by us |
| Startup (companion to tray) | <1 s | backend local: <3 s to health |
| Screenshot/vision | on explicit request only | never continuous capture |
| Browser agent (Playwright Chromium) | on request only, process exits after task | peak RAM measured per task; never resident |
| Concurrent agents | configurable, default by RAM tier (§6) | sequential on low-end/battery |
| Disk | companion ≤20 MB installed; no model downloads by default | |
| Network idle | 1 held long-poll connection, KB/hour | backoff on failure, no retry storms |

Enforcement ideas (implementation phase): companion self-reports RSS/CPU in
heartbeat; dashboard resource panel shows live RAM/CPU (backend + companion),
mode, battery; worker pool with idle shutdown (browser agent, OCR, STT);
memory ceiling per worker with graceful refusal message.

---

## 5. OS compatibility matrix (adapters)

One adapter interface; per-OS implementation; capability detection at
pairing/startup (`environment` action already exists — extend it). Anything
unsupported returns a named reason + install hint, as today.

| Capability | Windows 10/11 | Arch (KDE Wayland) | Ubuntu/Debian (GNOME) | Fedora (GNOME) |
|---|---|---|---|---|
| Open/close apps | Win32 `ShellExecute`/process APIs, allowlist | `.desktop` exec / direct binary, allowlist (today) | same | same |
| Files (jailed home) | Win32 paths, `%USERPROFILE%` jail | today | same | same |
| Screenshot | Win32 GDI/DXGI capture, no prompt | spectacle (today) or portal | xdg-desktop-portal Screenshot (user consent dialog) | portal |
| Window list/focus | Win32 `EnumWindows`/`SetForegroundWindow` | kdotool (today) | X11: wmctrl; Wayland GNOME: **limited** — no general window control API; portal/extension only, report unsupported honestly | same as Ubuntu |
| Volume | Core Audio (WASAPI) endpoint volume | wpctl/PipeWire (today), pactl fallback | PipeWire/Pulse pactl/wpctl | PipeWire wpctl |
| Brightness | WMI `WmiMonitorBrightnessMethods` (laptop panels; external monitors often unsupported) | brightnessctl (today) | brightnessctl / logind | brightnessctl / logind |
| Keyboard/mouse | `SendInput` (confirm-gated) | Wayland: portal RemoteDesktop / ydotool (uinput, permission); X11: xdotool | portal RemoteDesktop consent | portal |
| Wi-Fi/Bluetooth | WinRT/WLAN APIs, Bluetooth APIs | nmcli/bluetoothctl (today) | nmcli/bluetoothctl | nmcli/bluetoothctl |
| Media control | SMTC (System Media Transport Controls) | playerctl/MPRIS (today) | playerctl/MPRIS | playerctl |
| Notifications | Windows toast (AppUserModelID) | D-Bus `org.freedesktop.Notifications` | same | same |
| System stats | Win32/PDH counters, battery API | /proc, /sys (today) | /proc, /sys, UPower | same |
| Tray icon | `Shell_NotifyIcon` | StatusNotifierItem D-Bus (KDE native) | SNI — GNOME needs AppIndicator extension; **detect + warn if tray host absent** | same |
| Autostart (opt-in only) | HKCU `...\CurrentVersion\Run` or Startup folder shortcut | XDG autostart `.desktop` or systemd `--user` unit | XDG autostart | XDG autostart |
| Credential storage | Windows Credential Manager (DPAPI-backed) | Secret Service (KWallet/GNOME Keyring) via D-Bus | Secret Service (GNOME Keyring) | Secret Service |
| Browser automation | Playwright Chromium on demand | same | same | same |

Key platform truths baked into the plan:

- **Wayland ≠ X11.** Wayland clients cannot read the screen or other windows;
  capture/input go through xdg-desktop-portal with a user consent dialog and
  a compositor-matched backend (kde/gnome/wlr). GNOME Wayland window control
  is genuinely limited — ITACHI must say so, not pretend.
- **Windows brightness/input** work differently (WMI/SendInput) and external
  monitors often refuse brightness control — report, don't fake.
- **GNOME tray** may be invisible without an extension; companion must detect
  a missing StatusNotifier host and tell the user (dashboard still works).
- **glibc floor:** Linux binaries built on the oldest supported base
  (e.g. Ubuntu 22.04/Debian 12 class) or static Go binary avoids most of it —
  another Go advantage (pure-Go static, no glibc dependency for core).

### Installation (research summary)

| Platform | Recommended | Notes |
|---|---|---|
| Windows | NSIS `setup.exe`, per-user install (no admin) | MSI/WiX only if enterprise deployment ever needed; code-signing cert is a real cost/trust decision — unsigned = SmartScreen warnings, must be disclosed |
| Arch | AUR PKGBUILD + tarball binary | user's own distro first |
| Ubuntu/Debian | `.deb` (depends: none for static Go; recommends portal/keyring pkgs) | |
| Fedora | `.rpm` | |
| Any Linux | AppImage as universal fallback | needs FUSE on some systems; larger; secondary |
| Updates | signed update check in companion (opt-in), or package manager | never silent auto-update of a PC-control tool without consent |
| Uninstall | removes binary, autostart entry, keyring token; offers data wipe | pairing token revoked server-side too |

No Docker/Kubernetes/heavy runtime anywhere. Normal users need no terminal:
installer → tray icon → "Pair" opens dashboard → enter one-time code.

---

## 6. Adaptive execution + resource management (design)

Modes (auto-selected, user-overridable in Settings):

| Mode | When | Behaviour |
|---|---|---|
| Cloud | default, internet OK | reasoning/research/voice remote; companion only executes PC actions |
| Hybrid | local backend running + cloud keys | local tools/memory, cloud models (today's laptop mode) |
| Local | user chose local model (Ollama) | small model only, explicit download, RAM check first |
| Offline-basic | no internet | local commands only: system stats, files, media, volume, memory search, queued automation; AI chat shows honest offline state, never fake replies |

Resource tiers from detected RAM/battery (design values, tune after benchmarks):

| Tier | Trigger | Max concurrent agents | Vision | Background |
|---|---|---|---|---|
| Full | ≥8 GB, plugged in | 4 (configurable) | normal | automation on |
| Balanced | 4–8 GB or battery | 2 | throttled, smaller images | automation on, workers idle-exit |
| Low-resource | <4 GB free, battery <20 %, or user toggle | 1 (sequential) | explicit-only, downscaled | non-essential services off, browser agent confirm-first |

Plus: battery-aware execution (UPower on Linux, Win32 battery API on
Windows), live resource dashboard (companion+backend RAM/CPU, mode, tier),
configurable `max_concurrent_agents`, per-task cancellation + existing
emergency stop, automatic worker shutdown after idle timeout.

---

## 7. Security

Carried over unchanged: allowlisted actions only, no arbitrary shell,
permission categories (safe auto / high-impact confirm / destructive deny),
audit log, emergency stop, home-dir jail, destructive-pattern refusal in
both backend and companion.

New/strengthened for universal companion:

- **Outbound-only**: companion listens on no port; local control API is never
  exposed (cloud mode) or loopback-only with token (local mode).
- **Pairing**: one-time code from dashboard → long-lived device token stored
  in OS credential store (Windows Credential Manager / Secret Service via
  go-keyring), **never** on the command line (today's `--token` flag leaks
  into process lists — fix in companion rewrite), never in plaintext config.
  Server stores token hash only (already true). Revoke = dashboard button +
  local wipe.
- **Transport**: HTTPS/TLS to cloud backend; certificate validation on;
  token rotation on re-pair; per-device scopes (e.g. files on/off,
  input-control on/off) separate for Windows/Linux profiles.
- **Least privilege**: per-user install, no admin/root, no system service;
  autostart only after explicit opt-in toggle; input injection
  (keyboard/mouse) is its own permission, off by default.
- **Supply chain**: signed releases + published checksums; unsigned Windows
  build ⇒ SmartScreen warning disclosed honestly until a cert decision.
- **Privacy**: screenshot/vision only on explicit trigger (already rule);
  portal consent dialogs on Wayland are a feature, not a bug to bypass.

### Security risks (named)

| Risk | Severity | Mitigation |
|---|---|---|
| Stolen device token = PC control | High | OS keyring storage, hash-only server side, revoke, per-device scopes, confirm-gates |
| Cloud backend compromise reaches all companions | High | allowlist+confirm enforced **in companion**, destructive deny local, emergency stop local tray |
| Malicious task via prompt injection in research/chat | Medium | tool intents never auto-run high-impact actions; audit + confirm |
| Unsigned installer / AV false positive | Medium | signing decision, checksums, per-user NSIS, no packers |
| Keyring absent on minimal Linux (no Secret Service) | Medium | detect, fall back to encrypted file with user passphrase, warn clearly |
| Tray-less GNOME hides running companion | Low | detect SNI host, notify, dashboard status always visible |
| Token in process list (current Python CLI) | Medium | fixed by keyring storage in rewrite; until then laptop-only use |

---

## 8. Minimum hardware (proposed, to verify)

| | Minimum (cloud mode) | Recommended | Local-backend mode |
|---|---|---|---|
| RAM | 4 GB total system | 8 GB | 8 GB (16 GB comfortable — user's laptop) |
| CPU | dual-core x86-64, ~2015+ | quad-core | quad-core |
| Disk | 200 MB free (companion+cache) | 1 GB | 2 GB (+Chromium for browser agent ~500 MB, on demand) |
| OS | Windows 10 22H2 / Ubuntu 22.04 / Debian 12 / Fedora 39+ / Arch current | Windows 11 / current LTS | same |
| Network | broadband for cloud AI/voice | — | optional (offline-basic without) |
| GPU | **none** | none | none (local LLM optional, CPU small models only) |

4 GB claim is a **target**: companion ≤30 MB + browser tab is the only local
cost in cloud mode, but it is NOT TESTED on 4 GB hardware yet (§9).

---

## 9. Test matrix — honest status

Benchmarks to record per cell: idle/peak RAM, idle CPU %, startup time,
battery drain/hour idle, task latency (open app, screenshot, chat round-trip).

| # | Environment | Status | Evidence / blocker |
|---|---|---|---|
| 1 | VM (4 vCPU/8 GB) backend+Python companion idle | **PASS** (budget) | Measured 2026-12-24: 61 MB + 23 MB, CPU ≈0.2 % (§1) |
| 2 | Arch Linux, KDE Wayland, i7/16 GB (user laptop) | **BLOCKED** | Laptop access not granted; companion never run there |
| 3 | Windows 10, 4 GB | **NOT TESTED** | No Windows machine/VM available |
| 4 | Windows 11, 8 GB | **NOT TESTED** | No Windows machine/VM available |
| 5 | Windows 11, 16 GB | **NOT TESTED** | No Windows machine/VM available |
| 6 | Ubuntu LTS, 4 GB | **NOT TESTED** | No test machine; VM is not Ubuntu desktop |
| 7 | Debian 12, 8 GB | **NOT TESTED** | No test machine |
| 8 | Fedora, 8 GB | **NOT TESTED** | No test machine |
| 9 | Arch, 4 GB (low-end) | **NOT TESTED** | No low-end hardware |
| 10 | Battery impact (any laptop) | **NOT TESTED** | Needs physical laptop |
| 11 | Go companion idle RAM/CPU (VM) | **PASS** (budget) | Built 2026-12-24: idle RSS 9.3 MB, CPU 0.0 %/10 s long-poll, total with backend ≈71 MB (§12) |
| 12 | Installers (NSIS/deb/rpm/AUR/AppImage) | **PARTIAL** | .deb built in VM; NSIS/PKGBUILD/rpm/AppImage scripts ready, NOT TESTED on target OS (§12) |
| 13 | Cloud chat/voice latency from low-end laptop | **PARTIAL** | APIs live-verified from VM (Groq/Gemini/Fish); laptop network path untested |

Nothing above is FAIL — the design fits budgets on paper and in VM — but
**universal compatibility is unproven until rows 2–12 run on real hardware.**

---

## 10. Implementation priorities (after user approval only)

1. **P0 — Protocol freeze + Go companion skeleton**: pairing via keyring,
   long-poll, tray menu, existing 16 actions on Linux first (parity with
   Python), capability detection. Measure idle RAM/CPU vs budget.
2. **P0 — Windows adapter**: apps/files/volume/screenshot/stats/notifications/
   autostart/Credential Manager; NSIS per-user installer.
3. **P1 — Resource manager**: tiers, low-resource + battery modes,
   max-concurrent-agents config, worker idle-shutdown, resource dashboard.
4. **P1 — Packaging**: .deb/.rpm/AUR/AppImage, update check, uninstaller,
   checksums; signing decision for Windows.
5. **P2 — Input control** (keyboard/mouse) behind its own permission +
   portal consent on Wayland; window management where OS allows.
6. **P2 — Hardware test pass**: fill §9 matrix on real 4/8/16 GB machines
   (borrowed/VM-with-caps labelled as such), publish numbers, tune tiers.
7. **Later, only if needed**: Tauri shell for a native window (accepting
   webview RAM), macOS adapter, local-LLM polish.

Missing capabilities today (explicit): Windows support, tray, installers,
autostart, keyring token storage, long-poll, resource modes/dashboard,
input control, update mechanism, any low-end/Windows benchmark.

---

## 11. Sources (researched 2026-12-24)

- Tauri vs Electron vs Wails size/memory (Elanis empty-app CI benchmark,
  reported): https://www.pkgpulse.com/guides/electron-vs-tauri-2026 ·
  https://levelupgo.dev/blog/stop-using-electron-use-wails ·
  https://shipdeskapps.com/guides/wails-vs-tauri/
- fyne.io/systray (cgo, D-Bus SNI on Linux): http://github.com:443/fyne-io/systray
- gogpu/systray (pure Go, young): https://github.com/gogpu/systray
- Rust tray-icon (AppIndicator/KSNI backends): https://docs.rs/crate/tray-icon/0.28.0
- Tauri bundling (NSIS/MSI, deb/rpm/AppImage):
  https://tutorialscenter.com/tauri/bundling-and-installers ·
  https://federicocalo.dev/en/blog/cross-platform-deploy-tauri
- Wayland portals/screenshot consent:
  https://linuxdork.com/blog/wayland-screenshots-screen-recording/ ·
  https://linuxdork.com/blog/xdg-desktop-portal-explained/
- Credential storage (go-keyring: Credential Manager / Secret Service):
  https://docsearch.algolia.com/mcp/docs/repo/zalando/go-keyring ·
  https://deepwiki.com/zalando/go-keyring/9.2-platform-specific-details
- Autostart mechanisms (HKCU Run / XDG autostart / systemd --user):
  https://deepwiki.com/arismarioneves/hyphp/4.4-autostart-desktop-and-system-info

Benchmark figures from third-party empty-app tests are labelled as such in
§3; ITACHI's own numbers are only the VM measurements in §1.


## 12. Implementation status (2026-12-24, after approval)

User approved this architecture and the website design on 2026-12-24;
implementation proceeded in the agreed priority order. Detail +
evidence: `TEST_REPORT.md` rows G1–G9, `companion-go/README.md`.

1. **Go companion — PASS (VM).** `companion-go/`: tray app
   (gogpu/systray pure-Go zero-CGO; headless fallback), 17 allowlisted
   actions (16 Python parity + notify), Linux adapters with
   Arch/Ubuntu/Debian/Fedora + KDE Wayland/X11 detection, honest
   unsupported errors. Idle RSS **9.3 MB**, idle CPU **0.0 %** (10 s,
   VM), binary 9.19 MB linux/amd64.
2. **Windows support — PARTIAL / NOT TESTED.** Build-tagged adapter
   cross-compiles (7.62 MB PE32+) and vets clean; **not run on Windows**.
   No Windows compatibility claim.
3. **Secure outbound-only comms — PASS (VM).** No listening port;
   backend long-poll `?wait=N` added (default behaviour unchanged);
   token in OS keyring (go-keyring) with labelled 0600 fallback (VM used
   fallback — no Secret Service); HTTPS enforced non-loopback; token
   never on argv/logged.
4. **Resource manager — PASS (VM).** Max-concurrent semaphore,
   low-resource/battery-saver sequential modes, battery<20 % auto-cap,
   per-task workers exit when done, live self-report in
   `system_stats.companion_resources`, tray pause/emergency-stop.
5. **Installers — PARTIAL.** `.deb` built (3.21 MB); NSIS per-user
   script, Arch PKGBUILD, rpm/AppImage scripts ready — NOT TESTED on
   target OSes (tools/hardware absent). Unsigned Windows build =
   SmartScreen warning, disclosed.
6. **Hardware benchmarking — NOT TESTED.** VM only (above). 4/8/16 GB,
   Windows 10/11, Arch laptop, Ubuntu/Debian/Fedora desktops, battery:
   all still NOT TESTED/BLOCKED per §9. Next gate: user's Arch laptop
   access, then Windows machine.
