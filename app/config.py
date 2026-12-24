"""Central configuration. Everything is env-driven so VENOM can merge into
JARVIS without code edits: point VENOM_DB_PATH / SUPABASE_* at JARVIS infra,
set VENOM_AUTH_TOKEN='' to run behind JARVIS auth."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("VENOM_DATA_DIR", ROOT / "data"))
DB_PATH = Path(os.environ.get("VENOM_DB_PATH", DATA_DIR / "venom.db"))
# Tools (files/coding agents) may only touch this directory tree.
ALLOWED_DIR = Path(os.environ.get("VENOM_ALLOWED_DIR", ROOT / "workspace_files"))
# Optional bearer token for the dashboard API. Empty = disabled (local dev /
# merged behind JARVIS auth). Set it before exposing VENOM on a network.
AUTH_TOKEN = os.environ.get("VENOM_AUTH_TOKEN", "")
# Optional Supabase sync (never required; local SQLite is the source of truth).
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")
HOST = os.environ.get("VENOM_HOST", "127.0.0.1")
PORT = int(os.environ.get("VENOM_PORT", "8765"))

DATA_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_DIR.mkdir(parents=True, exist_ok=True)
