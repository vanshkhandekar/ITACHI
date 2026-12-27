"""httpx client construction that survives malformed proxy env vars.

0.4.6 fix (hardcore self-test): a NO_PROXY/no_proxy value containing a
bracketed IPv6 entry such as ``[::1],localhost`` makes httpx 0.29 raise
``InvalidURL: Invalid port: ':1]'`` at *client construction* time, so
every provider/Fish call died before any network I/O. Bracketed IPv6 is
a common NO_PROXY spelling (curl accepts it), so we sanitize it to the
bare address httpx accepts (``::1``) instead of crashing. Legitimate
HTTP(S)_PROXY settings are preserved; if construction still fails for
any other malformed env value, we fall back to ``trust_env=False``
(direct connection) rather than failing the user's request outright.
"""
import os
import re

import httpx

_BRACKETED = re.compile(r"^\[([0-9a-fA-F:]+)\](?::\d+)?$")


def sanitize_no_proxy(value: str) -> str:
    """Rewrite bracketed-IPv6 NO_PROXY entries to bare IPv6.

    ``[::1]`` / ``[::1]:8080`` -> ``::1`` (httpx cannot parse the
    bracketed form; dropping an explicit port widens the bypass to all
    ports for that loopback address, which is the safe direction).
    Other entries pass through untouched.
    """
    out = []
    for entry in (value or "").split(","):
        entry = entry.strip()
        if not entry:
            continue
        m = _BRACKETED.match(entry)
        out.append(m.group(1) if m else entry)
    return ",".join(out)


def _sanitize_env() -> None:
    for name in ("NO_PROXY", "no_proxy"):
        raw = os.environ.get(name)
        if raw and "[" in raw:
            os.environ[name] = sanitize_no_proxy(raw)


def async_client(**kwargs) -> httpx.AsyncClient:
    """httpx.AsyncClient with proxy-env sanitization + safe fallback."""
    _sanitize_env()
    try:
        return httpx.AsyncClient(**kwargs)
    except Exception:  # malformed proxy env must never kill a request
        kwargs["trust_env"] = False
        return httpx.AsyncClient(**kwargs)


def sync_client(**kwargs) -> httpx.Client:
    _sanitize_env()
    try:
        return httpx.Client(**kwargs)
    except Exception:
        kwargs["trust_env"] = False
        return httpx.Client(**kwargs)
