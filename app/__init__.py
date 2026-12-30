"""ITACHI — personal AI operating system (internal codename: venom)."""
from pathlib import Path as _P
try:
    __version__ = (_P(__file__).resolve().parent.parent / "VERSION").read_text().strip()
except Exception:
    __version__ = "0.7.0"
