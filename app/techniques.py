"""Pentesting technique library + self-learning memory (0.5.12).

Learnings distilled from authorized labs (TryHackMe OhSINT / Basic
Pentesting / Pickle Rick / OWASP Top 10, Hack The Box Starting Point /
Academy) into reusable techniques. Every technique states when to use
it, the authorized-scope requirement, safe steps, evidence to capture
and a report template. No technique authorizes anything by itself:
scope/authorization is always enforced by the caller (bugbounty scope
allowlist / pentest authorization) before any request is made.

Self-learning: each scan records which techniques were attempted and
which produced confirmed/likely findings vs nothing. Ranking uses a
Bayesian-smoothed success rate so next scans try historically useful
techniques first for similar signals. Learning data is local only,
contains no secrets/targets beyond check ids and counts.
"""
import json
import os
import re
import time

from . import config

STORE = config.DATA_DIR / "technique_learning.json"

# id, name, source lab, signals (when), scope, steps, evidence, report
TECHNIQUES = [
 dict(id="osint-workflow", name="OSINT workflow (OhSINT style)",
      source="TryHackMe OhSINT",
      signals=["username", "email", "photo", "exif", "person", "domain"],
      check_ids=["osint-exposure"],
      scope="Public sources only, or program scope. Never dox private individuals; lab/program subjects only.",
      steps=["Extract metadata (EXIF GPS/camera) from provided files",
             "Pivot username -> public profiles, email format, breach-free public mentions",
             "Correlate location clues (SSID, landmarks) with public maps",
             "Record source URL + timestamp for every fact"],
      evidence="Source links, metadata dump, correlation chain (fact -> source).",
      report="OSINT exposure: {fact} found via {source}; impact: {impact}; fix: strip metadata, separate identities."),
 dict(id="enumeration", name="Service enumeration (ports/banners)",
      source="TryHackMe Basic Pentesting / HTB Meow,Fawn,Dancing,Redeemer",
      signals=["host", "ip", "ports", "ssh", "smb", "ftp", "telnet", "redis", "mysql"],
      check_ids=["open-service", "weak-service"],
      scope="Only hosts in program/lab scope. Banner grab only; no credential brute force.",
      steps=["TCP connect scan of common ports, grab banners",
             "Map service+version -> known issue classes (default creds in labs, anon access)",
             "Check anonymous/read-only access where the service offers it (SMB shares, FTP anon, Redis no-auth) with one safe probe",
             "Note usernames exposed by enumeration endpoints"],
      evidence="Port/service/banner table, one safe anon-access response (redacted).",
      report="Exposed service {service} on {host}:{port} ({banner}); impact: {impact}; fix: close/restrict, require auth."),
 dict(id="smb-ssh", name="SMB / SSH checks",
      source="TryHackMe Basic Pentesting",
      signals=["smb", "445", "ssh", "22", "shares"],
      check_ids=["smb-anon", "ssh-weak"],
      scope="In-scope hosts only. No password spraying/brute force; lab-provided or program test credentials only.",
      steps=["List SMB shares anonymously if allowed; read only program/lab files",
             "Check SSH banner/version and auth methods offered",
             "With test creds: confirm key-only vs password, fail2ban/lockout presence (observation)"],
      evidence="Share list, SSH auth-methods line, redacted login proof with test account.",
      report="{service} weakness on {host}: {detail}; fix: disable anon shares, key-only SSH, MFA."),
 dict(id="web-dir-discovery", name="Web directory / file discovery",
      source="TryHackMe Basic Pentesting / Pickle Rick",
      signals=["web", "http", "website", "directory", "hidden"],
      check_ids=["dir-discovery", "exposed-file"],
      scope="In-scope web hosts, rate-limited, small curated wordlist only.",
      steps=["Crawl links/forms/robots.txt/sitemap first",
             "Probe curated common paths (admin, backup, .git, dev, api docs) at program rate limit",
             "Diff status/size vs soft-404 baseline to avoid false positives"],
      evidence="Path, status, size, baseline comparison, redacted snippet.",
      report="Sensitive path exposed: {path} ({status}); fix: remove from webroot / require auth."),
 dict(id="command-injection", name="OS command injection",
      source="TryHackMe Pickle Rick",
      signals=["ping", "host param", "exec", "convert", "lookup", "command"],
      check_ids=["command-injection"],
      scope="In-scope, own test input only, harmless marker command (echo) only.",
      steps=["Find params that reach shell tools (ping/host/convert)",
             "Send separator + echo unique marker; confirm marker in response",
             "Never run destructive/read-secret commands; marker proof is enough"],
      evidence="Request with marker payload, response containing marker (redacted).",
      report="Command injection in {param}: marker executed; fix: avoid shell, allowlist args, use library APIs."),
 dict(id="sqli-xss", name="SQLi / XSS safe probes",
      source="HTB SQL Injection Fundamentals / OWASP",
      signals=["search", "param", "form", "input", "query"],
      check_ids=["sqli", "xss"],
      scope="In-scope params/forms, error/marker probes only, no data extraction.",
      steps=["Quote probe -> SQL error diff vs baseline",
             "Unique marker reflection -> check encoding/context",
             "Confirm in second request before reporting"],
      evidence="Baseline vs probe response diff, marker location.",
      report="{kind} in {param}; fix: parameterized queries / context encoding + CSP."),
 dict(id="lfi-ssti", name="Path traversal / LFI / SSTI",
      source="OWASP Top 10 / HTB Web Requests",
      signals=["file", "page", "template", "name param", "download"],
      check_ids=["lfi", "ssti"],
      scope="In-scope, marker files / arithmetic template probe only.",
      steps=["Traversal probe toward a known harmless marker (passwd root line in labs)",
             "Template arithmetic probe {{7*7}} -> 49 confirmation",
             "Stop at proof; do not read secrets/config"],
      evidence="Probe request + marker/49 in response.",
      report="{kind} in {param}; fix: allowlist file ids, sandbox templates, never render user input."),
 dict(id="idor-access-control", name="IDOR / broken access control (A vs B)",
      source="OWASP Broken Access Control / Bug Bounty labs",
      signals=["login", "account", "order", "id", "admin", "role"],
      check_ids=["idor", "authz-missing", "role-access", "mass-assignment"],
      scope="Two own test accounts A/B only; never real user data.",
      steps=["Crawl as A, collect object URLs (numeric/UUID ids, JSON APIs)",
             "Replay as B and anonymous; same private body = IDOR",
             "Open admin/role routes as low-privilege A",
             "Mass-assignment harmless probe field (confirm-gated)"],
      evidence="A/B/anon status+body comparison, cookies redacted.",
      report="IDOR/access-control at {path}: B reads A's object; fix: object-level authorization every request."),
 dict(id="auth-session", name="Auth / session / CSRF / JWT",
      source="OWASP / HTB Academy",
      signals=["login", "session", "cookie", "jwt", "csrf", "reset", "otp"],
      check_ids=["csrf", "jwt-alg-none", "jwt-no-exp", "jwt-long-exp",
                 "cors-credentialed", "graphql-introspection"],
      scope="Own test accounts; GET-only observation of reset/OTP; no brute force.",
      steps=["POST forms: CSRF token presence + SameSite",
             "JWT header/payload: alg, exp, lifetime (decode only)",
             "Credentialed CORS reflection probe, GraphQL introspection read-only",
             "Session expiry -> re-login prompt, fixation observation"],
      evidence="Form fields, JWT claims (no token), CORS headers.",
      report="{kind}: {detail}; fix: anti-CSRF tokens, pin JWT alg, short exp, CORS allowlist."),
 dict(id="crypto-weak-key", name="Weak crypto / shared derivative key",
      source="OWASP Top 10 2025 Insecure Data Handling",
      signals=["crypto", "encrypted", "notes", "key", "hash", "cipher"],
      check_ids=["weak-crypto"],
      scope="Lab/program data you own; analyze key space, do not decrypt others' data.",
      steps=["Identify scheme: key length/space, shared vs per-user key, KDF iterations",
             "Estimate brute-force space (e.g. 4-char key) and derivative-key sharing",
             "Check hash type (fast hash for passwords = weak), ECB/deterministic patterns"],
      evidence="Scheme description, key-space math, own-sample ciphertext only.",
      report="Weak crypto: {scheme}, key space {space}; fix: per-user keys, Argon2/bcrypt, AES-GCM, proper KDF."),
 dict(id="priv-esc-checklist", name="Linux privilege-escalation checklist (lab)",
      source="TryHackMe Basic Pentesting / Pickle Rick",
      signals=["shell", "linux", "sudo", "suid", "cron", "privesc"],
      check_ids=["privesc"],
      scope="Lab machine / own host enumeration output only. Analysis, not exploitation of others' systems.",
      steps=["Parse enum output: id/groups, sudo -l entries, SUID binaries, writable cron/systemd, capabilities",
             "Flag NOPASSWD sudo, unusual SUID, world-writable scheduled scripts",
             "Rank by reliability; verify manually in lab"],
      evidence="Enum lines that triggered each flag (redacted).",
      report="Priv-esc surface: {item}; fix: least privilege, remove SUID/NOPASSWD, lock cron scripts."),
 dict(id="logic-workflow", name="Business logic / workflow",
      source="Bug Bounty logic labs / OWASP",
      signals=["cart", "price", "checkout", "workflow", "quantity", "coupon"],
      check_ids=["price-tamper", "price-tamper-surface", "file-upload", "ssrf"],
      scope="Own test account/sandbox, confirm-gated state-changing probes, no real orders.",
      steps=["Hidden price/quantity fields -> tamper probe in sandbox",
             "Workflow skip: direct success/confirm page observation",
             "Upload accept restriction + SSRF url-param surface (safe marker)"],
      evidence="Form fields, sandbox response, redacted.",
      report="Logic flaw {kind} at {path}; fix: recompute server-side, state machine checks."),
 dict(id="cookie-jar-session", name="Cookie jar persist + POST JSON reuse",
      source="HTB Academy Web Requests / Starting Point",
      signals=["cookie", "session", "login", "post json", "api"],
      check_ids=["session-reuse"],
      scope="Own test account session on in-scope target only; jar never leaves target host.",
      steps=["Login in browser, import cookie header into per-target encrypted jar",
             "Reuse jar for GET + POST JSON; save Set-Cookie rotation back",
             "Expiry check: login redirect/401 -> re-login prompt"],
      evidence="Cookie names only (values never shown), status codes.",
      report="Session handling at {host}: {detail}; fix: HttpOnly/Secure/SameSite, rotation on login."),
 dict(id="crud-api-workflow", name="CRUD API workflow (PUT/DELETE verify)",
      source="HTB Academy / API labs",
      signals=["api", "crud", "put", "delete", "rest", "json"],
      check_ids=["crud-workflow", "crud-authz"],
      scope="Own test record only, confirm-gated state changes, cleanup delete verified.",
      steps=["POST create test object, capture id",
             "GET read, PUT/PATCH update, GET verify change applied",
             "DELETE, GET verify 404; replay as B/anon for authz"],
      evidence="Step status table, object id, before/after fields (redacted).",
      report="CRUD authz flaw at {path}: {detail}; fix: per-object authorization on every verb."),
 dict(id="mysql-session", name="MySQL client session + query parse",
      source="HTB Starting Point (Redeemer/MySQL labs)",
      signals=["mysql", "3306", "mariadb", "database"],
      check_ids=["mysql-auth", "mysql-exposure"],
      scope="Lab/program DB with provided test credentials only; read-only queries.",
      steps=["Handshake: server version + auth plugin",
             "Auth with lab creds (native/caching_sha2 fast path)",
             "SELECT VERSION(), SHOW DATABASES; parse result sets"],
      evidence="Server version, database names, redacted rows.",
      report="MySQL exposed at {host}:3306 ({version}); fix: bind localhost/VPN, strong auth, least privilege."),
 dict(id="interactive-terminal", name="Interactive terminal (telnet/SSH prompts)",
      source="HTB Meow (telnet) / Fawn / Dancing",
      signals=["telnet", "ssh", "terminal", "shell", "prompt", "login"],
      check_ids=["telnet-login", "ssh-login"],
      scope="Lab machine / own host with provided credentials; no brute force.",
      steps=["Connect, strip telnet IAC, expect login:/password:/shell prompt",
             "Login with lab creds, run id/hostname/cat flag files",
             "SSH: key auth preferred, batch mode, capture output + flags"],
      evidence="Banner, prompt transcript (password redacted), flag capture.",
      report="Cleartext/weak terminal service {service} on {host}; fix: disable telnet, key-only SSH."),
 dict(id="sqli-user-verify", name="SQLi specific-user logic verify",
      source="HTB SQL Injection Fundamentals",
      signals=["sqli", "username", "login form", "search user"],
      check_ids=["sqli-user"],
      scope="In-scope param, boolean logic only, no data extraction.",
      steps=["Baseline user lookup vs AND 1=1 vs AND 1=2 differential",
             "OR username='<named user>' condition -> row reachable marker",
             "Confirm both signals before reporting specific-user impact"],
      evidence="Length/status signatures per condition, marker presence.",
      report="SQLi in {param} reaches user '{user}' row; fix: parameterized queries."),
 dict(id="target-lifecycle", name="Target lifecycle (spawn/expiry/flags)",
      source="HTB Starting Point machine timer",
      signals=["machine", "spawn", "expiry", "flag", "target"],
      check_ids=["flag-capture"],
      scope="Lab/program targets you spawned; track TTL, extend before expiry.",
      steps=["Record spawn time + TTL, warn at 15 min left",
             "Extend/terminate bookkeeping; expired state honest",
             "Extract HTB{}/THM{}/user.txt/root.txt flags from all output"],
      evidence="Target timeline, captured flags with source step.",
      report="Lab {name}: flags {flags}; expiry handling verified."),
]

