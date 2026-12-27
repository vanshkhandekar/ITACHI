"""0.5.13 hard lab scenarios: chained bugs, local lab only."""
import base64
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import pytest

from app import bugbounty


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(bugbounty, "STORE", tmp_path / "bb.json")


class HardLab(BaseHTTPRequestHandler):
    coupon_used = [False]
    coupon_lock = threading.Lock()

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="text/html", extra=None):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _user(self):
        c = self.headers.get("Cookie", "")
        auth = self.headers.get("Authorization", "")
        token = auth.replace("Bearer ", "") or (
            c.split("session=")[1].split(";")[0] if "session=" in c else "")
        parts = token.split(".")
        if len(parts) == 3 and parts[2] == "":  # alg none accepted (vuln)
            try:
                payload = json.loads(base64.urlsafe_b64decode(
                    parts[1] + "=" * (-len(parts[1]) % 4)))
                if payload.get("role") == "admin":
                    return "admin"
            except Exception:
                pass
        if "session=A" in c:
            return "A"
        if "session=B" in c:
            return "B"
        return None

    def do_GET(self):
        p = urlparse(self.path)
        qs = parse_qs(p.query)
        user = self._user()
        if self.headers.get("X-Forwarded-Host") == "evil.example":
            return self._send(200, "link: https://evil.example/reset")
        if p.path == "/":
            if not user:
                return self._send(302, "", extra={"Location": "/login"})
            body = ('<a href="/me">me</a><a href="/fetch?url=x">fetch</a>'
                    '<a href="/render?name=hi">render</a>'
                    '<a href="/item?id=1">item</a>'
                    '<a href="/go?next=/home">go</a>'
                    '<a href="/coupon">coupon</a>'
                    '<a href="/xml-import">xml</a>'
                    '<a href="/upload">upload</a>'
                    '<a href="/api/login?username=x">api</a>'
                    '<a href="/oauth/authorize">oauth</a>'
                    '<a href="/profile">profile</a>'
                    '<script>el.innerHTML=location.hash; new WebSocket("wss://x")</script>'
                    '<form method="post" action="/login">'
                    '<input name="username"><input name="password" type="password">'
                    '</form>HTB{hard_lab_home_flag}')
            return self._send(200, body, extra={
                "Set-Cookie": "session=A; Path=/"})  # no flags (vuln)
        if p.path == "/me":
            if user == "admin":
                return self._send(200, '{"user":"admin","role":"admin"}',
                                  "application/json")
            if user:
                return self._send(200, '{"user":"A","role":"user"}',
                                  "application/json")
            return self._send(401, "login")
        if p.path == "/fetch":
            url = qs.get("url", [""])[0]
            if "169.254.169.254" in url:
                return self._send(200, "ami-id: ami-123 instance-id: i-1")
            return self._send(200, "fetched")
        if p.path == "/render":
            name = qs.get("name", [""])[0]
            for payload, out in [("${7*7}", "49"), ("#{7*7}", "49"),
                                 ("{{7*7}}", "49"), ("{{7*'7'}}", "7777777")]:
                if payload in name:
                    return self._send(200, f"Hello {out}")
            return self._send(200, f"Hello {name}")
        if p.path == "/item":
            q = qs.get("id", [""])[0]
            if "SLEEP(2)" in q:
                time.sleep(2)
            return self._send(200, "item page")
        if p.path == "/go":
            nxt = qs.get("next", ["/"])[0]
            return self._send(302, "", extra={"Location": nxt})
        if p.path == "/coupon":
            return self._send(200, "coupon page")
        if p.path == "/xml-import":
            return self._send(200, "xml import page")
        if p.path == "/upload":
            return self._send(200,
                              '<form method="post" action="/upload" '
                              'enctype="multipart/form-data">'
                              '<input type="file" name="file"></form>')
        if p.path == "/login":
            return self._send(200, "login page")
        if p.path == "/api/login":
            return self._send(200, "api login page")
        if p.path == "/oauth/authorize":
            return self._send(302, "", extra={"Location": qs.get("redirect_uri",["/"])[0]})
        if p.path.startswith("/profile"):
            return self._send(200, "private profile data padding padding",
                              extra={"Cache-Control": "public, max-age=3600"})
        if "itachi-error-probe" in p.path:
            return self._send(500, "Traceback (most recent call last): File app.py")
        if self.headers.get("Host") == "evil.example":
            return self._send(200, "link: https://evil.example/reset")
        return self._send(404, "not found here padding padding padding")

    def do_TRACE(self):
        self._send(200, "TRACE / HTTP/1.1 echo")

    def do_POST(self):
        p = urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8", "replace")
        if p.path == "/api/login":
            if "$ne" in raw:
                return self._send(200, '{"user":"admin","welcome":true}', "application/json")
            if "__proto__" in raw:
                return self._send(200, '{"itachiPolluted":"yes123"}', "application/json")
            return self._send(401, "bad")
        if "__proto__" in raw:
            return self._send(200, '{"itachiPolluted":"yes123"}', "application/json")
        if p.path == "/graphql":
            if "adminUsers" in raw:
                return self._send(200, '{"data":{"adminUsers":'
                                  '[{"id":1,"email":"a@x.io","role":"admin"}]}}',
                                  "application/json")
            return self._send(200, '{"data":{}}', "application/json")
        if p.path == "/xml-import":
            if "ENTITY" in raw:
                return self._send(200, "root:x:0:0:root:/root:/bin/bash")
            return self._send(200, "ok")
        if p.path == "/login":
            if "OR" in raw and "1" in raw:
                return self._send(200, "Welcome dashboard logout")
            if "itachi-nonexistent" in raw:
                return self._send(401, "user not found in system at all here padding")
            return self._send(401, "wrong password")
        if p.path == "/coupon":
            # race vuln: check-then-set without lock, slow window
            if not self.coupon_used[0]:
                time.sleep(0.3)
                self.coupon_used[0] = True
                return self._send(200, '{"applied":true,"discount":50}',
                                  "application/json")
            return self._send(400, '{"error":"used"}', "application/json")
        if p.path == "/upload":
            if "itachi-marker.php" in raw:
                return self._send(200, "uploaded itachi-marker.php.txt success")
            return self._send(200, "uploaded")
        return self._send(404, "nope")


