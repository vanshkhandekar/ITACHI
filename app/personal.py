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
import imaplib
import ipaddress
import json
import os
import re
import socket
import ssl
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urljoin, urlparse, urlunparse

import httpx

from . import crypto, db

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


# ---------------------------------------------------- calendar/email connect
"""Calendar (Google ICS secret URL and/or Google OAuth client) and email
(IMAP) connect options.

Honesty rules, same as the rest of ITACHI:
- Nothing is "connected" until the user enters settings AND a live test
  connection succeeds. Configured-but-untested stays "disconnected".
- Secrets (ICS secret URL, OAuth client secret + refresh token, IMAP app
  password) are Fernet-encrypted at rest via app.crypto (same store as
  provider API keys), are never returned by any API (masked/bullet
  previews only), never logged, and never written to the repo.
- Every outbound connection goes through the SSRF/private-host guard
  below: all DNS answers are validated and the socket is pinned to a
  validated IP (TLS SNI / certificate hostname stay the real hostname),
  mirroring app.cyber.resolve_validated/connect_pinned. Cloud metadata
  addresses are blocked unconditionally. A deliberate LAN calendar/mail
  server needs VENOM_ALLOW_PRIVATE_FETCH=1 (same opt-in as
  app.browser_agent / app.tools); metadata stays blocked even then.
- Local notes/reminders/memory keep working with no integration at all.
"""
INTEGRATION_TIMEOUT_S = 10.0
_MAX_ICS_BYTES = 2_000_000
_METADATA_IPS = {ipaddress.ip_address(a) for a in
                 ("169.254.169.254", "169.254.170.2", "fd00:ec2::254",
                  "100.100.100.200")}
_CAL_KEY = "integration_calendar"
_EMAIL_KEY = "integration_email"


class IntegrationError(ValueError):
    """User-facing integration failure (message is safe to show/log:
    it never contains a secret value)."""


def _allow_private_fetch() -> bool:
    return os.environ.get("VENOM_ALLOW_PRIVATE_FETCH") == "1"


def _stored(key: str) -> dict:
    try:
        raw = db.get_setting(key, "")
    except Exception:  # DB not initialised yet — treat as unconfigured
        return {}
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _save_stored(key: str, data: dict) -> None:
    db.set_setting(key, json.dumps(data))


def _enc(value: str) -> str:
    return crypto.encrypt(value) if value else ""


def _dec(value: str) -> str:
    return crypto.decrypt(value) if value else ""


def _clean_host(host: str, what: str = "Host") -> str:
    host = (host or "").strip().strip("[]").lower().rstrip(".")
    if not host or any(c.isspace() for c in host) or "/" in host \
            or "@" in host or ":" in host and _try_ip(host) is None:
        raise IntegrationError(f"{what} is not a valid host name.")
    # Ambiguous numeric forms (2130706433, 0x7f000001, 0177.0.0.1) are
    # parsed differently by different stacks: refuse outright (cyber.py).
    if re.fullmatch(r"(0[xX][0-9a-fA-F]+|\d+)(\.(0[xX][0-9a-fA-F]+|\d+))*",
                    host) and _try_ip(host) is None:
        raise IntegrationError(f"{what} '{host}' is an ambiguous numeric "
                               "address — use a normal host name.")
    if not _allow_private_fetch():
        if host == "localhost" or host.endswith((".local", ".internal",
                                                 ".lan")):
            raise IntegrationError(
                f"Refused: '{host}' is a local host name. Set "
                "VENOM_ALLOW_PRIVATE_FETCH=1 only for a deliberate LAN "
                "calendar/mail server.")
        ip = _try_ip(host)
        if ip is not None and _ip_block_reason(ip):
            raise IntegrationError(
                f"Refused: '{host}' is a {_ip_block_reason(ip)}. Set "
                "VENOM_ALLOW_PRIVATE_FETCH=1 only for a deliberate LAN "
                "calendar/mail server.")
    return host


