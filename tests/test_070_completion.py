"""0.7.0: lab gaps round 7 (XSS distinction/blind/WS authz), wake
gate, backup checksum integrity, agent run verification.
VM/local-lab evidence only — no physical claims."""
import html
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

_tmp = tempfile.mkdtemp(prefix="venom-test070-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import bugbounty, db, lab_gaps7, orchestration  # noqa: E402
from app.main import app  # noqa: E402
from app.voice_commands import detect_wake_phrase  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    yield


def make_server(vulnerable):
    store = {"comment": "", "blind_hits": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body, code=200):
            d = body.encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(d)))
            self.end_headers()
            self.wfile.write(d)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/view":
                c = store["comment"]
                self._send(f"<div>{c if vulnerable else html.escape(c)}</div>"
                           + (" FLAG{xss_lab}" if vulnerable and c else ""))
            elif u.path == "/search":
                term = q.get("q", [""])[0]
                self._send(f"results for {term if vulnerable else html.escape(term)}")
            elif u.path == "/callback-check":
                self._send("hits: " + ",".join(store["blind_hits"]))
            elif u.path == "/ws":
                if vulnerable:
                    self._send("switching", 101)
                else:
                    self._send("unauthorized", 401)
            else:
                self._send("ok")

        def do_POST(self):
            u = urlparse(self.path)
            raw = self.rfile.read(
                int(self.headers.get("Content-Length", 0))).decode()
            if u.path == "/comment":
                store["comment"] = parse_qs(raw).get("comment", [""])[0]
                # vulnerable admin view fires blind canary into callback log
                if vulnerable and "itachi-blind-" in store["comment"]:
                    store["blind_hits"].append(store["comment"])
                self._send("saved")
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


def test_xss_distinction_stored(lab):
    vuln, base, c = lab
    r = lab_gaps7.xss_distinction(c, base + "/comment", base + "/view",
                                  base + "/search")
    assert r["vulnerable"] is vuln
    assert r["kind"] == ("stored" if vuln else "none")


def test_blind_xss_only_on_callback_hit(lab):
    vuln, base, c = lab
    r = lab_gaps7.blind_xss(c, base + "/comment", base + "/callback-check")
    assert r["vulnerable"] is vuln
    assert r["status"] == ("CONFIRMED" if vuln else "UNVERIFIED")


def test_websocket_authz(lab):
    vuln, base, c = lab
    r = lab_gaps7.websocket_authz(c, base + "/ws")
    assert r["vulnerable"] is vuln


def test_wake_gate():
    assert detect_wake_phrase("Hey Itachi, VS Code kholo") == {
        "woke": True, "phrase": "hey itachi", "command": "vs code kholo"}
    assert detect_wake_phrase("activate itachi")["woke"]
    assert not detect_wake_phrase("Itachi ek anime character hai")["woke"]
    assert not detect_wake_phrase("kya itachi activate hoga")["woke"]
    r = client.post("/api/voice/wake-check",
                    json={"text": "hey itachi status batao"}).json()
    assert r["woke"] and r["command"] == "status batao"


def test_backup_checksum_tamper_rejected():
    bundle = client.get("/api/backup/bundle").json()
    assert bundle["checksum"]
    ok = client.post("/api/backup/restore-bundle", json=bundle)
    assert ok.status_code == 200 and ok.json()["checksum_verified"]
    tampered = dict(bundle)
    tampered["memory"] = list(bundle["memory"]) + [
        {"kind": "fact", "title": "injected", "content": "x", "tags": ""}]
    bad = client.post("/api/backup/restore-bundle", json=tampered)
    assert bad.status_code == 400


def test_agent_run_verification():
    run = orchestration.create_run(
        "verify-test", [{"handler": "echo", "title": "e1",
                         "params": {"text": "hi"}}])
    rid = run["id"] if isinstance(run, dict) else run
    final = orchestration.wait_run(rid, timeout=10)
    v = orchestration.verify_run(rid)
    assert v["consistent"], v
    assert v["verdict"] in ("VERIFIED", "INCOMPLETE")
    r = client.get(f"/api/orchestration/runs/{rid}/verify")
    assert r.status_code == 200 and r.json()["run_id"] == rid
