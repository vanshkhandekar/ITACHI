"""Cybersecurity engine (Unified Step 3b, master prompt §7).

Authorized-assessment only, by construction:
- Targets must be REGISTERED by the user with an explicit scope
  (allowlist host/path/port, or a local directory). Non-loopback web
  targets require a stated authorization basis. Loopback/lab targets
  are the default scope.
- Scope is enforced HERE, deterministically, outside the LLM: every
  network call goes through fetch()/connect checks that raise
  ScopeError BEFORE any socket is opened. An agent cannot expand its
  own scope; redirects out of scope are not followed.
- Passive checks are the default. Active probes (sensitive-path
  requests) run only when the target has allow_active=1, which the
  user sets explicitly at registration / in the dashboard.
- No unauthorized access, credential theft, persistence, malware,
  destructive or stealth behaviour exists in this module. Checks are
  read-only observation: headers, cookies, TLS, CORS, error pages,
  exposed-file presence (evidence redacted), source/dependency/config
  static analysis of a registered local directory.
- Findings carry CONFIRMED/LIKELY/UNVERIFIED/FALSE POSITIVE/FIXED/
  REGRESSION status, confidence, CVSS/CWE mapping and REDACTED
  evidence. CONFIRMED requires directly observed evidence.
- External tools (nmap, nuclei, ...) are detect/health/version only.
  Nothing is auto-installed; install is explicit-approval gated.
"""
import hashlib
import ipaddress
import json
import math
import os
import re
import shutil
import socket
import ssl
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse, urlunparse

import httpx

from . import config, db

SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL"]
STATUSES = ["CONFIRMED", "LIKELY", "UNVERIFIED", "FALSE POSITIVE",
            "FIXED", "REGRESSION"]
LOOPBACK = {"127.0.0.1", "localhost", "::1", "0.0.0.0"}


class ScopeError(PermissionError):
    """Raised before any network call when a request is out of scope."""


class ApprovalRequired(PermissionError):
    pass


# --------------------------------------------------------------- registry
# id, name, responsibilities, native tools, external tools, output format
_AGENT_DEFS = [
    ("cyber-recon", "Reconnaissance Agent",
     "Asset discovery within scope: DNS, robots/sitemap, technology "
     "fingerprint, TLS summary. Passive only.",
     ["dns_resolve", "robots_txt", "tech_fingerprint", "tls_summary"],
     ["subfinder", "httpx", "katana"]),
    ("cyber-web", "Web Security Agent",
     "HTTP security headers, cookie flags, CORS, error disclosure, "
     "directory listing and (active, approved scope only) exposed "
     "sensitive files.",
     ["security_headers", "cookie_flags", "cors_check",
      "error_disclosure", "directory_listing", "exposed_files"],
     ["nuclei", "nikto", "zap", "ffuf"]),
    ("cyber-network", "Network Security Agent",
     "TCP reachability + passive banner on ALLOWLISTED ports only, "
     "TLS version/certificate checks. No port scanning beyond scope.",
     ["tcp_connect_allowlisted", "banner_grab_passive", "tls_check"],
     ["nmap"]),
    ("cyber-source-code", "Source Code Security Agent",
     "Static secret scan (regex + entropy, redacted evidence) of a "
     "registered local directory.",
     ["secret_scan"], ["semgrep", "gitleaks"]),
    ("cyber-dependency", "Dependency Security Agent",
     "Dependency manifest audit (requirements.txt, package.json). "
     "Known-vulnerability matching only against a local/configured "
     "vuln DB; otherwise honest pinning heuristics, labelled.",
     ["manifest_audit"], ["trivy"]),
    ("cyber-api", "API Security Agent",
     "OpenAPI/Swagger exposure, allowed HTTP methods, CORS on API "
     "surface. Passive GET/OPTIONS only.",
     ["openapi_exposure", "http_methods", "cors_check"],
     ["nuclei", "zap"]),
    ("cyber-config", "Configuration Security Agent",
     "Config checks in a registered directory: debug mode, default "
     "credential patterns, TLS verification disabled, wildcard CORS "
     "in code, committed .env files.",
     ["config_scan"], ["trivy"]),
    ("cyber-cloud", "Cloud Security Agent",
     "Static IaC checks (Terraform/Docker/Kubernetes YAML patterns: "
     "public buckets, 0.0.0.0/0 ingress, privileged containers). "
     "Static only — no cloud account access.",
     ["iac_scan"], ["trivy"]),
    ("cyber-mobile", "Mobile Security Agent",
     "Static AndroidManifest checks (debuggable, allowBackup, "
     "cleartext traffic). Static only — no device/emulator access.",
     ["android_manifest_scan"], []),
    ("cyber-verification", "Vulnerability Verification Agent",
     "Re-runs the exact check behind a finding and confirms or "
     "refutes it with fresh evidence. Hypotheses are never reported "
     "as confirmed.",
     ["verify_finding"], []),
    ("cyber-remediation", "Remediation Agent",
     "Deterministic remediation plans per finding; applying a fix "
     "requires explicit approval and only safe local-file fixes are "
     "auto-applied (with backup).",
     ["remediation_plan", "apply_approved_fix"], []),
    ("cyber-retesting", "Retesting Agent",
     "Re-checks findings after remediation: FIXED when the evidence "
     "is gone, REGRESSION when a fixed issue reappears.",
     ["retest_finding"], []),
    ("cyber-report", "Report Generation Agent",
     "Professional HTML + PDF security report from stored findings, "
     "evidence, scope, methodology and logs. Never fabricates.",
     ["generate_report"], []),
]
OUTPUT_FORMAT = ("{agent, target, mode, findings:[{title, severity, "
                 "status, confidence, cvss, cwe, affected, evidence "
                 "(redacted), remediation}], observations, skipped, "
                 "execution_id}")


def ensure_agents() -> list[dict]:
    db.init_db()
    for aid, name, resp, native, external in _AGENT_DEFS:
        db.execute(
            "INSERT INTO cyber_agents(id,name,responsibilities,tools,limits,"
            "output_format) VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE "
            "SET name=excluded.name, responsibilities=excluded.responsibilities,"
            "tools=excluded.tools, output_format=excluded.output_format",
            (aid, name, resp,
             json.dumps({"native": native, "external_optional": external}),
             json.dumps({"timeout_s": 30, "max_requests": 60,
                         "max_files": 2000}),
             OUTPUT_FORMAT))
    return list_agents()


def list_agents() -> list[dict]:
    ensure = db.rows("SELECT COUNT(*) c FROM cyber_agents")[0]["c"]
    if not ensure:
        return ensure_agents()
    assignments = {r["agent_id"]: r for r in
                   db.rows("SELECT * FROM agent_model_assignments")}
    out = []
    for a in db.rows("SELECT * FROM cyber_agents ORDER BY rowid"):
        a["tools"] = json.loads(a["tools"] or "{}")
        a["limits"] = json.loads(a["limits"] or "{}")
        a["model_assignment"] = assignments.get(a["id"])
        a["executions"] = db.rows(
            "SELECT id,kind,status,started_at,finished_at,error FROM "
            "cyber_executions WHERE agent_id=? ORDER BY started_at DESC "
            "LIMIT 5", (a["id"],))
        out.append(a)
    return out


def set_agent_enabled(agent_id: str, enabled: bool) -> dict:
    ensure_agents()
    if not db.row("SELECT id FROM cyber_agents WHERE id=?", (agent_id,)):
        raise ValueError(f"Unknown cyber agent {agent_id}")
    db.execute("UPDATE cyber_agents SET enabled=? WHERE id=?",
               (1 if enabled else 0, agent_id))
    return [a for a in list_agents() if a["id"] == agent_id][0]


# ---------------------------------------------------------------- targets
def register_target(name: str, base_url: str = "", local_path: str = "",
                    allowed_hosts=None, allowed_paths=None,
                    allowed_ports=None, allow_active: bool = False,
                    authorization: str = "") -> dict:
    if not name.strip():
        raise ValueError("Target name required")
    if not base_url and not local_path:
        raise ValueError("Register a base_url and/or a local_path")
    hosts, ports, paths = [], [], ["/"]
    kind = "hybrid" if base_url and local_path else (
        "web" if base_url else "local_path")
    if base_url:
        u = urlparse(base_url)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError("base_url must be http(s)://host[:port][/path]")
        if u.username or u.password:
            raise ValueError("Credentials in target URL are not accepted")
        hosts = [_norm_host(h) for h in (allowed_hosts or [u.hostname])]
        if any(not h or "/" in h or ":" in h.replace("::", "")
               and not _is_ip_literal(h.strip("[]")) for h in hosts):
            raise ValueError("allowed_hosts must be plain hostnames/IPs "
                             "(or *.domain)")
        ports = allowed_ports or [u.port or (443 if u.scheme == "https"
                                             else 80)]
        if any(not (1 <= int(p) <= 65535) for p in ports):
            raise ValueError("allowed_ports must be 1..65535")
        paths = [_norm_path(p) for p in (allowed_paths or [u.path or "/"])]
        _h = _norm_host(u.hostname)
        _is_loop = _h in LOOPBACK or (_is_ip_literal(_h) and
                                      ipaddress.ip_address(_h).is_loopback)
        if not _is_loop and not authorization.strip():
            raise ValueError(
                "Non-loopback target requires a stated authorization "
                "basis (own infrastructure / approved client / staging "
                "/ CTF). Scope is never assumed.")
        if not authorization.strip():
            authorization = "localhost/lab target (default scope)"
    if local_path:
        p = Path(local_path).expanduser()
        if not p.is_dir():
            raise ValueError(f"local_path is not a directory: {local_path}")
        local_path = str(p.resolve())
        if not authorization.strip():
            authorization = "user-registered local directory"
    tid = db.new_id()
    db.execute(
        "INSERT INTO cyber_targets(id,name,kind,base_url,local_path,"
        "allowed_hosts,allowed_paths,allowed_ports,allow_active,"
        "authorization,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (tid, name.strip(), kind, base_url, local_path, json.dumps(hosts),
         json.dumps(paths), json.dumps([int(p) for p in ports]),
         1 if allow_active else 0, authorization.strip(),
         db.now(), db.now()))
    db.log("info", "cyber", f"Target registered: {name} ({kind}) "
                            f"active={'yes' if allow_active else 'no'}")
    return get_target(tid)


