# ITACHI 0.5.0 — Voice Coverage Matrix (honest)

| Capability | Status | Notes |
|---|---|---|
| Activation OFF/SLEEP/LISTENING, deactivate, emergency distinct | PASS (VM) | Physical mic NOT TESTED |
| Eye switch Sharingan/Rinnegan + transformation FX + toggles | PASS (VM) | Demo screenshots/video |
| Deep Focus, popup, animation, wallpaper, voice on/off, pages, status | PASS (VM) | Parser + endpoint tests |
| Morning briefing, remember/reminder, screenshot/photo vision | PASS/PARTIAL | Vision needs provider key for AI description |
| Pentest voice scan/pause/resume/cancel | PASS (VM) | Authorized targets only |
| PC control: apps, VS Code project, files, terminal tiers, browser, volume/brightness/wifi/bluetooth, screenshot, clipboard, media, window | PARTIAL | Routing+tiers PASS VM; physical laptop NOT TESTED; Go companion not compiled in VM |
| Free Fish voices fetch/preview/select, neel default | PASS (mocked) | Live Fish needs user key in dashboard |
| Name Cyber Franky, mood tone, conversation memory/recall/search, barge-in/follow-up, apology+correction | PASS (VM) | |
| Phone notifications, translation, read aloud, game/work mode, routine learning | PASS/PARTIAL | Phone notification physical NOT TESTED; translation needs AI key |
| Multi-command, clarification, quiet text-only, today account | PASS (VM) | Clarification physical mic NOT TESTED |
| Backup/restore bundle, phone→laptop remote setup, voice shortcuts | PASS/PARTIAL | Remote physical NOT TESTED |
| Preference learning, screen annotation, calendar/email/notes, adaptive perf | PASS/PARTIAL | Calendar/email honest disconnected until configured; local notes work |
| Scheduled voice tasks | PASS (VM) | Confirmation-needed commands never auto-run |
| Mistake review, teacher mode, delegation, course helper | PASS/PARTIAL | Course: learn/practice only; graded exam user himself, no impersonation |
| Form fill, shopping compare, video summary, code write/run/fix | PARTIAL | Submit/order only after approval; needs AI key/browser |
| Food/booking, travel, money account, health reminders | PARTIAL | Options/compare; payment/booking final step user |
| Auto-update, offline mode, dictation, two voices, hand gestures, voice identity, morning wake-up | NOT IMPLEMENTED | User explicitly excluded |
| Windows runtime, Arch KDE double-click/tray, Android PWA | NOT TESTED | Physical validation pending |

## 0.5.1 deep-completion pass (2026-12-25)
Fixed from audit: scheduled voice tasks now execute (settings/system/
remember/device queue, terminal tiering), time validation (no 500),
question + negation guards first, activation target shielding,
pentest invalid/private target = blocked with no score, Fish-only
preview (no edge fallback), popup /mini 404, topbar clipping, mini
branding, silent validation toasts, voice orb labels, clarification
"haan" executes, multi-command aur/comma, English UI leaks, installer
path + English messages. Regression: tests/test_051.py +
tests/test_051_backend.py. Remaining PARTIAL/NOT TESTED unchanged:
physical laptop mic/double-click/tray, Windows runtime, Android,
live Fish/Groq/Gemini keys in dashboard, companion device actions.
