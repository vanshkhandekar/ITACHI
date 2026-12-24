# ITACHI Advanced Computer Use — Phase 0 Spike Report (2026-12-24)

Architecture approved by user with locked conditions (same Go companion,
accessibility-first, Wayland limits explicit, terminal tiers, Observe→Act→
Verify, input/terminal independent modules, OCR/vision fallback, cloud
vision ask-first, no signing cert). **Phase PASS = actual functionality
test only** (`ACCEPTANCE_CRITERIA.md`). Companion/backend code untouched;
all spike code in `spikes/`. Environment: Ubuntu 24.04 VM, Go 1.27.5,
Xvfb, D-Bus session. VM results never claim laptop/Windows compatibility.

## Results

| # | Spike | Status | Env | Measured evidence |
|---|---|---|---|---|
| A | AT-SPI pure-Go (godbus) | **PASS** | VM | Real GTK3 app tree via a11y bus: 8 nodes, 6 named (frame "ITACHI Spike App", label, entry, push-button "Fix Bug", check-box), connect 2 ms, walk 7–8 ms, RSS 6.1 MB |
| B | Windows UIA pure-Go COM (go-ole) | **PARTIAL** (compile+protocol only) | SIM | Cross-compiles `GOOS=windows` (2.96 MB PE32+), vet clean modulo inherent unsafeptr COM warnings; CLSID/IID/vtable offsets per Microsoft UIAutomationClient.h. **Runtime NOT TESTED — no Windows in VM** |
| C | Wayland portal/libei | **PARTIAL** | VM/SIM | Portal probe code runs, typed D-Bus error handled cleanly (`org.freedesktop.portal.Desktop` not provided — no compositor in VM). Runtime input NOT TESTED; matrix below |
| D | X11 XTest pure-Go (xgb) | **PASS** | VM | 14/14 injected events received+verified by real X window (motion×2, left/right/scroll click, 'a'×3), p50 inject latency 0.28 ms |
| E | Terminal PTY + risk classifier | **PASS** | VM | creack/pty: output+exit 0, failing exit 7 detected, interactive session arithmetic verified, timeout-kill 509 ms (budget 1500). Classifier 42/42, T3 denied 15/15, T3-as-T0 = 0 (2 initial misses found+fixed: `rm -rf /*`, echo-redirect write) |
| F | OCR Tesseract EN+Hindi | **PASS** (synthetic) | VM | Rendered UI text: EN 19/19 words (20px+28px), Hindi 15/15, 0.2–0.4 s/frame. **Synthetic clean text only** — real screenshot corpus is Phase 7; tessdata 16 MB |

## Findings per spike

**A. AT-SPI.** godbus alone is enough — no CGO, no libatspi. Gotchas found
by running it: `dbus.Dial` + `Auth` + `Hello` required (plain `Connect`
hangs on the a11y bus); per-call context timeouts mandatory; role enum is
AT-SPI's own (75=application, 43=push-button, 61=entry/text — not ATK
numbers). `Component.GetExtents` returned no geometry under Xvfb without a
window manager — extents must be re-verified on PHYS KDE. Entry had empty
accessible name (placeholder not exposed) — real apps will need
labelled-by/placeholder handling in Phase 1 pruning. Library choice:
**godbus/dbus/v5** (already a companion dependency via go-keyring — zero
new deps).

**B. UIA.** go-ole + hand-written vtable calls cross-compile static, no
CGO — same pattern as companion. Risks: vtable offset errors only surface
at runtime on real Windows; VARIANT marshalling for property values needs
care; UIPI wall stands (unsigned medium-IL cannot drive elevated windows,
UAC desktop unreachable — honest refusal designed in Phase 6 criteria).
No maintained pure-Go UIA binding exists; hand wrapper ~300–500 lines
(estimate). Library: **go-ole/go-ole**.

**C. Wayland.** No compositor in VM, so runtime is NOT TESTED — probe
proves only clean error handling. Research matrix:

