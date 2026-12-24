# ITACHI — Install, Update, Backup, Rollback (0.4.0, §17)

Honest labels: **CI-not-hardware** = built/tested on CI/VM only.
No platform package below is claimed tested on physical hardware.

## Install

### Backend + dashboard (Python)
```bash
./start.sh        # Linux/macOS — venv + deps + Playwright Chromium + serve :8765
start.bat         # Windows equivalent (CI-not-hardware for the .bat path)
```
Requires Python 3.11+ (CI matrix: 3.11/3.12 × ubuntu/windows/macos,
`.github/workflows/ci.yml`). Data lives in `data/` (override
`VENOM_DATA_DIR`, `VENOM_DB_PATH`, `VENOM_ALLOWED_DIR`, `VENOM_PORT`).

### Companion (Go, local hands — optional)
| Platform | Package | Status |
|---|---|---|
| Linux amd64/arm64 | binary + `companion-go/packaging/install.sh` (user-local, SHA-256 verified, no root) | Built + VM-tested; laptop NOT TESTED |
| Debian/Ubuntu | `.deb` in `companion-go/dist/` | Built + inspected in VM; install on real distro NOT TESTED |
| Arch | `companion-go/packaging/PKGBUILD` | Script present; NOT TESTED on Arch hardware |
| Windows | NSIS script `companion-go/packaging/itachi-companion.nsi` + cross-compiled `.exe` | Cross-compile/vet only — runtime NOT TESTED (no Windows) |
| macOS | Cross-compiled binary (CI matrix darwin amd64/arm64) | Cross-compile only — runtime NOT TESTED, no signing/notarization |
| systemd (Linux) | `companion-go/packaging/itachi-companion.service` | Unit present; NOT TESTED on laptop |

Autostart is opt-in only (`--autostart enable`). Companion opens **no
listening port** (outbound long-poll only).

## Update

- **Companion:** local verified-update mechanism exists
  (`companion-go/update.go`): staged binary SHA-256 checked against
  `manifest.json` **before** touching the installed binary, previous
  binary kept as `<exe>.bak`, atomic rename swap, rollback restores
  `.bak`. This is checksum integrity, **not code signing** (no cert yet).
  There is **no update server / auto-update checker yet** — PARTIAL.
- **Backend:** update = replace code, keep `data/`. DB migrations are
  additive (`app/db.py`); config is env-driven. **Back up `data/` first**
  (below). Automatic update checker: MISSING.
- User data is preserved across updates; nothing deletes `data/` or
  `workspace_files/` automatically.

## Backup (before every update)

```bash
cp -a data "data-backup-$(date +%Y%m%d-%H%M%S)"     # simplest, server stopped
# or online SQLite backup while running:
python3 -c "import sqlite3; s=sqlite3.connect('data/venom.db'); d=sqlite3.connect('venom-backup.db'); s.backup(d); d.close()"
sha256sum venom-backup.db > venom-backup.db.sha256   # integrity manifest
```
Verify the mechanism any time: `python3 scripts/test_backup_restore.py`
(6/6 PASS on synthetic temp data, 2026-12-24: backup, checksum verify,
restore, tamper rejection, live-untouched, `.bak` rollback).
Scheduled/automatic backups: MISSING (manual only today).

## Restore / rollback

1. Stop the server. Keep the current DB as `data/venom.db.bak` (rollback point).
2. Verify backup checksum (`sha256sum -c`) — **never restore a backup
   whose checksum fails**; the test script proves a tampered backup is
   rejected and live data stays untouched.
3. Copy the verified backup to `data/venom.db`, start server, run Doctor.
4. If the restored version misbehaves: stop, copy `venom.db.bak` back.
- Companion rollback: restore `<exe>.bak` (mechanism in `update.go`).

## Uninstall (data preserved by default)

```bash
companion-go/packaging/uninstall.sh   # binary+autostart+unit; asks re config
```
Backend: stop server, delete the project folder **except** `data/` +
`workspace_files/` if you want to keep memory/files. Full removal =
delete those too (your explicit choice only). Companion config:
`~/.config/itachi-companion` (delete manually for full removal);
`--unpair` removes the stored token first.

## Diagnostics bundle

Doctor output (dashboard) is secret-redacted by design. For a support
bundle today: Doctor screenshot/text + `python3 scripts/measure_resources.py`
output + companion `--detect` JSON. One-click redacted bundle export:
MISSING (PARTIAL via Doctor). Never share `data/venom.db` or keys.
