"""TryHackMe gap techniques round 2 (0.5.15): IDOR enumeration/extraction,
case-variant registration, SIEM log parsing, API TRACE/misconfig,
dependency confusion, token/secret leak, User-Agent bypass, lab lifecycle
state save/resume. Authorized labs/scope only; evidence is redacted.
"""
import json, os, re, time
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

from .thm_gaps import extract_flags

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

def _redact(v):
    v = str(v)
    return v[:4] + "…" + v[-2:] if len(v) > 8 else "•••"

# ---------------------------------------------------------------- IDOR
def idor_enumerate(client, url_template, ids, own_id=None, max_ids=200):
    """Enumerate object ids ({id} placeholder); extract emails/flags/fields.
    A hit = 200 with data for an id that is not the caller's own."""
    hits, seen = [], []
    for oid in list(ids)[:max_ids]:
        url = url_template.replace("{id}", str(oid))
        r = client.get(url)
        if not r:
            continue
        seen.append({"id": oid, "status": r.status_code, "len": len(r.text)})
        if r.status_code != 200:
            continue
        emails = sorted(set(EMAIL_RE.findall(r.text)))
        flags = extract_flags(r.text)
        fields = {}
        try:
            data = r.json()
            if isinstance(data, dict):
                fields = {k: data[k] for k in ("id", "username", "name", "role", "email")
                          if k in data}
        except Exception:
            pass
        if str(oid) != str(own_id) and (emails or flags or fields):
            hits.append({"id": oid, "url": url, "status": r.status_code,
                         "emails": emails, "flags": flags, "fields": fields,
                         "evidence": f"GET {url} -> 200, other-user data extracted"})
    return {"hits": hits, "checked": seen,
            "vulnerable": bool(hits)}

# ------------------------------------------------- case-variant registration
def case_variants(name):
    out = []
    for v in (name, name.lower(), name.upper(), name.capitalize(),
              name.title(), name.swapcase(),
              name[0].upper() + name[1:].lower() if name else name):
        if v and v not in out:
            out.append(v)
    return out

def case_variant_registration(client, register_url, base_name, password,
                              email_domain="example.com"):
    """Register Admin/admin/ADMIN variants; flag duplicate-bypass and any
    variant that lands a privileged role (case-insensitive role check bug)."""
    results, hits = [], []
    for variant in case_variants(base_name):
        email = f"{variant.lower()}.case@{email_domain}"
        r = client.request("POST", register_url,
                           data={"username": variant, "email": email,
                                 "password": password})
        if not r:
            continue
        body = r.text.lower()
        flags = extract_flags(r.text)
        privileged = bool(flags) or "role=admin" in body or "welcome admin" in body
        accepted = r.status_code < 400 and "already" not in body and "exists" not in body
        results.append({"variant": variant, "status": r.status_code,
                        "accepted": accepted, "privileged": privileged,
                        "flags": flags})
        if privileged:
            hits.append({"variant": variant, "flags": flags,
                         "evidence": f"register {variant!r} -> privileged role"})
    accepted_names = [r["variant"] for r in results if r["accepted"]]
    return {"results": results, "hits": hits,
            "duplicate_bypass": len({n.lower() for n in accepted_names}) < len(accepted_names),
            "vulnerable": bool(hits)}

# ------------------------------------------------------------ SIEM logs
SEVERITY_WORDS = {"critical": 5, "crit": 5, "alert": 4, "error": 4, "err": 4,
                  "warning": 3, "warn": 3, "notice": 2, "info": 1, "debug": 0}
EVENT_PATTERNS = [
    ("failed_login", re.compile(r"failed (password|login)|authentication failure|invalid user", re.I)),
    ("successful_login", re.compile(r"accepted password|login success|session opened", re.I)),
    ("sudo", re.compile(r"\bsudo\b.*COMMAND=", re.I)),
    ("port_scan", re.compile(r"port ?scan|nmap|syn scan", re.I)),
    ("sql_injection", re.compile(r"union\s+select|or\s+1=1|' or '", re.I)),
    ("xss", re.compile(r"<script|onerror\s*=", re.I)),
    ("path_traversal", re.compile(r"\.\./|\.\.%2f|/etc/passwd", re.I)),
    ("privilege_escalation", re.compile(r"privilege escalation|setuid|NOPASSWD", re.I)),
]

