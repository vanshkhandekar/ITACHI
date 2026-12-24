# Acceptance harness — ITACHI companion computer-use (VM evidence)

Run: `bash acceptance/run.sh` (from `companion-go/`). It builds the
companion, starts Xvfb + a D-Bus session + at-spi2 + a real GTK3 app
(`testapp.py`: status label, click counter, named entry, checkbox,
scrollable list), runs `acceptance_test.go` (build tag `acceptance`)
through the real `Execute()` action contract, then measures headless
companion idle RSS/CPU with both modules enabled.

VM ≠ user's laptop. Wayland portal and Windows UIA runtime are
**NOT TESTED** here (no compositor / no Windows in VM) — code-only.

## Measured 2026-12-24 (VM, Xvfb + GTK3)

| Check | Result | Budget/bar |
|---|---|---|
| ui_tree (input OFF) | 74 nodes, walk 47–132 ms, payload 16.2 KB, source at-spi | ≤200 nodes, p50 ≤500 ms, ≤256 KB |
| ui_click button | at-spi-doaction, verified=true (label idle→fixed) | verified re-read |
| ui_click checkbox | verified, states_after includes checked | verified re-read |
| ui_type | at-spi-editable-text, focused=true, value read-back exact | focus check + verify |
| ui_key ctrl+a+BackSpace | entry cleared, verified via tree | — |
| clipboard round-trip | OK, method x11-selection (no xclip in VM; native X11 selection) | round-trip |
| window_switch | x11-focus, verified=true | — |
| ui_scroll | injected x11-wheel, verified=false (honest: list scroll not observable in tree snapshot) | PARTIAL |
| mouse_click at extents | counter advanced=true | coordinate fallback works |
| 48 input actions | **48/48 success (100%)**, latency p50 153 ms, p95 193 ms | ≥95% of ≥40, p50 ≤300, p95 ≤1000 |
| Headless idle RSS (modules on) | 11–12 MB, CPU 0 ticks/5 s idle | ≤30 MB, <1% CPU |
| Idle RSS per module config | none 12.36 / input 12.26 / terminal 12.18 / both 12.30 MB (flags only; code resident in binary) vs 9.3 MB pre-0.2.0 benchmark | ≤30 MB |
| Test-process RSS | 9.8 start → 15.6 after ui_tree → 17.7 during term session (go-test binary, allocations retained; companion binary above is authoritative) | — |

Unit evidence (`go test ./...`): classifier corpus 103/103, T3 denied
43/43, T3-as-T0 = 0; terminal tiers/sessions/timeout (kill at
1.00 s for 1 s timeout); emergency stop mid-`term_run` halted in
~0.5 ms (budget ≤1 s); module independence both ways + ui_tree with
input off; file write/edit/backup/overwrite-confirm/delete→trash→
restore/archive/extract/search/batch-rename/traversal-refused.
`go vet` linux + windows + darwin clean; Windows amd64 cross-compiles
(7.9 MB stripped), Linux arm64 cross-compiles.

Not covered here (honest): Qt/Chromium trees (Phase 1 wants ≥3 apps —
GTK only in VM ⇒ Phase 1 PARTIAL), KDE Wayland portal runtime,
Windows UIA/SendInput runtime, PHYS hardware of any kind.