_BY_ID = {t["id"]: t for t in TECHNIQUES}
_CHECK_TO_TECH = {}
for _t in TECHNIQUES:
    for _c in _t["check_ids"]:
        _CHECK_TO_TECH[_c] = _t["id"]


def technique_for_check(check_id: str):
    tid = _CHECK_TO_TECH.get(check_id)
    return _BY_ID.get(tid) if tid else None


def list_techniques() -> list:
    stats = learning_stats()
    out = []
    for t in TECHNIQUES:
        s = stats.get(t["id"], {})
        out.append({**t, "attempts": s.get("attempts", 0),
                    "successes": s.get("successes", 0),
                    "score": round(score(t["id"], stats), 3)})
    return sorted(out, key=lambda x: -x["score"])


# --------------------------------------------------------------- learning
def _load() -> dict:
    if STORE.exists():
        try:
            return json.loads(STORE.read_text())
        except Exception:
            pass
    return {"techniques": {}, "history": []}


def _save(data: dict) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, indent=1))
    try:
        os.chmod(STORE, 0o600)
    except OSError:
        pass


def learning_stats() -> dict:
    return _load()["techniques"]


def score(technique_id: str, stats: dict = None) -> float:
    """Bayesian-smoothed success rate; unseen = 0.5 prior."""
    s = (stats if stats is not None else learning_stats()).get(technique_id, {})
    return (s.get("successes", 0) + 1) / (s.get("attempts", 0) + 2)


