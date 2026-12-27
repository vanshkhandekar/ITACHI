"""THM gaps round 2 (0.5.15) local-lab equivalents: IDOR, case-variant,
SIEM, API TRACE/misconfig, dependency confusion, secret leak, UA bypass,
lab lifecycle state."""
import json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
import pytest
from app import bugbounty, thm_gaps2

@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(bugbounty, "STORE", tmp_path / "bb.json")

USERS = {1: {"id": 1, "username": "alice", "email": "alice@example.com", "role": "user"},
         2: {"id": 2, "username": "admin", "email": "admin@example.com", "role": "admin"},
         3: {"id": 3, "username": "bob", "email": "bob@example.com", "role": "user"}}

class Lab(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _s(self, code, body, extra=None):
        d = body.encode(); self.send_response(code)
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(d))); self.end_headers()
        self.wfile.write(d)
    def do_TRACE(self):
        # misconfig: TRACE echoes headers
        self._s(200, f"TRACE echo X-Itachi-Trace: {self.headers.get('X-Itachi-Trace','')}")
    def do_OPTIONS(self):
        self._s(200, "ok", {"Allow": "GET, POST, TRACE, DELETE"})
    def do_GET(self):
        p = urlparse(self.path)
        if p.path.startswith("/api/users/"):
            uid = int(p.path.rsplit("/", 1)[1])
            u = USERS.get(uid)
            if not u: return self._s(404, "nope")
            body = json.dumps(u)
            if uid == 2: body += " THM{idor_admin_extracted}"
            return self._s(200, body)
        if p.path == "/admin":
            ua = self.headers.get("User-Agent", "")
            if "Googlebot" in ua or "ITACHI-Admin" in ua:
                return self._s(200, "admin panel THM{ua_bypass_solved}")
            return self._s(403, "forbidden")
        if p.path == "/.env":
            return self._s(200, "DB_PASSWORD=supersecret123\nAPI_KEY=abcd1234efgh5678\n")
        if p.path == "/actuator/env":
            return self._s(200, '{"actuator":"env","SECRET":"leaked"}')
        if p.path == "/":
            return self._s(200, "home")
        return self._s(404, "nope")
    def do_POST(self):
        p = urlparse(self.path)
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        data = {k: v[0] for k, v in parse_qs(raw).items()}
        if p.path == "/register":
            name = data.get("username", "")
            # bug: exact 'admin' blocked, case variants get admin role
            if name == "admin":
                return self._s(409, "username already exists")
            if name.lower() == "admin":
                return self._s(200, "welcome admin role=admin THM{case_variant_solved}")
            return self._s(200, "registered user")
        if self.headers.get("X-HTTP-Method-Override") == "DELETE":
            return self._s(200, "override honoured")
        return self._s(404, "nope")

@pytest.fixture(scope="module")
def lab():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Lab)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()

def _client():
    prog = bugbounty.save_program("THM2", "In scope: 127.0.0.1\nRate limit: 50 requests per second", True)
    return bugbounty._Client(prog, {"cookies": {}, "headers": {}}, 50)

def test_idor_enumeration_extraction(lab):
    r = thm_gaps2.idor_enumerate(_client(), lab + "/api/users/{id}",
                                 ids=[1, 2, 3, 99], own_id=1)
    assert r["vulnerable"]
    admin = [h for h in r["hits"] if h["id"] == 2][0]
    assert admin["emails"] == ["admin@example.com"]
    assert admin["flags"] == ["THM{idor_admin_extracted}"]
    assert all(h["id"] != 1 for h in r["hits"])  # own object not flagged

def test_case_variant_registration(lab):
    r = thm_gaps2.case_variant_registration(_client(), lab + "/register",
                                            "admin", "ItachiTest123!")
    assert r["vulnerable"] and r["hits"]
    assert any("THM{case_variant_solved}" in h["flags"] for h in r["hits"])
    exact = [x for x in r["results"] if x["variant"] == "admin"][0]
    assert not exact["accepted"]  # exact blocked, variant bypassed

