"""0.5.11 Authenticated Bug Bounty: scope, session import, A/B IDOR lab."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import bugbounty


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(bugbounty, "STORE", tmp_path / "bb.json")


def test_scope_parse_text_and_excluded():
    s = bugbounty.parse_scope(
        "In scope: *.example.com, api.example.com\n"
        "Out of scope: blog.example.com\nRate limit: 2 requests per second")
    assert "example.com" in s["allowed"]
    assert "blog.example.com" in s["excluded"]
    assert s["rate_limit_rps"] == 2.0
    prog = {"allowed": s["allowed"], "excluded": s["excluded"]}
    assert bugbounty.in_scope(prog, "https://app.example.com/x")
    assert not bugbounty.in_scope(prog, "https://blog.example.com/x")
    assert not bugbounty.in_scope(prog, "https://evil.com/x")


def test_session_import_cookie_har_burp_encrypted():
    prog = bugbounty.save_program("P", "In scope: example.com", True)
    r = bugbounty.import_session(prog["id"], "A", "user", "cookie",
                                 "session=SECRET_A; csrftoken=x", "https://example.com")
    assert r["cookie_names"] == ["csrftoken", "session"]
    raw = bugbounty.STORE.read_text()
    assert "SECRET_A" not in raw  # encrypted at rest
    har = json.dumps({"log": {"entries": [{"request": {
        "url": "https://example.com/me", "cookies": [{"name": "session", "value": "SECRET_B"}],
        "headers": []}}]}})
    bugbounty.import_session(prog["id"], "B", "user", "har", har)
    assert "SECRET_B" not in bugbounty.STORE.read_text()
    burp = "GET /me HTTP/1.1\nHost: example.com\nCookie: session=SECRET_C\n\n"
    parsed = bugbounty.parse_burp_request(burp)
    assert parsed["cookies"]["session"] == "SECRET_C"


def test_no_scope_no_scan_and_no_session_no_scan():
    with pytest.raises(ValueError):
        bugbounty.save_program("P", "In scope: example.com", False)
    prog = bugbounty.save_program("P", "In scope: example.com", True)
    with pytest.raises(ValueError, match="not in scope"):
        bugbounty.run_scan(prog["id"], "https://evil.com")
    with pytest.raises(ValueError, match="No session"):
        bugbounty.run_scan(prog["id"], "https://example.com")


class Lab(BaseHTTPRequestHandler):
    """Vulnerable lab: IDOR (any logged-in user reads any order), CSRF form,
    admin page open to user, credentialed CORS reflection, GraphQL open."""
    def log_message(self, *a):
        pass

    def _user(self):
        c = self.headers.get("Cookie", "")
        if "session=A" in c:
            return "A"
        if "session=B" in c:
            return "B"
        return None

    def do_GET(self):
        u, user = self.path, self._user()
        if u == "/":
            if not user:
                self.send_response(302); self.send_header("Location", "/login"); self.end_headers(); return
            body = ('<a href="/orders/1">my order</a><a href="/admin">admin</a>'
                    '<a href="/forgot">forgot</a>'
                    '<a href="/search?q=hello">search</a><a href="/upload">upload</a>'
                    '<form method="post" action="/cart">'
                    '<input name="item" value="1"><input type="hidden" name="price" value="100">'
                    '</form>')
        elif u == "/orders/1":
            if not user:
                self.send_response(401); self.end_headers(); return
            body = "ORDER 1 owner=A secret-address-xyz total=100"
        elif u == "/admin":
            if not user:
                self.send_response(401); self.end_headers(); return
            body = "ADMIN PANEL all users"
        elif u.startswith("/search"):
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(u).query).get("q", [""])[0]
            if "'" in q:
                body = "You have an error in your SQL syntax; check MySQL manual"
            else:
                body = f"Results for {q}"  # reflected unencoded = XSS lab
        elif u == "/upload":
            body = '<form method="post" enctype="multipart/form-data"><input type="file" name="f"></form>'
        elif u == "/forgot":
            body = "reset password form"
        else:
            self.send_response(404); self.end_headers(); return
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        if self.headers.get("Origin"):
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            self.send_header("Access-Control-Allow-Credentials", "true")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)

    def do_POST(self):
        if self.path == "/cart":
            length = int(self.headers.get("Content-Length", 0))
            data = self.rfile.read(length).decode()
            from urllib.parse import parse_qs
            price = parse_qs(data).get("price", ["100"])[0]
            body = f"Cart total: {price}".encode()
            self.send_response(200); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body); return
        if self.path == "/graphql":
            data = b'{"data":{"__schema":{"queryType":{"name":"Query"}}}}'
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data))); self.end_headers()
            self.wfile.write(data)
        else:
            self.send_response(200); self.end_headers()


def test_lab_idor_csrf_role_cors_graphql():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Lab)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        prog = bugbounty.save_program(
            "Lab", "In scope: 127.0.0.1\nRate limit: 5 requests per second", True)
        bugbounty.import_session(prog["id"], "A", "user", "cookie", "session=A", base)
        bugbounty.import_session(prog["id"], "B", "user", "cookie", "session=B", base)
        scan = bugbounty.run_scan(prog["id"], base, confirm_state_changing=True)
        checks = {f["check_id"] for f in scan["findings"]}
        assert "idor" in checks, checks
        assert "csrf" in checks
        assert "role-access" in checks
        assert "cors-credentialed" in checks
        assert "graphql-introspection" in checks
        assert "sqli" in checks, checks
        assert "xss" in checks
        assert "file-upload" in checks
        assert "price-tamper" in checks
        assert "session=A" not in scan["report_md"]
        assert "CVSS" in scan["report_md"]
        assert scan["pages_crawled"] >= 3
    finally:
        srv.shutdown()


def test_expired_session_prompts_relogin():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Lab)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        prog = bugbounty.save_program("Lab", "In scope: 127.0.0.1", True)
        bugbounty.import_session(prog["id"], "A", "user", "cookie", "session=EXPIRED", base)
        with pytest.raises(ValueError, match="expired"):
            bugbounty.run_scan(prog["id"], base)
    finally:
        srv.shutdown()


def test_version_and_ui():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    assert '__version__ = "0.5.14"' in (root / "app/__init__.py").read_text()
    html = (root / "static/index.html").read_text()
    for needle in ("Bug Bounty Mode", "Step 1", "Step 2", "Step 3", "Step 4",
                   "RUN BUG BOUNTY SCAN"):
        assert needle in html


class CleanLab(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if "session=A" not in self.headers.get("Cookie", "") and "session=B" not in self.headers.get("Cookie", ""):
            self.send_response(401); self.end_headers(); return
        if self.path == "/":
            body = '<a href="/orders/1">mine</a><form method="post" action="/x"><input name="csrf_token" value="t"></form>'
        elif self.path == "/orders/1":
            if "session=A" not in self.headers.get("Cookie", ""):
                self.send_response(403); self.end_headers(); return
            body = "ORDER 1 owner=A private"
        else:
            self.send_response(404); self.end_headers(); return
        data = body.encode(); self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Security-Policy", "default-src 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)

def test_clean_lab_no_false_positives():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), CleanLab)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        prog = bugbounty.save_program("Clean", "In scope: 127.0.0.1\nRate limit: 5 requests per second", True)
        bugbounty.import_session(prog["id"], "A", "user", "cookie", "session=A", base)
        bugbounty.import_session(prog["id"], "B", "user", "cookie", "session=B", base)
        scan = bugbounty.run_scan(prog["id"], base)
        assert scan["findings"] == [], scan["findings"]
    finally:
        srv.shutdown()

def test_jwt_alg_none_detected():
    import base64
    def b64(o): return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
    tok = b64({"alg": "none"}) + "." + b64({"sub": "1"}) + "."
    out = bugbounty._jwt_findings({"cookies": {"session": tok}, "headers": {}}, "https://example.com")
    assert any(f["check_id"] == "jwt-alg-none" for f in out)
