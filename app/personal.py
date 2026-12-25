"""Personal AI controls (Unified Step 3a, §5): memory inspect/edit/delete,
retention policy, explicit/approved-only extraction, dashboard
notifications, custom instructions, conversation search, and honest
calendar/email integration status.

Memory is never saved indiscriminately: extraction modes are
- off:      nothing is extracted, ever;
- explicit: only explicit "remember ..." phrases are saved directly;
- approved: extracted facts wait as candidates until the user approves.
Default is "approved".
"""
import json
import os
import re

from . import db

EXTRACTION_MODES = ("off", "explicit", "approved")
DEFAULT_RETENTION = {"auto_expire_days": 0, "extraction_mode": "approved"}


# ------------------------------------------------------------------ memory
def retention_policy() -> dict:
    raw = db.get_setting("memory_retention", "")
    try:
        stored = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        stored = {}
    policy = {**DEFAULT_RETENTION, **stored}
    if policy["extraction_mode"] not in EXTRACTION_MODES:
        policy["extraction_mode"] = "approved"
    return policy


def set_retention_policy(updates: dict) -> dict:
    policy = retention_policy()
    if "auto_expire_days" in updates and updates["auto_expire_days"] is not None:
        days = int(updates["auto_expire_days"])
        if days < 0:
            raise ValueError("auto_expire_days cannot be negative (0 = never)")
        policy["auto_expire_days"] = days
    if updates.get("extraction_mode") is not None:
        if updates["extraction_mode"] not in EXTRACTION_MODES:
            raise ValueError(f"extraction_mode must be one of {EXTRACTION_MODES}")
        policy["extraction_mode"] = updates["extraction_mode"]
    db.set_setting("memory_retention", json.dumps(policy))
    return policy


def run_retention(now_ts: float | None = None) -> dict:
    """Delete expired memory: per-entry expires_at, plus entries older
    than auto_expire_days. Pinned entries never auto-expire."""
    now_ts = now_ts if now_ts is not None else db.now()
    policy = retention_policy()
    expired = db.rows(
        "SELECT id,title FROM memory WHERE pinned=0 AND expires_at IS NOT NULL "
        "AND expires_at<=?", (now_ts,))
    aged = []
    if policy["auto_expire_days"] > 0:
        cutoff = now_ts - policy["auto_expire_days"] * 86400
        aged = db.rows(
            "SELECT id,title FROM memory WHERE pinned=0 AND updated_at<? "
            "AND (expires_at IS NULL OR expires_at>?)", (cutoff, now_ts))
    doomed = {r["id"]: r["title"] for r in expired + aged}
    for mid in doomed:
        db.execute("DELETE FROM memory WHERE id=?", (mid,))
    if doomed:
        db.log("info", "memory",
               f"Retention removed {len(doomed)} expired entries")
    return {"removed": len(doomed), "titles": list(doomed.values()),
            "policy": policy}


_EXPLICIT_RE = re.compile(
    r"^\s*(?:hey\s+itachi[, ]*)?(?:please\s+)?"
    r"(?:remember|yaad\s+rakh(?:o|na)?|note\s+kar(?:o|na)?)\b[:\s]+(.+)$",
    re.I | re.S)
_FACT_PATTERNS = [
    (re.compile(r"\bmy\s+([a-z][a-z ]{1,30}?)\s+is\s+([^.!?\n]{2,80})", re.I),
     "fact"),
    (re.compile(r"\bi\s+(?:prefer|like|love)\s+([^.!?\n]{2,80})", re.I),
     "preference"),
    (re.compile(r"\bi\s+(?:hate|dislike|don't\s+like)\s+([^.!?\n]{2,80})",
                re.I), "preference"),
    (re.compile(r"\bmera\s+([a-z][a-z ]{1,30}?)\s+hai\s+([^.!?\n]{2,80})",
                re.I), "fact"),
]


