# ITACHI 0.8.0 UI Audit (dev/unified-ui-0.8.0, 2026-12-30)

Audit only. Main not modified, nothing pushed/released.

## Implemented (VM verified, backend running, 0 console errors)
- Unified dashboard: 13-item sidebar (scrolls; 8 visible at 900px), hero ITACHI + Personal AI & Cybersecurity OS, right system/provider/quick-actions/recent (real /api/status + /api/dashboard data, 0/0 providers = configuration required, no fake green), bottom Attach/Voice/Send/task status.
- Pages present: dashboard, chat, voice, cyber, pentest (Hardcore Lab), agents, pc, browser, files, memory, system, models, settings.
- Mangekyou canvas hero in static/unified.js (37 lines): rotating pinwheel, reduced-motion/hidden pause. Crude geometry vs reference; approved Sharingan default preserved elsewhere.
- Mini eye page static/mini.html: rotating 3-tomoe Sharingan, tap-to-reopen flag, right-click menu, quit-all flag, WINDOW_STATE contract.
- Launcher packaging/desktop/itachi-launcher.sh: main browser --app window close -> opens /mini popup window; reopen/quit flags loop. Browser cannot force always-on-top/position (comment in launcher); Wayland physical NOT TESTED.
- Fake-button scan: 101 onclick handlers, 0 undefined. No mock telemetry found in unified.js.

## Incomplete / gaps
- No Itachi character artwork (copyrighted image not used; original canvas eye only).
- Mangekyou geometry crude, no listening/processing/speaking/error visual states wired to real voice state in hero.
- Floating eye is a browser --app window, not native transparent always-on-top; desktop close->mini->restore NOT TESTED on physical KDE Wayland.
- Minimize/maximize are browser-window behaviour, not app-controlled; explicit exit via mini Quit flag only.
- Sidebar 13 items overflow at laptop height; top telemetry strip clipped right.
- First-run setup modal blocks dashboard until skipped (by design, but screenshot/audit friction).
- Screenshots dir is gitignored; fresh audit080-*.png are local only.

## Files to change (proposed order)
1. static/unified.js + static/index.html hero: Mangekyou geometry + state wiring.
2. static/shell.css: sidebar density/telemetry clipping.
3. packaging/desktop/itachi-launcher.sh + companion-go: native floating eye / always-on-top where OS permits, honest fallback.
4. static/mini.html: eye style sync with hero choice.
5. Tests: tests/test_unified_ui.py extend; physical checklist.

Performance: idle RAM ~69MB measured 0.7.2 VM; unified canvas single rAF, pauses hidden. No new benchmark this audit.
