"""ITACHI doctor — plain-words diagnostics (idea adapted from OpenSkydive's
`doctor` command; original implementation).

Run:  python -m app.doctor
API:  GET /api/doctor

Every check reports 🟢 green (ok) / 🟡 yellow (configuration required) /
🔴 red (broken/disconnected) / ⚪ grey (not tested). No secret value is ever
included — only presence booleans and counts.
"""
import importlib.util
import os
import platform
import shutil
import sys
import time
from pathlib import Path

from . import config, db

ICONS = {"green": "🟢", "yellow": "🟡", "red": "🔴", "grey": "⚪"}


def _check(name: str, status: str, detail: str, hint: str = "") -> dict:
    return {"name": name, "status": status, "icon": ICONS[status],
            "detail": detail, "hint": hint}


def _playwright_browser_present() -> bool:
    roots = []
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env:
        roots.append(Path(env))
    roots.append(Path.home() / ".cache" / "ms-playwright")
    for root in roots:
        try:
            if root.is_dir() and any(
                    p.name.startswith(("chromium", "firefox", "webkit"))
                    for p in root.iterdir()):
                return True
        except OSError:
            continue
    return False


def run_checks() -> dict:
    checks: list[dict] = []

    # Python + dependencies
    checks.append(_check(
        "Python", "green" if sys.version_info >= (3, 10) else "yellow",
        f"Python {platform.python_version()} on {platform.system()}"))
    missing = [m for m in ("fastapi", "uvicorn", "httpx", "pydantic",
                           "cryptography", "multipart")
               if importlib.util.find_spec(m) is None]
    checks.append(_check(
        "Backend dependencies", "red" if missing else "green",
        ("Missing: " + ", ".join(missing)) if missing
        else "fastapi/uvicorn/httpx/pydantic/cryptography installed",
        "pip install -r requirements.txt" if missing else ""))

    # Database writable (real query, no secret involved)
    try:
        db.init_db()
        db.row("SELECT COUNT(*) c FROM agents")
        writable = os.access(config.DB_PATH.parent, os.W_OK)
        checks.append(_check(
            "Database", "green" if writable else "red",
            f"SQLite at {config.DB_PATH} — readable"
            + (" and writable" if writable else " but NOT writable")))
    except Exception as e:  # noqa: BLE001 - doctor reports, never crashes
        checks.append(_check("Database", "red", f"Database error: {e}",
                             "Check VENOM_DATA_DIR permissions"))

    # AI providers
    provs = db.rows("SELECT id,name,enabled,health,base_url FROM providers")
    enabled = [p for p in provs if p["enabled"]]
    with_key = 0
    for p in enabled:
        keys = db.row("SELECT COUNT(*) c FROM provider_keys "
                      "WHERE provider_id=? AND enabled=1", (p["id"],))["c"]
        local = any(h in p["base_url"] for h in ("127.0.0.1", "localhost"))
        if keys or local:
            with_key += 1
    verified = [p for p in enabled if p["health"] == "ok"]
    if not provs:
        checks.append(_check("AI providers", "yellow",
                             "No AI provider configured yet — chat is BLOCKED, "
                             "tool commands still work",
                             "AI Model Manager → add Groq/Gemini free key → Self-test"))
    elif verified:
        checks.append(_check("AI providers", "green",
                             f"{len(verified)} verified · {len(enabled)} enabled · "
                             f"{with_key} with key/local"))
    elif with_key:
        checks.append(_check("AI providers", "grey",
                             f"{len(enabled)} enabled with key/local — not tested yet",
                             "Press Self-test in AI Model Manager"))
    else:
        checks.append(_check("AI providers", "yellow",
                             f"{len(enabled)} enabled but no API key saved",
                             "Paste a key in AI Model Manager (never in chat)"))

    # Fish Audio (one voice API)
    fish = db.row("SELECT id,encrypted_key,is_default FROM voice_profiles "
                  "WHERE provider='fish_audio' ORDER BY is_default DESC, "
                  "created_at DESC LIMIT 1")
    if not fish:
        checks.append(_check("Fish Audio (one voice API)", "yellow",
                             "No Fish Audio voice profile — browser voice fallback active",
                             "Voice Studio → add Fish Audio profile + key"))
    elif not fish["encrypted_key"]:
        checks.append(_check("Fish Audio (one voice API)", "yellow",
                             "Fish profile exists but no API key — synthesis BLOCKED",
                             "Paste Fish key in Voice Studio (never in chat)"))
    else:
        checks.append(_check("Fish Audio (one voice API)", "grey",
                             "Fish key saved (masked) — not verified by doctor; "
                             "doctor never spends API credit",
                             "Voice Studio → Test connection / Preview"))

    # Companion
    devices = db.rows("SELECT name,last_seen_at FROM devices")
    now = time.time()
    online = [d for d in devices
              if d["last_seen_at"] and now - d["last_seen_at"] < 90]
    if online:
        checks.append(_check("Arch companion", "green",
                             f"{online[0]['name']} polled recently — connected"))
    elif devices:
        checks.append(_check("Arch companion", "red",
                             f"{len(devices)} device(s) paired but companion offline",
                             "Run companion on the laptop when you choose"))
    else:
        checks.append(_check("Arch companion", "red",
                             "Laptop not connected — no device paired",
                             "PC Control → Pair device (only when you choose)"))

    # Playwright browser
    pw_module = importlib.util.find_spec("playwright") is not None
    pw_browser = _playwright_browser_present()
    if pw_module and pw_browser:
        checks.append(_check("Browser agent (Playwright)", "green",
                             "Playwright + Chromium present"))
    elif pw_module:
        checks.append(_check("Browser agent (Playwright)", "yellow",
                             "Playwright installed, Chromium binary not found",
                             "playwright install chromium"))
    else:
        checks.append(_check("Browser agent (Playwright)", "yellow",
                             "Playwright not installed — fetch/extract still works",
                             "pip install playwright && playwright install chromium"))

    # Vision OCR
    checks.append(_check(
        "Vision OCR (tesseract)",
        "green" if shutil.which("tesseract") else "grey",
        "tesseract present — local OCR available" if shutil.which("tesseract")
        else "tesseract not installed — vision falls back to metadata / AI provider",
        "" if shutil.which("tesseract") else "Arch: sudo pacman -S tesseract"))

    # Auth + exposure (presence only, never the token value)
    beyond_local = config.HOST not in ("127.0.0.1", "localhost")
    if config.AUTH_TOKEN:
        checks.append(_check("API auth token", "green",
                             "VENOM_AUTH_TOKEN is set (value never shown)"))
    elif beyond_local:
        checks.append(_check("API auth token", "red",
                             f"Bound to {config.HOST} WITHOUT auth token — "
                             "anyone on the network can control ITACHI",
                             "Set VENOM_AUTH_TOKEN before LAN exposure"))
    else:
        checks.append(_check("API auth token", "yellow",
                             "No auth token — fine on 127.0.0.1 only",
                             "Set VENOM_AUTH_TOKEN before LAN exposure"))
    checks.append(_check(
        "Network exposure", "yellow" if beyond_local else "green",
        f"Binding {config.HOST}:{config.PORT}"
        + (" (beyond localhost)" if beyond_local else " (localhost only)")))

    # Allowed dir + emergency stop
    checks.append(_check(
        "Allowed files directory",
        "green" if config.ALLOWED_DIR.is_dir() else "red",
        f"File/coding tools jailed to {config.ALLOWED_DIR}"))
    checks.append(_check(
        "Emergency stop",
        "red" if db.emergency_stopped() else "green",
        "ON — all tool execution blocked" if db.emergency_stopped() else "OFF"))

    summary = {s: sum(1 for c in checks if c["status"] == s)
               for s in ("green", "yellow", "red", "grey")}
    return {"checks": checks, "summary": summary,
            "note": "Doctor never prints secret values and never calls paid APIs."}


def main() -> int:
    result = run_checks()
    print("ITACHI doctor — plain-words diagnostics\n")
    for c in result["checks"]:
        print(f"{c['icon']} {c['name']}: {c['detail']}")
        if c["hint"]:
            print(f"   → {c['hint']}")
    s = result["summary"]
    print(f"\n🟢 {s['green']} ok · 🟡 {s['yellow']} config required · "
          f"🔴 {s['red']} problem · ⚪ {s['grey']} not tested")
    return 1 if s["red"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
