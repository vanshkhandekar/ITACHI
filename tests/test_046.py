"""ITACHI 0.4.6 regression tests (hardcore self-test glitches):

1. Pentest authorization scoped to origin scheme://host:port.
2. /api/chat (+stream) intercepts tool commands like /api/orchestrate.
3. TTS preview / mic errors surface toast + reset label (static wiring).
4. Malformed NO_PROXY bracketed IPv6 must not break httpx clients.
5. POST /api/settings/ui/reset.
6. Empty memory title rejected 400.
Run: .venv/bin/python -m pytest tests/test_046.py -q"""
import asyncio
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

_tmp = tempfile.mkdtemp(prefix="venom-test046-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOW_LOCAL_LAB_TARGETS", "1")
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import __version__, cyber, db, features045, http_client, pentest  # noqa: E402
from app import providers, voice_cloud  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    yield
    client.post("/api/settings/ui/reset")


def test_version_046():
    assert __version__ in ("0.5.0", "0.5.1", "0.5.5", "0.5.6", "0.5.7", "0.5.8", "0.5.9", "0.5.10", "0.5.11", "0.5.12", "0.5.13", "0.5.14", "0.5.15", "0.5.17", "0.6.0", "0.6.2", "0.6.4", "0.6.5", "0.7.0", "0.7.2", "0.8.0", "0.8.2", "0.8.3", "0.8.4")
    assert client.get("/api/health").json()["version"] == __version__
    assert f">{__version__}</span>" in client.get("/").text


# --------------------------------------------------------------- 1 pentest
class _Clean(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = b"<html><body>clean</body></html>"
        self.send_response(200)
        self.send_header("Content-Security-Policy", "default-src 'self'")
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="module")
def two_origins():
    a = ThreadingHTTPServer(("127.0.0.1", 0), _Clean)
    b = ThreadingHTTPServer(("127.0.0.1", 0), _Clean)
    for s in (a, b):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    yield (f"http://127.0.0.1:{a.server_address[1]}",
           f"http://127.0.0.1:{b.server_address[1]}")
    a.shutdown(); b.shutdown()


def _cancel(scan_id):
    if scan_id:
        client.post(f"/api/pentest/scans/{scan_id}/cancel")
        time.sleep(0.2)


def test_pentest_authorization_scoped_to_origin(two_origins):
    origin_a, origin_b = two_origins
    assert origin_a != origin_b  # same host, different port
    pentest.revoke_authorization("127.0.0.1")
    try:
        # No confirmation yet -> refused, naming the exact origin.
        r = client.post("/api/pentest/start", json={"url": origin_a})
        assert r.status_code in (400, 403), r.text
        assert origin_a in r.text and "confirm" in r.text.lower()

        # Confirm origin A (active approved): stored as origin, and the
        # scan scope must NOT widen to common ports on the host.
        r = client.post("/api/pentest/start", json={
            "url": origin_a, "ownership_confirmed": True,
            "active_approved": True, "rate_rps": 5})
        assert r.status_code == 200, r.text
        _cancel(r.json()["id"])
        auths = client.get("/api/pentest/authorizations").json()
        mine = [x for x in auths["authorizations"]
                if x["origin"] == origin_a]
        assert mine and mine[0]["domain"] == origin_a
        assert mine[0]["legacy_host_only"] is False
        targets = [t for t in cyber.list_targets()
                   if t["base_url"].startswith(origin_a)]
        assert targets
        assert targets[-1]["allowed_ports"] == [urlparse(origin_a).port]

        # Same origin again: no fresh confirmation needed.
        r = client.post("/api/pentest/start",
                        json={"url": origin_a + "/some/page",
                              "rate_rps": 5})
        assert r.status_code == 200, r.text
        _cancel(r.json()["id"])

        # Different PORT on the same host: fresh confirmation required.
        r = client.post("/api/pentest/start", json={"url": origin_b})
        assert r.status_code in (400, 403), r.text
        assert origin_b in r.text and "confirm" in r.text.lower()

        # Different SCHEME on the same host:port: also a new origin.
        https_a = "https://" + origin_a.split("://", 1)[1]
        r = client.post("/api/pentest/start", json={"url": https_a})
        assert r.status_code in (400, 403), r.text
        assert https_a in r.text

        # Legacy host-only row authorizes nothing.
        pentest.revoke_authorization(origin_a)
        db.execute("INSERT OR REPLACE INTO pentest_authorizations"
                   "(domain,confirmed_at,note) VALUES(?,?,?)",
                   ("127.0.0.1", db.now(), "legacy host-only"))
        r = client.post("/api/pentest/start", json={"url": origin_a})
        assert r.status_code in (400, 403), r.text

        # Revoke by origin URL (slashes in path) works via the API.
        client.post("/api/pentest/start", json={
            "url": origin_a, "ownership_confirmed": True, "rate_rps": 5})
        from urllib.parse import quote
        r = client.delete("/api/pentest/authorizations/"
                          + quote(origin_a, safe=""))
        assert r.status_code == 200, r.text
        assert r.json()["revoked"] == origin_a
        assert r.json()["revoked_count"] == 1
    finally:
        pentest.revoke_authorization("127.0.0.1")


def test_origin_canonicalization_and_scheme_scope():
    assert pentest.origin_of(urlparse("https://Example.COM")) == \
        "https://example.com:443"
    assert pentest.origin_of(urlparse("https://example.com:443/x")) == \
        "https://example.com:443"
    assert pentest.origin_of(urlparse("http://example.com")) == \
        "http://example.com:80"
    assert pentest.origin_of(urlparse("http://[::1]:8080")) == \
        "http://[::1]:8080"
    target = {"base_url": "https://example.com:443",
              "allowed_hosts": ["example.com"], "allowed_ports": [443],
              "allowed_paths": ["/"]}
    cyber.assert_in_scope(target, "https://example.com:443/page")
    with pytest.raises(cyber.ScopeError):  # scheme downgrade, same port
        cyber.assert_in_scope(target, "http://example.com:443/page")
    with pytest.raises(cyber.ScopeError):  # different port
        cyber.assert_in_scope(target, "https://example.com:8443/page")