def _target_view(t: dict) -> dict:
    for k in ("allowed_hosts", "allowed_paths", "allowed_ports"):
        t[k] = json.loads(t[k] or "[]")
    t["allow_active"] = bool(t["allow_active"])
    t["findings_open"] = db.row(
        "SELECT COUNT(*) c FROM cyber_findings WHERE target_id=? AND "
        "status IN ('CONFIRMED','LIKELY','UNVERIFIED','REGRESSION')",
        (t["id"],))["c"]
    return t


def get_target(tid: str) -> dict:
    t = db.row("SELECT * FROM cyber_targets WHERE id=?", (tid,))
    if not t:
        raise ValueError(f"Unknown target {tid}")
    return _target_view(t)


def list_targets() -> list[dict]:
    return [_target_view(t) for t in
            db.rows("SELECT * FROM cyber_targets ORDER BY created_at")]


def delete_target(tid: str) -> dict:
    get_target(tid)
    db.execute("DELETE FROM cyber_findings WHERE target_id=?", (tid,))
    db.execute("DELETE FROM cyber_targets WHERE id=?", (tid,))
    return {"deleted": tid}


def update_target(tid: str, allow_active=None, authorization=None) -> dict:
    t = get_target(tid)
    if allow_active is not None:
        db.execute("UPDATE cyber_targets SET allow_active=?,updated_at=? "
                   "WHERE id=?", (1 if allow_active else 0, db.now(), tid))
    if authorization:
        db.execute("UPDATE cyber_targets SET authorization=?,updated_at=? "
                   "WHERE id=?", (authorization, db.now(), tid))
    return get_target(tid)


def _norm_host(host: str) -> str:
    h = (host or "").strip().strip("[]").lower().rstrip(".")
    try:
        return h.encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        return h


def _host_allowed(host: str, allowed: list) -> bool:
    host = _norm_host(host)
    if not host:
        return False
    for pat in allowed:
        pat = _norm_host(str(pat))
        if pat.startswith("*."):
            suffix = pat[1:]  # ".example.com"
            # Wildcard = exactly one extra label, never the apex and
            # never multi-level (a.b.example.com is out of scope).
            if host.endswith(suffix):
                label = host[:-len(suffix)]
                if label and "." not in label:
                    return True
        elif host == pat:
            return True
    return False


class TLSVerificationError(ScopeError):
    """Certificate did not verify. Reported, never silently bypassed."""


# Cloud metadata endpoints: blocked unconditionally, lab flag or not.
_METADATA_IPS = {ipaddress.ip_address(a) for a in
                 ("169.254.169.254", "169.254.170.2", "fd00:ec2::254",
                  "100.100.100.200")}


def _ip_block_reason(ip) -> str:
    """'' if the address may be contacted under current policy."""
    if ip in _METADATA_IPS:
        return "cloud metadata address"
    if ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return "multicast/reserved/unspecified address"
    if ip.is_global:
        return ""
    # loopback / private / link-local / CGNAT / documentation ranges
    if config.allow_local_lab_targets() and (ip.is_loopback or ip.is_private):
        return ""
    return ("non-public address (loopback/private/link-local); set "
            "VENOM_ALLOW_LOCAL_LAB_TARGETS=1 only for authorized "
            "local-lab targets")


def resolve_validated(host: str, port: int) -> list:
    """Resolve ALL addresses for host and validate every one.

    DNS-rebinding defence: if ANY answer is blocked (mixed public +
    private answers included) the whole name is refused, and callers
    connect to one of these exact IPs (pinning) instead of re-resolving.
    """
    host = _norm_host(host)
    # Ambiguous numeric forms (2130706433, 0x7f000001, 0177.0.0.1) are
    # parsed differently by different stacks: refuse outright.
    if re.fullmatch(r"(0[xX][0-9a-fA-F]+|\d+)(\.(0[xX][0-9a-fA-F]+|\d+))*",
                    host) and not _is_ip_literal(host):
        raise ScopeError(f"Refused ambiguous numeric host {host!r}")
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as e:
        raise ScopeError(f"DNS resolution failed for {host}: {e}") from e
    ips = []
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        # IPv4-mapped IPv6 must be judged as the embedded IPv4.
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if ip not in ips:
            ips.append(ip)
    if not ips:
        raise ScopeError(f"DNS resolution returned no addresses for {host}")
    for ip in ips:
        reason = _ip_block_reason(ip)
        if reason:
            raise ScopeError(
                f"Refused {host} -> {ip}: {reason}. No network call "
                "was made.")
    return ips


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def connect_pinned(host: str, port: int, timeout: float = 8.0,
                   ssl_context=None):
    """TCP (optionally TLS) connect to a validated, pinned IP.
    TLS SNI / hostname verification still use the original hostname."""
    ips = resolve_validated(host, port)
    last = None
    for ip in ips:
        try:
            sock = socket.create_connection((str(ip), port),
                                            timeout=timeout)
        except OSError as e:
            last = e
            continue
        if ssl_context is not None:
            try:
                return ssl_context.wrap_socket(sock,
                                               server_hostname=host)
            except ssl.SSLCertVerificationError as e:
                sock.close()
                raise TLSVerificationError(
                    f"TLS certificate verification failed for "
                    f"{host}:{port}: {e}") from e
            except Exception:
                sock.close()
                raise
        return sock
    raise last or OSError(f"connect failed for {host}:{port}")


def _norm_path(path: str) -> str:
    # Decode %-escapes (incl. %2e%2e, %2f) before judging scope so an
    # encoded traversal cannot slip past a prefix check.
    decoded = unquote(path or "/")
    if "\\" in decoded or "\x00" in decoded:
        raise ScopeError(f"Refused suspicious path {path!r}")
    parts = []
    for seg in decoded.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if parts:
                parts.pop()
            else:
                raise ScopeError(
                    f"Refused path escaping scope root: {path!r}")
        else:
            parts.append(seg)
    return "/" + "/".join(parts)


def assert_in_scope(target: dict, url: str) -> None:
    """Deterministic scope gate. Raises ScopeError BEFORE any network
    call. This is the single choke point for web checks."""
    if any(ord(c) < 0x20 or c == " " for c in url) or "\\" in url:
        raise ScopeError(f"Refused malformed URL: {url!r}")
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ScopeError(f"Refused (not an http/https URL): {url}")
    if u.username or u.password:
        raise ScopeError("Refused URL with embedded credentials")
    try:
        port = u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        raise ScopeError(f"Refused invalid port in URL: {url}")
    if not _host_allowed(u.hostname, target["allowed_hosts"]):
        raise ScopeError(
            f"Refused out-of-scope host {u.hostname} — allowlist is "
            f"{target['allowed_hosts']}. No network call was made.")
    # Origin scope (0.4.6): scheme must match the target's base scheme —
    # an https target must not be downgraded/redirected to http on the
    # same host:port, and vice versa.
    base_scheme = urlparse(target.get("base_url") or "").scheme
    if base_scheme in ("http", "https") and u.scheme != base_scheme:
        raise ScopeError(
            f"Refused out-of-scope scheme {u.scheme} — target origin "
            f"scheme is {base_scheme}. No network call was made.")
    if target["allowed_ports"] and port not in target["allowed_ports"]:
        raise ScopeError(
            f"Refused out-of-scope port {port} — allowlist is "
            f"{target['allowed_ports']}. No network call was made.")
    path = _norm_path(u.path or "/")
    allowed = [_norm_path(p) for p in target["allowed_paths"]]
    if not any(path == p or p == "/" or path.startswith(p + "/")
               for p in allowed):
        raise ScopeError(
            f"Refused out-of-scope path {path} — allowlist is "
            f"{target['allowed_paths']}. No network call was made.")


_MAX_RESPONSE_BYTES = 2_000_000


def _tls_verify_for(ips) -> tuple[bool, str]:
    """verify=True always, except the explicitly labelled lab case:
    local-lab flag AND self-signed flag AND every resolved address is
    loopback/private."""
    if (config.allow_local_lab_targets()
            and config.allow_lab_self_signed_tls()
            and all(ip.is_loopback or ip.is_private for ip in ips)):
        return False, ("LAB-ONLY: TLS verification disabled by explicit "
                       "VENOM_ALLOW_LAB_SELF_SIGNED_TLS=1")
    return True, ""


def fetch(target: dict, url: str, method: str = "GET",
          headers: dict | None = None, timeout: float = 10.0,
          max_bytes: int = _MAX_RESPONSE_BYTES):
    """Scope-checked, DNS-validated, IP-pinned HTTP.

    - Scope (host/port/path) re-checked on the initial URL and every
      redirect hop; out-of-scope or https->http downgrade redirects are
      reported, never followed.
    - All DNS answers validated (SSRF/rebinding); the TCP connection
      goes to a validated IP while Host header and TLS SNI/cert
      verification keep the original hostname.
    - TLS verify=True by default (see _tls_verify_for for the labelled
      lab exception). Invalid certs raise TLSVerificationError.
    - Response body capped at max_bytes (truncation noted in hops).
    """
    method = method.upper()
    if method not in ("GET", "HEAD", "OPTIONS"):
        raise ScopeError(f"Refused method {method}: cyber fetch is "
                         "read-only (GET/HEAD/OPTIONS)")
    assert_in_scope(target, url)
    if db.emergency_stopped():
        raise ScopeError("Emergency stop is ON — cyber checks are blocked")
    hops, current = [], url
    for _ in range(4):
        assert_in_scope(target, current)
        u = urlparse(current)
        host = _norm_host(u.hostname)
        port = u.port or (443 if u.scheme == "https" else 80)
        ips = resolve_validated(host, port)
        verify, tls_note = _tls_verify_for(ips)
        ip = ips[0]
        pinned_host = f"[{ip}]" if ip.version == 6 else str(ip)
        pinned = urlunparse(u._replace(
            netloc=f"{pinned_host}:{port}", fragment=""))
        hdrs = {"User-Agent": "ITACHI-Cyber/3b (authorized assessment)",
                "Host": host if port in (80, 443) else f"{host}:{port}"}
        hdrs.update(headers or {})
        hdrs["Host"] = host if port in (80, 443) else f"{host}:{port}"
        extensions = {"sni_hostname": host} if u.scheme == "https" else {}
        try:
            with httpx.Client(timeout=timeout, follow_redirects=False,
                              verify=verify, trust_env=False) as client:
                with client.stream(method, pinned, headers=hdrs,
                                   extensions=extensions) as resp:
                    body = b""
                    truncated = False
                    for chunk in resp.iter_bytes():
                        body += chunk
                        if len(body) > max_bytes:
                            body, truncated = body[:max_bytes], True
                            break
                    r = httpx.Response(
                        resp.status_code,
                        headers=[(k.decode("latin-1"), v.decode("latin-1"))
                                 for k, v in resp.headers.raw],
                        content=body, request=resp.request)
        except httpx.ConnectError as e:
            cause = e.__cause__ or e
            if isinstance(cause, ssl.SSLCertVerificationError) or \
                    "certificate verify failed" in str(e).lower():
                raise TLSVerificationError(
                    f"TLS certificate verification failed for "
                    f"{host}:{port}: {cause}") from e
            raise
        hop = {"url": current, "status": r.status_code,
               "pinned_ip": str(ip), "tls_verify": verify}
        if tls_note:
            hop["tls_note"] = tls_note
        if truncated:
            hop["truncated_at_bytes"] = max_bytes
        hops.append(hop)
        loc = r.headers.get("location")
        if r.status_code in (301, 302, 303, 307, 308) and loc \
                and method == "GET":
            nxt = urljoin(current, loc)
            if urlparse(current).scheme == "https" and \
                    urlparse(nxt).scheme == "http":
                return r, hops, ("https->http downgrade redirect not "
                                 f"followed: {nxt}")
            try:
                assert_in_scope(target, nxt)
                # DNS for the redirect target is validated at the top
                # of the next loop iteration, before connecting.
            except ScopeError:
                return r, hops, f"redirect out of scope not followed: {nxt}"
            current = nxt
            continue
        return r, hops, ""
    return r, hops, "redirect limit reached"


