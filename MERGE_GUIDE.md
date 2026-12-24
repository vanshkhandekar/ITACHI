# Merging VENOM v1 into the existing JARVIS

**Precondition:** the JARVIS repo/zip must be provided — it was not available
when v1 was built, so nothing here has been merged or tested against real
JARVIS code yet. Do not push/deploy any of this without explicit approval.

## 1. What to copy
Copy into the JARVIS repo (adjust package name if JARVIS uses one):
- `app/` → e.g. `jarvis/venom/` (keep module names; fix relative imports if
  the package path changes — imports are relative, so a straight folder copy
  works).
- `static/` → JARVIS's static/PWA folder, or serve as-is (step 4).
- `companion/venom_companion.py` → wherever the Arch companion lives;
  retire/merge duplicate desktop-control code in favour of the allowlist.
- `tests/test_venom.py` → JARVIS test suite.
- Add to JARVIS requirements: `cryptography`, `edge-tts`, `python-multipart`
  (FastAPI/uvicorn/httpx/pydantic presumably already there).

## 2. Mount the backend (single service, no duplicate auth/DB)
Option A — VENOM becomes the backend: point JARVIS's entrypoint at
`app.main:app` and re-add any JARVIS-only routes.
Option B — mount inside JARVIS's FastAPI app:
```python
from venom.app.main import app as venom_app
jarvis_app.mount("/venom", venom_app)   # dashboard at /venom/, API at /venom/api/…
```
Note: the dashboard JS calls absolute `/api/...` paths — under a sub-path
mount, either serve VENOM at root or add a path-prefix rewrite. Root is
simpler; prefer Option A or a reverse-proxy path strip.

**Auth:** leave `VENOM_AUTH_TOKEN` empty and let JARVIS auth guard the
routes (VENOM's middleware then no-ops). Do not create a second user table.
Companion endpoints keep their device-token auth either way.

## 3. Database mapping (no duplicates)
VENOM's only persistence surface is `app/db.py`. Two paths:
- **Keep SQLite** for VENOM config (providers/keys/voices/agents) and point
  memory at JARVIS's existing Supabase memory table via
  `supabase_adapter.py` (set `SUPABASE_URL`/`SUPABASE_KEY` to JARVIS's
  project; rename `venom_memory` to the existing table if columns match:
  id/kind/title/content/tags/created_at/updated_at).
- **Full Postgres:** apply `supabase/schema.sql` (creates `venom_*` tables,
  RLS enabled) and re-implement `db.py` functions against it — same table
  and column names, routes unchanged.
Never duplicate JARVIS's auth/users table; VENOM has none by design.
Existing Groq/Gemini keys from JARVIS env should be entered once via the
dashboard (they become encrypted at rest) — do not commit them anywhere.

## 4. PWA merge
VENOM's `static/` is a complete PWA (manifest + service worker). If JARVIS
already has a PWA shell, keep one manifest/service worker: merge VENOM's
sections into JARVIS's shell or replace the shell with VENOM's and port
JARVIS-only screens. Two service workers on one origin will fight — keep one.

## 5. Companion pairing
Dashboard → Devices → Pair → token (shown once, hash stored). On Arch:
`python3 venom_companion.py --server https://<jarvis-host> --token <token>`.
For cloud backend + home laptop, the laptop only needs outbound HTTPS
(polling) — no inbound ports. Optional tools: `wpctl` (WirePlumber) or
`pactl`, `brightnessctl`, `nmcli`, `bluetoothctl`, `playerctl`,
`grim`/`spectacle`, `kdotool` (KDE Wayland windows), `tesseract` (OCR).

## 6. Env vars
`VENOM_HOST/PORT`, `VENOM_AUTH_TOKEN` (empty behind JARVIS auth),
`VENOM_SECRET_KEY` (Fernet key — put in hosting secrets, not git),
`VENOM_DB_PATH`, `VENOM_ALLOWED_DIR`, `SUPABASE_URL`, `SUPABASE_KEY`.
Generate a secret key: `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

## 7. Verify after merge
`.venv/bin/python -m pytest tests/ -q` (12 tests), boot, `/api/health`,
add Groq+Gemini, test-connection + test-model on both, voice preview,
pair companion, queue `system_stats`, confirm result + audit log.