def record_outcomes(attempted_check_ids, findings, context: str = "") -> dict:
    """Record scan outcome: attempted techniques vs ones with findings.
    Only check ids/counts stored — no target, no secrets."""
    data = _load()
    attempted = {_CHECK_TO_TECH[c] for c in attempted_check_ids
                 if c in _CHECK_TO_TECH}
    succeeded = {_CHECK_TO_TECH[f.get("check_id", "")]
                 for f in findings if f.get("check_id") in _CHECK_TO_TECH}
    # a finding technique was by definition attempted
    attempted |= succeeded
    for tid in attempted:
        s = data["techniques"].setdefault(
            tid, {"attempts": 0, "successes": 0, "last_at": 0})
        s["attempts"] += 1
        if tid in succeeded:
            s["successes"] += 1
        s["last_at"] = int(time.time())
    data["history"] = (data["history"] + [{
        "at": int(time.time()), "context": re.sub(r"https?://\S+", "[url]", context)[:80],
        "attempted": sorted(attempted), "succeeded": sorted(succeeded)}])[-100:]
    _save(data)
    return {"attempted": sorted(attempted), "succeeded": sorted(succeeded)}


def recommend(signals_text: str = "", limit: int = 6) -> list:
    """Rank techniques for a target description: signal match first,
    learned success score breaks ties / boosts."""
    text = (signals_text or "").lower()
    stats = learning_stats()
    ranked = []
    for t in TECHNIQUES:
        hits = sum(1 for s in t["signals"] if s in text)
        ranked.append((hits, score(t["id"], stats), t))
    ranked.sort(key=lambda x: (-x[0], -x[1]))
    return [{"id": t["id"], "name": t["name"], "source": t["source"],
             "signal_hits": h, "score": round(sc, 3),
             "when": t["signals"], "scope": t["scope"],
             "steps": t["steps"]} for h, sc, t in ranked[:limit]]


