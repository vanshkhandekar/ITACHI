"""0.5.17 lab gaps round 4: ITACHI engine vs local 127.0.0.1 labs.
Vulnerable lab must be caught, clean lab zero false positive."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from app import bugbounty, lab_gaps4


def make_server(vulnerable):
    state = {"otp": 0}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body, code=200, cookie=None):
            data = body.encode()
            self.send_response(code)
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/login":
                self._send("login form", cookie="session=pre123; Path=/")
            elif u.path == "/profile":
                roles = parse_qs(u.query).get("role", ["user"])
                role = roles[-1] if vulnerable else roles[0]
                self._send(f"role={role} FLAG{{hpp_lab}}" if role == "admin"
                           else "role=user")
            else:
                self._send("ok")

        def do_POST(self):
            u = urlparse(self.path)
            length = int(self.headers.get("Content-Length", 0))
            form = parse_qs(self.rfile.read(length).decode())
            user = form.get("username", [""])[0]
            pw = form.get("password", [""])[0]
            if u.path == "/login":
                if vulnerable and "*)(uid=" in user:
                    self._send("welcome FLAG{ldap_lab}")
                elif user == "tester" and pw == "correct":
                    if vulnerable:  # keep preset session id
                        preset = self.headers.get("Cookie", "")
                        val = preset.split("session=")[-1].split(";")[0] or "pre123"
                        self._send("welcome", cookie=f"session={val}; Path=/")
                    else:
                        self._send("welcome", cookie="session=rotated999; Path=/")
                else:
                    self._send("invalid credentials", 401)
            elif u.path == "/otp":
                state["otp"] += 1
                if not vulnerable and state["otp"] >= 3:
                    self._send("too many attempts, locked", 429)
                else:
                    self._send("invalid code", 401)
            else:
                self._send("ok")

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def client_for(base):
    program = {"allowed": ["127.0.0.1"], "excluded": [],
               "custom_headers": {}, "rate_limit_rps": 20}
    return bugbounty._Client(program, {"cookies": {}, "headers": {}}, 20)


@pytest.fixture(params=[True, False], ids=["vulnerable", "clean"])
def lab(request):
    srv, base = make_server(request.param)
    yield request.param, base, client_for(base)
    srv.shutdown()


def test_session_fixation(lab):
    vuln, base, client = lab
    r = lab_gaps4.session_fixation(client, base, username="tester",
                                   password="correct")
    assert r["vulnerable"] is vuln


def test_hpp(lab):
    vuln, base, client = lab
    r = lab_gaps4.hpp_role_pollution(client, base + "/profile")
    assert r["vulnerable"] is vuln


def test_ldap(lab):
    vuln, base, client = lab
    r = lab_gaps4.ldap_injection(client, base)
    assert r["vulnerable"] is vuln


def test_otp(lab):
    vuln, base, client = lab
    r = lab_gaps4.otp_logic(client, base + "/otp")
    assert r["vulnerable"] is vuln
    if not vuln:
        assert r["locked_at"] == 3