# ------------------------------------------------------------------ 2 chat
def test_chat_tool_command_without_provider():
    r = client.post("/api/chat", json={"message": "system status"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["route"] == "tool"
    assert body["action"] == "system_info"
    assert "System status" in body["reply"] and "CPU" in body["reply"]
    assert body["result"]["cpu_count"] >= 1

    r = client.post("/api/chat",
                    json={"message": "remember: test046 marker xyz"})
    assert r.status_code == 200, r.text
    assert r.json()["action"] == "memory_save"
    rows = client.get("/api/memory?q=test046 marker").json()
    assert rows
    for row in rows:
        client.delete(f"/api/memory/{row['id']}")


def test_chat_tool_bypasses_daily_cap_but_ai_chat_does_not():
    db.execute("INSERT INTO usage_events(id,ts,kind,ok) VALUES(?,?,?,1)",
               (db.new_id(), db.now(), "chat"))
    client.put("/api/settings/ui", json={"daily_ai_cap": 1})
    try:
        assert client.get("/api/usage/daily").json()["capped"] is True
        r = client.post("/api/chat", json={"message": "system status"})
        assert r.status_code == 200, r.text  # tool: no AI, no cap
        r = client.post("/api/chat", json={"message": "hello there friend"})
        assert r.status_code == 429, r.text  # AI chat still capped
    finally:
        client.post("/api/settings/ui/reset")


def test_chat_stream_tool_command():
    r = client.post("/api/chat/stream", json={"message": "system status"})
    assert r.status_code == 200, r.text
    assert "System status" in r.text and "[DONE]" in r.text
    assert '"route": "tool"' in r.text


# ------------------------------------------------------------- 3 TTS / mic
def test_tts_preview_and_mic_error_wiring():
    js = (ROOT / "static" / "app.js").read_text()
    preview = js[js.index("async function previewServer"):]
    preview = preview[:preview.index("const previewProfile")]
    assert "AbortController" in preview          # hung fetch cannot stick
    assert "await target.play()" in preview      # play() rejection caught
    assert "TTS preview failed" in preview       # error toast
    assert 'setOrb("idle")' in preview           # label reset
    assert "empty audio" in preview
    # Mic: shared start helper + error toast + fatal wake stop.
    assert "function startRecognition" in js
    assert "Mic start failed" in js and "Mic error:" in js
    assert "rec._fatal" in js and "setWakeButtons" in js
    assert "recognition.start(); listening = true" not in js
    assert "rec.onend = () => { setOrb" not in js  # focusMic override gone
    # Browser TTS errors toast too (except barge-in cancel).
    assert "Browser voice failed" in js
    # Eye/UI identity preserved.
    assert "Sharingan" in js


# --------------------------------------------------------------- 4 NO_PROXY
def test_malformed_no_proxy_does_not_break_clients(monkeypatch):
    assert http_client.sanitize_no_proxy("[::1],localhost") == \
        "::1,localhost"
    assert http_client.sanitize_no_proxy("[::1]:8080, example.com") == \
        "::1,example.com"
    monkeypatch.setenv("NO_PROXY", "[::1],localhost")
    monkeypatch.setenv("no_proxy", "[::1],localhost")

    async def build_and_close():
        for make in (lambda: providers._client(5),
                     lambda: voice_cloud._client(5),
                     lambda: http_client.async_client(timeout=5)):
            c = make()  # must not raise InvalidURL
            await c.aclose()
    asyncio.run(build_and_close())
    # Env was sanitized in place for any later httpx construction.
    assert os.environ["NO_PROXY"] == "::1,localhost"


def test_garbage_proxy_env_falls_back_to_direct(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://[::1")
    monkeypatch.setenv("https_proxy", "http://[::1")
    monkeypatch.setenv("NO_PROXY", "[::1]")

    async def build_and_close():
        c = providers._client(5)
        await c.aclose()
    asyncio.run(build_and_close())  # trust_env=False fallback, no crash


# ------------------------------------------------------- 5 settings reset
def test_settings_ui_reset_endpoint():
    client.put("/api/settings/ui",
               json={"theme": "oled", "main_anim": False,
                     "daily_ai_cap": 5})
    assert client.get("/api/settings/ui").json()["theme"] == "oled"
    r = client.post("/api/settings/ui/reset")
    assert r.status_code == 200, r.text
    assert r.json() == features045.UI_DEFAULTS
    assert client.get("/api/settings/ui").json() == \
        features045.UI_DEFAULTS
    js = (ROOT / "static" / "app.js").read_text()
    assert 'post("/api/settings/ui/reset")' in js


# ------------------------------------------------------------ 6 memory title
def test_empty_memory_title_rejected():
    for title in ("", "   ", "\t\n"):
        r = client.post("/api/memory",
                        json={"title": title, "content": "x"})
        assert r.status_code == 400, (title, r.text)
    r = client.post("/api/memory",
                    json={"title": "  test046 title  ", "content": "x"})
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    assert r.json()["title"] == "test046 title"  # trimmed
    r = client.put(f"/api/memory/{mid}",
                   json={"title": " ", "content": "y"})
    assert r.status_code == 400, r.text
    assert client.get(f"/api/memory/{mid}").json()["title"] == \
        "test046 title"  # unchanged after rejected update
    client.delete(f"/api/memory/{mid}")