| Path | KDE Plasma 6 (user laptop) | GNOME/Mutter | wlroots (Sway/Hyprland) |
|---|---|---|---|
| RemoteDesktop portal + libei (`ConnectToEIS`) | ✅ via xdg-desktop-portal-kde, consent dialog + restore token | ✅ Mutter 45+ EIS server | ⚠️ portal backend minimal (Screenshot/ScreenCast only in xdp-wlr) |
| `NotifyKeyboardKeysym`/pointer via portal | ✅ | ✅ | ❌ |
| Compositor virtual-input protocols | ❌ KWin doesn't implement wlr-virtual-pointer/virtual-keyboard | ❌ | ✅ zwlr_virtual_pointer + zwp_virtual_keyboard |
| KDE-private `org.kde.KWin.EIS.RemoteDesktop` D-Bus → libei fd | ✅ Plasma 6, skips portal dialog (private API, version risk) | — | — |
| AT-SPI tree | ✅ (toolkit-level, compositor-independent) | ✅ | ✅ |
| Clipboard background set | ✅ ext-data-control | ❌ native (portal/XWayland bridge only) | ✅ |

Decision for Phase 2: **portal RemoteDesktop + libei first** (consent +
restore token, works KDE+GNOME), KDE-private EIS as optional fast path
behind a flag, wlroots protocols later if needed. Pure-Go libei client
does not exist (Rust `reis`, C libei) — Go implementation of the EI
protocol over the portal fd is the main Phase 2 unknown; fallback is
portal `Notify*` methods (D-Bus only, higher latency, no fd protocol).
uinput stays last-resort opt-in (privilege surface), per user decision
portal-first. Sources: gap analysis §9 + portal/libei research
2026-12-24 (KDE/GNOME/wlroots input landscape).

**D. X11.** xgb/xtest pure Go, no CGO. Keycode lookup via keyboard
mapping works; focus must be set/verified before typing (Phase 2
criterion). X11 result does **not** transfer to Wayland — separate PHYS
test on KDE. Library: **jezek/xgb**.

**E. Terminal.** creack/pty works for session, exit codes, interactive
input, kill. Classifier prototype proves tier approach; production needs
larger corpus + fuzzed obfuscation (base64, `$()`, aliases, PowerShell
`-EncodedCommand`) before Phase 4 PASS — criteria already require it.
Unknown command ⇒ T2 approval, never auto. Library: **creack/pty**.

**F. OCR.** Tesseract 5.3.4 + hin traineddata, 16 MB on disk, subprocess
(not linked) keeps companion small; on-demand only. Synthetic accuracy is
a ceiling, not a promise — Phase 7 corpus (real screenshots, dark mode,
scaling) decides. Hindi UI text readable at 20 px in clean render.

## Resource check vs budgets

Spike clients RSS 6.1 MB (AT-SPI walk); all spikes are short-lived
processes, idle Δ ≈ 0 when not running — consistent with companion idle
9.3 MB / total ≤110 MB budgets. Chromium remains the only heavy piece
(on-demand, existing). OCR subprocess transient (~50–150 MB peak typical,
to measure in Phase 7).

## Go / no-go per phase

| Phase | Verdict | Basis |
|---|---|---|
| 1 Observe | **GO** | AT-SPI proven real (VM); UIA compile-proven, runtime PHYS-gated |
| 2 Input Linux/KDE | **GO with risk** | X11 proven; Wayland portal path researched, libei-in-Go is the open unknown — portal Notify* fallback exists |
| 3 Loop | **GO** | No spike blocker; simulated-device criteria locked |
| 4 Terminal | **GO** | PTY + classifier proven (VM); corpus must grow |
| 5 Files/coding | **GO** | Depends on 4's policy gate only |
| 6 Windows input | **CONDITIONAL GO** | Compile-proven only; PASS impossible until PHYS Windows |
| 7 Vision | **GO** | OCR ceiling good; real corpus decides |
| 8 Hardware | **BLOCKED** | Awaits laptop access (existing gate) |

## Updated phase plan (unchanged order, risks annotated)

0 Spikes ✅ (this report) → 1 Observe (AT-SPI first, UIA parallel compile)
→ 2 Input Linux (X11 VM PASS path; KDE Wayland portal/libei, PHYS verify)
→ 3 Loop → 4 Terminal → 5 Files/coding → 6 Windows input (PHYS) →
7 Vision grounding → 8 Hardware pass incl. end-to-end target task
("VS Code kholo, project open karo, bug fix karo, result dikhao").

Module independence (input ⊥ terminal) and Observe→Act→Verify are
exit criteria in every phase (`ACCEPTANCE_CRITERIA.md`), not aspirations.
