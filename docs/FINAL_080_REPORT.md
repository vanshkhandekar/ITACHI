# ITACHI 0.8.0 Final Master Mission — Consolidated Report (dev only)

Date: 2026-12-30. Branch: `dev/unified-ui-0.8.0`. Nothing pushed/merged/released.
VERSION stays 0.7.2 (canonical release version) until owner approves 0.8.0 release.

## Audit verified
- origin/main = origin/master = 46f80a7 (0.7.2); backup/main-0.6.5-20261230 = c2c7645 remote.
- Dev HEAD before this report: f323875 (Phase 2). 0.7.2 tar SHA-256 matches update.json.
- Discrepancy: reported "556 PASS" after Phase 1; reproduced full suite now: **553 passed, 3 skipped** (371s, VM). Count difference unexplained by code change since; reproduced number is the truth.
- Discrepancy fixed locally: companion-go/dist linux binary was stale (2026-12-24, no floating eye). Rebuilt from dev source; dist is gitignored, packaging must rebuild it.

## Visual (VM, backend running, 0 console errors)
9 screens captured 1440x900: dashboard, chat, voice, cyber, hardcore-lab, agents,
pc-control, provider-manager, settings (screenshots/final080-*.png, gitignored)
+ floating eye (final080-floating-eye.png). One black/crimson identity, original
hero artwork, Mangekyou states idle/listening/thinking/speaking/error.
Real telemetry/provider state; 0/0 providers = configuration required.

## Native floating eye (VM/Xvfb re-verified)
Rebuilt Go companion: eye mapped transparent=true at 1124,596, RSS 12.9 MB,
duplicate process blocked exit 1. Go suite: ok (8.8s). Windows companion
cross-compiles (12 MB exe) — compile only, NOT runtime tested; native eye on
Windows/macOS = honest unsupported. Physical KDE Wayland always-on-top,
drag/restore on laptop: NOT TESTED.

## Performance (VM measured)
Backend startup 2.66s, idle RSS 69.0 MB, idle CPU 0.2% one core.
Companion eye RSS 12.9 MB. Total idle ~82 MB < 110 MB target (VM only).

## Security
Secret-pattern scan of app/static/companion-go/docs/README: clean.
Scope enforcement, SSRF, backup-verify etc. covered by regression suite.
No critical/high issue found in this pass; no scan marked clean beyond coverage.

## Builds
Linux dev tarball from git archive verified (12 MB, contains hero/unified/
floating-eye source), SHA-256 7cbac245...e6957 (/tmp, not a release).
0.7.2 AppImage/.deb/tar remain the published artifacts. Windows installer/
Android APK for 0.8.0: NOT built (makensis/SDK absent). Arch: tarball route,
physical Arch NOT TESTED.

## Remaining / NOT TESTED
Physical laptop (mic, Wayland eye, double-click install), Windows/macOS/Android
runtime, real TryHackMe/Intigriti authenticated proof, Mangekyou premium polish.
Recommended release: 0.8.0 after owner screenshot approval + physical checklist.
