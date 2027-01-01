"""0.8.4 lab gaps round 9: vulnerable lab caught, clean zero FP.
LOCAL 127.0.0.1 labs only — not real THM/HTB proof."""
import threading, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
import pytest
from app import bugbounty, lab_gaps9

REGISTERED = "https://app.example.com/callback"
MARKER = "ITACHI-INTERNAL-MARKER-9"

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
            q = parse_qs(u.query)
            if u.path == "/authorize":
                uri = q.get("redirect_uri", [""])[0]
                if vulnerable:
                    # BUG: naive substring allowlist on registered host
                    ok = "app.example.com" in uri
                else:
                    ok = uri == REGISTERED  # exact match
                if ok:
                    sep = "&" if "?" in uri else "?"
                    self._send("", 302, [("Location",
                                          f"{uri}{sep}code=lab-code-123")])
                else:
                    self._send("redirect_uri not allowed", 400)
            elif u.path == "/internal-secret":
                self._send(f"{MARKER} FLAG{{ssrf_redirect_lab}}")
            elif u.path == "/redirector":
                host = self.headers.get("Host", "127.0.0.1")
                self._send("", 302, [("Location",
                                      f"http://{host}/internal-secret")])
            elif u.path == "/fetch":
                target = q.get("url", [""])[0]
                tpath = urlparse(target).path
                if tpath.startswith("/internal"):
                    return self._send("blocked internal", 403)
                try:
                    if vulnerable:
                        # BUG: validates initial URL only, follows
                        # redirects into internal unchecked
                        with urllib.request.urlopen(target,
                                                    timeout=5) as r:
                            body = r.read().decode()
                    else:
                        # clean: revalidate every redirect hop
                        class Guard(urllib.request.HTTPRedirectHandler):
                            def redirect_request(self, req, fp, code,
                                                 msg, headers, newurl):
                                if urlparse(newurl).path.startswith(
                                        "/internal"):
                                    raise urllib.error.HTTPError(
                                        newurl, 403, "blocked", headers,
                                        None)
                                return super().redirect_request(
                                    req, fp, code, msg, headers, newurl)
                        opener = urllib.request.build_opener(Guard)
                        with opener.open(target, timeout=5) as r:
                            body = r.read().decode()
                    self._send(body)
                except urllib.error.HTTPError as e:
                    self._send("fetch blocked", e.code)
                except Exception:
                    self._send("fetch failed", 502)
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

def test_oauth_redirect_uri_bypass(lab):
    vuln, base, c = lab
    r = lab_gaps9.oauth_redirect_uri_bypass(
        c, base + "/authorize?response_type=code&client_id=lab",
        REGISTERED)
    assert r["vulnerable"] is vuln
    assert r["baseline_rejected"] is True
    assert r["baseline_status"] == 400
    if vuln:
        assert r["bypass"]["actual_host"].endswith("evil.example")
        assert r["bypass"]["carries_code_or_token"] is True

def test_ssrf_redirect_bypass(lab):
    vuln, base, c = lab
    r = lab_gaps9.ssrf_redirect_bypass(
        c, base + "/fetch", base + "/redirector",
        internal_url=base + "/internal-secret", marker=MARKER)
    assert r["vulnerable"] is vuln
    assert r["baseline_rejected"] is True
    assert r["baseline_marker_found"] is False
    assert r["marker_found_via_redirect"] is vuln
