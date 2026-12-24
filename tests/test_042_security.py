"""0.4.2 security hardening: SSRF/DNS-rebinding, TLS verify, FP
downgrades, auth fail-closed, scan reliability, credential handling."""
import json
import os
import socket
import ssl
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

_tmp = tempfile.mkdtemp(prefix="venom-042-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
os.environ.setdefault("VENOM_ALLOW_LOCAL_LAB_TARGETS", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import config, cyber, db, pentest  # noqa: E402
from app.main import app  # noqa: E402
from app import main as main_mod  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")
db.init_db()
db.set_setting("emergency_stop", "0")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/redir-internal":
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/")
            self.end_headers()
        elif u.path == "/redir-evil":
            port = self.server.server_address[1]
            self.send_response(302)
            self.send_header("Location", f"http://evil.test:{port}/ok")
            self.end_headers()
        elif u.path == "/redir-ok":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
        elif u.path == "/search":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                f"<html>results {q.get('q',[''])[0]}</html>".encode())
        else:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Security-Policy", "default-src 'self'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=()")
            self.end_headers()
            self.wfile.write(b"<html><body>ok</body></html>")

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Allow", "GET")
        self.end_headers()


@pytest.fixture(scope="module")
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture(scope="module")
def server2():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _target(url, hosts=None, ports=None, paths=None):
    u = urlparse(url)
    return {"id": "t", "base_url": url,
            "allowed_hosts": hosts or [u.hostname],
            "allowed_ports": ports or [u.port],
            "allowed_paths": paths or ["/"]}


def _fake_dns(monkeypatch, mapping):
    def fake(host, port, *args, **kw):
        if host not in mapping:  # IP literal (pinned connect)
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                     (host, port))]
        ips = mapping[host]
        if callable(ips):
            ips = ips()
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))
                for ip in ips]
    monkeypatch.setattr(cyber.socket, "getaddrinfo", fake)


# ------------------------------------------------------------- SSRF / DNS
def test_dns_mixed_public_private_refused(monkeypatch):
    monkeypatch.delenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", raising=False)
    _fake_dns(monkeypatch, {"mixed.test": ["93.184.216.34", "127.0.0.1"],
                            "pub.test": ["93.184.216.34"],
                            "meta.test": ["169.254.169.254"]})
    with pytest.raises(cyber.ScopeError):
        cyber.resolve_validated("mixed.test", 443)
    assert [str(i) for i in cyber.resolve_validated("pub.test", 443)] == \
        ["93.184.216.34"]
    with pytest.raises(cyber.ScopeError):
        cyber.resolve_validated("meta.test", 80)
    # metadata stays blocked even with the lab flag on
    monkeypatch.setenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", "1")
    with pytest.raises(cyber.ScopeError):
        cyber.resolve_validated("meta.test", 80)
    assert cyber.resolve_validated("mixed.test", 443)  # lab: private ok


def test_dns_rebinding_second_answer_private_refused(monkeypatch):
    monkeypatch.delenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", raising=False)
    answers = iter([["93.184.216.34"], ["10.0.0.5"]])
    _fake_dns(monkeypatch, {"rebind.test": lambda: next(answers)})
    assert cyber.resolve_validated("rebind.test", 443)
    with pytest.raises(cyber.ScopeError):
        cyber.resolve_validated("rebind.test", 443)


def test_private_target_refused_without_lab_flag(server, monkeypatch):
    monkeypatch.delenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", raising=False)
    with pytest.raises(cyber.ScopeError, match="LOCAL_LAB"):
        cyber.fetch(_target(server), server + "/")


def test_redirect_to_internal_not_followed(server, monkeypatch):
    monkeypatch.setenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", "1")
    r, hops, note = cyber.fetch(_target(server),
                                server + "/redir-internal")
    assert r.status_code == 302 and "out of scope" in note
    r, hops, note = cyber.fetch(_target(server), server + "/redir-ok")
    assert r.status_code == 200 and len(hops) == 2
    assert hops[0]["pinned_ip"] == "127.0.0.1"


def test_redirect_to_allowed_host_resolving_to_metadata_refused(
        server, monkeypatch):
    monkeypatch.setenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", "1")
    _fake_dns(monkeypatch, {"evil.test": ["169.254.169.254"],
                            "127.0.0.1": ["127.0.0.1"]})
    port = urlparse(server).port
    t = _target(server, hosts=["127.0.0.1", "evil.test"], ports=[port])
    with pytest.raises(cyber.ScopeError):
        cyber.fetch(t, server + "/redir-evil")