def parse_siem_logs(text, burst_threshold=5):
    """Parse JSON-lines / syslog / Apache logs into events + findings."""
    events, ips, users = [], Counter(), Counter()
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        ev = {"raw": line[:300], "flags": extract_flags(line)}
        if line.startswith("{"):
            try:
                data = json.loads(line)
                ev["fields"] = {k: data[k] for k in data
                                if k.lower() in ("timestamp", "time", "level", "severity",
                                                 "event", "action", "user", "username",
                                                 "src_ip", "ip", "message", "status")
                                and not isinstance(data[k], (dict, list))}
            except Exception:
                ev["fields"] = {}
        found_ips = IP_RE.findall(line)
        ev["ips"] = found_ips
        for ip in found_ips:
            ips[ip] += 1
        m = re.search(r"(?:user(?:name)?[=:\s]+|for (?:invalid user )?)([A-Za-z0-9._-]{2,32})", line, re.I)
        if m:
            ev["user"] = m.group(1); users[m.group(1)] += 1
        ev["kinds"] = [name for name, pat in EVENT_PATTERNS if pat.search(line)]
        sev = max((SEVERITY_WORDS[w] for w in SEVERITY_WORDS
                   if re.search(rf"\b{w}\b", line, re.I)), default=1)
        ev["severity"] = sev
        events.append(ev)
    findings = []
    failed_by_ip = Counter()
    for ev in events:
        if "failed_login" in ev["kinds"]:
            for ip in ev["ips"]:
                failed_by_ip[ip] += 1
    for ip, n in failed_by_ip.items():
        if n >= burst_threshold:
            findings.append({"kind": "brute_force_burst", "ip": ip, "count": n,
                             "severity": "HIGH",
                             "evidence": f"{n} failed logins from {ip}"})
    for ev in events:
        for kind in ev["kinds"]:
            if kind in ("sql_injection", "xss", "path_traversal", "privilege_escalation"):
                findings.append({"kind": kind, "severity": "HIGH",
                                 "evidence": ev["raw"][:160]})
        for flag in ev["flags"]:
            findings.append({"kind": "flag_in_logs", "flag": flag, "severity": "INFO",
                             "evidence": ev["raw"][:160]})
    return {"events": events, "event_count": len(events),
            "top_ips": ips.most_common(10), "top_users": users.most_common(10),
            "findings": findings,
            "flags": sorted({f for ev in events for f in ev["flags"]})}

# ------------------------------------------------- API TRACE / misconfig
TRACE_PATHS = ["/actuator/trace", "/actuator/httptrace", "/actuator/env",
               "/actuator/mappings", "/.env", "/debug", "/trace",
               "/api/debug", "/swagger-ui.html", "/openapi.json", "/graphql"]
DEBUG_MARKERS = ("actuator", "httptrace", "environment", "mappings", "swagger",
                 "openapi", "debug", "trace", "DB_PASSWORD", "SECRET")