# --------------------------------------------------------------- findings
# check_id -> (severity, cvss, cwe, remediation)
CHECK_META = {
    "missing-csp": ("MEDIUM", 5.3, "CWE-693",
                    "Add a Content-Security-Policy header (start with "
                    "default-src 'self' and tighten)."),
    "missing-x-content-type-options": ("LOW", 3.7, "CWE-693",
                    "Add X-Content-Type-Options: nosniff."),
    "missing-frame-protection": ("MEDIUM", 4.3, "CWE-1021",
                    "Add X-Frame-Options: DENY/SAMEORIGIN or CSP "
                    "frame-ancestors."),
    "missing-referrer-policy": ("LOW", 3.7, "CWE-200",
                    "Add Referrer-Policy: no-referrer or strict-origin."),
    "missing-permissions-policy": ("LOW", 3.7, "CWE-693",
                    "Add a Permissions-Policy restricting camera/mic/"
                    "geolocation unless needed."),
    "missing-hsts": ("MEDIUM", 5.3, "CWE-319",
                    "Add Strict-Transport-Security: max-age=31536000; "
                    "includeSubDomains on HTTPS."),
    "plain-http": ("MEDIUM", 5.9, "CWE-319",
                    "Serve over HTTPS and redirect HTTP to HTTPS."),
    "cookie-no-httponly": ("MEDIUM", 4.3, "CWE-1004",
                    "Set HttpOnly on session/auth cookies."),
    "cookie-no-secure": ("MEDIUM", 4.3, "CWE-614",
                    "Set Secure on cookies so they only travel over HTTPS."),
    "cookie-no-samesite": ("LOW", 3.7, "CWE-1275",
                    "Set SameSite=Lax or Strict on cookies."),
    "cors-wildcard-credentials": ("HIGH", 7.5, "CWE-942",
                    "Never combine Access-Control-Allow-Origin: * (or "
                    "reflected origin) with Allow-Credentials: true; "
                    "allowlist trusted origins."),
    "cors-wildcard": ("LOW", 3.7, "CWE-942",
                    "Restrict Access-Control-Allow-Origin to trusted "
                    "origins instead of *."),
    "version-disclosure": ("LOW", 3.7, "CWE-200",
                    "Remove version numbers from Server/X-Powered-By "
                    "headers."),
    "directory-listing": ("MEDIUM", 5.3, "CWE-548",
                    "Disable autoindex/directory listing on the server."),
    "error-disclosure": ("MEDIUM", 5.3, "CWE-209",
                    "Return generic error pages; log stack traces "
                    "server-side only (debug off in production)."),
    "exposed-env-file": ("CRITICAL", 9.1, "CWE-538",
                    "Remove .env from the web root immediately, rotate "
                    "every secret it contained, block dotfiles."),
    "exposed-sensitive-file": ("HIGH", 7.5, "CWE-538",
                    "Remove the file from the web root and block access."),
    "tls-expired": ("HIGH", 7.4, "CWE-295",
                    "Renew the TLS certificate."),
    "tls-expiring": ("MEDIUM", 5.3, "CWE-295",
                    "Renew the TLS certificate before it expires."),
    "tls-old-version": ("HIGH", 7.4, "CWE-327",
                    "Disable TLS < 1.2; offer TLS 1.2+ only."),
    "tls-untrusted": ("MEDIUM", 5.9, "CWE-295",
                    "Use a certificate from a trusted CA (self-signed "
                    "is only acceptable in a lab)."),
    "openapi-exposed": ("LOW", 3.7, "CWE-200",
                    "Require auth for API docs/schema in production, "
                    "or accept the disclosure consciously."),
    "dangerous-http-methods": ("LOW", 3.7, "CWE-749",
                    "Disable TRACE and unused write methods."),
    "secret-in-source": ("HIGH", 7.5, "CWE-798",
                    "Remove the secret from source, rotate it, load "
                    "from environment/secret manager, purge history."),
    "dependency-known-vuln": ("HIGH", 7.5, "CWE-1395",
                    "Upgrade the dependency past the affected range."),
    "dependency-unpinned": ("LOW", 3.7, "CWE-1104",
                    "Pin exact versions + commit a lockfile so builds "
                    "are reproducible and auditable."),
    "dependency-vcs-or-url": ("MEDIUM", 5.3, "CWE-829",
                    "Depend on registry releases with hashes instead "
                    "of git/URL sources where possible."),
    "config-debug": ("HIGH", 7.5, "CWE-489",
                    "Disable debug mode outside local development."),
    "config-default-credentials": ("CRITICAL", 9.8, "CWE-798",
                    "Remove default credentials; force a unique "
                    "password/secret per deployment."),
    "config-tls-verify-off": ("HIGH", 7.4, "CWE-295",
                    "Enable TLS certificate verification."),
    "config-wildcard-cors": ("MEDIUM", 5.3, "CWE-942",
                    "Allowlist CORS origins in code."),
    "config-committed-env": ("HIGH", 7.5, "CWE-538",
                    "Remove .env from the repo, add it to .gitignore, "
                    "rotate contained secrets."),
    "cloud-public-bucket": ("HIGH", 7.5, "CWE-732",
                    "Make the bucket private; grant least-privilege."),
    "cloud-open-ingress": ("HIGH", 7.5, "CWE-284",
                    "Restrict ingress CIDRs; never 0.0.0.0/0 for "
                    "admin/database ports."),
    "cloud-privileged-container": ("HIGH", 7.5, "CWE-250",
                    "Drop privileged mode / runAsRoot; use least "
                    "privilege securityContext."),
    "mobile-debuggable": ("HIGH", 7.5, "CWE-489",
                    "android:debuggable=false in release builds."),
    "mobile-allow-backup": ("MEDIUM", 5.3, "CWE-922",
                    "android:allowBackup=false or define backup rules."),
    "mobile-cleartext": ("MEDIUM", 5.9, "CWE-319",
                    "Disable cleartext traffic; use HTTPS."),
}


def redact(value: str) -> str:
    v = str(value)
    digest = hashlib.sha256(v.encode()).hexdigest()[:8]
    return f"[redacted len={len(v)} sha256:{digest}]"


def record_finding(target_id: str, agent_id: str, check_id: str,
                   title: str, affected: str, evidence: dict,
                   status: str = "CONFIRMED", confidence: float = 0.95,
                   run_id: str = "", severity: str | None = None,
                   cvss=None, cwe: str | None = None,
                   remediation: str | None = None) -> dict:
    meta = CHECK_META.get(check_id, ("INFORMATIONAL", None, "", ""))
    severity = severity or meta[0]
    cvss = meta[1] if cvss is None else cvss
    cwe = meta[2] if cwe is None else cwe
    remediation = meta[3] if remediation is None else remediation
    fp = hashlib.sha256(f"{check_id}|{affected}".encode()).hexdigest()[:24]
    existing = db.row("SELECT * FROM cyber_findings WHERE target_id=? AND "
                      "fingerprint=?", (target_id, fp))
    now = db.now()
    if existing:
        new_status = status
        if existing["status"] == "FIXED" and status in (
                "CONFIRMED", "LIKELY"):
            new_status = "REGRESSION"
        elif existing["status"] == "FALSE POSITIVE":
            new_status = "FALSE POSITIVE"  # human verdict stands
        db.execute(
            "UPDATE cyber_findings SET agent_id=?,title=?,severity=?,"
            "status=?,confidence=?,cvss=?,cwe=?,evidence=?,remediation=?,"
            "run_id=?,last_seen=? WHERE id=?",
            (agent_id, title, severity, new_status, confidence, cvss, cwe,
             json.dumps(evidence)[:8000], remediation, run_id, now,
             existing["id"]))
        return get_finding(existing["id"])
    fid = db.new_id()
    db.execute(
        "INSERT INTO cyber_findings(id,target_id,agent_id,check_id,title,"
        "severity,status,confidence,cvss,cwe,affected,evidence,remediation,"
        "fingerprint,run_id,first_seen,last_seen) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (fid, target_id, agent_id, check_id, title, severity, status,
         confidence, cvss, cwe, affected, json.dumps(evidence)[:8000],
         remediation, fp, run_id, now, now))
    return get_finding(fid)


def get_finding(fid: str) -> dict:
    f = db.row("SELECT * FROM cyber_findings WHERE id=?", (fid,))
    if not f:
        raise ValueError(f"Unknown finding {fid}")
    f["evidence"] = json.loads(f["evidence"] or "{}")
    return f


def list_findings(target_id: str = "", status: str = "") -> list[dict]:
    sql, params = "SELECT * FROM cyber_findings WHERE 1=1", []
    if target_id:
        sql += " AND target_id=?"; params.append(target_id)
    if status:
        sql += " AND status=?"; params.append(status)
    sql += (" ORDER BY CASE severity WHEN 'CRITICAL' THEN 0 WHEN 'HIGH' "
            "THEN 1 WHEN 'MEDIUM' THEN 2 WHEN 'LOW' THEN 3 ELSE 4 END, "
            "last_seen DESC")
    out = db.rows(sql, params)
    for f in out:
        f["evidence"] = json.loads(f["evidence"] or "{}")
    return out