@pytest.fixture(scope="module")
def hardlab():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), HardLab)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_hard_lab_chained_bugs_detected(hardlab):
    HardLab.coupon_used[0] = False
    prog = bugbounty.save_program(
        "HardLab", "In scope: 127.0.0.1\nRate limit: 50 requests per second",
        True)
    # serialized-object cookie + session A
    pickle_cookie = base64.b64encode(b"\x80\x04\x95fake").decode()
    bugbounty.import_session(prog["id"], "A", "user", "cookie",
                             f"session=A; prefs={pickle_cookie}", hardlab)
    bugbounty.import_session(prog["id"], "B", "user", "cookie",
                             "session=B", hardlab)
    scan = bugbounty.run_scan(prog["id"], hardlab + "/",
                              confirm_state_changing=True)
    checks = {f["check_id"] for f in scan["findings"]}
    expected = {"jwt-forge", "ssrf-metadata", "ssti-rce", "sqli-blind",
                "auth-bypass", "race-coupon", "graphql-authz",
                "upload-bypass", "xxe", "deserialization",
                "open-redirect", "security-headers", "cookie-flags",
                "nosqli", "prototype-pollution", "host-header",
                "cache-deception", "account-enumeration", "http-methods",
                "error-disclosure", "oauth-redirect"}
    missing = expected - checks
    assert not missing, f"missing {missing}; got {sorted(checks)}"
    assert "HTB{hard_lab_home_flag}" in scan["flags"]
    report = scan["report_md"]
    assert "Methodology" in report and "CRITICAL" in report
    assert "session=A" not in report  # secrets redacted