# --------------------------------------------------------------- analyzers
def analyze_privesc(enum_text: str) -> list:
    """Parse Linux enumeration output (lab/own host) -> priv-esc flags."""
    text = enum_text or ""
    flags = []
    def add(kind, line, risk):
        flags.append({"check_id": "privesc", "kind": kind,
                      "evidence": line.strip()[:200], "risk": risk})
    for line in text.splitlines():
        low = line.lower()
        if "nopasswd" in low:
            add("sudo-nopasswd", line, "HIGH")
        elif re.search(r"\(all.*\)\s*(all|/usr/bin|/bin)", low) and "sudo" in low or \
                re.match(r"\s*\S+\s+ALL=\(ALL", line):
            add("sudo-all", line, "HIGH")
        if re.search(r"-rws|^-rws|suid", low) and any(
                b in low for b in ("python", "perl", "ruby", "bash", "vim",
                                   "find", "nmap", "less", "more", "cp", "mv")):
            add("suid-interpreter", line, "HIGH")
        if re.search(r"cap_setuid|cap_dac_override|cap_sys_admin", low):
            add("dangerous-capability", line, "HIGH")
        if re.search(r"cron", low) and re.search(r"-rwxrwxrwx|777|world-writable", low):
            add("writable-cron", line, "MEDIUM")
        if re.search(r"uid=\d+\((root|admin)\)", low):
            add("already-privileged", line, "INFO")
        if re.search(r"docker|lxd|disk|shadow|sudo|wheel|adm", low) and \
                re.search(r"groups=|groups:", low):
            add("privileged-group", line, "MEDIUM")
    # dedupe
    seen, out = set(), []
    for f in flags:
        k = (f["kind"], f["evidence"])
        if k not in seen:
            seen.add(k); out.append(f)
    return out


