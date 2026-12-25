# ITACHI 0.5.0 — Voice Coverage Audit (complete access)

Audit: every app page + companion device action vs voice reachability.
UI text English; spoken English/Hinglish/Devanagari accepted.
Permission tiers READ/CONTROL/MODIFY/ELEVATED/DESTRUCTIVE; destructive
terminal (T3) refused, T2/ELEVATED/delete/clipboard-read/emergency/
pentest-ownership require spoken confirmation. Every command is
audit-logged with its tier (hash-chained history).

| Capability | Voice example | Tier | Status |
|---|---|---|---|
| Eye switch + transform FX | Activate Rinnegan | CONTROL | PASS (VM) |
| Deep Focus / popup / animation / wallpaper / theme / lite / font / glow / sidebar / sound cues | Theme cyan · Animation off | CONTROL | PASS (VM) |
| Voice replies on/off | Voice off | CONTROL | PASS (VM) |
| Morning briefing / system status | Morning briefing | READ | PASS (VM) |
| Screenshot vision (ask-first) | What is on my screen? | READ | PARTIAL (companion NOT TESTED) |
| Remember / reminder / memory search | Remember that… · Reminder in 5 minutes | MODIFY | PASS (VM) |
| Pentest scan/pause/resume/cancel | Scan example.com (confirm ownership) | ELEVATED | PASS (VM parser/confirm) |
| Apps open/close incl VS Code project path | Open VS Code project | CONTROL | PARTIAL (companion NOT TESTED) |
| Files list/search/create/delete(trash) | Show Downloads · Delete file X (confirm) | READ/MODIFY | PARTIAL |
| Terminal safe tiers | Run git status in terminal | MODIFY (T0/T1 auto, T2 confirm, T3 refuse) | PASS (VM classifier) |
| Browser open URL | Open example.com in browser | CONTROL | PARTIAL |
| Volume/brightness/media | Volume 50 · Next song | CONTROL | PARTIAL |
| Wi-Fi/Bluetooth status+toggle | Wi-Fi off (confirm) | READ/ELEVATED | PARTIAL |
| Clipboard read(confirm)/set | Read clipboard | CONTROL | PARTIAL |
| Window minimize/switch/close(confirm), notify | Minimize window | CONTROL | PARTIAL |
| Every page open | Open agents/settings/pentest… | CONTROL | PASS (VM) |
| Emergency stop | Emergency stop (confirm) | ELEVATED | PASS (VM) |
| Free Fish voices fetch/preview/select | Voice Studio buttons (neel preselected) | — | PASS (mocked Fish) |

NOT TESTED: physical Arch/KDE laptop, real mic/wake-word, companion
execution of device actions, Windows. Go companion OpenApp path change
not compiled in VM (no Go toolchain) — verify on laptop build.
