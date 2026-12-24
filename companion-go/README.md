# ITACHI Companion (Go) — lightweight tray companion

Approved architecture: `../UNIVERSAL_COMPATIBILITY_REPORT.md` (user-approved
2026-12-24, website design approved same day). Cloud-first intelligence
(Groq/Gemini/Fish stay server-side); this binary is only the local hands:
tray icon, outbound-only long-poll, allowlisted PC actions, resource
manager. The Python companion (`../companion/`) stays as fallback.

**Honest status (0.2.0):** computer-use phases 1/2/4/5(file actions)/6
(code-only) built + tested in VM (Linux amd64, Xvfb+GTK acceptance
harness in `acceptance/`). Windows UIA/SendInput cross-compiles and
vets clean but runtime is **NOT TESTED on real Windows** — never PASS
on code alone. KDE Wayland portal code is protocol-ready, runtime
**NOT TESTED** (no compositor in VM) — never PASS until PHYS KDE test.
Arch laptop run pending user access (Phase 8).

## Budgets (approved) vs VM measurement

| Metric | Budget | VM measured |
|---|---|---|
| Companion idle RSS | ≤30 MB (hard cap 50) | see TEST_REPORT.md Go section |
| Companion idle CPU | <1 % | long-poll held connection |
| Binary size | ≤20 MB installed | see `dist/` sizes in TEST_REPORT |
| Listening ports | 0 (outbound only) | by design; no server code |

## Use

```bash
# 1. Pair (token from Dashboard > Devices > Pair device; stored in OS
#    keyring — Windows Credential Manager / Linux Secret Service;
#    0600 file fallback is labelled if no keyring exists)
./itachi-companion --server http://127.0.0.1:8765 --pair

# 2. Run (tray icon; --headless for testing/servers)
./itachi-companion
./itachi-companion --headless --low-resource
./itachi-companion --enable-input --enable-terminal   # computer-use modules (both default OFF)

# Other flags
./itachi-companion --detect          # environment JSON (distro/desktop/tools)
./itachi-companion --autostart enable|disable   # opt-in only
./itachi-companion --unpair          # delete stored token
./itachi-companion --max-concurrent 1 --battery-saver
```

Remote backend must be `https://` (plain http only for loopback).
Token is never a CLI argument and never logged.

## Actions (45 = original 17 + 28 computer-use)

Original 17 preserved: `environment, system_stats, processes, open_app,
close_app, window, volume, brightness, wifi_status, wifi_toggle,
bluetooth_status, bluetooth_toggle, media, screenshot, list_files,
search_files, notify`. `run_command` still does not exist.

Computer-use modules are **independent and default OFF** (config
`enable_input`/`enable_terminal`, flags `--enable-input`/
`--enable-terminal`); disabling one never affects the other or the
companion. `ui_tree` observe works with input OFF. OCR/vision fallback
is the backend's job. Every result carries `ts` + `action` + `target`
+ `tier`/`result` + `audit{}` for the backend action-history log.

- **Observe/input** (input module): `ui_tree {max_nodes?,app?}` →
  `{nodes:[{id,role,name,states,extents,actions,value}],count,walk_ms,
  source:"at-spi"|"uia"}`; `ui_click {name,role?,button?,double?}`
  (AT-SPI DoAction / UIA Invoke first, verified by state/value/label
  re-read, `verified`+`method` in result); `ui_type {name,role?,text,
  clear?}` (focus checked first, value read-back verified);
  `ui_key {keys}` (AT-SPI DeviceEventController → X11 XTest → Wayland
  portal NotifyKeyboardKeysym); `ui_scroll`, `ui_drag` (names or
  explicit `{coordinate:true}`), `mouse_move`, `mouse_click`
  (explicit coordinate fallback), `clipboard_get/set` (xclip/wl-copy
  if present, else native X11 selection / Win32), `window_switch`.
- **Terminal** (terminal module): `term_run {command,cwd?,timeout_s?,
  approved?,approver?}` → `{tier,output,exit_code,timed_out,...}`;
  tiers T0 read-only/T1 workspace auto, T2 system-change needs
  `approved=true` (else `needs_approval` error), T3 destructive always
  denied (classifier hardened: chaining, `$()`/backticks, base64-pipe,
  aliases, env/variable expansion, rm variants, PowerShell
  `-EncodedCommand`); cwd home-jailed, output capped 64 KB.
  `term_start/write/read/stop/list` PTY sessions (PowerShell pipes on
  Windows, NOT TESTED). Sessions are in-memory only: a companion
  crash kills the PTY (SIGHUP), sessions never resurrect or re-execute;
  task dedupe prevents replay side-effects; `term_list` after restart
  honestly reports empty.
