"""0.8.3 lab gaps round 8: vulnerable lab caught, clean zero FP.
LOCAL 127.0.0.1 labs only — not real THM/HTB proof."""
import base64, hashlib, hmac, json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse
import pytest
from app import bugbounty, lab_gaps8

def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

def make_server(vulnerable):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, body, code=200, extra=None):
            d = body.encode(); self.send_response(code)
            for k, v in (extra or []): self.send_header(k, v)
            self.send_header("Content-Length", str(len(d))); self.end_headers()
            self.wfile.write(d)
        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/api/me":
                token = self.headers.get("Authorization", "").removeprefix("Bearer ")
                try:
                    head, body, sig = token.split(".")
                    header = json.loads(_unb64(head))
                except Exception:
                    return self._send("bad token", 401)
                if vulnerable:
                    # BUG: kid used as file path -> /dev/null = empty key
                    try: key = open("/dev/null", "rb").read() \
                        if header.get("kid", "").endswith("dev/null") else b"real-secret"
                    except OSError: key = b"real-secret"
                else:
                    key = b"real-secret"  # kid ignored, fixed key
                expect = base64.urlsafe_b64encode(hmac.new(
                    key, f"{head}.{body}".encode(), hashlib.sha256
                ).digest()).rstrip(b"=").decode()
                if hmac.compare_digest(expect, sig):
                    self._send("welcome admin FLAG{jwt_kid_lab}" if vulnerable else "welcome")
                else:
                    self._send("invalid signature", 401)
            elif u.path == "/redirect":
                nxt = parse_qs(u.query).get("next", ["/"])[0]
                if vulnerable:
                    # BUG: raw value into header, CRLF splits response
                    raw = f"HTTP/1.1 302 Found\r\nLocation: {nxt}\r\nContent-Length: 0\r\n\r\n"
                    self.wfile.write(raw.encode()); return
                safe = nxt.replace("\r", "").replace("\n", "")
                self._send("", 302, [("Location", safe)])
            else:
                self._send("ok")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"

def client_for():
    program = {"allowed": ["127.0.0.1"], "excluded": [],
               "custom_headers": {}, "rate_limit_rps": 20}
    return bugbounty._Client(program, {"cookies": {}, "headers": {}}, 20)

@pytest.fixture(params=[True, False], ids=["vulnerable", "clean"])
def lab(request):
    srv, base = make_server(request.param)
    yield request.param, base, client_for()
    srv.shutdown()

def test_jwt_kid_injection(lab):
    vuln, base, c = lab
    r = lab_gaps8.jwt_kid_injection(c, base + "/api/me")
    assert r["vulnerable"] is vuln
    assert r["baseline_status"] == 401

def test_crlf_header_injection(lab):
    vuln, base, c = lab
    r = lab_gaps8.crlf_header_injection(c, base + "/redirect")
    assert r["vulnerable"] is vuln