def analyze_crypto(description: str) -> dict:
    """Weak-crypto analysis from a scheme description / sample metadata."""
    text = (description or "").lower()
    issues = []
    m = re.search(r"(\d+)[- ]?(?:char|character|digit)[- ]?(?:key|pin|password)", text)
    key_space = None
    if m:
        n = int(m.group(1))
        key_space = 36 ** n
        if n <= 6:
            issues.append(f"Short {n}-character key: key space ~36^{n} = {key_space:,} "
                          "— brute-forceable offline in minutes/hours.")
    if "shared" in text and "key" in text:
        issues.append("Shared/derivative key across users: one leak decrypts everyone.")
    if re.search(r"\bmd5\b|\bsha1\b", text) and "password" in text:
        issues.append("Fast hash (MD5/SHA1) for passwords: use Argon2id/bcrypt.")
    if "ecb" in text:
        issues.append("ECB mode leaks plaintext patterns; use AES-GCM/ChaCha20-Poly1305.")
    if "base64" in text and "encrypt" in text:
        issues.append("Base64 is encoding, not encryption.")
    if re.search(r"des\b|rc4|3des", text):
        issues.append("Broken/legacy cipher (DES/3DES/RC4).")
    if "no salt" in text or "unsalted" in text:
        issues.append("Unsalted hashing enables rainbow-table lookup.")
    return {"check_id": "weak-crypto", "issues": issues,
            "key_space": key_space, "weak": bool(issues)}


def osint_checklist(subject: str) -> dict:
    """OSINT workflow plan (public sources / lab subject only)."""
    t = _BY_ID["osint-workflow"]
    return {"subject": subject, "technique": t["name"], "scope": t["scope"],
            "steps": t["steps"],
            "pivots": ["EXIF/metadata of provided files",
                       "username reuse across public platforms",
                       "email format -> public mentions",
                       "SSID/landmark -> location correlation",
                       "code-hosting profile -> repos, commit emails (public)"],
            "evidence": t["evidence"]}


# --------------------------------------------------------------- reports
def lab_report(lab_name: str, objective: str, steps_done: list,
               findings: list, result: str) -> str:
    lines = [f"# Lab Report — {lab_name}", "",
             f"**Objective:** {objective}", f"**Result:** {result}", "",
             "## Steps (techniques used)"]
    lines += [f"{i}. {s}" for i, s in enumerate(steps_done, 1)] or ["- none recorded"]
    lines += ["", "## Findings / proof"]
    if findings:
        for f in findings:
            lines.append(f"- [{f.get('severity','INFO')}] {f.get('title','finding')} "
                         f"({f.get('check_id','')}) — {f.get('evidence','')[:200]}")
    else:
        lines.append("- No findings recorded.")
    lines += ["", "## Lessons for next lab",
              "- Techniques that worked are recorded in ITACHI learning memory "
              "and ranked higher next time; failed ones are deprioritised.",
              "", "_Authorized lab only. Flags/secrets are not stored in learning memory._"]
    return "\n".join(lines)