def test_scope_bypasses_refused(server):
    t = _target(server, hosts=["*.example.com", "127.0.0.1"],
                ports=[urlparse(server).port], paths=["/app"])
    port = urlparse(server).port
    for bad in (f"http://a.b.example.com:{port}/app",          # multi-level
                f"http://127.0.0.1:{port}/app/%2e%2e/admin",  # encoded ..
                f"http://127.0.0.1:{port}/apple",             # prefix trick
                f"http://user:pass@127.0.0.1:{port}/app",     # credentials
                f"http://127.0.0.1:9/app",                    # port
                f"http://127.0.0.1:{port}/app\\@evil",        # backslash
                "https://example.com/app"):                    # host
        with pytest.raises(cyber.ScopeError):
            cyber.assert_in_scope(t, bad)
    cyber.assert_in_scope(t, f"http://x.example.com:{port}/app/page")
    cyber.assert_in_scope(t, f"http://127.0.0.1.:{port}/app")  # trailing dot
    with pytest.raises(cyber.ScopeError):
        cyber.fetch(t, f"http://127.0.0.1:{port}/app", method="POST")
    with pytest.raises(cyber.ScopeError):
        cyber.resolve_validated("2130706433", 80)  # ambiguous numeric


# ------------------------------------------------------------------- TLS
def test_tls_verify_default_and_lab_optin(monkeypatch, tmp_path):
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime.now(datetime.timezone.utc))
            .not_valid_after(datetime.datetime.now(datetime.timezone.utc)
                             + datetime.timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName(
                [x509.IPAddress(__import__("ipaddress").ip_address(
                    "127.0.0.1"))]), False)
            .sign(key, hashes.SHA256()))
    cp, kp = tmp_path / "c.pem", tmp_path / "k.pem"
    cp.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    kp.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption()))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cp, kp)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"https://127.0.0.1:{srv.server_address[1]}"
    try:
        monkeypatch.setenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", "1")
        monkeypatch.delenv("VENOM_ALLOW_LAB_SELF_SIGNED_TLS", raising=False)
        with pytest.raises(cyber.TLSVerificationError):
            cyber.fetch(_target(url), url + "/")
        monkeypatch.setenv("VENOM_ALLOW_LAB_SELF_SIGNED_TLS", "1")
        r, hops, _ = cyber.fetch(_target(url), url + "/")
        assert r.status_code == 200
        assert hops[0]["tls_verify"] is False
        assert "LAB-ONLY" in hops[0]["tls_note"]
        # public addresses: verify stays on even with both lab flags
        import ipaddress
        verify, _ = cyber._tls_verify_for(
            [ipaddress.ip_address("93.184.216.34")])
        assert verify is True
    finally:
        srv.shutdown()


# -------------------------------------------------------- false positives
def test_xss_context_analysis():
    payload = 'itachiXSS9271"><svg>'
    body = pentest.analyze_reflection(f"<p>{payload}</p>", payload,
                                      "text/html")
    assert body["status"] == "LIKELY" and body["context"] == "html-body"
    for html, ctx in ((f"<!-- {payload} -->", "html-comment"),
                      (f"<textarea>{payload}</textarea>", "textarea")):
        a = pentest.analyze_reflection(html, payload, "text/html")
        assert a["status"] == "UNVERIFIED" and a["context"] == ctx
    a = pentest.analyze_reflection('{"q":"' + payload + '"}', payload,
                                   "application/json")
    assert a["status"] == "UNVERIFIED"
    assert pentest.analyze_reflection("<p>clean</p>", payload)["reflected"] \
        is False


class _StubScan:
    def __init__(self, target):
        self.target = target if isinstance(target, dict) else {"id": target}
        self.recorded = []
        self.failed, self.skipped = [], []
        self._responses = {}

    def record(self, tid, agent, check, title, affected, evidence, **kw):
        self.recorded.append({"check_id": check, "title": title,
                              "evidence": evidence, **kw})
        return self.recorded[-1]

    def fetch(self, url, method="GET", headers=None):
        body, ct = self._responses.get(urlparse(url).path,
                                       ("{}", "application/json"))
        return httpx.Response(200, text=body,
                              headers={"content-type": ct}), [], ""