def _try_ip(host: str):
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _ip_block_reason(ip) -> str:
    """'' if the address may be contacted under current policy
    (mirrors app.cyber._ip_block_reason)."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip in _METADATA_IPS:
        return "cloud metadata address"
    if ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return "multicast/reserved/unspecified address"
    if ip.is_global:
        return ""
    if _allow_private_fetch() and (ip.is_loopback or ip.is_private):
        return ""
    return "non-public address (loopback/private/link-local)"


def resolve_public_host(host: str, port: int) -> list:
    """Resolve ALL addresses for host and validate every one.

    DNS-rebinding defence: if ANY answer is blocked the whole name is
    refused, and callers connect to one of these exact IPs (pinning)
    instead of re-resolving."""
    host = _clean_host(host)
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as e:
        raise IntegrationError(f"DNS resolution failed for {host}: {e}")
    ips = []
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if ip not in ips:
            ips.append(ip)
    if not ips:
        raise IntegrationError(f"DNS resolution returned no addresses "
                               f"for {host}.")
    for ip in ips:
        reason = _ip_block_reason(ip)
        if reason:
            raise IntegrationError(
                f"Refused {host} -> {ip}: {reason}. No network call "
                "was made. Set VENOM_ALLOW_PRIVATE_FETCH=1 only for a "
                "deliberate LAN calendar/mail server.")
    return ips


def _pinned_request(method: str, url: str, timeout: float,
                    headers: dict | None = None, data: dict | None = None,
                    max_bytes: int = _MAX_ICS_BYTES):
    """HTTPS request to a validated, IP-pinned host (redirects followed
    manually for GET, each hop re-validated; https->http never followed).
    Returns (status_code, body_bytes). The URL may carry a secret (ICS
    private address) — it is never logged or put in an error message."""
    current = url
    for _hop in range(4):
        u = urlparse(current)
        if u.scheme != "https":
            raise IntegrationError("Only https:// URLs are allowed for "
                                   "calendar connections.")
        host = _clean_host(u.hostname or "", "Calendar host")
        try:
            port = u.port or 443
        except ValueError:
            raise IntegrationError("Calendar URL has an invalid port.")
        ips = resolve_public_host(host, port)
        ip = ips[0]
        pinned_host = f"[{ip}]" if ip.version == 6 else str(ip)
        pinned = urlunparse(u._replace(netloc=f"{pinned_host}:{port}",
                                       fragment=""))
        hdrs = {"User-Agent": "ITACHI-Calendar/0.5.10",
                "Host": host if port == 443 else f"{host}:{port}"}
        hdrs.update(headers or {})
        hdrs["Host"] = host if port == 443 else f"{host}:{port}"
        try:
            with httpx.Client(timeout=timeout, follow_redirects=False,
                              trust_env=False) as client:
                with client.stream(
                        method, pinned, headers=hdrs, data=data,
                        extensions={"sni_hostname": host}) as resp:
                    body = b""
                    for chunk in resp.iter_bytes():
                        body += chunk
                        if len(body) > max_bytes:
                            raise IntegrationError(
                                "Calendar response is too large "
                                f"(over {max_bytes // 1_000_000} MB) — "
                                "refused.")
                    status, resp_headers = resp.status_code, resp.headers
        except IntegrationError:
            raise
        except httpx.TimeoutException:
            raise IntegrationError(
                f"Calendar host {host} timed out after "
                f"{int(timeout)}s — check the connection and retry.")
        except httpx.HTTPError as e:
            raise IntegrationError(
                f"Could not reach calendar host {host}: "
                f"{crypto.redact_text(str(e))[:200]}")
        if status in (301, 302, 303, 307, 308) and method == "GET":
            loc = resp_headers.get("location", "")
            if not loc:
                return status, body
            nxt = urljoin(current, loc)
            if urlparse(nxt).scheme != "https":
                raise IntegrationError(
                    "Calendar URL redirected away from https — not "
                    "followed.")
            current = nxt
            continue
        return status, body
    raise IntegrationError("Calendar URL redirected too many times.")


# ---------------------------------------------------------------- calendar
def _calendar_config() -> dict:
    """Effective calendar config: saved settings first, environment as
    fallback. Secret values stay in this dict only — views mask them."""
    s = _stored(_CAL_KEY)
    ics_url = _dec(s.get("ics_url_enc", "")) or \
        os.environ.get("VENOM_CALENDAR_ICS_URL", "").strip()
    client_id = s.get("google_client_id", "") or \
        os.environ.get("VENOM_GOOGLE_CLIENT_ID", "").strip()
    client_secret = _dec(s.get("google_client_secret_enc", "")) or \
        os.environ.get("VENOM_GOOGLE_CLIENT_SECRET", "").strip()
    refresh = _dec(s.get("google_refresh_token_enc", "")) or \
        os.environ.get("VENOM_GOOGLE_REFRESH_TOKEN", "").strip()
    source = "settings" if (s.get("ics_url_enc") or
                            s.get("google_client_id")) else \
        "environment" if (ics_url or client_id or
                          os.environ.get("VENOM_CALENDAR_TOKEN")) else "none"
    return {"ics_url": ics_url, "google_client_id": client_id,
            "google_client_secret": client_secret,
            "google_refresh_token": refresh,
            "google_calendar_id": s.get("google_calendar_id") or "primary",
            "source": source, "stored": s}


def calendar_settings_view() -> dict:
    cfg = _calendar_config()
    host = urlparse(cfg["ics_url"]).hostname or "" if cfg["ics_url"] else ""
    return {
        "source": cfg["source"],
        "has_ics_url": bool(cfg["ics_url"]),
        "ics_host": host,
        "ics_url_masked": (f"https://{host}/…(secret link saved)"
                           if host else ""),
        "google_client_id_masked": crypto.mask(cfg["google_client_id"]),
        "has_google_client_secret": bool(cfg["google_client_secret"]),
        "has_google_refresh_token": bool(cfg["google_refresh_token"]),
        "google_calendar_id": cfg["google_calendar_id"],
    }


def save_calendar_settings(updates: dict) -> dict:
    """Save calendar settings. Blank secret fields keep the saved value;
    clear_ics_url / clear_oauth remove them. Saving always clears the
    verified state — run Test connection again to reconnect."""
    s = _stored(_CAL_KEY)
    if updates.get("clear_ics_url"):
        s.pop("ics_url_enc", None)
    elif (updates.get("ics_url") or "").strip():
        url = updates["ics_url"].strip()
        u = urlparse(url)
        if u.scheme != "https" or not u.hostname:
            raise IntegrationError(
                "ICS URL must be an https:// link (Google Calendar > "
                "Settings > Integrate calendar > Secret address in "
                "iCal format).")
        if u.username or u.password:
            raise IntegrationError("ICS URL must not contain a user "
                                   "name/password.")
        _clean_host(u.hostname, "Calendar host")
        s["ics_url_enc"] = _enc(url)
    if updates.get("clear_oauth"):
        for k in ("google_client_id", "google_client_secret_enc",
                  "google_refresh_token_enc"):
            s.pop(k, None)
    else:
        if updates.get("google_client_id") is not None and \
                str(updates["google_client_id"]).strip():
            s["google_client_id"] = \
                str(updates["google_client_id"]).strip()[:300]
        if (updates.get("google_client_secret") or "").strip():
            s["google_client_secret_enc"] = _enc(
                updates["google_client_secret"].strip())
        if (updates.get("google_refresh_token") or "").strip():
            s["google_refresh_token_enc"] = _enc(
                updates["google_refresh_token"].strip())
    if updates.get("google_calendar_id") is not None:
        s["google_calendar_id"] = \
            str(updates["google_calendar_id"]).strip()[:300] or "primary"
    for k in ("last_verified_at", "last_test_ok", "last_test_summary",
              "last_test_error"):
        s.pop(k, None)
    _save_stored(_CAL_KEY, s)
    db.log("info", "integrations",
           "Calendar settings saved (not verified yet)")
    return integration_status("calendar")


def disconnect_calendar() -> dict:
    db.execute("DELETE FROM settings WHERE key=?", (_CAL_KEY,))
    db.log("info", "integrations", "Calendar settings removed")
    return integration_status("calendar")


def _ics_unescape(text: str) -> str:
    return (text.replace("\\n", "\n").replace("\\N", "\n")
            .replace("\\,", ",").replace("\\;", ";")
            .replace("\\\\", "\\").strip())


def _parse_ics_dt(value: str, params: dict):
    value = value.strip()
    tz = timezone.utc
    tzid = params.get("TZID", "")
    if tzid:
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(tzid)
        except Exception:
            tz = timezone.utc
    try:
        if re.fullmatch(r"\d{8}", value):
            return datetime.strptime(value, "%Y%m%d").replace(tzinfo=tz), True
        if value.endswith("Z"):
            return datetime.strptime(
                value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc), False
        return datetime.strptime(value, "%Y%m%dT%H%M%S").replace(
            tzinfo=tz), False
    except ValueError:
        return None, False


def _rrule_next(start: datetime, rrule: str, after: datetime,
                limit: int = 400):
    """Next occurrence of a simple RRULE at/after `after`, or None.
    Supports FREQ=DAILY/WEEKLY/MONTHLY/YEARLY with INTERVAL/COUNT/UNTIL
    (BYDAY etc. are not expanded — the base DTSTART is still honoured)."""
    parts = dict(p.split("=", 1) for p in rrule.split(";") if "=" in p)
    freq = parts.get("FREQ", "").upper()
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return None
    try:
        interval = max(1, int(parts.get("INTERVAL", "1")))
        count = int(parts["COUNT"]) if "COUNT" in parts else None
    except ValueError:
        return None
    until = None
    if "UNTIL" in parts:
        until, _ = _parse_ics_dt(parts["UNTIL"], {})
    cur, n = start, 0
    while n < limit:
        if count is not None and n >= count:
            return None
        if until is not None and cur > until:
            return None
        if cur >= after:
            return cur
        n += 1
        if freq == "DAILY":
            cur += timedelta(days=interval)
        elif freq == "WEEKLY":
            cur += timedelta(weeks=interval)
        elif freq == "MONTHLY":
            month = cur.month - 1 + interval
            year = cur.year + month // 12
            month = month % 12 + 1
            day = min(cur.day, [31, 29 if year % 4 == 0 and
                                (year % 100 != 0 or year % 400 == 0)
                                else 28, 31, 30, 31, 30, 31, 31, 30, 31,
                                30, 31][month - 1])
            cur = cur.replace(year=year, month=month, day=day)
        else:
            try:
                cur = cur.replace(year=cur.year + interval)
            except ValueError:  # Feb 29 -> Feb 28
                cur = cur.replace(year=cur.year + interval, day=28)
    return None


def parse_ics_upcoming(text: str, now: datetime | None = None,
                       limit: int = 10) -> list[dict]:
    """Parse an ICS calendar and return upcoming events (soonest first).
    Pure function — unit-tested without any network."""
    now = now or datetime.now(timezone.utc)
    unfolded = re.sub(r"\r?\n[ \t]", "", text or "")
    events, cur = [], None
    for line in unfolded.splitlines():
        line = line.strip()
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT" and cur is not None:
            events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            name_params, value = line.split(":", 1)
            bits = name_params.split(";")
            params = dict(b.split("=", 1) for b in bits[1:] if "=" in b)
            cur[bits[0].upper()] = (value, params)
    out = []
    for ev in events:
        if "DTSTART" not in ev:
            continue
        start, all_day = _parse_ics_dt(ev["DTSTART"][0], ev["DTSTART"][1])
        if start is None:
            continue
        end = None
        if "DTEND" in ev:
            end, _ = _parse_ics_dt(ev["DTEND"][0], ev["DTEND"][1])
        duration = (end - start) if end and end > start else \
            timedelta(days=1 if all_day else 1)
        # Include ongoing events; expand a simple RRULE to its next hit.
        horizon = now - duration
        occ = start
        if start < horizon and "RRULE" in ev:
            occ = _rrule_next(start, ev["RRULE"][0], horizon)
            if occ is None:
                continue
        elif start < horizon:
            continue
        out.append({
            "title": _ics_unescape(ev.get("SUMMARY", ("(no title)",))[0])
                     or "(no title)",
            "start": occ.isoformat(),
            "end": (occ + duration).isoformat(),
            "all_day": all_day,
            "location": _ics_unescape(ev.get("LOCATION", ("",))[0]),
        })
    out.sort(key=lambda e: e["start"])
    return out[:max(1, min(limit, 50))]


def fetch_calendar_events(limit: int = 10,
                          timeout: float = INTEGRATION_TIMEOUT_S) -> dict:
    """Fetch upcoming events via ICS URL (preferred) or Google OAuth
    (refresh-token flow). Raises IntegrationError with a safe message."""
    cfg = _calendar_config()
    if cfg["ics_url"]:
        status, body = _pinned_request("GET", cfg["ics_url"], timeout)
        if status != 200:
            raise IntegrationError(
                f"Calendar ICS link returned HTTP {status} — the secret "
                "link may have been reset in Google Calendar settings. "
                "Copy a fresh Secret address in iCal format and save it.")
        text = body.decode("utf-8", "replace")
        if "BEGIN:VCALENDAR" not in text:
            raise IntegrationError(
                "That link did not return a calendar (no VCALENDAR "
                "data). Use the Secret address in iCal format, not the "
                "public/embed link.")
        return {"method": "ics",
                "events": parse_ics_upcoming(text, limit=limit)}
    if cfg["google_client_id"] and cfg["google_refresh_token"]:
        status, body = _pinned_request(
            "POST", "https://oauth2.googleapis.com/token", timeout,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={"client_id": cfg["google_client_id"],
                  "client_secret": cfg["google_client_secret"],
                  "refresh_token": cfg["google_refresh_token"],
                  "grant_type": "refresh_token"},
            max_bytes=200_000)
        try:
            token_data = json.loads(body or b"{}")
        except json.JSONDecodeError:
            token_data = {}
        access = token_data.get("access_token", "")
        if status != 200 or not access:
            raise IntegrationError(
                "Google OAuth token refresh failed "
                f"(HTTP {status}) — check the client ID/secret and "
                "refresh token, or use the ICS secret link instead.")
        cal_id = quote(cfg["google_calendar_id"], safe="")
        time_min = quote(datetime.now(timezone.utc).isoformat(), safe="")
        url = (f"https://www.googleapis.com/calendar/v3/calendars/"
               f"{cal_id}/events?timeMin={time_min}&singleEvents=true"
               f"&orderBy=startTime&maxResults={max(1, min(limit, 50))}")
        status, body = _pinned_request(
            "GET", url, timeout,
            headers={"Authorization": f"Bearer {access}"},
            max_bytes=1_000_000)
        if status != 200:
            raise IntegrationError(
                f"Google Calendar API returned HTTP {status} — check "
                "the calendar ID and that the refresh token has "
                "calendar read access.")
        try:
            items = json.loads(body or b"{}").get("items", [])
        except json.JSONDecodeError:
            items = []
        events = []
        for it in items:
            start = it.get("start", {})
            end = it.get("end", {})
            events.append({
                "title": it.get("summary") or "(no title)",
                "start": start.get("dateTime") or start.get("date") or "",
                "end": end.get("dateTime") or end.get("date") or "",
                "all_day": bool(start.get("date")),
                "location": it.get("location", "")})
        return {"method": "google_oauth", "events": events}
    if cfg["google_client_id"]:
        raise IntegrationError(
            "Google OAuth client is saved but not authorized yet: add "
            "a refresh token (from your Google Cloud OAuth client), or "
            "use the simpler ICS secret link above.")
    raise IntegrationError(
        "Calendar is not configured yet — paste your Google Calendar "
        "secret ICS link (or OAuth client settings) and save first.")


def test_calendar(timeout: float = INTEGRATION_TIMEOUT_S) -> dict:
    s = _stored(_CAL_KEY)
    try:
        result = fetch_calendar_events(limit=10, timeout=timeout)
    except IntegrationError as e:
        s.update({"last_test_ok": False, "last_test_error": str(e)})
        s.pop("last_verified_at", None)
        _save_stored(_CAL_KEY, s)
        return {"ok": False, "integration": "calendar",
                "status": "disconnected", "connected": False,
                "error": str(e), "events": [],
                "detail": "Calendar test failed — ITACHI does not read "
                          "your calendar. Local reminders/notes still "
                          "work."}
    events = result["events"]
    summary = (f"Connected via {result['method'].upper() if result['method'] == 'ics' else 'Google OAuth'}"
               f" — {len(events)} upcoming event(s) found.")
    s.update({"last_test_ok": True, "last_verified_at": time.time(),
              "last_test_summary": summary})
    s.pop("last_test_error", None)
    _save_stored(_CAL_KEY, s)
    db.log("info", "integrations",
           f"Calendar test succeeded ({len(events)} upcoming events)")
    return {"ok": True, "integration": "calendar", "status": "connected",
            "connected": True, "method": result["method"],
            "events": events, "count": len(events), "detail": summary,
            "tested_at": s["last_verified_at"]}


# ------------------------------------------------------------------- email
def _email_config() -> dict:
    s = _stored(_EMAIL_KEY)
    host = s.get("host", "") or \
        os.environ.get("VENOM_EMAIL_IMAP_HOST", "").strip()
    address = s.get("address", "") or \
        os.environ.get("VENOM_EMAIL_ADDRESS", "").strip()
    password = _dec(s.get("app_password_enc", "")) or \
        os.environ.get("VENOM_EMAIL_APP_PASSWORD", "").strip()
    try:
        port = int(s.get("port") or
                   os.environ.get("VENOM_EMAIL_IMAP_PORT") or 993)
    except (TypeError, ValueError):
        port = 993
    source = "settings" if s.get("host") else \
        "environment" if (host or address) else "none"
    return {"host": host, "port": port, "address": address,
            "app_password": password,
            "use_ssl": bool(s.get("use_ssl", True)),
            "mailbox": s.get("mailbox") or "INBOX",
            "source": source, "stored": s}


def email_settings_view() -> dict:
    cfg = _email_config()
    return {"source": cfg["source"], "host": cfg["host"],
            "port": cfg["port"], "address": cfg["address"],
            "use_ssl": cfg["use_ssl"], "mailbox": cfg["mailbox"],
            "has_app_password": bool(cfg["app_password"]),
            "app_password_masked": "•••••••• (saved)"
            if cfg["app_password"] else ""}


def save_email_settings(updates: dict) -> dict:
    """Save IMAP settings. Blank app-password keeps the saved one;
    clear_password removes it. Saving clears the verified state."""
    s = _stored(_EMAIL_KEY)
    if updates.get("host") is not None and str(updates["host"]).strip():
        s["host"] = _clean_host(str(updates["host"]).strip(),
                                "IMAP host")
    if updates.get("port") is not None and str(updates["port"]).strip() != "":
        try:
            port = int(updates["port"])
        except (TypeError, ValueError):
            raise IntegrationError("IMAP port must be a number "
                                   "(993 for SSL, 143 for STARTTLS).")
        if not 1 <= port <= 65535:
            raise IntegrationError("IMAP port must be between 1 and 65535.")
        s["port"] = port
    if updates.get("address") is not None and \
            str(updates["address"]).strip():
        address = str(updates["address"]).strip()
        if "@" not in address or any(c.isspace() for c in address):
            raise IntegrationError("Email address does not look valid.")
        s["address"] = address[:300]
    if updates.get("use_ssl") is not None:
        s["use_ssl"] = bool(updates["use_ssl"])
    if updates.get("mailbox") is not None and \
            str(updates["mailbox"]).strip():
        s["mailbox"] = str(updates["mailbox"]).strip()[:100]
    if updates.get("clear_password"):
        s.pop("app_password_enc", None)
    elif (updates.get("app_password") or "").strip():
        # Gmail app passwords are shown with spaces; they are not part
        # of the password.
        s["app_password_enc"] = _enc(
            re.sub(r"\s+", "", updates["app_password"].strip()))
    for k in ("last_verified_at", "last_test_ok", "last_test_summary",
              "last_test_error", "last_unread_count"):
        s.pop(k, None)
    _save_stored(_EMAIL_KEY, s)
    db.log("info", "integrations",
           "Email settings saved (not verified yet)")
    return integration_status("email")


def disconnect_email() -> dict:
    db.execute("DELETE FROM settings WHERE key=?", (_EMAIL_KEY,))
    db.log("info", "integrations", "Email settings removed")
    return integration_status("email")


class _PinnedIMAP(imaplib.IMAP4):
    """IMAP over a pre-connected (validated-IP-pinned) socket. The
    hostname is kept for TLS SNI/certificate checks and STARTTLS."""

    def __init__(self, host, port, sock, timeout):
        self._pinned_sock = sock
        super().__init__(host, port, timeout=timeout)

    def open(self, host, port, timeout=None):
        self.host, self.port = host, port
        self.sock = self._pinned_sock
        self.file = self.sock.makefile("rb")


def _imap_connect(host: str, port: int, use_ssl: bool,
                  timeout: float) -> imaplib.IMAP4:
    """Connect to a validated pinned IP. TLS always: implicit SSL, or
    STARTTLS before any password is sent (plain login is refused)."""
    ips = resolve_public_host(host, port)
    last = None
    for ip in ips:
        try:
            sock = socket.create_connection((str(ip), port),
                                            timeout=timeout)
            break
        except OSError as e:
            last = e
    else:
        raise IntegrationError(
            f"Could not connect to IMAP host {host}:{port} "
            f"({crypto.redact_text(str(last))[:160]}). Check the host, "
            "port and your internet connection.")
    sock.settimeout(timeout)
    if use_ssl:
        try:
            sock = ssl.create_default_context().wrap_socket(
                sock, server_hostname=host)
        except (ssl.SSLError, OSError) as e:
            sock.close()
            raise IntegrationError(
                f"TLS connection to {host}:{port} failed "
                f"({crypto.redact_text(str(e))[:160]}). For port 143 "
                "turn SSL off to use STARTTLS instead.")
    try:
        conn = _PinnedIMAP(host, port, sock, timeout)
    except Exception as e:
        sock.close()
        raise IntegrationError(
            f"IMAP host {host}:{port} did not answer like a mail "
            f"server ({crypto.redact_text(str(e))[:160]}).")
    if not use_ssl:
        try:
            conn.starttls(ssl.create_default_context())
        except Exception:
            try:
                conn.shutdown()
            except Exception:
                pass
            raise IntegrationError(
                f"{host} did not offer STARTTLS, so the app password "
                "was NOT sent over a plain connection. Use port 993 "
                "with SSL on.")
    return conn


def test_email(timeout: float = INTEGRATION_TIMEOUT_S) -> dict:
    """IMAP login + unread count. The app password is used only for
    this login — never returned, logged or stored anywhere new."""
    cfg = _email_config()
    s = _stored(_EMAIL_KEY)

    def fail(message: str) -> dict:
        s.update({"last_test_ok": False, "last_test_error": message})
        s.pop("last_verified_at", None)
        _save_stored(_EMAIL_KEY, s)
        return {"ok": False, "integration": "email",
                "status": "disconnected", "connected": False,
                "error": message, "unread_count": None,
                "detail": "Email test failed — ITACHI does not read "
                          "your email. Local notes/reminders still work."}

    if not cfg["host"] or not cfg["address"] or not cfg["app_password"]:
        return fail("Email is not fully configured yet — enter the IMAP "
                    "host, your email address and an app password "
                    "(Gmail: imap.gmail.com, port 993, app password "
                    "from your Google Account), save, then test.")
    try:
        host = _clean_host(cfg["host"], "IMAP host")
    except IntegrationError as e:
        return fail(str(e))
    try:
        conn = _imap_connect(host, cfg["port"], cfg["use_ssl"], timeout)
    except IntegrationError as e:
        return fail(str(e))
    try:
        try:
            conn.login(cfg["address"], cfg["app_password"])
        except imaplib.IMAP4.error:
            return fail("IMAP login was refused — check the email "
                        "address and use an app password (not your "
                        "normal account password). For Gmail, IMAP "
                        "must be enabled and 2-Step Verification on.")
        except (OSError, ssl.SSLError) as e:
            return fail(f"IMAP connection dropped during login "
                        f"({crypto.redact_text(str(e))[:160]}).")
        try:
            status, data = conn.select(cfg["mailbox"], readonly=True)
            if status != "OK":
                return fail(f"Mailbox '{cfg['mailbox']}' could not be "
                            "opened — check the mailbox name "
                            "(usually INBOX).")
            total = int(data[0]) if data and data[0] else 0
            status, data = conn.search(None, "UNSEEN")
            unread = len(data[0].split()) if status == "OK" and data \
                and data[0] else 0
        except (imaplib.IMAP4.error, OSError, ssl.SSLError) as e:
            return fail("Logged in, but reading the mailbox failed "
                        f"({crypto.redact_text(str(e))[:160]}).")
    finally:
        try:
            conn.logout()
        except Exception:
            try:
                conn.shutdown()
            except Exception:
                pass
    summary = (f"Connected to {host} — {unread} unread message(s) in "
               f"{cfg['mailbox']} ({total} total).")
    s.update({"last_test_ok": True, "last_verified_at": time.time(),
              "last_test_summary": summary, "last_unread_count": unread})
    s.pop("last_test_error", None)
    _save_stored(_EMAIL_KEY, s)
    db.log("info", "integrations",
           f"Email test succeeded ({unread} unread)")
    return {"ok": True, "integration": "email", "status": "connected",
            "connected": True, "unread_count": unread,
            "total_count": total, "mailbox": cfg["mailbox"],
            "detail": summary, "tested_at": s["last_verified_at"]}


# ------------------------------------------------------------------ status
def integration_status(name: str) -> dict:
    """Real calendar/email state. "connected" only after the user saved
    settings AND a live test succeeded; configured-but-untested and
    environment-only setups stay honestly "disconnected" and ITACHI
    does not read anything. Local notes/reminders always work."""
    name = (name or "").strip().lower()
    if name not in ("calendar", "email"):
        raise ValueError(
            f"Unknown integration '{name}'; expected calendar or email")
    if name == "calendar":
        cfg, view = _calendar_config(), calendar_settings_view()
        configured = bool(cfg["ics_url"] or cfg["google_client_id"] or
                          os.environ.get("VENOM_CALENDAR_TOKEN"))
        method = "ics" if cfg["ics_url"] else \
            "google_oauth" if cfg["google_client_id"] and \
            cfg["google_refresh_token"] else \
            "google_oauth_incomplete" if cfg["google_client_id"] else "none"
        how = ("Paste your Google Calendar secret ICS link (Settings > "
               "Integrate calendar > Secret address in iCal format) "
               "or Google OAuth client settings in Settings > "
               "Integrations, save, then Test connection.")
    else:
        cfg, view = _email_config(), email_settings_view()
        configured = bool(cfg["host"] or cfg["address"])
        method = "imap" if configured else "none"
        how = ("Enter your IMAP host, email address and app password "
               "(Gmail: imap.gmail.com, port 993) in Settings > "
               "Integrations, save, then Test connection.")
    s = cfg["stored"]
    verified = bool(s.get("last_test_ok") and s.get("last_verified_at"))
    if verified and configured:
        detail = s.get("last_test_summary") or \
            f"{name.capitalize()} is connected (verified by a live test)."
        status, connected = "connected", True
    elif configured:
        detail = (f"{name.capitalize()} is disconnected: settings are "
                  f"saved ({cfg['source']}) but not verified yet, so "
                  f"ITACHI does not read your {name}. Run Test "
                  "connection in Settings > Integrations. Local "
                  "notes/reminders work meanwhile.")
        if s.get("last_test_error"):
            detail += f" Last test error: {s['last_test_error']}"
        status, connected = "disconnected", False
    else:
        detail = (f"{name.capitalize()} is disconnected: no {name} "
                  "integration is configured, so ITACHI does not "
                  f"read your {name}. {how} Local notes/reminders "
                  "work meanwhile.")
        status, connected = "disconnected", False
    return {"integration": name, "configured": configured,
            "connected": connected, "implemented": True,
            "status": status, "method": method, "source": cfg["source"],
            "detail": detail, "settings": view,
            "last_verified_at": s.get("last_verified_at"),
            "last_test_error": s.get("last_test_error", "")}
