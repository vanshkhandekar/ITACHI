# ITACHI Feature Parity Matrix — Sprint A (0.6.5)

Statuses: IMPLEMENTED_AND_TESTED / IMPLEMENTED_BUT_UNVERIFIED / PARTIAL /
MISSING / BROKEN / PLATFORM_LIMITED. Evidence = source + tests; physical
device results are never inferred from VM tests.

| Feature | Source | Status | Evidence / limitation |
|---|---|---|---|
| Chat (Groq/Gemini/Colab Auto, fallback) | app/providers.py, app/main.py | IMPLEMENTED_AND_TESTED | suite mocks; live keys user-entered, physical NOT TESTED |
| Voice (Fish neel default, free voices) | app/voice_cloud.py | IMPLEMENTED_BUT_UNVERIFIED | scope-fix tested; real mic/Fish key NOT TESTED |
| Eye Sharingan/Rinnegan + mini popup | static/*.js, mini.html | IMPLEMENTED_AND_TESTED | VM screenshot/lifecycle tests; Wayland topmost NOT TESTED |
| Memory/reminders/briefing | app/personal.py | IMPLEMENTED_AND_TESTED | suite |
| Calendar/Email connect | app/main.py settings | PARTIAL | honest disconnected until user configures; real account NOT TESTED |
| PC control / companion | companion-go, app/computer_use.py | IMPLEMENTED_BUT_UNVERIFIED | VM only; physical laptop NOT TESTED |
| Bug bounty scope/session/logic | app/bugbounty.py | IMPLEMENTED_AND_TESTED | local labs; real program NOT TESTED (login pending) |
| Pentest Pro 22-phase + reports | app/pentest_pro.py | IMPLEMENTED_AND_TESTED | hard local lab, clean-lab zero FP |
| Lab checks rounds 3–6 | app/lab_gaps3..6.py | IMPLEMENTED_AND_TESTED | vulnerable caught + clean zero FP each round |
| CSV injection / MFA logic / takeover (0.6.5) | app/lab_gaps6.py | IMPLEMENTED_AND_TESTED | tests/test_065_lab_gaps6.py 6 passed |
| Updater (redirect-safe, SHA, rollback) | app/updater.py | IMPLEMENTED_AND_TESTED | real GitHub manifest verified each release |
| Linux AppImage/.deb/tar | packaging, scripts/build_release.sh | IMPLEMENTED_AND_TESTED | links HTTP 200; physical install NOT TESTED |
| Windows Setup / macOS / Android current | — | PLATFORM_LIMITED | not built for current version (tooling absent), labelled older |
| Stored/blind XSS distinction, WS authz | — | MISSING | next lab rounds |
| Real THM/HTB + Intigriti proof | — | PARTIAL | pending user login/session |
