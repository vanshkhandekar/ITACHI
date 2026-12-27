"""THM gaps + OWASP Insecure Data / Broken Access 100% equivalents (local lab)."""
import hashlib, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
import pytest
from app import bugbounty, thm_gaps

@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(bugbounty, "STORE", tmp_path / "bb.json")

USERS = {}

class OWASPLab(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _s(self, code, body, extra=None):
        d = body.encode(); self.send_response(code)
        self.send_header("Content-Type", "text/html")
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
    def do_GET(self):
        p = urlparse(self.path)
        if p.path == "/":
            return self._s(200, '''<a href="/register">r</a><script>
            fetch('/api/notes'); axios.get("/api/admin/users");
            const u='/api/v1/profile';</script>THM{home_flag}''')
        if p.path == "/register":
            return self._s(200, '<form method="post" action="/register">'
                           '<input name="username"><input name="email">'
                           '<input type="password" name="password">'
                           '<input type="hidden" name="csrf" value="tok1"></form>')
        if p.path == "/login":
            return self._s(200, '<form method="post" action="/login">'
                           '<input name="username"><input type="password" name="password"></form>')
        if p.path == "/notes":
            # weak shared key: correct 4-char key decrypts to flag, wrong = short error
            key = parse_qs(p.query).get("key", [""])[0]
            if key == "ab12":
                return self._s(200, "decrypted note: THM{insecure_data_solved} padding padding padding")
            return self._s(200, "bad key")
        return self._s(404, "nope")
    def do_POST(self):
        p = urlparse(self.path)
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        data = {k: v[0] for k, v in parse_qs(raw).items()}
        if p.path == "/register":
            # Broken Access vuln: trusts isadmin param
            role = "admin" if data.get("isadmin") in ("1", "true") or data.get("role") == "admin" else "user"
            USERS[data.get("username", "")] = {"password": data.get("password", ""), "role": role}
            if role == "admin":
                return self._s(200, "welcome admin THM{broken_access_solved}",
                               {"Set-Cookie": "session=adm; Path=/"})
            return self._s(200, "registered user", {"Set-Cookie": "session=usr; Path=/"})
        if p.path == "/login":
            u = USERS.get(data.get("username", ""))
            if u and u["password"] == data.get("password"):
                return self._s(200, f"dashboard role={u['role']}",
                               {"Set-Cookie": "session=usr; Path=/"})
            return self._s(401, "bad login")
        return self._s(404, "nope")

@pytest.fixture(scope="module")
def lab():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), OWASPLab)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()

def _client(lab):
    prog = bugbounty.save_program("THM", "In scope: 127.0.0.1\nRate limit: 50 requests per second", True)
    return prog, bugbounty._Client(prog, {"cookies": {}, "headers": {}}, 50)

def test_form_discovery_and_js_endpoints(lab):
    prog, client = _client(lab)
    home = client.get(lab + "/")
    eps = thm_gaps.extract_js_endpoints(home.text, lab)
    assert any("/api/notes" in e for e in eps) and any("/api/admin/users" in e for e in eps)
    reg = client.get(lab + "/register")
    forms = thm_gaps.discover_forms(reg.text, lab)
    assert forms[0]["kind"] == "register"
    assert {f["name"] for f in forms[0]["fields"]} >= {"username", "email", "password", "csrf"}
    assert thm_gaps.extract_flags(home.text) == ["THM{home_flag}"]

def test_register_login_cookie_flow(lab):
    prog, client = _client(lab)
    r = thm_gaps.register_login_flow(client, lab + "/", "itachi_tester", "ItachiTest123!")
    kinds = [s["step"] for s in r["steps"]]
    assert "register" in kinds and "login" in kinds
    assert r["logged_in"] and "session" in r["cookie_names"]

def test_owasp_insecure_data_weak_key_solved(lab):
    prog, client = _client(lab)
    def oracle(candidate):
        r = client.get(f"{lab}/notes?key={candidate}")
        return len(r.text) if r else 0
    # bounded search over lab charset subset containing the key
    r = thm_gaps.weak_key_brute(oracle, charset="ab12", key_len=4, max_tries=300)
    assert r["key"] == "ab12"
    final = client.get(f"{lab}/notes?key={r['key']}")
    assert "THM{insecure_data_solved}" in final.text  # 100% equivalent

def test_owasp_broken_access_priv_fuzz_solved(lab):
    prog, client = _client(lab)
    hits = thm_gaps.fuzz_priv_params(client, lab + "/register",
        {"username": "evil_tester", "email": "e@example.com", "password": "ItachiTest123!"})
    assert hits and hits[0]["flags"] == ["THM{broken_access_solved}"]  # 100% equivalent

def test_payload_generators():
    ssti = thm_gaps.ssti_jinja_payloads()
    assert any("cycler.__init__" in p for p in ssti)
    assert any("{{7*7}}" == p for p in ssti)
    pk = thm_gaps.pickle_payloads()
    assert pk["raw_b64"] and "marker" in pk["note"].lower()
    assert len(thm_gaps.priv_param_variants({})) == len(thm_gaps.PRIV_PARAMS) * len(thm_gaps.PRIV_VALUES)