def test_csrf_samesite_and_autocomplete_fp(server):
    target = cyber.register_target("fp-lab", base_url=server)
    disc = {"forms": [{"action": server + "/transfer", "method": "post",
                       "inputs": [{"name": "amount", "type": "text",
                                   "autocomplete": ""}]},
                      {"action": server + "/login", "method": "post",
                       "inputs": [{"name": "pw", "type": "password",
                                   "autocomplete": "off"}]}],
            "cookies": ["session=x; Path=/; SameSite=Lax"],
            "html": "", "urls": [], "base": server + "/",
            "headers": {}}
    stub = _StubScan(target["id"])
    pentest._check_csrf_auth(stub, disc)
    csrf = [r for r in stub.recorded if r["check_id"] == "csrf-no-token"]
    assert csrf and csrf[0]["status"] == "UNVERIFIED"
    assert csrf[0]["evidence"]["mitigated"] is True
    assert not [r for r in stub.recorded
                if r["check_id"] == "auth-autocomplete-password"]
    disc["cookies"] = ["session=x; Path=/"]
    stub2 = _StubScan(target["id"])
    pentest._check_csrf_auth(stub2, disc)
    csrf2 = [r for r in stub2.recorded if r["check_id"] == "csrf-no-token"]
    assert csrf2 and csrf2[0]["status"] == "LIKELY"


def test_api_200_needs_sensitive_evidence_and_idor_unverified(server):
    target = cyber.register_target("api-fp-lab", base_url=server)
    disc = {"urls": [server + "/item?id=1"], "base": server + "/",
            "forms": [], "html": "", "headers": {}, "cookies": []}
    stub = _StubScan(target)
    stub._responses = {"/api/admin": ('{"status":"ok"}',
                                      "application/json"),
                       "/api/users": ('{"users":["a"]}',
                                      "application/json"),
                       "/api/config": ("<html>login</html>", "text/html")}
    pentest._check_idor_api(stub, disc, {"test_accounts_provided": 2})
    api = [r for r in stub.recorded
           if r["check_id"] == "api-unauthenticated-sensitive"]
    assert len(api) == 1 and api[0]["status"] == "LIKELY"
    idor = [r for r in stub.recorded if r["check_id"] == "idor-unverified"]
    assert idor and idor[0]["status"] == "UNVERIFIED"  # even with accounts


def test_score_incomplete_never_good_and_dedupes():
    clean = []
    score, verdict = pentest.security_score(
        clean, {"complete": False, "skipped": ["intrusive"], "failed": []})
    assert score <= 69 and "GOOD" not in verdict
    assert "INCOMPLETE" in verdict
    score, verdict = pentest.security_score(clean, {"complete": True})
    assert score == 100 and verdict.startswith("GOOD")
    dup = [{"check_id": "x", "affected": "u", "status": "CONFIRMED",
            "severity": "HIGH", "fingerprint": "f1"}] * 3
    score, _ = pentest.security_score(dup, {"complete": True})
    assert score == 82  # counted once


# ------------------------------------------------------------------- auth
def test_bind_fail_closed():
    with pytest.raises(RuntimeError):
        config.validate_bind_safety("0.0.0.0", "")
    with pytest.raises(RuntimeError):
        config.validate_bind_safety("192.168.1.5", "  ")
    config.validate_bind_safety("0.0.0.0", "a-strong-token")
    config.validate_bind_safety("127.0.0.1", "")
    config.validate_bind_safety("::1", "")


def test_middleware_host_origin_and_nonloopback(monkeypatch):
    monkeypatch.setattr(config, "AUTH_TOKEN", "")
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health",
                      headers={"Host": "evil.example"}).status_code == 403
    assert client.post("/api/pentest/start", json={},
                       headers={"Origin": "https://evil.example"}
                       ).status_code == 403
    remote = TestClient(app, base_url="http://127.0.0.1",
                        client=("8.8.8.8", 12345))
    assert remote.get("/api/health").status_code == 403


def test_rate_limiter_bounded_and_pentest_sensitive(monkeypatch):
    monkeypatch.setattr(main_mod, "RATE_LIMIT_MAX_KEYS", 10)
    monkeypatch.setattr(main_mod, "RATE_LIMIT_SENSITIVE_PER_MIN", 2)
    main_mod._rate_buckets.clear()
    try:
        for i in range(50):
            main_mod._rate_limited(f"10.0.0.{i}", "/api/health")
        assert len(main_mod._rate_buckets) <= 10
        assert main_mod._rate_limited("1.2.3.4", "/api/pentest/start") \
            is False
        assert main_mod._rate_limited("1.2.3.4", "/api/pentest/start") \
            is False
        assert main_mod._rate_limited("1.2.3.4", "/api/pentest/start") \
            is True
    finally:
        main_mod._rate_buckets.clear()


def test_provider_url_validation():
    r = client.post("/api/providers", json={
        "name": "bad-http", "kind": "openai_compatible",
        "base_url": "http://api.example.com/v1"})
    assert r.status_code == 400
    r = client.post("/api/providers", json={
        "name": "bad-meta", "kind": "openai_compatible",
        "base_url": "https://169.254.169.254/latest"})
    assert r.status_code == 400
    r = client.post("/api/providers", json={
        "name": "ok-042", "kind": "openai_compatible",
        "base_url": "https://api.example.com/v1"})
    assert r.status_code == 200, r.text
    client.delete(f"/api/providers/{r.json()['id']}")


