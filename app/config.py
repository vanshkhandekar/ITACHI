"""Central configuration. Everything is env-driven so VENOM can merge into
JARVIS without code edits: point VENOM_DB_PATH / SUPABASE_* at JARVIS infra.

Security defaults (0.4.2):
- VENOM_AUTH_TOKEN empty is only acceptable on a loopback bind. A
  non-loopback bind without a token fails closed at startup
  (validate_bind_safety) and non-loopback clients are refused by the
  API middleware even if the server was bound some other way.
- Cyber/pentest targets that resolve to loopback/private addresses are
  refused unless VENOM_ALLOW_LOCAL_LAB_TARGETS=1 is set explicitly for
  authorized local-lab testing. Self-signed lab TLS additionally needs
  VENOM_ALLOW_LAB_SELF_SIGNED_TLS=1. Both are read dynamically so they
  can never be silently baked in by an import-time default.
"""
import ipaddress
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("VENOM_DATA_DIR", ROOT / "data"))
DB_PATH = Path(os.environ.get("VENOM_DB_PATH", DATA_DIR / "venom.db"))
# Tools (files/coding agents) may only touch this directory tree.
ALLOWED_DIR = Path(os.environ.get("VENOM_ALLOWED_DIR", ROOT / "workspace_files"))
# Bearer token for the dashboard API. Required for any non-loopback bind.
AUTH_TOKEN = os.environ.get("VENOM_AUTH_TOKEN", "")
# Optional Supabase sync (never required; local SQLite is the source of truth).
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")
HOST = os.environ.get("VENOM_HOST", "127.0.0.1")
PORT = int(os.environ.get("VENOM_PORT", "8765"))

DATA_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_DIR.mkdir(parents=True, exist_ok=True)


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes")


def allow_local_lab_targets() -> bool:
    """Explicit opt-in: cyber/pentest may contact loopback/private
    targets (authorized localhost/lab tests only). Metadata, multicast
    and reserved addresses stay blocked even with this on."""
    return _env_flag("VENOM_ALLOW_LOCAL_LAB_TARGETS")


def allow_lab_self_signed_tls() -> bool:
    """Explicit opt-in, on top of the local-lab flag: accept self-signed
    TLS on lab targets. Never applies to public targets."""
    return _env_flag("VENOM_ALLOW_LAB_SELF_SIGNED_TLS")


def allowed_hosts() -> set:
    """Extra Host-header values accepted by the API (e.g. a LAN
    hostname when bound beyond loopback WITH a token)."""
    return {h.strip().lower().rstrip(".") for h in
            os.environ.get("VENOM_ALLOWED_HOSTS", "").split(",")
            if h.strip()}


def is_loopback_host(host: str) -> bool:
    h = (host or "").strip().strip("[]").lower().rstrip(".")
    if h in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def validate_bind_safety(host: str | None = None,
                         token: str | None = None) -> None:
    """Fail closed: refuse to start exposed without auth. Raises
    RuntimeError; callers must not catch-and-continue."""
    host = HOST if host is None else host
    token = AUTH_TOKEN if token is None else token
    if not is_loopback_host(host) and not (token or "").strip():
        raise RuntimeError(
            f"Refusing to start: VENOM_HOST={host!r} is not loopback but "
            "VENOM_AUTH_TOKEN is empty. Set a strong VENOM_AUTH_TOKEN "
            "before exposing ITACHI beyond this machine, or bind "
            "127.0.0.1.")