def extract_candidates(text: str) -> list[dict]:
    """Deterministic extraction (no LLM): explicit remember-phrases and a
    small set of first-person fact/preference patterns. Returns candidate
    dicts; saving depends on the extraction mode."""
    text = (text or "").strip()
    if not text:
        return []
    m = _EXPLICIT_RE.match(text)
    if m:
        fact = m.group(1).strip()
        return [{"title": fact[:80], "content": fact, "kind": "fact",
                 "tags": "explicit", "explicit": True}]
    out, seen = [], set()
    for pattern, kind in _FACT_PATTERNS:
        for match in pattern.finditer(text):
            groups = [g.strip() for g in match.groups() if g]
            content = match.group(0).strip()
            if content.lower() in seen:
                continue
            seen.add(content.lower())
            title = (" ".join(groups))[:80] if groups else content[:80]
            out.append({"title": title, "content": content, "kind": kind,
                        "tags": "extracted", "explicit": False})
    return out[:10]


def save_memory(title: str, content: str = "", kind: str = "fact",
                tags: str = "", source: str = "manual",
                expires_at: float | None = None, pinned: bool = False) -> dict:
    mid = db.new_id()
    db.execute(
        "INSERT INTO memory(id,kind,title,content,tags,created_at,updated_at,"
        "source,expires_at,pinned) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (mid, kind, title, content, tags, db.now(), db.now(), source,
         expires_at, int(pinned)))
    return db.row("SELECT * FROM memory WHERE id=?", (mid,))


def extract_and_store(text: str, source: str = "chat") -> dict:
    """Apply the extraction policy to one piece of text."""
    policy = retention_policy()
    mode = policy["extraction_mode"]
    if mode == "off":
        return {"mode": mode, "saved": [], "pending": [],
                "note": "Memory extraction is OFF — nothing was saved."}
    candidates = extract_candidates(text)
    saved, pending = [], []
    for cand in candidates:
        if mode == "explicit" and cand["explicit"]:
            saved.append(save_memory(
                cand["title"], cand["content"], cand["kind"], cand["tags"],
                source=f"explicit:{source}"))
        elif mode == "explicit":
            continue  # non-explicit facts are never saved in explicit mode
        else:  # approved: queue for the user, save nothing yet
            cid = db.new_id()
            db.execute(
                "INSERT INTO memory_candidates(id,title,content,kind,tags,"
                "source,status,created_at) VALUES(?,?,?,?,?,?,'pending',?)",
                (cid, cand["title"], cand["content"], cand["kind"],
                 cand["tags"], source, db.now()))
            pending.append(db.row(
                "SELECT * FROM memory_candidates WHERE id=?", (cid,)))
    return {"mode": mode, "saved": saved, "pending": pending,
            "note": ("Saved explicit memory." if saved else
                     "Queued for your approval — nothing saved yet."
                     if pending else
                     "No explicit fact found — nothing saved.")}


def decide_candidate(cid: str, approve: bool) -> dict:
    cand = db.row("SELECT * FROM memory_candidates WHERE id=?", (cid,))
    if not cand:
        raise ValueError("Candidate not found")
    if cand["status"] != "pending":
        raise ValueError(f"Candidate already {cand['status']}")
    db.execute("UPDATE memory_candidates SET status=?, decided_at=? WHERE id=?",
               ("approved" if approve else "rejected", db.now(), cid))
    saved = None
    if approve:
        saved = save_memory(cand["title"], cand["content"], cand["kind"],
                            cand["tags"], source=f"approved:{cand['source']}")
    return {"candidate": db.row(
        "SELECT * FROM memory_candidates WHERE id=?", (cid,)),
        "saved_memory": saved}


def memory_context(limit: int = 8) -> str:
    """Small recall block shared with providers (subject to gateway
    share_context + per-provider data_sharing). Pinned + recent first."""
    rows = db.rows(
        "SELECT title,content,kind FROM memory "
        "WHERE expires_at IS NULL OR expires_at>? "
        "ORDER BY pinned DESC, updated_at DESC LIMIT ?", (db.now(), limit))
    if not rows:
        return ""
    lines = [f"- ({r['kind']}) {r['title']}: {r['content'][:200]}"
             for r in rows]
    return "What ITACHI remembers about the user:\n" + "\n".join(lines)


# -------------------------------------------------------- custom instructions
def custom_instructions() -> dict:
    raw = db.get_setting("custom_instructions", "")
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        data = {}
    return {"text": data.get("text", ""),
            "enabled": bool(data.get("enabled", True)) and bool(data.get("text"))}