- **Files**: `file_write` (backup before overwrite; overwrite needs
  `overwrite+confirmed`, else `needs_confirmation`), `file_edit`
  (backup), `file_mkdir`, `file_move/copy` (confirm+backup on existing
  dst), `file_delete` (confirm required; moves to `~/.itachi-trash`,
  recoverable, never permanent), `file_restore {trash_path|path}`
  (restores to original location; confirm+backup if destination
  exists), `file_archive`/`file_extract` (tar.gz/zip stdlib, zip-slip
  refused), `search_content`, `batch_rename` (confirm required, preview
  in error). All home-jailed incl. symlink-escape refusal.

Linux: AT-SPI2 via godbus (no CGO), X11 XTest via jezek/xgb, Wayland
RemoteDesktop portal (consent flow, typed errors, runtime NOT TESTED).
Windows: UIA COM via go-ole + SendInput + Win32 clipboard (runtime NOT
TESTED). Other OSes: honest unsupported errors for ui/input actions.

Emergency stop (tray / `kill -USR1` / backend flag) halts ALL ongoing
actions immediately: terminal sessions + in-flight `term_run` killed
(measured ~0.5 ms in unit test, budget ≤1 s), input/terminal actions
refused mid-queue until cleared.

## Resource manager

- Max concurrent actions (default 2, configurable 1–8); workers spawn per
  task and exit — nothing resident beyond the poll loop.
- `--low-resource` / `--battery-saver`: sequential tasks + longest
  long-poll hold (30 s). Battery <20 % on battery ⇒ sequential auto.
- Tray: Pause + Emergency stop (local, stops even polling); backend
  emergency stop honoured too.
- Self-report via `system_stats.companion_resources`.

## Build

```bash
export PATH=$HOME/workspace/tools/go/bin:$PATH   # VM toolchain location
go vet ./... && GOOS=windows go vet ./... && go test ./...
CGO_ENABLED=0 GOOS=linux   GOARCH=amd64 go build -trimpath -ldflags="-s -w" -o dist/itachi-companion-linux-amd64 .
CGO_ENABLED=0 GOOS=linux   GOARCH=arm64 go build -trimpath -ldflags="-s -w" -o dist/itachi-companion-linux-arm64 .
CGO_ENABLED=0 GOOS=windows GOARCH=amd64 go build -trimpath -ldflags="-s -w" -o dist/itachi-companion-windows-amd64.exe .
bash packaging/build-packages.sh   # .deb where dpkg-deb exists; rpm/AppImage labelled
```

Tray library: `github.com/gogpu/systray` (pure Go, zero CGO — Windows
Shell_NotifyIconW, Linux StatusNotifierItem/D-Bus; fyne/getlantern need
cgo on Linux which breaks static cross-compile). Young library (v0.4.3):
headless fallback covers tray-host absence. Token: `zalando/go-keyring`.

Packaging: `packaging/itachi-companion.nsi` (Windows per-user, unsigned =
SmartScreen warning disclosed), `packaging/PKGBUILD` (Arch),
`packaging/build-packages.sh` (.deb/.rpm/AppImage).

## Reliability + security (0.1.1, 2026-12-24; computer-use 0.2.0 same day)

Full report: `../RELIABILITY_SECURITY_REPORT.md`; release package:
`../release/itachi-companion-0.1.1.tar.gz`.

- Token expiry (backend `expires_days` at pairing) + revocation with
  30 s→5 min auth backoff (no retry storm).
- Duplicate prevention: persisted executed-task cache; replays never
  re-execute. Stale `running` tasks re-queued by backend after 180 s.
- Emergency stop: tray checkbox, backend flag, or `kill -USR1 <pid>`
  (Linux headless). Queued tasks never start after it engages.
- Update integrity: `--verify-release <dir>`, `--apply-update <dir>`
  (SHA-256 manifest-verified, `.bak` kept, downgrade refused),
  `--rollback`. No update server yet; binaries unsigned (no cert yet).
- Install: `packaging/install.sh` / `uninstall.sh` (user-local,
  checksum-verified), systemd user unit in `packaging/`.
