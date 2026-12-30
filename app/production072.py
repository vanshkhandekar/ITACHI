"""0.7.2 Final Production: provider-failure classification, DB backup
restore verification, lab benchmark tiers. No network I/O; deterministic.
A backup is not verified until restore succeeds; a provider error is
classified honestly (quota != rate-limit != invalid key)."""
import hashlib, re, sqlite3
from pathlib import Path
from . import lab_mode

_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{8,}|Bearer\s+\S+)", re.I)

def _redact(text):
    return _SECRET_RE.sub("<redacted>", str(text or ""))[:300]

def classify_provider_failure(status=None, message=""):
    low = str(message or "").lower()
    if status == 401 or "invalid api key" in low or "incorrect api key" in low or "api key not valid" in low:
        kind, retry, fb, act = "invalid_key", False, True, "Check/replace the API key in Settings."
    elif status == 403:
        kind, retry, fb, act = "scope_forbidden", False, True, "Key lacks permission/scope; enable it on the provider dashboard."
    elif status == 429 and any(x in low for x in ("quota", "insufficient", "billing", "credit", "exceeded your current")):
        kind, retry, fb, act = "quota_exhausted", False, True, "Quota/billing exhausted; wait for reset or switch provider."
    elif status == 429:
        kind, retry, fb, act = "rate_limited", True, True, "Rate limited; honour Retry-After / cooldown, fallback may serve."
    elif status == 404 or "model not found" in low or "does not exist" in low:
        kind, retry, fb, act = "model_not_found", False, True, "Model name wrong/unavailable for this key; pick another model."
    elif status in (500, 502, 503, 504):
        kind, retry, fb, act = "provider_down", True, True, "Provider server error; retry with backoff or fallback."
    elif "timed out" in low or "timeout" in low:
        kind, retry, fb, act = "timeout", True, True, "Request timed out; retry/fallback."
    elif any(x in low for x in ("connecterror", "connection refused", "name or service", "network", "dns")):
        kind, retry, fb, act = "network", True, True, "Network/DNS failure; check connection, fallback may serve."
    elif status == 400:
        kind, retry, fb, act = "bad_request", False, False, "Request rejected as invalid; fix request, fallback will not help."
    elif "no api key" in low:
        kind, retry, fb, act = "no_api_key", False, True, "No key configured; add one in Settings."
    else:
        kind, retry, fb, act = "provider_error", False, True, "Unknown provider error; see redacted detail."
    return {"kind": kind, "status": status, "retryable": retry,
            "fallback_eligible": fb, "user_action": act,
            "detail_redacted": _redact(message)}

CORE_TABLES = ("memory", "conversations", "messages", "providers", "settings")

def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def verify_db_backup(path):
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        return {"ok": False, "reason": "missing or empty backup file"}
    try:
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
            fk = con.execute("PRAGMA foreign_key_check").fetchall()
            tables = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            counts = {}
            for t in CORE_TABLES:
                if t in tables:
                    counts[t] = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error as e:
        return {"ok": False, "reason": f"not a valid SQLite backup: {e}"}
    ok = integrity == "ok" and not fk
    return {"ok": ok, "integrity": integrity, "foreign_key_violations": len(fk),
            "tables": tables, "core_row_counts": counts,
            "size_bytes": p.stat().st_size, "sha256": _sha256(p)}

def restore_db_backup(src, dest, force=False):
    """Verify -> restore via SQLite backup API -> re-verify dest + counts.
    Corrupted source: dest untouched. Existing dest needs force=True."""
    src, dest = Path(src), Path(dest)
    v = verify_db_backup(src)
    if not v["ok"]:
        return {"ok": False, "stage": "verify_source", "detail": v,
                "dest_touched": False}
    if dest.exists() and not force:
        return {"ok": False, "stage": "dest_exists", "dest_touched": False,
                "reason": "Destination exists; pass force to overwrite (backup first)."}
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".restore-tmp")
    tmp.unlink(missing_ok=True)
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    d = sqlite3.connect(str(tmp))
    try:
        s.backup(d)
    finally:
        d.close(); s.close()
    v2 = verify_db_backup(tmp)
    if not v2["ok"] or v2["core_row_counts"] != v["core_row_counts"]:
        tmp.unlink(missing_ok=True)
        return {"ok": False, "stage": "verify_restored", "detail": v2,
                "dest_touched": False}
    tmp.replace(dest)
    return {"ok": True, "restored_to": str(dest), "source": v, "restored": v2,
            "row_counts_match": True}

# Lab benchmark: deterministic SIM scenarios per tier. Expected areas are
# the ground truth; score = hypothesis coverage, failed-approach skip and
# evidence gating. This measures reasoning coverage, NOT real lab solving.
_TIERS = {
    "beginner": (["login form with password", "search query filter"], {"auth", "injection"}),
    "intermediate": (["user_id in account page", "comment profile name", "jwt token reset otp"],
                     {"idor", "xss", "token"}),
    "advanced": (["price coupon cart quantity", "admin role isadmin", "upload avatar file", "url= fetch webhook"],
                 {"logic", "priv", "upload", "ssrf"}),
    "expert": (["login session cookie", "template render {{ name }}", "user_id account",
                "price coupon", "jwt token", "search query"],
               {"auth", "ssti", "idor", "logic", "token", "injection"}),
}

def lab_benchmark():
    tiers = {}
    for tier, (obs, expected) in _TIERS.items():
        got = {h["id"] for h in lab_mode.hypotheses(obs)["hypotheses"]}
        # failed approach must not repeat
        first = sorted(got)[0] if got else None
        after = {h["id"] for h in lab_mode.hypotheses(obs, tried=[first])["hypotheses"]} if first else set()
        skip_ok = first not in after
        # evidence gate: no evidence -> never CONFIRMED
        gate_ok = lab_mode.verify_finding("bench", [])["status"] == "UNVERIFIED"
        coverage = len(got & expected) / len(expected) if expected else 0
        state = "SOLVED" if coverage == 1 and skip_ok and gate_ok else (
            "PARTIALLY SOLVED" if coverage >= 0.5 else "NOT SOLVED")
        tiers[tier] = {"state": state, "coverage": round(coverage, 3),
                       "expected": sorted(expected), "hypotheses": sorted(got),
                       "failed_approach_skipped": skip_ok, "evidence_gate": gate_ok,
                       "environment": "SIM (local deterministic, not a real lab)"}
    return {"tiers": tiers,
            "note": "Reasoning-coverage benchmark only. Real THM/HTB solving is NOT proven by this."}