def set_custom_instructions(text: str, enabled: bool = True) -> dict:
    db.set_setting("custom_instructions",
                   json.dumps({"text": (text or "")[:4000],
                               "enabled": bool(enabled)}))
    return custom_instructions()


def context_block() -> str:
    """Shared context injected into chat: custom instructions + memory
    recall. The gateway strips this per-provider when sharing is off."""
    parts = []
    ci = custom_instructions()
    if ci["enabled"]:
        parts.append("User's custom instructions (follow these):\n"
                     + ci["text"])
    mem = memory_context()
    if mem:
        parts.append(mem)
    return "\n\n".join(parts)


# ------------------------------------------------------------- notifications
def notify(title: str, body: str = "", kind: str = "reminder",
           task_id: str | None = None) -> dict:
    nid = db.new_id()
    db.execute(
        "INSERT INTO notifications(id,kind,title,body,task_id,status,"
        "created_at) VALUES(?,?,?,?,?,'unread',?)",
        (nid, kind, title, body, task_id, db.now()))
    return db.row("SELECT * FROM notifications WHERE id=?", (nid,))


def list_notifications(status: str = "", limit: int = 50) -> dict:
    if status:
        items = db.rows(
            "SELECT * FROM notifications WHERE status=? "
            "ORDER BY created_at DESC LIMIT ?", (status, min(limit, 200)))
    else:
        items = db.rows("SELECT * FROM notifications ORDER BY created_at DESC "
                        "LIMIT ?", (min(limit, 200),))
    unread = db.row("SELECT COUNT(*) c FROM notifications "
                    "WHERE status='unread'")["c"]
    return {"notifications": items, "unread": unread}


def set_notification_status(nid: str, status: str) -> dict:
    if status not in ("read", "dismissed", "unread"):
        raise ValueError("status must be read|dismissed|unread")
    if not db.row("SELECT id FROM notifications WHERE id=?", (nid,)):
        raise ValueError("Notification not found")
    db.execute("UPDATE notifications SET status=?, read_at=? WHERE id=?",
               (status, db.now() if status == "read" else None, nid))
    return db.row("SELECT * FROM notifications WHERE id=?", (nid,))


# ------------------------------------------------------- conversation search
def search_conversations(q: str, agent_id: str = "", limit: int = 50) -> list[dict]:
    like = f"%{q}%"
    if agent_id:
        return db.rows(
            "SELECT * FROM conversations WHERE content LIKE ? AND agent_id=? "
            "ORDER BY created_at DESC LIMIT ?",
            (like, agent_id, min(limit, 200)))
    return db.rows(
        "SELECT * FROM conversations WHERE content LIKE ? "
        "ORDER BY created_at DESC LIMIT ?", (like, min(limit, 200)))


# ---------------------------------------------------- calendar/email honesty
def integration_status(name: str) -> dict:
    """Calendar/email are NOT connected integrations. Report the real
    state plainly: status is always "disconnected" (never a
    placeholder like "awaiting_implementation" that reads as a
    half-connected state), and no data is ever faked or read.
    Environment credentials being present does not connect anything.
    """
    name = (name or "").strip().lower()
    env_keys = {"calendar": ("VENOM_CALENDAR_ICS_URL", "VENOM_CALENDAR_TOKEN"),
                "email": ("VENOM_EMAIL_IMAP_HOST", "VENOM_EMAIL_ADDRESS")}
    if name not in env_keys:
        raise ValueError(
            f"Unknown integration '{name}'; expected calendar or email")
    configured = any(os.environ.get(k) for k in env_keys[name])
    if configured:
        detail = (f"{name.capitalize()} is disconnected: credentials "
                  "are present in the environment, but no "
                  f"{name} integration is connected, so ITACHI does "
                  f"not read your {name}. Reminders/tasks work "
                  "locally meanwhile.")
    else:
        detail = (f"{name.capitalize()} is disconnected: no {name} "
                  "integration is configured, so ITACHI does not "
                  f"read your {name}. Reminders/tasks work locally "
                  "meanwhile.")
    return {"integration": name, "configured": configured,
            "connected": False, "implemented": False,
            "status": "disconnected", "detail": detail}