# ---------------------------------------------------------- scan reliability
def test_test_account_credentials_never_stored_or_returned(server):
    secret = "SUPER-SECRET-PW-042"
    s = pentest.start_scan(server, ownership_confirmed=True, sync=True,
                           rate_rps=5,
                           test_accounts=[{"username": "a",
                                           "password": secret},
                                          {"username": "b",
                                           "password": secret}])
    assert secret not in json.dumps(s)
    assert s["config"]["test_accounts_provided"] == 2
    assert "test_accounts" not in s["config"]
    raw = db.row("SELECT config FROM pentest_scans WHERE id=?",
                 (s["id"],))["config"]
    assert secret not in raw
    # legacy plaintext row is scrubbed on init
    db.execute("INSERT INTO pentest_scans(id,target_id,url,domain,status,"
               "phase,config,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
               ("legacy042", s["target_id"], server, "127.0.0.1", "done",
                "complete", json.dumps({"test_accounts":
                                        [{"password": secret}]}),
                db.now(), db.now()))
    pentest._init()
    raw = db.row("SELECT config FROM pentest_scans WHERE id='legacy042'"
                 )["config"]
    assert secret not in raw
    assert secret not in json.dumps(pentest.get_scan("legacy042"))


def test_interruption_recovery_never_done(server):
    for sid, status, progress, expect in (
            ("rec-run", "running", 40, "partial"),
            ("rec-queue", "queued", 0, "failed"),
            ("rec-done", "done", 100, "done")):
        db.execute("INSERT OR REPLACE INTO pentest_scans(id,target_id,url,"
                   "domain,status,phase,progress,config,created_at,"
                   "updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (sid, "", server, "127.0.0.1", status, "x", progress,
                    "{}", db.now(), db.now()))
    out = pentest.recover_interrupted_scans()
    got = {r["id"]: r["status"] for r in out["recovered"]}
    assert got.get("rec-run") == "partial"
    assert got.get("rec-queue") == "failed"
    assert db.row("SELECT status FROM pentest_scans WHERE id='rec-done'"
                  )["status"] == "done"


def test_scan_budgets(server):
    target = cyber.register_target("budget-lab", base_url=server)
    scan = pentest._Scan("budget1", target,
                         {"rate_rps": 5, "max_requests": 2})
    scan.fetch(server + "/")
    scan.fetch(server + "/")
    with pytest.raises(pentest.ScanBudgetExceeded):
        scan.fetch(server + "/")
    scan2 = pentest._Scan("budget2", target,
                          {"rate_rps": 5, "max_duration_s": 0.01})
    time.sleep(0.05)
    with pytest.raises(pentest.ScanBudgetExceeded):
        scan2.gate()


def test_dedupe_and_concurrency_limit(server, server2, monkeypatch):
    monkeypatch.setenv("VENOM_PENTEST_MAX_CONCURRENT", "1")
    a = pentest.start_scan(server, ownership_confirmed=True,
                           active_approved=True, intrusive_approved=True,
                           rate_rps=0.2)
    try:
        deadline = time.time() + 10
        while a["id"] not in pentest._LIVE and time.time() < deadline:
            time.sleep(0.1)
        assert a["id"] in pentest._LIVE
        dup = pentest.start_scan(server, ownership_confirmed=True,
                                 active_approved=True,
                                 intrusive_approved=True, rate_rps=0.2)
        assert dup["id"] == a["id"] and dup.get("deduped") is True
        with pytest.raises(RuntimeError, match="concurrency"):
            pentest.start_scan(server2, ownership_confirmed=True,
                               sync=True, rate_rps=5)
    finally:
        pentest.control_scan(a["id"], "cancel")
        deadline = time.time() + 20
        while a["id"] in pentest._LIVE and time.time() < deadline:
            time.sleep(0.2)
    assert pentest.get_scan(a["id"])["status"] == "cancelled"


def test_per_run_findings_exclude_historical(server):
    target = cyber.register_target("perrun-lab", base_url=server)
    old = cyber.record_finding(target["id"], "cyber-web", "missing-csp",
                               "old", server + "/old", {},
                               run_id="old-run")
    db.execute("UPDATE cyber_findings SET last_seen=? WHERE id=?",
               (db.now() - 10000, old["id"]))
    started = db.now()
    fresh = cyber.record_finding(target["id"], "cyber-web",
                                 "missing-hsts", "new", server + "/new",
                                 {}, run_id="new-run")
    run = pentest._run_findings("new-run", target["id"], started)
    ids = {f["id"] for f in run}
    assert fresh["id"] in ids and old["id"] not in ids
