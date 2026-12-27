"""0.5.13 technique library + self-learning, engine-vs-lab gaps."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from app import bugbounty, techniques


@pytest.fixture(autouse=True)
def tmp_stores(tmp_path, monkeypatch):
    monkeypatch.setattr(bugbounty, "STORE", tmp_path / "bb.json")
    monkeypatch.setattr(techniques, "STORE", tmp_path / "learn.json")


def test_library_covers_lab_learnings():
    ids = {t["id"] for t in techniques.TECHNIQUES}
    for need in ("osint-workflow", "enumeration", "smb-ssh",
                 "web-dir-discovery", "command-injection",
                 "priv-esc-checklist", "crypto-weak-key",
                 "idor-access-control"):
        assert need in ids
    for t in techniques.TECHNIQUES:
        assert t["signals"] and t["scope"] and t["steps"]
        assert t["evidence"] and t["report"] and t["source"]


def test_learning_ranking_improves_with_success():
    assert techniques.score("idor-access-control") == 0.5
    techniques.record_outcomes(["idor", "csrf"],
                               [{"check_id": "idor"}], "Lab")
    techniques.record_outcomes(["idor", "csrf"],
                               [{"check_id": "idor"}], "Lab")
    assert techniques.score("idor-access-control") > \
        techniques.score("auth-session")
    rec = techniques.recommend("login account order id")
    assert rec[0]["id"] == "idor-access-control"
    raw = techniques.STORE.read_text()
    assert "session=" not in raw and "http" not in raw


def test_privesc_and_crypto_analyzers():
    flags = techniques.analyze_privesc(
        "uid=1000(jan) groups=1000(jan),27(sudo)\n"
        "jan ALL=(ALL) NOPASSWD: /usr/bin/python3\n"
        "-rwsr-xr-x 1 root root /usr/bin/find\n"
        "/usr/bin/python3 = cap_setuid+ep\n")
    kinds = {f["kind"] for f in flags}
    assert "sudo-nopasswd" in kinds and "dangerous-capability" in kinds
    c = techniques.analyze_crypto(
        "notes encrypted with shared derivative 4-character key, md5 password hash")
    assert c["weak"] and c["key_space"] == 36 ** 4
    assert any("Shared" in i for i in c["issues"])
    assert techniques.osint_checklist("labuser")["pivots"]


class GapLab(BaseHTTPRequestHandler):
    """Pickle-Rick/Basic-Pentesting style gaps: cmd inj, LFI, SSTI, hidden dir."""
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        user = "session=A" in self.headers.get("Cookie", "") or \
            "session=B" in self.headers.get("Cookie", "")
        if u.path == "/":
            if not user:
                self.send_response(302); self.send_header("Location", "/login")
                self.end_headers(); return
            body = ('<a href="/ping?host=127.0.0.1">ping</a>'
                    '<a href="/view?file=home">view</a>'
                    '<a href="/hello?name=world">hello</a>')
        elif u.path == "/ping":
            host = q.get("host", [""])[0]
            body = "PING ok itachiCMDi123" if "echo itachiCMDi123" in host else "PING ok"
        elif u.path == "/view":
            f = q.get("file", [""])[0]
            body = "root:x:0:0:root:/root:/bin/bash" if "etc/passwd" in f else "home page"
        elif u.path == "/hello":
            name = q.get("name", [""])[0]
            body = "Hello 49" if name == "{{7*7}}" else f"Hello {name}"
        elif u.path == "/development":
            body = "dev notes: staging credentials rotated weekly, internal only"
        elif u.path == "/.env":
            body = "APP_ENV=production DEBUG=false"
        else:
            self.send_response(404); self.end_headers()
            self.wfile.write(b"not found here padding padding"); return
        data = body.encode()
        self.send_response(200); self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)


def test_engine_solves_gap_lab_and_learns():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), GapLab)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        prog = bugbounty.save_program(
            "GapLab", "In scope: 127.0.0.1\nRate limit: 5 requests per second", True)
        bugbounty.import_session(prog["id"], "A", "user", "cookie", "session=A", base)
        bugbounty.import_session(prog["id"], "B", "user", "cookie", "session=B", base)
        scan = bugbounty.run_scan(prog["id"], base)
        checks = {f["check_id"] for f in scan["findings"]}
        assert "command-injection" in checks, checks
        assert "lfi" in checks, checks
        assert "ssti" in checks, checks
        assert "dir-discovery" in checks or "exposed-file" in checks, checks
        assert "command-injection" in scan["attempted_checks"]
        assert "command-injection" in scan["learning"]["succeeded"]
        assert techniques.score("command-injection") > 0.5
        assert "Technique:" in scan["report_md"]
        assert "Lab Report" in scan["lab_report_md"]
        assert "session=A" not in scan["report_md"]
    finally:
        srv.shutdown()


def test_version_and_ui():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    assert '__version__ = "0.5.15"' in (root / "app/__init__.py").read_text()
    html = (root / "static/index.html").read_text()
    assert "Technique Library" in html
