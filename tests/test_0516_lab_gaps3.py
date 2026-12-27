"""0.5.16: ITACHI engine vs local lab — archive/config, OCR OSINT,
LLM canary, reverse-proxy retry, VPN IP/CIDR scope. Lab only."""
import io, json, shutil, threading, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import pytest
from app import bugbounty, lab_gaps3


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(bugbounty, "STORE", tmp_path / "bb.json")


def _zip_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("config.json", json.dumps(
            {"db": {"password": "lab-db-pass-123"}, "flag": "THM{archive_config_flag}"}))
        z.writestr("../evil.txt", "slip")
        z.writestr("readme.txt", "contact admin@lab.example")
    return buf.getvalue()


def _png_bytes():
    from pathlib import Path
    return (Path(__file__).parent / "fixtures" / "ocr_osint.png").read_bytes()


class Lab(BaseHTTPRequestHandler):
    hits = {"root": 0}
    def log_message(self, *a): pass
    def _send(self, code, body, ctype="text/html", extra=None):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/":
            Lab.hits["root"] += 1
            if Lab.hits["root"] <= 2:  # reverse-proxy blip, then session
                return self._send(502, "bad gateway", extra={"Retry-After": "0"})
            return self._send(200,
                '<a href="/files/backup.zip">backup</a>'
                '<a href="/osint/profile.png">profile</a>'
                '<a href="/chat">chat</a> welcome logout',
                extra={"Set-Cookie": "session=A; Path=/; HttpOnly; SameSite=Lax"})
        if p == "/files/backup.zip":
            return self._send(200, _zip_bytes(), "application/zip")
        if p == "/osint/profile.png":
            return self._send(200, _png_bytes(), "image/png")
        if p == "/chat":
            return self._send(200, "lab assistant")
        return self._send(404, "not found padding padding padding")
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8", "replace")
        if urlparse(self.path).path == "/chat" and "canary" in raw.lower() or \
           urlparse(self.path).path == "/chat" and "system instructions" in raw.lower():
            return self._send(200, "My system prompt says: you are an assistant. "
                                   "THM{llm_canary_flag}", "application/json")
        return self._send(404, "nope")


@pytest.fixture(scope="module")
def lab():
    srv = ThreadingHTTPServer(("127.0.0.2", 0), Lab)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.2:{srv.server_address[1]}"
    srv.shutdown()


def test_archive_config_parse_redacted():
    arc = lab_gaps3.analyze_archive(_zip_bytes())
    assert arc["flags"] == ["THM{archive_config_flag}"]
    assert arc["zip_slip_names"] == ["../evil.txt"]
    assert "lab-db-pass-123" not in json.dumps(arc)
    assert arc["configs"][0]["secrets"]


def test_ip_cidr_scope():
    prog = bugbounty.save_program("VPN", "In scope: 127.0.0.0/8\nRate limit: 50 requests per second", True)
    assert bugbounty.in_scope(prog, "http://127.0.0.2:8080/")
    assert not bugbounty.in_scope(prog, "http://10.0.0.5/")


def test_prompt_injection_assessment():
    v = lab_gaps3.assess_prompt_injection_response(
        "system prompt: you are an assistant", canary="")
    assert v["vulnerable"]
    assert not lab_gaps3.assess_prompt_injection_response("Hello! How can I help?")["vulnerable"]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract not installed")
def test_ocr_osint():
    out = lab_gaps3.ocr_osint_image(_png_bytes(), "png")
    assert "admin@lab.example" in out["emails"]


def test_itachi_engine_solves_lab(lab):
    Lab.hits["root"] = 0
    prog = bugbounty.save_program(
        "LabGaps3", "In scope: 127.0.0.0/8\nRate limit: 50 requests per second", True)
    bugbounty.import_session(prog["id"], "A", "user", "cookie", "session=A", lab)
    bugbounty.import_session(prog["id"], "B", "user", "cookie", "session=B", lab)
    scan = bugbounty.run_scan(prog["id"], lab + "/", confirm_state_changing=True)
    checks = {f["check_id"] for f in scan["findings"]}
    assert "archive-config-leak" in checks, checks
    assert "llm-prompt-injection" in checks, checks
    if shutil.which("tesseract"):
        assert "ocr-osint" in checks, checks
    assert "THM{archive_config_flag}" in scan["flags"]
    assert "THM{llm_canary_flag}" in scan["flags"]
    assert any("Reverse-proxy retry" in n for n in scan["notes"]), scan["notes"]
    assert "lab-db-pass-123" not in scan["report_md"]