def test_siem_log_parsing():
    logs = "\n".join(
        [f"Jan 1 00:0{i} srv sshd[1]: Failed password for invalid user admin from 10.0.0.9 port 22"
         for i in range(6)] +
        ['{"timestamp":"2026-01-01","level":"critical","event":"login","user":"alice","src_ip":"10.0.0.2"}',
         '10.0.0.3 - - [01/Jan/2026] "GET /x?id=1 UNION SELECT password FROM users HTTP/1.1" 200',
         '10.0.0.4 - - [01/Jan/2026] "GET /../../etc/passwd HTTP/1.1" 404 THM{siem_flag}'])
    r = thm_gaps2.parse_siem_logs(logs)
    kinds = {f["kind"] for f in r["findings"]}
    assert "brute_force_burst" in kinds
    assert "sql_injection" in kinds and "path_traversal" in kinds
    assert r["flags"] == ["THM{siem_flag}"]
    assert dict(r["top_ips"])["10.0.0.9"] == 6

def test_api_trace_misconfig(lab):
    r = thm_gaps2.api_trace_misconfig(_client(), lab)
    kinds = {h["kind"] for h in r["hits"]}
    assert "http_trace_enabled" in kinds
    assert "dangerous_methods_allowed" in kinds
    assert "debug_endpoint_exposed" in kinds
    assert any(h.get("path") == "/.env" for h in r["hits"])

def test_dependency_confusion():
    r = thm_gaps2.dependency_confusion_scan({
        "package.json": json.dumps({"dependencies": {
            "@corp-internal/auth-lib": "^1.0.0", "express": "4.18.2"}}),
        "requirements.txt": "internal-billing-sdk>=2.0\nrequests==2.31.0\n"
                            "--extra-index-url https://pypi.org/simple\n"})
    kinds = {f["kind"] for f in r["findings"]}
    assert "internal_package_public_risk" in kinds
    assert "extra_index_url" in kinds
    assert "unpinned_dependency" in kinds
    assert r["vulnerable"]

def test_token_secret_leak(lab):
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJ1c2VyIjoiYWRtaW4ifQ.signature123"
    r = thm_gaps2.token_secret_leak_scan(
        f"token={jwt} aws=AKIAIOSFODNN7EXAMPLE", _client(), lab)
    kinds = {f["kind"] for f in r["findings"]}
    assert "jwt" in kinds and "aws_access_key" in kinds
    assert all(jwt not in f["evidence"] for f in r["findings"])  # redacted
    assert any(f["source"] == "/.env" for f in r["findings"])

def test_user_agent_bypass(lab):
    r = thm_gaps2.user_agent_bypass(_client(), lab + "/admin")
    assert r["vulnerable"]
    assert any("THM{ua_bypass_solved}" in h["flags"] for h in r["hits"])
    browser = [x for x in r["results"] if x["agent"] == "browser"][0]
    assert browser["status"] == 403

def test_lab_lifecycle_state(tmp_path):
    path = tmp_path / "lab_state.json"
    saved = thm_gaps2.lab_state_save({
        "room": "owaspbrokenaccesscontrol", "target": "10.49.0.1",
        "tasks_done": [1, 2, 3], "flags": ["THM{x}"],
        "password": "should-not-store", "cookie": "session=abc",
        "expires_at": time.time() + 3600}, path=path)
    assert saved["saved"] and not saved["expired"]
    loaded = thm_gaps2.lab_state_load(path=path)
    assert loaded["state"]["tasks_done"] == [1, 2, 3]
    assert loaded["state"]["password"] == "•••"  # scrubbed
    assert "should-not-store" not in path.read_text()
    # expired target -> respawn hint
    thm_gaps2.lab_state_save({"room": "r", "expires_at": time.time() - 10}, path=path)
    assert thm_gaps2.lab_state_load(path=path)["expired"]
    assert thm_gaps2.lab_state_clear(path=path)["cleared"]
    assert thm_gaps2.lab_state_load(path=path)["state"] is None
