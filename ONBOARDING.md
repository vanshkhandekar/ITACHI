# ITACHI — Onboarding / First-Run Guide (0.4.0)

Honest status: the steps below describe the intended first-run flow using
features that exist in the dashboard/companion today. A dedicated in-app
first-run **wizard UI** is PARTIAL (guided by dashboard badges + Doctor,
not a step-by-step wizard screen) — see `GAP_MATRIX_040.md` §17. Physical
laptop/phone validation is NOT TESTED yet; nothing here claims it passed.

## 1. Start ITACHI

```bash
./start.sh          # Linux/macOS: creates .venv, installs deps, starts server
# Windows: start.bat
```
Open `http://127.0.0.1:8765`. First start creates `data/` (SQLite DB) and
`workspace_files/` (the only folder file tools may touch).

## 2. API setup (chat brain)

Dashboard → **API & Models / AI Model Manager** → add a provider key →
**Self-test**. Recommended free start (full guide: `KEYS_GUIDE.md`):
Groq (primary chat) + Gemini (second provider/fallback). Rules:
- Keys are entered **only in the dashboard**, never in chat. They are
  stored encrypted (Fernet) and shown masked; full keys never appear in
  API responses, logs, or Doctor output.
- No key yet? Chat shows an honest BLOCKED/setup state — ITACHI never
  fakes a reply. Add a second provider later for automatic fallback.
- Per-agent model assignment is independent of voice settings.

## 3. Voice setup (Fish Audio only)

Dashboard → **Voice Studio** → add Fish Audio key → **Test connection** →
pick a voice → **Preview**. Per the user's rule, Fish Audio is the one
voice API; browser voice is only a fallback. Microphone/wake-word need a
real browser mic permission — if the browser blocks it, ITACHI reports
mic-unavailable instead of pretending to listen (real-device mic test:
NOT TESTED until physical validation).

## 4. Companion pairing (PC control, optional, opt-in)

Only if you want ITACHI to control this computer:
1. Dashboard → **Devices → Pair device** → copy the pairing token.
2. On that computer: `./itachi-companion --server http://127.0.0.1:8765 --pair`
   (paste token when prompted; it is stored in the OS keyring, or a
   labelled 0600 file if no keyring exists — never on the command line).
3. Run `./itachi-companion` (tray) or `--headless`. Connection test:
   Dashboard PC Control should show Connected, OS/version, capabilities,
   last heartbeat, and resource use.
4. Input/terminal modules are **default OFF**; enable explicitly with
   `--enable-input` / `--enable-terminal` only when wanted.
5. Revoke any time: dashboard revoke + `./itachi-companion --unpair`.
   Remote (non-loopback) backends must be `https://`.

## 5. Permissions — what ITACHI may do

- Safe/read actions run directly; system/file/network/media actions follow
  the permission categories you set; high-impact actions ask first;
  destructive actions are denied by the deterministic policy engine —
  the AI cannot talk its way past it.
- **Emergency stop** (dashboard + companion) halts actions immediately;
  queued tasks do not start after it engages.
- File tools are jailed to `workspace_files/` (backend) / home jail
  (companion); path traversal is refused.
- Skills/tools never override system policy; untrusted skills are never
  auto-installed.

## 6. Health check

Dashboard → **Doctor** (🟢🟡🔴⚪ per check, no secrets shown). Fix 🔴 first;
🟡 usually means "add a key" or "pair the companion".

## 7. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Chat says BLOCKED / no provider | No API key, or key invalid (401) | AI Model Manager → check key → Self-test; see `KEYS_GUIDE.md` errors section |
| Rate limited (429) | Free-tier limit | Wait, or add a second provider for fallback |
| Voice preview fails | Fish key missing/credit (402) | Voice Studio → Test connection; check Fish balance |
| Companion disconnected | Not running, wrong server URL, token revoked | Run companion; check `--server`; re-pair (Dashboard → Devices) |
| Companion token rejected (401) | Revoked/expired pairing | Re-pair; companion backs off automatically, no restart needed after re-pair |
| Mic does nothing | Browser mic permission / no mic | Allow mic for the site; check OS input device; HTTPS or localhost required by browsers |
| Port 8765 busy | Another ITACHI/server running | `VENOM_PORT=8766 ./start.sh` |
| Playwright/Chromium missing | Browser agent not installed | `start.sh` installs it; if it failed, rest of ITACHI still works, browser agent reports setup error |
| Slow on low-end PC | Heavy modules on | Companion `--low-resource --battery-saver`; keep input/terminal off when unused; cloud models do the heavy work |

## 8. Your data

Local SQLite is the source of truth (`data/venom.db`). Memory export:
Dashboard/API `GET /api/memory/export`. Backup/restore/rollback:
`INSTALL_UPDATE.md`. Uninstall preserves data unless you delete it.
