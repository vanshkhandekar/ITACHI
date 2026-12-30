"""0.6.5 lab gaps round 6: vulnerable lab caught, clean zero FP."""
import json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
import pytest
from app import bugbounty, lab_gaps6

def make_server(vulnerable):
    store = {}
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, body, code=200):
            d = body.encode(); self.send_response(code)
            self.send_header("Content-Length", str(len(d))); self.end_headers()
            self.wfile.write(d)
        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/export.csv":
                name = store.get("name", "alice")
                cell = name if vulnerable else ("'" + name if name[:1] in "=+-@" else name)
                self._send(f"name,note\n{cell},hi\n" + ("FLAG{csv_lab}" if vulnerable else ""))
            elif u.path == "/dangling":
                self._send("There isn't a GitHub Pages site here. FLAG{takeover_lab}"
                           if vulnerable else "welcome to our site")
            else: self._send("ok")
        def do_POST(self):
            u = urlparse(self.path)
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
            if u.path == "/profile":
                store["name"] = parse_qs(raw).get("name", [""])[0]; self._send("saved")
            elif u.path == "/mfa/verify":
                try: payload = json.loads(raw)
                except ValueError: payload = {}
                code = payload.get("code", None)
                if code == "123456": self._send("verified")
                elif vulnerable and code in ("", None, True) or (vulnerable and isinstance(code, str) and not code.strip()):
                    self._send("verified FLAG{mfa_lab}")
                else: self._send("invalid code", 401)
            else: self._send("ok")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"

def client_for():
    program = {"allowed": ["127.0.0.1"], "excluded": [], "custom_headers": {}, "rate_limit_rps": 20}
    return bugbounty._Client(program, {"cookies": {}, "headers": {}}, 20)

@pytest.fixture(params=[True, False], ids=["vulnerable", "clean"])
def lab(request):
    srv, base = make_server(request.param)
    yield request.param, base, client_for()
    srv.shutdown()

def test_csv_injection(lab):
    vuln, base, c = lab
    assert lab_gaps6.csv_injection(c, base + "/profile", base + "/export.csv")["vulnerable"] is vuln

def test_mfa_logic(lab):
    vuln, base, c = lab
    r = lab_gaps6.mfa_logic(c, base + "/mfa/verify")
    assert r["vulnerable"] is vuln and r["wrong_code_rejected"]

def test_subdomain_takeover(lab):
    vuln, base, c = lab
    assert lab_gaps6.subdomain_takeover(c, base + "/dangling")["vulnerable"] is vuln
