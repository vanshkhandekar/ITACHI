"""API-key encryption at rest (Fernet / AES-128-CBC+HMAC via `cryptography`).

Key source, in order: VENOM_SECRET_KEY env var (a Fernet key), else a
generated key file at data/.secret_key with 0600 permissions. Keys are never
returned to the frontend in full and never logged — only masked previews.
"""
import os
import re
import stat

from cryptography.fernet import Fernet, InvalidToken

from . import config

_fernet = None


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is not None:
        return _fernet
    env_key = os.environ.get("VENOM_SECRET_KEY", "")
    if env_key:
        _fernet = Fernet(env_key.encode())
        return _fernet
    key_file = config.DATA_DIR / ".secret_key"
    if key_file.exists():
        key = key_file.read_bytes().strip()
    else:
        key = Fernet.generate_key()
        key_file.write_bytes(key)
        os.chmod(key_file, stat.S_IRUSR | stat.S_IWUSR)
    _fernet = Fernet(key)
    return _fernet


def encrypt(plaintext: str) -> str:
    return _get_fernet().encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    try:
        return _get_fernet().decrypt(ciphertext.encode()).decode()
    except (InvalidToken, ValueError):
        return ""


def mask(secret: str) -> str:
    """Safe preview: first 3 + last 2 chars, e.g. 'gsk…a1'. Never the full key."""
    if not secret:
        return ""
    if len(secret) <= 6:
        return "•••"
    return f"{secret[:3]}…{secret[-2:]}"

_SECRET_PATTERNS = [
    (re.compile(r"(?i)(authorization\s*:\s*bearer\s+)\S+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|password|passwd|secret|token)\s*[:=]\s*[^\s,;\"']+"), r"\1=[REDACTED]"),
    (re.compile(r"\b(?:sk|gsk|ghp|github_pat|xox[baprs])[-_][A-Za-z0-9_\-]{8,}\b"), "[REDACTED]"),
    (re.compile(r"\bAIza[A-Za-z0-9_\-]{10,}\b"), "[REDACTED]"),
    (re.compile(r"\b[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b"), "[REDACTED-JWT]"),
]

def redact_text(text):
    """Redact credential-shaped values from logs/exports/diagnostics.
    Recursive for dict/list; dict keys naming secrets are fully redacted."""
    if isinstance(text, dict):
        return {k: ("[REDACTED]" if re.search(r"(?i)(api[_-]?key|password|secret|token|encrypted_key|authorization)", str(k)) and v else redact_text(v)) for k, v in text.items()}
    if isinstance(text, (list, tuple)):
        return [redact_text(v) for v in text]
    if not isinstance(text, str):
        return text
    out = text
    for pat, repl in _SECRET_PATTERNS:
        out = pat.sub(repl, out)
    return out
