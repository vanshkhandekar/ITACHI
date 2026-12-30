"""0.6.2 lab gaps round 5: ITACHI engine vs local 127.0.0.1 labs.
Vulnerable lab must be caught, clean lab zero false positive."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from app import bugbounty, lab_gaps5


def make_server(vulnerable):
    cache = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body, code=200):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/page":
                if vulnerable and u.path in cache:
                    self._send(cache[u.path])
                    return
                host = self.headers.get("X-Forwarded-Host", "example.com")
                body = (f'<a href="https://{host}/">home</a> '
                        "FLAG{cache_lab}" if vulnerable and "itachi-" in host
                        else f'<a href="https://{host if vulnerable else "example.com"}/">home</a>')
                if vulnerable:
                    cache[u.path] = body
                self._send(body)
            else:
                self._send("ok")

        def do_POST(self):
            u = urlparse(self.path)
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode()
            if u.path == "/login":
                form = parse_qs(raw)
                user = form.get("username", [""])[0]
                if vulnerable and ("' or " in user or "| //user" in user):
                    self._send("welcome FLAG{xpath_lab}")
                else:
                    self._send("invalid credentials", 401)
            elif u.path == "/api/login":
                try:
                    payload = json.loads(raw)
                except ValueError:
                    payload = {}
                pw = payload.get("password")
                # loose == : true/0/null/[]/{} all "match" stored hash
                if vulnerable and not isinstance(pw, str):
                    self._send("welcome FLAG{juggle_lab}")
                elif pw == "correct":
                    self._send("welcome")
                else:
                    self._send("invalid credentials", 401)
            elif u.path == "/reset":
                if vulnerable:
                    host = self.headers.get("X-Forwarded-Host", "example.com")
                    self._send(f"reset link https://{host}/reset"
                               "?token=abc123secrettoken FLAG{reset_lab}")
                else:
                    self._send("if the account exists, email sent")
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


def test_xpath(lab):
    vuln, base, client = lab
    r = lab_gaps5.xpath_injection(client, base)
    assert r["vulnerable"] is vuln


def test_type_juggling(lab):
    vuln, base, client = lab
    r = lab_gaps5.type_juggling(client, base + "/api/login")
    assert r["vulnerable"] is vuln


def test_password_reset(lab):
    vuln, base, client = lab
    r = lab_gaps5.password_reset_logic(client, base + "/reset")
    assert r["vulnerable"] is vuln
    if vuln:
        assert r["token_leaked_in_response"] and r["host_header_reflected"]
        assert "abc123secrettoken" not in str(r)  # redacted


def test_cache_poisoning(lab):
    vuln, base, client = lab
    r = lab_gaps5.cache_poisoning(client, base + "/page")
    assert r["vulnerable"] is vuln