def set_finding_status(fid: str, status: str) -> dict:
    if status not in STATUSES:
        raise ValueError(f"Status must be one of {STATUSES}")
    get_finding(fid)
    db.execute("UPDATE cyber_findings SET status=?,last_seen=? WHERE id=?",
               (status, db.now(), fid))
    return get_finding(fid)


# ------------------------------------------------------------ web checks
def _base(target: dict) -> str:
    return target["base_url"].rstrip("/") + "/"


def check_headers_cookies(target, run_id=""):
    """Passive: one GET of the base URL. Returns (findings, obs)."""
    url = _base(target)
    try:
        r, hops, note = fetch(target, url)
    except TLSVerificationError as e:
        f = record_finding(
            target["id"], "cyber-web", "tls-untrusted",
            "TLS certificate does not verify (invalid/self-signed/"
            "expired/mismatched)", url, {"error": str(e)[:300]},
            status="CONFIRMED", confidence=0.95, run_id=run_id)
        return [f], {"url": url, "tls_error": str(e)[:300],
                     "coverage": "failed: TLS verification"}
    h = {k.lower(): v for k, v in r.headers.items()}
    findings, obs = [], {"url": url, "status": r.status_code, "hops": hops,
                         "headers_present": sorted(h)}
    if note:
        obs["note"] = note
    is_https = urlparse(url).scheme == "https"
    host = urlparse(url).hostname
    checks = [
        ("content-security-policy", "missing-csp",
         "Missing Content-Security-Policy header"),
        ("x-content-type-options", "missing-x-content-type-options",
         "Missing X-Content-Type-Options header"),
        ("referrer-policy", "missing-referrer-policy",
         "Missing Referrer-Policy header"),
        ("permissions-policy", "missing-permissions-policy",
         "Missing Permissions-Policy header"),
    ]
    for header, cid, title in checks:
        if header not in h:
            findings.append(record_finding(
                target["id"], "cyber-web", cid, title, url,
                {"response_status": r.status_code,
                 "header_absent": header}, run_id=run_id))
    if "x-frame-options" not in h and "frame-ancestors" not in \
            h.get("content-security-policy", ""):
        findings.append(record_finding(
            target["id"], "cyber-web", "missing-frame-protection",
            "Missing clickjacking protection (X-Frame-Options / "
            "frame-ancestors)", url, {"response_status": r.status_code},
            run_id=run_id))
    if is_https and "strict-transport-security" not in h:
        findings.append(record_finding(
            target["id"], "cyber-web", "missing-hsts",
            "Missing Strict-Transport-Security (HSTS) on HTTPS", url,
            {"response_status": r.status_code}, run_id=run_id))
    if not is_https and host not in LOOPBACK:
        findings.append(record_finding(
            target["id"], "cyber-web", "plain-http",
            "Site served over plain HTTP", url,
            {"scheme": "http"}, run_id=run_id))
    # cookies (raw Set-Cookie headers; httpx joins with ", " sometimes,
    # so read from the raw header list when available)
    raw_cookies = []
    try:
        raw_cookies = r.headers.get_list("set-cookie")
    except Exception:
        if "set-cookie" in h:
            raw_cookies = [h["set-cookie"]]
    obs["cookies"] = [c.split("=")[0] for c in raw_cookies]
    _auth_cookie = re.compile(
        r"(?i)(session|sess|auth|token|sid|jwt|login|csrf|xsrf|remember)")
    for cookie in raw_cookies:
        name = cookie.split("=")[0].strip()
        # Parse attributes properly: "httponly" inside a cookie VALUE
        # must not count as the HttpOnly flag.
        attrs = {part.strip().split("=")[0].strip().lower()
                 for part in cookie.split(";")[1:]}
        low = cookie.lower()
        # Flag-strength findings only for auth/session-like cookies;
        # a missing HttpOnly on an analytics cookie is noise (FP).
        sensitive_cookie = bool(_auth_cookie.search(name))
        if sensitive_cookie and "httponly" not in attrs:
            findings.append(record_finding(
                target["id"], "cyber-web", "cookie-no-httponly",
                f"Cookie '{name}' missing HttpOnly", f"{url} cookie:{name}",
                {"cookie": name, "flags_present":
                 [f for f in ("httponly", "secure", "samesite")
                  if f in attrs]}, run_id=run_id))
        if sensitive_cookie and "samesite" not in attrs:
            findings.append(record_finding(
                target["id"], "cyber-web", "cookie-no-samesite",
                f"Cookie '{name}' missing SameSite",
                f"{url} cookie:{name}", {"cookie": name}, run_id=run_id))
        if sensitive_cookie and "secure" not in attrs:
            # On plain-HTTP loopback this is expected lab behaviour:
            # LIKELY, not CONFIRMED. On HTTPS / real hosts: CONFIRMED.
            confirmed = is_https or host not in LOOPBACK
            findings.append(record_finding(
                target["id"], "cyber-web", "cookie-no-secure",
                f"Cookie '{name}' missing Secure flag",
                f"{url} cookie:{name}", {"cookie": name,
                                          "scheme": urlparse(url).scheme},
                status="CONFIRMED" if confirmed else "LIKELY",
                confidence=0.95 if confirmed else 0.6, run_id=run_id))
    # fingerprint / version disclosure
    for header in ("server", "x-powered-by"):
        val = h.get(header, "")
        if re.search(r"\d+\.\d+", val):
            findings.append(record_finding(
                target["id"], "cyber-web", "version-disclosure",
                f"Version disclosure in {header} header", url,
                {"header": header, "value": val[:120]}, run_id=run_id))
    obs["server"] = h.get("server", "")
    obs["powered_by"] = h.get("x-powered-by", "")
    return findings, obs


def check_cors(target, run_id=""):
    url = _base(target)
    findings = []
    r, _, _ = fetch(target, url, headers={
        "Origin": "https://itachi-cors-probe.example"})
    acao = r.headers.get("access-control-allow-origin", "")
    acac = r.headers.get("access-control-allow-credentials", "").lower()
    obs = {"acao": acao, "acac": acac}
    if acao and acac == "true" and acao in (
            "*", "https://itachi-cors-probe.example"):
        findings.append(record_finding(
            target["id"], "cyber-web", "cors-wildcard-credentials",
            "CORS allows any/reflected origin WITH credentials", url,
            {"acao": acao, "acac": acac}, run_id=run_id))
    elif acao == "*":
        findings.append(record_finding(
            target["id"], "cyber-web", "cors-wildcard",
            "CORS Access-Control-Allow-Origin: *", url, {"acao": acao},
            status="LIKELY", confidence=0.7, run_id=run_id))
    return findings, obs


_ERROR_PATTERNS = [
    r"Traceback \(most recent call last\)", r"at [\w.$]+\([\w.]+:\d+\)",
    r"SQL syntax.*MySQL", r"ORA-\d{5}", r"Microsoft OLE DB",
    r"Fatal error:.*on line \d+", r"Warning:.*on line \d+",
    r"Stack trace:", r"File \"[^\"]+\", line \d+",
]


def check_error_disclosure(target, run_id=""):
    probe = urljoin(_base(target), "itachi-nonexistent-probe-404")
    try:
        r, _, _ = fetch(target, probe)
    except ScopeError:
        raise
    except Exception as e:
        return [], {"error": str(e)[:200]}
    body = r.text[:20000]
    for pat in _ERROR_PATTERNS:
        m = re.search(pat, body)
        if m:
            return [record_finding(
                target["id"], "cyber-web", "error-disclosure",
                "Error page discloses stack trace / internal detail",
                probe, {"status": r.status_code, "pattern": pat,
                        "excerpt": body[max(0, m.start()-40):
                                        m.start()+120][:200]},
                run_id=run_id)], {"status": r.status_code}
    return [], {"status": r.status_code, "error_disclosure": "none seen"}


_SENSITIVE_PATHS = [".env", ".git/config", "wp-config.php.bak",
                    "config.php.bak", ".aws/credentials", "backup.sql"]


def check_exposed_files(target, run_id=""):
    """ACTIVE probe — caller must have verified allow_active."""
    findings, obs = [], []
    for rel in _SENSITIVE_PATHS:
        url = urljoin(_base(target), rel)
        try:
            r, _, _ = fetch(target, url)
        except ScopeError as e:
            obs.append({"path": rel, "skipped": str(e)})
            continue
        except Exception as e:
            obs.append({"path": rel, "error": str(e)[:120]})
            continue
        body = r.text[:20000]
        obs.append({"path": rel, "status": r.status_code})
        if r.status_code != 200 or not body.strip():
            continue
        if rel == ".env":
            keys = re.findall(r"^([A-Z][A-Z0-9_]{2,})=", body, re.M)
            if keys:
                findings.append(record_finding(
                    target["id"], "cyber-web", "exposed-env-file",
                    "Exposed .env file with secrets (values redacted)",
                    url, {"status": 200, "variable_names": keys[:20],
                          "values": "REDACTED — never stored"},
                    run_id=run_id))
                continue
        if rel == ".git/config" and "[core]" in body:
            findings.append(record_finding(
                target["id"], "cyber-web", "exposed-sensitive-file",
                "Exposed .git/config", url, {"status": 200},
                run_id=run_id))
        elif rel not in (".env",) and re.search(
                r"(password|secret|api[_-]?key|BEGIN .*PRIVATE KEY)",
                body, re.I):
            findings.append(record_finding(
                target["id"], "cyber-web", "exposed-sensitive-file",
                f"Exposed sensitive file {rel} (content redacted)", url,
                {"status": 200, "content": redact(body)}, run_id=run_id))
    # directory listing on base + a common dir
    for rel in ("", "uploads/", "files/"):
        url = urljoin(_base(target), rel) if rel else _base(target)
        try:
            r, _, _ = fetch(target, url)
        except Exception:
            continue
        if r.status_code == 200 and re.search(
                r"<title>Index of /|Index of /", r.text[:20000]):
            findings.append(record_finding(
                target["id"], "cyber-web", "directory-listing",
                "Directory listing enabled", url, {"status": 200},
                run_id=run_id))
    return findings, {"probed": obs}


