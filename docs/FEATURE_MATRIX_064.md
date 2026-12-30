# ITACHI Feature Matrix — 0.6.4 (2026-12-30)
Status: VERIFIED=code+test, PARTIAL, BLOCKED, NOT TESTED physical. 10/10 NOT claimed.
| Feature | Location | Status |
|---|---|---|
| Chat/providers fallback | app/providers.py,gateway.py | VERIFIED (mocked+live keys earlier) |
| Voice Fish/neel, eye commands | app/voice*.py,eye_commands.py | PARTIAL — physical mic NOT TESTED |
| Sharingan/Rinnegan+mini eye | static/,app/professional.py | VERIFIED VM; Wayland topmost NOT TESTED |
| Bug bounty scope/session/logic | app/bugbounty.py,pentest*.py,lab_gaps*.py | VERIFIED local labs; real program BLOCKED login |
| Memory/reminders/briefing | app/personal.py,db.py | VERIFIED tests |
| PC control/companion | companion-go/,app/computer_use.py | PARTIAL — physical laptop NOT TESTED |
| Updater redirect+SHA+rollback | app/updater.py | VERIFIED tests+live manifest |
| Request body limit 25MB | app/main.py middleware | VERIFIED 0.6.4 test |
| CI release gate+secret scan | .github/workflows/ci.yml | VERIFIED config; GitHub run pending push |
| Windows/macOS/Android 0.6.4 | packaging/ | BLOCKED no makensis/SDK/Mac |
## Performance (measured 2026-12-30, VM Linux x86_64 4CPU/8GB, py3.12)
startup 1.69s, idle RSS 68.7MB, idle CPU 0.33% one core, 3s, backend only. Laptop NOT TESTED.
## Remaining for 10/10
Physical laptop/mic/Wayland, Windows/Android builds+device test, real THM/HTB+Intigriti authenticated proof, signing.