def api_trace_misconfig(client, base_url):
    """TRACE method, method-override, verbose errors, debug/actuator exposure."""
    base = base_url.rstrip("/") + "/"
    hits = []
    r = client.request("TRACE", base, headers={"X-Itachi-Trace": "marker123"})
    if r and r.status_code == 200 and "marker123" in r.text:
        hits.append({"kind": "http_trace_enabled", "severity": "MEDIUM",
                     "evidence": "TRACE echoed X-Itachi-Trace header (XST risk)"})
    r = client.request("OPTIONS", base)
    allow = r.headers.get("allow", "") if r else ""
    if allow and any(m in allow.upper() for m in ("TRACE", "PUT", "DELETE")):
        hits.append({"kind": "dangerous_methods_allowed", "severity": "LOW",
                     "evidence": f"OPTIONS Allow: {allow}"})
    r = client.request("POST", base, headers={"X-HTTP-Method-Override": "DELETE"},
                       data={"itachi": "probe"})
    if r and r.status_code in (200, 204) and "override" in r.text.lower():
        hits.append({"kind": "method_override_accepted", "severity": "MEDIUM",
                     "evidence": "X-HTTP-Method-Override: DELETE honoured"})
    for path in TRACE_PATHS:
        r = client.get(urljoin(base, path))
        if r and r.status_code == 200 and any(m.lower() in r.text.lower()
                                              for m in DEBUG_MARKERS):
            hits.append({"kind": "debug_endpoint_exposed", "path": path,
                         "severity": "HIGH" if path in ("/.env", "/actuator/env") else "MEDIUM",
                         "flags": extract_flags(r.text),
                         "evidence": f"GET {path} -> 200 debug content"})
    r = client.get(urljoin(base, "/itachi-nonexistent-'\"<probe>"))
    if r and re.search(r"Traceback|stack trace|at [\w.]+\([\w.]+:\d+\)|SQLSTATE",
                       r.text or ""):
        hits.append({"kind": "verbose_error", "severity": "LOW",
                     "evidence": "error page leaks stack/SQL detail"})
    return {"hits": hits, "vulnerable": bool(hits)}

# ------------------------------------------------- dependency confusion
INTERNAL_HINTS = re.compile(r"(internal|private|corp|company|local|intranet)", re.I)

def dependency_confusion_scan(files):
    """files: {name: text}. Flags internal-looking packages resolved from a
    public registry, unpinned deps, and extra-index-url confusion surface."""
    findings = []
    for name, text in (files or {}).items():
        text = text or ""
        if "extra-index-url" in text:
            findings.append({"file": name, "kind": "extra_index_url",
                             "severity": "MEDIUM",
                             "evidence": "pip extra-index-url: public index can shadow internal packages"})
        deps = []
        if name.endswith("package.json"):
            try:
                data = json.loads(text)
                for section in ("dependencies", "devDependencies"):
                    deps += list((data.get(section) or {}).items())
                if not data.get("publishConfig", {}).get("registry") and \
                        any(INTERNAL_HINTS.search(d) for d, _ in deps):
                    findings.append({"file": name, "kind": "no_private_registry",
                                     "severity": "MEDIUM",
                                     "evidence": "internal deps but no publishConfig/.npmrc registry pin"})
            except Exception:
                pass
        elif "requirements" in name or name.endswith(".txt"):
            for line in text.splitlines():
                line = line.strip()
                if line and not line.startswith(("#", "-")):
                    parts = re.split(r"[<>=!~\[]", line, 1)
                    deps.append((parts[0].strip(),
                                 line[len(parts[0]):].strip()))
        for dep, spec in deps:
            if INTERNAL_HINTS.search(dep):
                findings.append({"file": name, "kind": "internal_package_public_risk",
                                 "package": dep, "severity": "HIGH",
                                 "evidence": f"{dep} looks internal; if absent from public registry an attacker can claim the name (dependency confusion)"})
            if spec in ("", "*", "latest") or str(spec).startswith(("^", "~", ">=")):
                findings.append({"file": name, "kind": "unpinned_dependency",
                                 "package": dep, "severity": "LOW",
                                 "evidence": f"{dep} spec {spec or '(none)'} not exactly pinned"})
    return {"findings": findings, "vulnerable": any(
        f["severity"] == "HIGH" for f in findings)}

# ------------------------------------------------- token / secret leak
SECRET_PATTERNS = [
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("generic_secret", re.compile(
        r"(?i)(api[_-]?key|secret|password|passwd|token)\s*[:=]\s*['\"]?([A-Za-z0-9_\-./+]{8,})")),
    ("bearer_token", re.compile(r"(?i)authorization\s*[:=]\s*bearer\s+([A-Za-z0-9._-]{10,})")),
]
LEAK_PATHS = ["/.env", "/.git/config", "/config.json", "/.aws/credentials",
              "/backup.sql", "/.DS_Store", "/server-status"]