# ------------------------------------------------------- TLS / network
def check_tls(target, run_id=""):
    """TLS version + certificate. Scope: host/port from the target
    allowlist only. Returns (findings, observation)."""
    u = urlparse(target["base_url"])
    host = u.hostname
    port = u.port or 443
    if not _host_allowed(host, target["allowed_hosts"]) or (
            target["allowed_ports"] and port not in target["allowed_ports"]):
        raise ScopeError(f"Refused TLS check out of scope: {host}:{port}")
    findings, obs = [], {"host": host, "port": port}
    # Inspection handshake is unverified ONLY to read cert details;
    # trust is judged by the verified handshake below / fetch().
    ctx = ssl._create_unverified_context()
    try:
        with connect_pinned(host, port, timeout=8,
                            ssl_context=ctx) as ss:
            if True:
                obs["tls_version"] = ss.version()
                obs["cipher"] = ss.cipher()[0] if ss.cipher() else ""
                der = ss.getpeercert(binary_form=True)
    except Exception as e:
        obs["error"] = str(e)[:200]
        return findings, obs
    if obs.get("tls_version") in ("TLSv1", "TLSv1.1", "SSLv3"):
        findings.append(record_finding(
            target["id"], "cyber-network", "tls-old-version",
            f"Old TLS version negotiated: {obs['tls_version']}",
            f"{host}:{port}", {"tls_version": obs["tls_version"]},
            run_id=run_id))
    # certificate details via cryptography (already a dependency)
    try:
        from cryptography import x509
        cert = x509.load_der_x509_certificate(der)
        obs["cert_subject"] = cert.subject.rfc4514_string()[:160]
        obs["cert_issuer"] = cert.issuer.rfc4514_string()[:160]
        obs["cert_not_after"] = cert.not_valid_after_utc.isoformat()
        obs["self_signed"] = cert.subject == cert.issuer
        days = (cert.not_valid_after_utc
                - datetime.now(timezone.utc)).days
        obs["cert_days_remaining"] = days
        if days < 0:
            findings.append(record_finding(
                target["id"], "cyber-network", "tls-expired",
                "TLS certificate expired", f"{host}:{port}",
                {"not_after": obs["cert_not_after"]}, run_id=run_id))
        elif days < 30:
            findings.append(record_finding(
                target["id"], "cyber-network", "tls-expiring",
                f"TLS certificate expires in {days} days",
                f"{host}:{port}", {"not_after": obs["cert_not_after"],
                                   "days_remaining": days},
                run_id=run_id))
        if obs["self_signed"] and not (
                config.allow_local_lab_targets()
                and config.allow_lab_self_signed_tls()):
            findings.append(record_finding(
                target["id"], "cyber-network", "tls-untrusted",
                "Self-signed TLS certificate on a non-loopback host",
                f"{host}:{port}", {"subject": obs["cert_subject"]},
                status="LIKELY", confidence=0.8, run_id=run_id))
    except Exception as e:
        obs["cert_parse_error"] = str(e)[:160]
    # verified handshake (trust) — failure on loopback lab is expected,
    # reported as observation, not a finding.
    try:
        vctx = ssl.create_default_context()
        with connect_pinned(host, port, timeout=8, ssl_context=vctx):
            obs["verified_handshake"] = "ok"
    except Exception as e:
        obs["verified_handshake"] = f"failed: {str(e)[:160]}"
        if not (config.allow_local_lab_targets()
                and config.allow_lab_self_signed_tls()) and not any(
                f["check_id"] == "tls-untrusted" for f in findings):
            findings.append(record_finding(
                target["id"], "cyber-network", "tls-untrusted",
                "TLS certificate does not verify against system trust",
                f"{host}:{port}", {"error": str(e)[:200]},
                status="LIKELY", confidence=0.8, run_id=run_id))
    return findings, obs


def check_network(target, run_id=""):
    """TCP connect + passive banner, ALLOWLISTED ports only."""
    u = urlparse(target["base_url"])
    host = u.hostname
    if not _host_allowed(host, target["allowed_hosts"]):
        raise ScopeError(f"Refused network check out of scope: {host}")
    obs = {"host": host, "ports": []}
    try:
        obs["resolved"] = [str(ip) for ip in resolve_validated(
            host, target["allowed_ports"][0]
            if target["allowed_ports"] else 80)]
    except Exception as e:
        obs["dns_error"] = str(e)[:200]
        return [], obs
    for port in target["allowed_ports"]:
        entry = {"port": port, "open": False}
        try:
            with connect_pinned(host, int(port), timeout=4) as s:
                entry["open"] = True
                s.settimeout(1.5)
                try:
                    banner = s.recv(200)
                    if banner:
                        entry["banner"] = banner.decode(
                            "utf-8", "replace").strip()[:160]
                except (socket.timeout, TimeoutError):
                    entry["banner"] = "(none — server waits for request)"
        except Exception as e:
            entry["error"] = str(e)[:120]
        obs["ports"].append(entry)
    findings = []
    if urlparse(target["base_url"]).scheme == "https":
        f, tls_obs = check_tls(target, run_id)
        findings += f
        obs["tls"] = tls_obs
    return findings, obs


def check_recon(target, run_id=""):
    obs = {}
    u = urlparse(target["base_url"])
    host = u.hostname
    if not _host_allowed(host, target["allowed_hosts"]):
        raise ScopeError(f"Refused recon out of scope: {host}")
    try:
        obs["resolved"] = [str(ip) for ip in resolve_validated(
            host, u.port or (443 if u.scheme == "https" else 80))]
    except Exception as e:
        obs["dns_error"] = str(e)[:200]
    for rel in ("robots.txt", "sitemap.xml"):
        url = urljoin(_base(target), rel)
        try:
            r, _, _ = fetch(target, url)
            obs[rel] = {"status": r.status_code,
                        "excerpt": r.text[:400] if r.status_code == 200
                        else ""}
        except ScopeError as e:
            obs[rel] = {"skipped": str(e)}
        except Exception as e:
            obs[rel] = {"error": str(e)[:120]}
    findings, hdr_obs = check_headers_cookies(target, run_id)
    # recon reports fingerprint as observation; header findings belong
    # to the web agent, so recon does not duplicate them.
    obs["fingerprint"] = {"server": hdr_obs.get("server", ""),
                          "powered_by": hdr_obs.get("powered_by", ""),
                          "status": hdr_obs.get("status")}
    if u.scheme == "https":
        _, obs["tls"] = check_tls(target, run_id)
    return [], obs


def check_api(target, run_id=""):
    findings, obs = [], {}
    for rel in ("openapi.json", "swagger.json", "api/openapi.json",
                "docs", "swagger-ui.html"):
        url = urljoin(_base(target), rel)
        try:
            r, _, _ = fetch(target, url)
        except Exception as e:
            obs[rel] = {"error": str(e)[:100]}
            continue
        obs[rel] = {"status": r.status_code}
        if r.status_code == 200 and (
                "openapi" in r.text[:2000].lower()
                or "swagger" in r.text[:2000].lower()):
            findings.append(record_finding(
                target["id"], "cyber-api", "openapi-exposed",
                f"API schema/docs publicly exposed at /{rel}", url,
                {"status": 200}, status="LIKELY", confidence=0.75,
                run_id=run_id))
    try:
        r, _, _ = fetch(target, _base(target), method="OPTIONS")
        allow = r.headers.get("allow", "")
        obs["allow_methods"] = allow
        bad = [m for m in ("TRACE",) if m in allow.upper()]
        if bad:
            findings.append(record_finding(
                target["id"], "cyber-api", "dangerous-http-methods",
                f"Dangerous HTTP methods allowed: {', '.join(bad)}",
                _base(target), {"allow": allow}, status="LIKELY",
                confidence=0.7, run_id=run_id))
    except Exception as e:
        obs["options_error"] = str(e)[:120]
    cors_f, cors_obs = check_cors(target, run_id)
    findings += [f for f in cors_f
                 if f["check_id"] == "cors-wildcard-credentials"]
    obs["cors"] = cors_obs
    return findings, obs


# ------------------------------------------------------------ file scans
_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__",
              "dist", "build", ".next", "vendor"}
_TEXT_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".yml",
             ".yaml", ".toml", ".ini", ".cfg", ".env", ".txt", ".md",
             ".php", ".rb", ".go", ".java", ".xml", ".tf", ".sh", ".sql",
             ".html", ".properties", ""}


def _iter_files(root: Path, max_files: int = 2000):
    count = 0
    root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fn in filenames:
            p = Path(dirpath) / fn
            if p.is_symlink():
                try:
                    if root not in p.resolve().parents and \
                            p.resolve() != root:
                        continue  # symlink escape refused
                except OSError:
                    continue
            if p.suffix.lower() not in _TEXT_EXT and fn not in (
                    "Dockerfile", ".env", "requirements.txt",
                    "package.json", "AndroidManifest.xml"):
                continue
            try:
                if p.stat().st_size > 512_000:
                    continue
            except OSError:
                continue
            count += 1
            if count > max_files:
                return
            yield p


def _read(p: Path) -> str:
    try:
        return p.read_text("utf-8", "replace")
    except OSError:
        return ""


def _entropy(s: str) -> float:
    if not s:
        return 0.0
    freq = {}
    for c in s:
        freq[c] = freq.get(c, 0) + 1
    return -sum((n / len(s)) * math.log2(n / len(s))
                for n in freq.values())


