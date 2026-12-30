# ITACHI Baseline Audit — Sprint A (0.6.5, 2026-12-30)

Branch/commit at audit start: main @ b829df8 (0.6.4 manifest sha fix).
Canonical version source: `VERSION`. Release gate: `scripts/release_gate.py`.

## Architecture map (real files)
- Backend/API: `app/main.py` (FastAPI), providers `app/providers.py`,
  voice `app/voice*.py`, memory/personal `app/personal.py`,
  cyber engine `app/bugbounty.py`, `app/pentest_pro.py`, `app/cyber.py`,
  lab-gap checks `app/lab_gaps3..6.py`, `app/thm_gaps*.py`,
  updater `app/updater.py`, scope deny-by-default in bugbounty client.
- UI: `static/index.html` + `app.js`/`simple.js`/`cinematic.js`,
  mini eye `static/mini.html`. Nav: Home/Chat/Voice/Tools/Settings.
- Desktop companion: Go companion (lightweight, outbound-only).
- Android: Standalone + Remote APK sources (older version, see
  RELEASE_STATUS.md — NOT built for current release, no SDK in env).

## Dead/fake control audit (this sprint, scripted)
- 100 distinct `onclick` handlers in index/mini HTML — **all 100 defined**
  in static JS, 0 missing.
- 211 buttons; 5 without onclick/id are mini-eye context-menu items using
  `data-act` delegation (open/voice/eye/pause/exit) — wired, not dead.
- TODO/FIXME scan in app/static: no production TODO; "placeholder" hits are
  input placeholders, secret-placeholder detection, and honestly-labelled
  cyber agent placeholders (grey status, never green).
- No mock/demo telemetry in production paths found; feature-status API
  returns NOT_TESTED / NEEDS_PERMISSION / UNSUPPORTED truthfully.

## Baseline tests
Full suite before this sprint: 529 passed, 3 skipped (0.6.4 report).
This sprint adds lab-gaps round 6 (6 tests) — see release notes for the
exact final count from the actual run, not hand-copied here.

## Known gaps / NOT TESTED (honest)
- Physical Arch laptop, mic/wake-word, KDE Wayland always-on-top: NOT TESTED.
- Windows/macOS/Android current-version builds: NOT built (no makensis/
  Mac/Android SDK in build env); older artifacts labelled as older.
- Real TryHackMe/HackTheBox engine proof + Intigriti authenticated scan:
  pending user login/session. Local-lab proof is not real-lab proof.
- Remaining check ideas: stored/blind XSS distinction, WebSocket authz.
