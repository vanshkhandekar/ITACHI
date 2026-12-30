# Release Consistency Audit — 2026-12-30

Local only, not pushed (owner approval pending).

## Root cause
GitHub default branch `main` is stuck at 0.6.5 (`c2c7645`). All 0.7.0–0.7.2
commits were pushed to `master` (`46f80a7`, 8 commits ahead of main).
GitHub homepage therefore shows README/RELEASE_STATUS 0.6.5, while the
v0.7.2 release itself exists live with correct notes.

## Verified
- Local VERSION = 0.7.2; local README + RELEASE_STATUS already 0.7.2.
- GitHub release v0.7.2 exists (live check 2026-12-30).
- Local 0.7.2 asset SHA-256 match SHA256SUMS.txt and update.json.
- Release gate: PASS (regeneration degrades test count to "see release
  notes", so generated file was reverted — gate script gap).
- Unified UI implemented in working tree only (uncommitted), not in
  0.7.2 release; README screenshots are Dec 25 old UI.
- Local tags missing v0.6.4/v0.6.5/v0.7.1/v0.7.2 (release-UI tags not fetched).
- Targeted tests: 13 passed (unified + simple-ui + professional).

## Fix requiring approval
Push/fast-forward `master` to `main` (or change default branch), then
commit unified UI as next version with fresh screenshots.
