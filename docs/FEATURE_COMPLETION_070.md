# ITACHI 0.7.0 — Full Feature Completion (honest status)

Not cosmetic. Every row: existing implementation, missing, actual
change this release, test evidence, environment (SIM/VM/PHYS),
status (PASS/PARTIAL/BLOCKED/NOT TESTED). A button or a mocked test
never counts as complete; physical compatibility is never claimed
without physical testing.

| Priority | Existing | Missing / change in 0.7.0 | Evidence | Env | Status |
|---|---|---|---|---|---|
| A. Desktop computer control | Go companion, computer_use loop, emergency stop, risk tiers, audit | No new VM-provable control surface; physical Arch/KDE Wayland control still unproven | suite (VM) | VM | PARTIAL; PHYS NOT TESTED |
| B. Personal Jarvis | Chat/providers/memory/reminders/briefing/calendar-email honest states | No fake completion added; real accounts still user-configured | suite mocks | SIM/VM | PARTIAL; real account NOT TESTED |
| C. Voice + wake word | Fish voice, activation/deactivation, barge-in UI | Added backend wake-phrase gate `detect_wake_phrase` + `POST /api/voice/wake-check` (phrase must start utterance; mentions/questions never wake; command remainder returned) | tests/test_070_completion.py wake tests | VM (transcript logic) | PARTIAL; physical mic/wake reliability NOT TESTED |
| D. Cyber / bug bounty | Scope/session/logic, Pentest Pro, lab rounds 3–6 | Lab round 7: stored vs reflected XSS distinction, blind XSS (CONFIRMED only on callback hit, else UNVERIFIED), WebSocket authz (unauth cross-origin upgrade) — `app/lab_gaps7.py`, 3 endpoints, scope-enforcing client | vulnerable caught + clean zero FP, 6 lab tests | VM local lab | PASS (local lab); real program NOT TESTED |
| E. Agent orchestration + verification | Orchestration runs, approval/cancel/retry | Added independent `verify_run` + `GET /api/orchestration/runs/{id}/verify`: done-without-result, done-run-with-failed-steps, progress mismatch = INCONSISTENT | test_agent_run_verification | VM | PASS (VM) |
| F. Windows/Linux/Android parity | Linux current; Win/macOS/Android older labelled | Parity attempt: no makensis/Android SDK/Go toolchain in build env — cannot build current Win/Android honestly; macOS zip cross-build possible but unsigned + runtime untested, not advertised as parity | RELEASE_STATUS.md | VM | BLOCKED (tooling); PHYS NOT TESTED |
| G. Install/update/backup/recovery | Updater redirect+SHA+rollback, daily backup, bundle export/restore | Backup bundle now carries SHA-256 checksum; restore rejects tampered/corrupted bundle untouched, legacy bundle labelled unverified | test_backup_checksum_tamper_rejected | VM | PASS (VM); physical install NOT TESTED |
| H. Performance + security regression | 25MB body limit, CI gate+secret scan, measured perf 0.6.4 | Full-suite regression run for 0.7.0 (count in RELEASE_STATUS.md, generated) | pytest full suite | VM | PASS (VM) if suite green; PHYS NOT TESTED |

## Explicitly NOT complete
- Physical laptop (Arch/KDE Wayland), mic/wake-word, Windows, macOS,
  Android phone: NOT TESTED.
- Real TryHackMe/HackTheBox engine proof and Intigriti authenticated
  scan: pending user login/session. Local-lab PASS is not real-lab PASS.
- Windows/Android current-version builds: BLOCKED on build tooling in
  this environment, older artifacts remain labelled older.