_SECRET_PATTERNS = [
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{30,}\b")),
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{6,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
]
_GENERIC_SECRET = re.compile(
    r"(?i)(api[_-]?key|secret|password|passwd|token|auth[_-]?key)"
    r"\s*[:=]\s*[\"']([^\"'\s]{12,})[\"']")
_PLACEHOLDERS = ("example", "changeme", "your-", "your_", "placeholder",
                 "xxxx", "test", "dummy", "sample", "<", "${", "os.environ",
                 "process.env", "getenv")


def scan_secrets(target, run_id=""):
    root = Path(target["local_path"])
    findings, scanned = [], 0
    for p in _iter_files(root):
        scanned += 1
        rel = str(p.relative_to(root))
        for lineno, line in enumerate(_read(p).splitlines(), 1):
            for kind, pat in _SECRET_PATTERNS:
                m = pat.search(line)
                if m:
                    findings.append(record_finding(
                        target["id"], "cyber-source-code",
                        "secret-in-source",
                        f"Hardcoded {kind} in source",
                        f"{rel}:{lineno}",
                        {"file": rel, "line": lineno, "kind": kind,
                         "value": redact(m.group(0))}, run_id=run_id))
            m = _GENERIC_SECRET.search(line)
            if m:
                value = m.group(2)
                low = value.lower()
                if any(ph in low for ph in _PLACEHOLDERS):
                    continue
                ent = _entropy(value)
                if len(value) >= 16 and ent >= 3.5:
                    findings.append(record_finding(
                        target["id"], "cyber-source-code",
                        "secret-in-source",
                        f"High-entropy hardcoded {m.group(1)} in source",
                        f"{rel}:{lineno}",
                        {"file": rel, "line": lineno,
                         "kind": "generic-" + m.group(1).lower(),
                         "entropy": round(ent, 2),
                         "value": redact(value)},
                        status="LIKELY", confidence=0.8, run_id=run_id))
    return findings, {"files_scanned": scanned, "root": str(root)}


_CONFIG_PATTERNS = [
    ("config-debug", re.compile(r"(?i)\bDEBUG\s*=\s*True\b"),
     "Debug mode enabled in code/config"),
    ("config-debug", re.compile(r"(?i)app\.run\([^)]*debug\s*=\s*True"),
     "Flask debug mode enabled"),
    ("config-tls-verify-off", re.compile(r"verify\s*=\s*False"),
     "TLS certificate verification disabled (verify=False)"),
    ("config-wildcard-cors", re.compile(
        r"(?i)(allow_origins|Access-Control-Allow-Origin|cors\()\s*[:=]?\s*"
        r"[\[\"']?\s*\*"),
     "Wildcard CORS origin in code"),
    ("config-default-credentials", re.compile(
        r"(?i)(password|passwd|secret_key|api_key)\s*[:=]\s*[\"']"
        r"(admin|password|changeme|default|123456|letmein)[\"']"),
     "Default/weak credential hardcoded"),
]


def scan_config(target, run_id=""):
    root = Path(target["local_path"])
    findings, scanned = [], 0
    for p in _iter_files(root):
        scanned += 1
        rel = str(p.relative_to(root))
        if p.name == ".env":
            findings.append(record_finding(
                target["id"], "cyber-config", "config-committed-env",
                ".env file present in project directory", rel,
                {"file": rel, "note": "contents not read into evidence"},
                status="LIKELY", confidence=0.7, run_id=run_id))
            continue
        for lineno, line in enumerate(_read(p).splitlines(), 1):
            for cid, pat, title in _CONFIG_PATTERNS:
                if pat.search(line):
                    findings.append(record_finding(
                        target["id"], "cyber-config", cid, title,
                        f"{rel}:{lineno}",
                        {"file": rel, "line": lineno,
                         "excerpt": line.strip()[:160]}, run_id=run_id))
    return findings, {"files_scanned": scanned}


_CLOUD_PATTERNS = [
    ("cloud-public-bucket", re.compile(
        r"(?i)(acl\s*=\s*\"public-read|\"Principal\"\s*:\s*\"\*\"|"
        r"allUsers)"),
     "Public bucket/object ACL pattern"),
    ("cloud-open-ingress", re.compile(r"0\.0\.0\.0/0"),
     "Ingress open to 0.0.0.0/0"),
    ("cloud-privileged-container", re.compile(
        r"(?i)(privileged\s*:\s*true|runAsUser\s*:\s*0\b|"
        r"run_as_root\s*=\s*true)"),
     "Privileged / root container pattern"),
]


def scan_cloud(target, run_id=""):
    root = Path(target["local_path"])
    findings, scanned = [], 0
    for p in _iter_files(root):
        if p.suffix.lower() not in (".tf", ".yml", ".yaml", ".json") \
                and p.name != "Dockerfile":
            continue
        scanned += 1
        rel = str(p.relative_to(root))
        for lineno, line in enumerate(_read(p).splitlines(), 1):
            for cid, pat, title in _CLOUD_PATTERNS:
                if pat.search(line):
                    findings.append(record_finding(
                        target["id"], "cyber-cloud", cid, title,
                        f"{rel}:{lineno}",
                        {"file": rel, "line": lineno,
                         "excerpt": line.strip()[:160],
                         "basis": "static IaC pattern — no cloud "
                                  "account was accessed"},
                        status="LIKELY", confidence=0.75, run_id=run_id))
    return findings, {"iac_files_scanned": scanned,
                      "note": "static-only; no cloud API access"}


def scan_mobile(target, run_id=""):
    root = Path(target["local_path"])
    findings, manifests = [], 0
    for p in _iter_files(root):
        if p.name != "AndroidManifest.xml":
            continue
        manifests += 1
        rel = str(p.relative_to(root))
        text = _read(p)
        checks = [
            ("mobile-debuggable", r'android:debuggable\s*=\s*"true"',
             "Android app is debuggable"),
            ("mobile-allow-backup", r'android:allowBackup\s*=\s*"true"',
             "Android allowBackup enabled"),
            ("mobile-cleartext",
             r'android:usesCleartextTraffic\s*=\s*"true"',
             "Android cleartext traffic allowed"),
        ]
        for cid, pat, title in checks:
            if re.search(pat, text):
                findings.append(record_finding(
                    target["id"], "cyber-mobile", cid, title, rel,
                    {"file": rel, "basis": "static manifest check"},
                    run_id=run_id))
    return findings, {"manifests_found": manifests,
                      "note": "static-only; no device/emulator"}


def _ver_tuple(v: str):
    parts = re.findall(r"\d+", v or "")
    return tuple(int(x) for x in parts[:4]) or (0,)


def _affected_match(version: str, affected: str) -> bool:
    """affected like '<2.31.0', '>=1.0,<1.5', '==1.2.3'."""
    v = _ver_tuple(version)
    for clause in affected.split(","):
        clause = clause.strip()
        m = re.match(r"(<=|>=|==|<|>|!=)\s*(.+)", clause)
        if not m:
            continue
        op, other = m.group(1), _ver_tuple(m.group(2))
        ok = {"<": v < other, "<=": v <= other, ">": v > other,
              ">=": v >= other, "==": v == other, "!=": v != other}[op]
        if not ok:
            return False
    return True


def load_vuln_db(path: str = "") -> list:
    """Local/configured known-vuln data only. No network, no invented
    CVEs. Format: [{package, ecosystem, affected, cve, cvss, summary}]"""
    path = path or db.get_setting("cyber_vuln_db_path", "")
    if not path or not Path(path).is_file():
        return []
    try:
        data = json.loads(Path(path).read_text())
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def scan_dependencies(target, run_id="", vuln_db_path: str = ""):
    root = Path(target["local_path"])
    vulns = load_vuln_db(vuln_db_path)
    findings, manifests, deps = [], [], []
    req = root / "requirements.txt"
    if req.is_file():
        manifests.append("requirements.txt")
        for raw in _read(req).splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "://" in line or line.startswith("git+") or " @ " in line:
                name = re.split(r"[\s@]", line)[0]
                deps.append((name, "", "pypi", "requirements.txt"))
                findings.append(record_finding(
                    target["id"], "cyber-dependency",
                    "dependency-vcs-or-url",
                    f"Dependency '{name}' from VCS/URL source",
                    f"requirements.txt:{name}",
                    {"line": line[:160]}, status="LIKELY",
                    confidence=0.8, run_id=run_id))
                continue
            m = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", line)
            if not m:
                continue
            name, spec = m.group(1), m.group(2).split(";")[0].strip()
            pinned = spec.startswith("==")
            version = spec[2:].strip() if pinned else ""
            deps.append((name, version, "pypi", "requirements.txt"))
            if not pinned:
                findings.append(record_finding(
                    target["id"], "cyber-dependency",
                    "dependency-unpinned",
                    f"Dependency '{name}' is not pinned to an exact "
                    f"version", f"requirements.txt:{name}",
                    {"spec": spec or "(none)",
                     "basis": "pinning heuristic — no vulnerability "
                              "is claimed"},
                    status="UNVERIFIED", confidence=0.6, run_id=run_id))
    pkg = root / "package.json"
    if pkg.is_file():
        manifests.append("package.json")
        try:
            data = json.loads(_read(pkg))
        except json.JSONDecodeError:
            data = {}
        for section in ("dependencies", "devDependencies"):
            for name, spec in (data.get(section) or {}).items():
                spec = str(spec)
                pinned = bool(re.match(r"^\d+\.\d+\.\d+$", spec))
                deps.append((name, spec if pinned else "", "npm",
                             "package.json"))
                if not pinned:
                    findings.append(record_finding(
                        target["id"], "cyber-dependency",
                        "dependency-unpinned",
                        f"Dependency '{name}' is not pinned to an exact "
                        f"version", f"package.json:{name}",
                        {"spec": spec,
                         "basis": "pinning heuristic — no vulnerability "
                                  "is claimed"},
                        status="UNVERIFIED", confidence=0.6,
                        run_id=run_id))
    # known-vuln matching ONLY from local/configured data
    for name, version, ecosystem, manifest in deps:
        if not version:
            continue
        for entry in vulns:
            if str(entry.get("package", "")).lower() != name.lower():
                continue
            if entry.get("ecosystem") and \
                    entry["ecosystem"] != ecosystem:
                continue
            if _affected_match(version, str(entry.get("affected", ""))):
                findings.append(record_finding(
                    target["id"], "cyber-dependency",
                    "dependency-known-vuln",
                    f"{name} {version} matches known vulnerability "
                    f"{entry.get('cve', '(no CVE id in local DB)')}",
                    f"{manifest}:{name}",
                    {"package": name, "version": version,
                     "affected": entry.get("affected"),
                     "cve": entry.get("cve"),
                     "summary": entry.get("summary", ""),
                     "source": "local/configured vuln DB"},
                    status="LIKELY", confidence=0.85, run_id=run_id,
                    cvss=entry.get("cvss")))
    obs = {"manifests": manifests, "dependencies": len(deps),
           "vuln_db_entries": len(vulns),
           "vuln_db_note": ("local/configured DB used" if vulns else
                            "no local vuln DB configured — pinning/"
                            "hygiene heuristics only, labelled "
                            "UNVERIFIED; no CVE claims made")}
    return findings, obs


# ------------------------------------------------------------- execution
def _execution(agent_id, target_id, kind, run_id=""):
    eid = db.new_id()
    db.execute("INSERT INTO cyber_executions(id,agent_id,target_id,run_id,"
               "kind,status,started_at) VALUES(?,?,?,?,?,'running',?)",
               (eid, agent_id, target_id, run_id, kind, db.now()))
    return eid


def _finish_execution(eid, status, detail=None, error=""):
    db.execute("UPDATE cyber_executions SET status=?,detail=?,error=?,"
               "finished_at=? WHERE id=?",
               (status, json.dumps(detail or {})[:8000], error[:500],
                db.now(), eid))


def run_agent(agent_id: str, target_id: str, mode: str = "passive",
              run_id: str = "", params: dict | None = None) -> dict:
    """Run one specialist agent against a registered target.
    mode='active' requires target.allow_active (user-approved scope);
    otherwise active probes are refused and recorded, passive checks
    still run."""
    ensure_agents()
    params = params or {}
    agent = db.row("SELECT * FROM cyber_agents WHERE id=?", (agent_id,))
    if not agent:
        raise ValueError(f"Unknown cyber agent {agent_id}")
    if not agent["enabled"]:
        raise ValueError(f"Agent {agent_id} is disabled")
    target = get_target(target_id)
    if db.emergency_stopped():
        raise ScopeError("Emergency stop is ON — cyber checks are blocked")
    eid = _execution(agent_id, target_id, mode, run_id)
    findings, obs, skipped = [], {}, []
    active_allowed = bool(target["allow_active"])
    try:
        if agent_id == "cyber-recon":
            _need_web(target)
            findings, obs = check_recon(target, run_id)
        elif agent_id == "cyber-web":
            _need_web(target)
            f1, o1 = check_headers_cookies(target, run_id)
            f2, o2 = check_cors(target, run_id)
            f3, o3 = check_error_disclosure(target, run_id)
            findings, obs = f1 + f2 + f3, {"headers": o1, "cors": o2,
                                            "errors": o3}
            if mode == "active":
                if active_allowed:
                    f4, o4 = check_exposed_files(target, run_id)
                    findings += f4
                    obs["exposed_files"] = o4
                else:
                    skipped.append(
                        "active probes (exposed files / directory "
                        "listing) REFUSED: target allow_active is off. "
                        "Enable active testing on the target to approve.")
            else:
                skipped.append("active probes not run (passive mode)")
        elif agent_id == "cyber-network":
            _need_web(target)
            findings, obs = check_network(target, run_id)
        elif agent_id == "cyber-api":
            _need_web(target)
            findings, obs = check_api(target, run_id)
        elif agent_id == "cyber-source-code":
            _need_path(target)
            findings, obs = scan_secrets(target, run_id)
        elif agent_id == "cyber-dependency":
            _need_path(target)
            findings, obs = scan_dependencies(
                target, run_id, params.get("vuln_db_path", ""))
        elif agent_id == "cyber-config":
            _need_path(target)
            findings, obs = scan_config(target, run_id)
        elif agent_id == "cyber-cloud":
            _need_path(target)
            findings, obs = scan_cloud(target, run_id)
        elif agent_id == "cyber-mobile":
            _need_path(target)
            findings, obs = scan_mobile(target, run_id)
        elif agent_id == "cyber-verification":
            obs = verify_findings(target_id, params.get("finding_ids"))
            findings = [get_finding(i) for i in obs["checked"]]
        elif agent_id == "cyber-retesting":
            obs = retest_findings(target_id, params.get("finding_ids"))
            findings = [get_finding(i) for i in obs["checked"]]
        elif agent_id == "cyber-remediation":
            obs = {"plans": create_remediation_plans(target_id)}
        elif agent_id == "cyber-report":
            from . import reports
            obs = reports.generate_report(target_id, run_id=run_id)
        else:  # pragma: no cover
            raise ValueError(agent_id)
    except ScopeError as e:
        _finish_execution(eid, "refused", {"skipped": skipped}, str(e))
        raise
    except Exception as e:
        _finish_execution(eid, "failed", {}, str(e))
        raise
    # dedupe findings by id (recon/web overlap etc.)
    seen, uniq = set(), []
    for f in findings:
        if f["id"] not in seen:
            seen.add(f["id"]); uniq.append(f)
    detail = {"mode": mode, "findings": len(uniq), "skipped": skipped,
              "observations": obs}
    _finish_execution(eid, "done", detail)
    db.log("info", "cyber",
           f"{agent_id} on {target['name']}: {len(uniq)} finding(s), "
           f"mode={mode}")
    return {"agent": agent_id, "target": target["name"],
            "target_id": target_id, "mode": mode, "execution_id": eid,
            "findings": uniq, "observations": obs, "skipped": skipped}


def _need_web(target):
    if not target["base_url"]:
        raise ValueError("Target has no base_url for web checks")


def _need_path(target):
    if not target["local_path"]:
        raise ValueError("Target has no local_path for file checks")


def scan_target(target_id: str, mode: str = "passive",
                run_id: str = "") -> dict:
    """Run every applicable specialist agent for a target."""
    target = get_target(target_id)
    agents = []
    if target["base_url"]:
        agents += ["cyber-recon", "cyber-web", "cyber-network",
                   "cyber-api"]
    if target["local_path"]:
        agents += ["cyber-source-code", "cyber-dependency",
                   "cyber-config", "cyber-cloud", "cyber-mobile"]
    results, errors = [], []
    for aid in agents:
        row = db.row("SELECT enabled FROM cyber_agents WHERE id=?",
                     (aid,))
        if row and not row["enabled"]:
            errors.append({"agent": aid, "error": "disabled — skipped"})
            continue
        try:
            results.append(run_agent(aid, target_id, mode, run_id))
        except Exception as e:
            errors.append({"agent": aid, "error": str(e)[:300]})
    findings = list_findings(target_id)
    return {"target": target["name"], "mode": mode, "agents_run":
            [r["agent"] for r in results], "errors": errors,
            "findings": findings,
            "summary": summarize(findings)}


def summarize(findings: list) -> dict:
    by_sev, by_status = {}, {}
    for f in findings:
        by_sev[f["severity"]] = by_sev.get(f["severity"], 0) + 1
        by_status[f["status"]] = by_status.get(f["status"], 0) + 1
    open_f = [f for f in findings if f["status"] in (
        "CONFIRMED", "LIKELY", "REGRESSION")]
    risk = "INFORMATIONAL"
    for sev in SEVERITIES:
        if any(f["severity"] == sev for f in open_f):
            risk = sev
            break
    return {"total": len(findings), "by_severity": by_sev,
            "by_status": by_status, "overall_risk": risk}


# ------------------------------------------- verification / retest / fix
def _reproduce(finding: dict) -> bool | None:
    """Re-run the originating check; True if the finding's fingerprint
    is observed again, False if not, None if it cannot be re-checked
    (e.g. active finding but active now disabled)."""
    target = get_target(finding["target_id"])
    agent = finding["agent_id"]
    before = {f["id"]: f["status"] for f in
              list_findings(target["id"])}
    try:
        if agent in ("cyber-web", "cyber-api", "cyber-network",
                     "cyber-recon"):
            mode = "active" if finding["check_id"] in (
                "exposed-env-file", "exposed-sensitive-file",
                "directory-listing") else "passive"
            if mode == "active" and not target["allow_active"]:
                return None
            run_agent(agent, target["id"], mode)
        elif agent == "cyber-source-code":
            scan_secrets(target)
        elif agent == "cyber-config":
            scan_config(target)
        elif agent == "cyber-dependency":
            scan_dependencies(target)
        elif agent == "cyber-cloud":
            scan_cloud(target)
        elif agent == "cyber-mobile":
            scan_mobile(target)
        else:
            return None
    except Exception:
        return None
    fresh = get_finding(finding["id"])
    # record_finding updates last_seen only when re-observed
    return fresh["last_seen"] > finding["last_seen"] or (
        fresh["status"] == "REGRESSION")


def verify_findings(target_id: str, finding_ids=None) -> dict:
    targets = ([get_finding(i) for i in finding_ids] if finding_ids
               else [f for f in list_findings(target_id)
                     if f["status"] in ("CONFIRMED", "LIKELY",
                                        "UNVERIFIED", "REGRESSION")])
    checked, results = [], {}
    for f in targets:
        reproduced = _reproduce(f)
        checked.append(f["id"])
        if reproduced is None:
            results[f["id"]] = "could not re-check (scope/mode) — " \
                               "status unchanged, NOT verified"
            continue
        if reproduced:
            # Reproduction confirms presence, not exploitability:
            # LIKELY/UNVERIFIED findings keep their ceiling.
            keep = f["status"] if f["status"] in (
                "LIKELY", "UNVERIFIED") else "CONFIRMED"
            db.execute("UPDATE cyber_findings SET status=?,"
                       "verified_at=? WHERE id=?",
                       (keep, db.now(), f["id"]))
            results[f["id"]] = (f"reproduced with fresh evidence → "
                                f"{keep}")
        else:
            new = "FALSE POSITIVE" if f["confidence"] < 0.9 else "FIXED"
            db.execute("UPDATE cyber_findings SET status=?,verified_at=?,"
                       "retest_result=? WHERE id=?",
                       (new, db.now(),
                        "not reproduced on verification re-check",
                        f["id"]))
            results[f["id"]] = f"not reproduced → {new}"
    return {"checked": checked, "results": results}


def retest_findings(target_id: str, finding_ids=None) -> dict:
    targets = ([get_finding(i) for i in finding_ids] if finding_ids
               else [f for f in list_findings(target_id)
                     if f["status"] in ("CONFIRMED", "LIKELY", "FIXED",
                                        "REGRESSION", "UNVERIFIED")])
    checked, results = [], {}
    for f in targets:
        was_fixed = f["status"] == "FIXED"
        reproduced = _reproduce(f)
        checked.append(f["id"])
        if reproduced is None:
            results[f["id"]] = "could not retest (scope/mode)"
            continue
        if reproduced:
            new = ("REGRESSION" if was_fixed else
                   f["status"] if f["status"] in ("LIKELY", "UNVERIFIED")
                   else "CONFIRMED")
            db.execute("UPDATE cyber_findings SET status=?,verified_at=?,"
                       "retest_result=? WHERE id=?",
                       (new, db.now(), "still present on retest",
                        f["id"]))
            results[f["id"]] = f"still present → {new}"
        else:
            db.execute("UPDATE cyber_findings SET status='FIXED',"
                       "verified_at=?,retest_result=? WHERE id=?",
                       (db.now(), "evidence gone on retest", f["id"]))
            results[f["id"]] = "evidence gone → FIXED"
    return {"checked": checked, "results": results}


def create_remediation_plans(target_id: str) -> list:
    plans = []
    for f in list_findings(target_id):
        if f["status"] not in ("CONFIRMED", "LIKELY", "REGRESSION",
                               "UNVERIFIED"):
            continue
        existing = db.row(
            "SELECT * FROM cyber_remediations WHERE finding_id=? AND "
            "status IN ('pending','approved')", (f["id"],))
        if existing:
            plans.append(existing)
            continue
        apply_kind = "local_file" if f["check_id"] == "config-debug" \
            and ":" in f["affected"] else "manual"
        rid = db.new_id()
        db.execute(
            "INSERT INTO cyber_remediations(id,finding_id,plan,apply_kind,"
            "status,created_at) VALUES(?,?,?,?,'pending',?)",
            (rid, f["id"],
             f"[{f['severity']}] {f['title']}\nAffected: {f['affected']}"
             f"\nFix: {f['remediation']}\nApply: "
             + ("auto-apply available for this local file after "
                "approval (backup kept)" if apply_kind == "local_file"
                else "manual — ITACHI will not change the target; "
                     "apply the fix, then run Retesting."),
             apply_kind, db.now()))
        plans.append(db.row("SELECT * FROM cyber_remediations WHERE id=?",
                            (rid,)))
    return plans


def decide_remediation(rid: str, approve: bool) -> dict:
    r = db.row("SELECT * FROM cyber_remediations WHERE id=?", (rid,))
    if not r:
        raise ValueError(f"Unknown remediation {rid}")
    if r["status"] != "pending":
        raise ValueError(f"Remediation already {r['status']}")
    db.execute("UPDATE cyber_remediations SET status=?,decided_at=? "
               "WHERE id=?",
               ("approved" if approve else "rejected", db.now(), rid))
    return db.row("SELECT * FROM cyber_remediations WHERE id=?", (rid,))


def apply_remediation(rid: str) -> dict:
    """Apply an APPROVED remediation. Only safe local-file fixes are
    auto-applied (debug=True → False, with .itachi-bak backup, inside
    the registered target directory). Everything else is honest
    manual guidance — the target is never modified remotely."""
    r = db.row("SELECT * FROM cyber_remediations WHERE id=?", (rid,))
    if not r:
        raise ValueError(f"Unknown remediation {rid}")
    if r["status"] != "approved":
        raise ApprovalRequired(
            "Remediation must be approved before applying "
            f"(current status: {r['status']})")
    f = get_finding(r["finding_id"])
    if r["apply_kind"] != "local_file":
        db.execute("UPDATE cyber_remediations SET result=? WHERE id=?",
                   ("Manual remediation: apply the plan on the target, "
                    "then run the Retesting agent. ITACHI did not "
                    "modify the target.", rid))
        return db.row("SELECT * FROM cyber_remediations WHERE id=?",
                      (rid,))
    target = get_target(f["target_id"])
    rel = f["affected"].rsplit(":", 1)[0]
    path = (Path(target["local_path"]) / rel).resolve()
    if Path(target["local_path"]).resolve() not in path.parents:
        raise ScopeError("Refused: file escapes the registered target "
                         "directory")
    text = path.read_text("utf-8", "replace")
    new = re.sub(r"(?i)\bDEBUG\s*=\s*True\b", "DEBUG = False", text)
    new = re.sub(r"(?i)(app\.run\([^)]*debug\s*=\s*)True", r"\g<1>False",
                 new)
    if new == text:
        db.execute("UPDATE cyber_remediations SET status='failed',"
                   "result=? WHERE id=?",
                   ("Pattern no longer present — nothing changed.", rid))
    else:
        backup = path.with_suffix(path.suffix + ".itachi-bak")
        backup.write_text(text)
        path.write_text(new)
        db.execute("UPDATE cyber_remediations SET status='applied',"
                   "applied_at=?,result=? WHERE id=?",
                   (db.now(), f"Applied to {rel}; backup at "
                              f"{backup.name}. Run Retesting to verify.",
                    rid))
    return db.row("SELECT * FROM cyber_remediations WHERE id=?", (rid,))


def list_remediations(target_id: str = "") -> list:
    if target_id:
        return db.rows(
            "SELECT r.* FROM cyber_remediations r JOIN cyber_findings f "
            "ON f.id=r.finding_id WHERE f.target_id=? "
            "ORDER BY r.created_at DESC", (target_id,))
    return db.rows("SELECT * FROM cyber_remediations "
                   "ORDER BY created_at DESC LIMIT 100")


# ---------------------------------------------------------- external tools
# Detect / health / version ONLY. Never auto-installed. Install is an
# explicit-approval action with a fixed allowlisted command per tool
# (no user-supplied shell), and its output is logged.
EXTERNAL_TOOLS = {
    "nmap": {"binary": "nmap", "version_args": ["--version"],
             "purpose": "Network discovery (scope-gated use only)",
             "install": {"apt": ["sudo", "apt-get", "install", "-y",
                                 "nmap"],
                         "pacman": ["sudo", "pacman", "-S",
                                    "--noconfirm", "nmap"]},
             "resource": "~10 MB binary, light"},
    "nuclei": {"binary": "nuclei", "version_args": ["-version"],
               "purpose": "Template-based vulnerability scanning",
               "install": {"go": ["go", "install",
                                  "github.com/projectdiscovery/nuclei/"
                                  "v3/cmd/nuclei@latest"]},
               "resource": "~50 MB + templates"},
    "semgrep": {"binary": "semgrep", "version_args": ["--version"],
                "purpose": "Static code analysis",
                "install": {"pip": ["pip", "install", "semgrep"]},
                "resource": "~100 MB, CPU-heavy on large repos"},
    "gitleaks": {"binary": "gitleaks", "version_args": ["version"],
                 "purpose": "Secret scanning in git history",
                 "install": {"go": ["go", "install",
                                    "github.com/gitleaks/gitleaks/v8"
                                    "@latest"]},
                 "resource": "~15 MB binary, light"},
    "trivy": {"binary": "trivy", "version_args": ["--version"],
              "purpose": "Dependency/container/IaC scanning",
              "install": {"apt": ["sudo", "apt-get", "install", "-y",
                                  "trivy"],
                          "pacman": ["sudo", "pacman", "-S",
                                     "--noconfirm", "trivy"]},
              "resource": "~60 MB + vuln DB download"},
    "nikto": {"binary": "nikto", "version_args": ["-Version"],
              "purpose": "Web server scanning",
              "install": {"apt": ["sudo", "apt-get", "install", "-y",
                                  "nikto"],
                          "pacman": ["sudo", "pacman", "-S",
                                     "--noconfirm", "nikto"]},
              "resource": "light (Perl)"},
    "httpx": {"binary": "httpx", "version_args": ["-version"],
              "purpose": "HTTP probing / fingerprinting",
              "install": {"go": ["go", "install",
                                 "github.com/projectdiscovery/httpx/"
                                 "cmd/httpx@latest"]},
              "resource": "~20 MB binary"},
    "subfinder": {"binary": "subfinder", "version_args": ["-version"],
                  "purpose": "Passive subdomain discovery",
                  "install": {"go": ["go", "install",
                                     "github.com/projectdiscovery/"
                                     "subfinder/v2/cmd/subfinder@latest"]},
                  "resource": "~25 MB binary"},
    "ffuf": {"binary": "ffuf", "version_args": ["-V"],
             "purpose": "Web fuzzing (active — approved scope only)",
             "install": {"go": ["go", "install",
                                "github.com/ffuf/ffuf/v2@latest"]},
             "resource": "~10 MB binary"},
    "katana": {"binary": "katana", "version_args": ["-version"],
               "purpose": "Web crawling",
               "install": {"go": ["go", "install",
                                  "github.com/projectdiscovery/katana/"
                                  "cmd/katana@latest"]},
               "resource": "~40 MB binary"},
    "zap": {"binary": "zap.sh", "version_args": ["-version"],
            "purpose": "OWASP ZAP web app scanner",
            "install": {"apt": ["sudo", "apt-get", "install", "-y",
                                "zaproxy"]},
            "resource": "heavy (Java, 500 MB+ RAM) — not for low-spec"},
}
_MANAGERS = {"apt": "apt-get", "pacman": "pacman", "pip": "pip",
             "go": "go"}


def detect_tools() -> list[dict]:
    out = []
    state = {r["name"]: r for r in db.rows("SELECT * FROM cyber_tool_state")}
    for name, spec in EXTERNAL_TOOLS.items():
        path = shutil.which(spec["binary"])
        version, health = "", "not_installed"
        if path:
            try:
                proc = subprocess.run(
                    [path] + spec["version_args"], capture_output=True,
                    text=True, timeout=5)
                text = (proc.stdout + proc.stderr).strip().splitlines()
                version = text[0][:120] if text else ""
                health = "ok" if proc.returncode == 0 else "error"
            except Exception as e:
                health = f"error: {str(e)[:100]}"
        st = state.get(name, {})
        out.append({
            "name": name, "binary": spec["binary"], "purpose":
            spec["purpose"], "installed": bool(path), "path": path or "",
            "version": version, "health": health,
            "enabled": bool(st.get("enabled", 1)),
            "resource_estimate": spec["resource"],
            "install_options": sorted(spec["install"]),
            "install_log": (st.get("install_log") or "")[-500:],
            "note": "optional external tool — detect/health/version "
                    "only; never auto-installed",
        })
    return out


def set_tool_enabled(name: str, enabled: bool) -> dict:
    if name not in EXTERNAL_TOOLS:
        raise ValueError(f"Unknown tool {name}")
    db.execute("INSERT INTO cyber_tool_state(name,enabled,updated_at) "
               "VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET "
               "enabled=excluded.enabled, updated_at=excluded.updated_at",
               (name, 1 if enabled else 0, db.now()))
    return [t for t in detect_tools() if t["name"] == name][0]


def install_tool(name: str, approved: bool = False,
                 confirm: str = "") -> dict:
    """Explicit-approval gated install. Without approved=True AND
    confirm='INSTALL' nothing runs. The command is a fixed allowlist
    entry — no user input reaches the shell."""
    if name not in EXTERNAL_TOOLS:
        raise ValueError(f"Unknown tool {name}")
    if not approved or confirm != "INSTALL":
        raise ApprovalRequired(
            f"Installing {name} needs explicit approval "
            "(approved=true and confirm='INSTALL'). Nothing was run.")
    spec = EXTERNAL_TOOLS[name]
    cmd = None
    for manager, candidate in spec["install"].items():
        if shutil.which(_MANAGERS[manager]):
            cmd = candidate
            break
    if not cmd:
        raise ValueError(
            f"No supported package manager for {name} on this machine "
            f"(options: {sorted(spec['install'])}). Install manually; "
            "ITACHI will detect it.")
    db.log("warn", "cyber", f"Approved install started: {name} via "
                            f"{' '.join(cmd[:2])}")
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=900)
    log = (proc.stdout + proc.stderr)[-4000:]
    db.execute("INSERT INTO cyber_tool_state(name,enabled,install_log,"
               "updated_at) VALUES(?,1,?,?) ON CONFLICT(name) DO UPDATE "
               "SET install_log=excluded.install_log, "
               "updated_at=excluded.updated_at",
               (name, log, db.now()))
    return {"name": name, "command": cmd, "returncode": proc.returncode,
            "log_tail": log[-1000:],
            "detected": [t for t in detect_tools()
                         if t["name"] == name][0]}