def token_secret_leak_scan(text="", client=None, base_url=""):
    findings = []
    def scan(blob, source):
        for kind, pat in SECRET_PATTERNS:
            for m in pat.finditer(blob or ""):
                value = m.group(m.lastindex) if m.lastindex else m.group(0)
                if value.lower() in ("password", "changeme", "example", "test1234"):
                    continue
                findings.append({"kind": kind, "source": source, "severity": "HIGH",
                                 "redacted": _redact(value),
                                 "evidence": f"{kind} leaked in {source}: {_redact(value)}"})
    scan(text, "provided_text")
    if client is not None and base_url:
        base = base_url.rstrip("/") + "/"
        for path in LEAK_PATHS:
            r = client.get(urljoin(base, path))
            if r and r.status_code == 200 and len(r.text) > 10:
                before = len(findings)
                scan(r.text, path)
                if len(findings) == before and path in ("/.env", "/.git/config"):
                    findings.append({"kind": "sensitive_file_exposed", "source": path,
                                     "severity": "HIGH",
                                     "evidence": f"GET {path} -> 200 ({len(r.text)} bytes)"})
    return {"findings": findings, "vulnerable": bool(findings)}

# ------------------------------------------------- User-Agent bypass
UA_AGENTS = {
    "browser": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "mobile": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
    "googlebot": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "curl": "curl/8.0.1",
    "admin_tool": "ITACHI-Admin/1.0",
    "empty": "",
    "sqlmap": "sqlmap/1.7",
}

def user_agent_bypass(client, url):
    """Same URL, different User-Agent: flag access granted only to some UA."""
    results, baseline = [], None
    for name, ua in UA_AGENTS.items():
        r = client.get(url, headers={"User-Agent": ua})
        if not r:
            continue
        entry = {"agent": name, "status": r.status_code, "len": len(r.text),
                 "flags": extract_flags(r.text)}
        results.append(entry)
        if name == "browser":
            baseline = entry
    hits = []
    for entry in results:
        if baseline and entry["agent"] != "browser" and \
                entry["status"] == 200 and baseline["status"] != 200:
            hits.append({**entry, "kind": "ua_access_bypass", "severity": "HIGH",
                         "evidence": f"UA {entry['agent']} -> 200 while browser -> {baseline['status']}"})
        elif entry["flags"] and not (baseline and baseline["flags"]):
            hits.append({**entry, "kind": "ua_flag_access", "severity": "HIGH",
                         "evidence": f"UA {entry['agent']} exposed flag"})
    return {"results": results, "hits": hits, "vulnerable": bool(hits)}

# ------------------------------------------------- lab lifecycle state
STATE_PATH = Path(os.environ.get("VENOM_DATA_DIR", "data")) / "lab_state.json"
_SECRET_KEYS = re.compile(r"(password|secret|token|cookie|api[_-]?key)", re.I)

def _scrub(obj):
    if isinstance(obj, dict):
        return {k: ("•••" if _SECRET_KEYS.search(k) else _scrub(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v) for v in obj]
    return obj

def lab_state_save(state, path=None):
    """Persist lab progress (target, room, tasks, flags, expiry) atomically;
    secrets are scrubbed, never stored."""
    p = Path(path) if path else STATE_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    data = _scrub(dict(state or {}))
    data["saved_at"] = time.time()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(p)
    return {"saved": True, "path": str(p), "saved_at": data["saved_at"],
            "expired": bool(data.get("expires_at") and data["expires_at"] < time.time())}

def lab_state_load(path=None):
    p = Path(path) if path else STATE_PATH
    if not p.exists():
        return {"state": None, "note": "no saved lab state"}
    try:
        data = json.loads(p.read_text())
    except Exception:
        return {"state": None, "note": "saved lab state corrupt; start fresh"}
    expired = bool(data.get("expires_at") and data["expires_at"] < time.time())
    return {"state": data, "expired": expired,
            "resume_hint": "target expired - respawn lab, then resume tasks"
                           if expired else "resume from saved tasks/flags"}

def lab_state_clear(path=None):
    p = Path(path) if path else STATE_PATH
    if p.exists():
        p.unlink()
    return {"cleared": True}
