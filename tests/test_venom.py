"""VENOM v1 test suite. Uses a temp DB + mocked HTTP for provider calls.
Run: .venv/bin/python -m pytest tests/ -q"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test-")
os.environ["VENOM_DATA_DIR"] = _tmp
os.environ["VENOM_DB_PATH"] = str(Path(_tmp) / "test.db")
os.environ["VENOM_ALLOWED_DIR"] = str(Path(_tmp) / "files")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import __version__, config, db, providers  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")
SECRET = "gsk-testsecretkey1234567890abcd"


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    (config.ALLOWED_DIR / "hello.py").write_text("print('venom')\n")
    (config.ALLOWED_DIR / "notes.txt").write_text("the quick brown fox\n")
    yield


def make_provider(name="Groq Test", **kw):
    body = {"name": name, "kind": "openai_compatible",
            "base_url": "https://api.groq.com/openai/v1",
            "model_id": "llama-3.3-70b-versatile", "api_key": SECRET, **kw}
    r = client.post("/api/providers", json=body)
    assert r.status_code == 200, r.text
    return r.json()


# --- providers: CRUD, masking, multiple keys -------------------------------
def test_provider_crud_and_key_masking():
    p = make_provider()
    assert p["key_count"] == 1
    assert SECRET not in str(p)  # full key never returned
    assert p["keys"][0]["masked"].startswith("gsk")
    listed = client.get("/api/providers").json()
    assert SECRET not in str(listed)
    # second key (rotation support)
    r = client.post(f"/api/providers/{p['id']}/keys",
                    json={"api_key": "gsk-secondkey9876543210", "label": "backup"})
    assert r.status_code == 200 and "secondkey" not in r.text
    p2 = [x for x in client.get("/api/providers").json() if x["id"] == p["id"]][0]
    assert p2["key_count"] == 2
    # update model + custom base URL
    r = client.put(f"/api/providers/{p['id']}", json={
        "name": "Custom", "kind": "openai_compatible",
        "base_url": "https://example.com/v1", "model_id": "my-custom-model"})
    assert r.json()["model_id"] == "my-custom-model"
    assert client.delete(f"/api/providers/{p['id']}").status_code == 200


def test_chat_no_provider_setup_error():
    # Disable everything first
    for p in client.get("/api/providers").json():
        client.put(f"/api/providers/{p['id']}", json={
            "name": p["name"], "kind": p["kind"], "base_url": p["base_url"],
            "model_id": p["model_id"], "enabled": False})
    r = client.post("/api/chat", json={"message": "hello"})
    assert r.status_code == 503
    assert r.json()["setup_required"] is True
    assert "Providers" in r.json()["error"]


def test_fallback_order_and_key_rotation(monkeypatch):
    """Primary provider fails -> fallback provider answers; within a provider,
    a failing key rotates to the next key."""
    calls = []

    async def fake_chat_once(provider, key, messages, model_override=""):
        calls.append((provider["name"], key))
        if provider["name"] == "PrimaryBad":
            raise providers.ProviderError("HTTP 500", 500)
        if key.endswith("badkey"):
            raise providers.ProviderError("HTTP 401", 401)
        return "OK from fallback"

    monkeypatch.setattr(providers, "_chat_once", fake_chat_once)
    bad = make_provider("PrimaryBad", is_primary=True, fallback_order=1)
    good = client.post("/api/providers", json={
        "name": "FallbackGood", "kind": "openai_compatible",
        "base_url": "https://api.example.com/v1", "model_id": "m1",
        "api_key": "sk-badkey", "fallback_order": 2}).json()
    client.post(f"/api/providers/{good['id']}/keys",
                json={"api_key": "sk-goodkey", "label": "second"})
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 200, r.text
    assert r.json()["reply"] == "OK from fallback"
    assert r.json()["provider"] == "FallbackGood"
    assert r.json()["fallbacks_tried"]  # primary failure recorded
    # key rotation happened inside FallbackGood
    good_keys = [k for n, k in calls if n == "FallbackGood"]
    assert good_keys[0].endswith("badkey") and good_keys[-1].endswith("goodkey")
    client.delete(f"/api/providers/{bad['id']}")
    client.delete(f"/api/providers/{good['id']}")


def test_test_endpoints_graceful_without_valid_key(monkeypatch):
    async def boom(provider):
        raise providers.ProviderError("HTTP 401: invalid key", 401)
    monkeypatch.setattr(providers, "fetch_models", boom)
    p = make_provider("NoKeyTest")
    r = client.post(f"/api/providers/{p['id']}/test-connection")
    assert r.status_code == 200 and r.json()["ok"] is False
    assert "401" in r.json()["error"] and "latency_ms" in r.json()
    client.delete(f"/api/providers/{p['id']}")


# --- voice independence -----------------------------------------------------
def test_model_and_voice_selection_are_independent():
    p = make_provider("IndependenceProvider")
    v = client.post("/api/voice/profiles", json={
        "name": "Hindi Voice", "provider": "fish_audio", "language": "hi",
        "voice_name": "ref-hindi-1", "speed": 1.1, "is_default": True}).json()
    # Assign both to main agent
    client.put("/api/agents/main", json={"provider_id": p["id"],
                                         "voice_profile_id": v["id"]})
    # Change ONLY the model -> voice must not move
    p2 = make_provider("OtherProvider")
    client.put("/api/agents/main", json={"provider_id": p2["id"],
                                         "model_id": "different-model"})
    agent = [a for a in client.get("/api/agents").json() if a["id"] == "main"][0]
    assert agent["provider_id"] == p2["id"]
    assert agent["voice_profile_id"] == v["id"], "model change moved the voice!"
    voice_after = [x for x in client.get("/api/voice/profiles").json()
                   if x["id"] == v["id"]][0]
    assert voice_after["speed"] == 1.1 and voice_after["language"] == "hi"
    # Change ONLY the voice -> model must not move
    v2 = client.post("/api/voice/profiles", json={
        "name": "English Voice", "provider": "fish_audio", "language": "en",
        "voice_name": "ref-english-1"}).json()
    client.put("/api/agents/main", json={"voice_profile_id": v2["id"]})
    agent = [a for a in client.get("/api/agents").json() if a["id"] == "main"][0]
    assert agent["voice_profile_id"] == v2["id"]
    assert agent["provider_id"] == p2["id"], "voice change moved the model!"
    assert agent["model_id"] == "different-model"
    # Voice profile CRUD + key masking
    assert "encrypted_key" not in str(v)
    assert client.delete(f"/api/voice/profiles/{v['id']}").status_code == 200
    client.delete(f"/api/voice/profiles/{v2['id']}")
    client.delete(f"/api/providers/{p['id']}")
    client.delete(f"/api/providers/{p2['id']}")
    client.put("/api/agents/main", json={"provider_id": None, "model_id": "",
                                         "voice_profile_id": None})


# --- memory -----------------------------------------------------------------
def test_memory_crud_search_export_import():
    m = client.post("/api/memory", json={
        "title": "User likes Hinglish", "content": "Reply in Hinglish",
        "kind": "preference", "tags": "language"}).json()
    found = client.get("/api/memory", params={"q": "Hinglish"}).json()
    assert any(x["id"] == m["id"] for x in found)
    client.put(f"/api/memory/{m['id']}", json={
        "title": "User likes Hinglish", "content": "Always Hinglish",
        "kind": "preference", "tags": "language"})
    exported = client.get("/api/memory/export").json()
    assert exported["memory"]
    client.delete(f"/api/memory/{m['id']}")
    assert not client.get("/api/memory", params={"q": "Always Hinglish"}).json()
    r = client.post("/api/memory/import", json=exported)
    assert r.json()["imported"] >= 1
    assert client.get("/api/memory", params={"q": "Hinglish"}).json()


# --- permissions / emergency stop / device tasks ----------------------------
def test_permissions_deny_destructive_and_emergency_stop():
    dev = client.post("/api/devices", json={"name": "Test Laptop"}).json()
    assert dev["pairing_token"]
    # run_command is destructive category -> deny by default
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "run_command",
        "params": {"cmd": "ls"}, "confirmed": True})
    assert r.status_code == 403
    # unknown action not in allowlist
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "format_disk", "params": {}})
    assert r.status_code == 403
    # high-impact needs confirmation
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "wifi_toggle", "params": {"on": False}})
    assert r.status_code == 403
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "wifi_toggle",
        "params": {"on": False}, "confirmed": True})
    assert r.status_code == 200 and r.json()["status"] == "queued"
    task_id = r.json()["id"]
    # cancel lifecycle
    r = client.post(f"/api/device-tasks/{task_id}/cancel")
    assert r.json()["status"] == "cancelled"
    assert client.post(f"/api/device-tasks/{task_id}/cancel").status_code == 409
    # companion poll requires token, returns queued tasks, marks running
    client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "system_stats", "params": {}})
    assert client.get("/api/companion/poll").status_code == 401
    r = client.get("/api/companion/poll",
                   headers={"Authorization": f"Bearer {dev['pairing_token']}"})
    assert r.status_code == 200 and len(r.json()["tasks"]) == 1
    tid = r.json()["tasks"][0]["id"]
    r = client.post("/api/companion/complete",
                    json={"task_id": tid, "ok": True, "result": {"ram": "ok"}},
                    headers={"Authorization": f"Bearer {dev['pairing_token']}"})
    assert r.json()["status"] == "done"
    # emergency stop blocks tools + queueing
    client.put("/api/permissions", json={"emergency_stop": True})
    r = client.post("/api/agents/system/action", json={"action": "system_info"})
    assert r.status_code == 403
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "system_stats", "params": {}})
    assert r.status_code == 403
    client.put("/api/permissions", json={"emergency_stop": False})
    r = client.post("/api/agents/system/action", json={"action": "system_info"})
    assert r.status_code == 200


# --- agents: every agent has a real tool ------------------------------------
def test_all_twelve_agents_have_real_tools():
    agents = client.get("/api/agents").json()
    assert len(agents) == 12
    for a in agents:
        assert a["tools"], f"{a['id']} has no tools"
    # system agent: real stats
    r = client.post("/api/agents/system/action", json={"action": "system_info"})
    assert r.json()["result"]["cpu_count"] >= 1
    # files agent: list + search in allowed dir
    r = client.post("/api/agents/files/action",
                    json={"action": "list_files", "params": {"path": "."}})
    names = [e["name"] for e in r.json()["result"]["entries"]]
    assert "hello.py" in names
    r = client.post("/api/agents/files/action",
                    json={"action": "search_files", "params": {"query": "quick brown"}})
    assert r.json()["result"]["by_text"]["count"] >= 1
    # path traversal refused
    r = client.post("/api/agents/files/action",
                    json={"action": "list_files", "params": {"path": "../.."}})
    assert r.status_code == 400
    # coding agent: read + compile check
    r = client.post("/api/agents/coding/action",
                    json={"action": "read_file", "params": {"path": "hello.py"}})
    assert "venom" in r.json()["result"]["content"]
    r = client.post("/api/agents/coding/action",
                    json={"action": "run_check", "params": {"kind": "compile"}})
    assert r.json()["result"]["exit_code"] == 0
    # memory agent
    client.post("/api/agents/memory/action", json={
        "action": "memory_save",
        "params": {"title": "Agent test fact", "content": "xyzzy"}})
    r = client.post("/api/agents/memory/action", json={
        "action": "memory_search", "params": {"query": "xyzzy"}})
    assert r.json()["result"]["count"] >= 1
    # security agent: audit
    r = client.post("/api/agents/security/action", json={"action": "audit"})
    assert "permissions" in r.json()["result"]
    # vision agent: honest result on non-image / missing file
    r = client.post("/api/agents/vision/action", json={
        "action": "analyze_image", "params": {"path": "notes.txt"}})
    assert "format" in r.json()["result"]
    # automation agent
    r = client.post("/api/agents/automation/action", json={"action": "list_tasks"})
    assert "tasks" in r.json()["result"]


def test_orchestrator_routing():
    r = client.post("/api/orchestrate", json={"message": "system status batao"})
    assert r.json()["route"] == "tool" and r.json()["agent"] == "system"
    r = client.post("/api/orchestrate",
                    json={"message": "remember: my laptop is Arch Linux"})
    assert r.json()["route"] == "tool" and r.json()["agent"] == "memory"
    r = client.post("/api/orchestrate", json={"message": "write a poem about rain"})
    assert r.json()["route"] == "chat"


# --- automation --------------------------------------------------------------
def test_automation_due_logic():
    past = db.now() - 10
    t = client.post("/api/tasks", json={
        "title": "Due reminder", "action": "reminder", "due_at": past}).json()
    future = client.post("/api/tasks", json={
        "title": "Future reminder", "action": "reminder",
        "due_at": db.now() + 3600}).json()
    recurring = client.post("/api/tasks", json={
        "title": "Recurring report", "action": "system_report",
        "due_at": past, "interval_minutes": 60}).json()
    ran = client.post("/api/tasks/run-due").json()["ran"]
    ran_ids = {x["id"] for x in ran}
    assert t["id"] in ran_ids and recurring["id"] in ran_ids
    assert future["id"] not in ran_ids
    tasks = {x["id"]: x for x in client.get("/api/tasks").json()}
    assert tasks[t["id"]]["status"] == "done"
    assert tasks[recurring["id"]]["status"] == "pending"  # rescheduled
    assert tasks[recurring["id"]]["due_at"] > db.now()
    assert "System report" in tasks[recurring["id"]]["last_result"]


# --- voice endpoints ----------------------------------------------------------
def test_stt_without_provider_is_honest_error():
    for p in client.get("/api/providers").json():
        client.delete(f"/api/providers/{p['id']}")
    r = client.post("/api/voice/stt",
                    files={"file": ("a.webm", b"fake-audio", "audio/webm")})
    assert r.status_code == 503
    assert "No provider" in r.json()["error"]


def test_health_and_status():
    assert client.get("/api/health").json()["ok"] is True
    s = client.get("/api/status").json()
    assert len(s["agents"]) == 12
    assert s["supabase"]["mode"].startswith("local-only")


# ============================ v1.1 additions ================================
# NOTE: mocked-transport tests verify request construction + error mapping
# ONLY. They are not live API verification (no real keys in this env).
import asyncio as _asyncio
import json as _json

import httpx as _httpx

from app import agents as _agents
from app import voice as _voice
from app import voice_cloud as _vc


def _mock_transport(handler):
    return _httpx.MockTransport(handler)


def _make_voice(provider, name="V", **kw):
    body = {"name": name, "provider": provider, **kw}
    r = client.post("/api/voice/profiles", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_fish_audio_primary_construction_mocked():
    """Fish Audio (PRIMARY): POST /v1/tts, Bearer + model header,
    reference_id, prosody.speed, language mapping. MOCKED transport."""
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["model"] = request.headers.get("model")
        captured["body"] = _json.loads(request.content)
        return _httpx.Response(200, content=b"FAKE-MP3-BYTES",
                               headers={"content-type": "audio/mpeg"})

    v = _make_voice("fish_audio", "Fish Hindi", voice_name="ref123abc",
                    language="hinglish", speed=1.2, api_key="fish-test-key-9999",
                    is_default=True, extra={"model_id": "s3-pro-free"})
    assert "fish-test-key-9999" not in str(v) and v["has_key"]
    _vc.TRANSPORT = _mock_transport(handler)
    try:
        r = client.post(f"/api/voice/profiles/{v['id']}/preview",
                        json={"text": "Namaste, main VENOM hu"})
        assert r.status_code == 200 and r.content == b"FAKE-MP3-BYTES"
        assert r.headers["x-itachi-tts-engine"] == "fish_audio"
    finally:
        _vc.TRANSPORT = None
    assert captured["url"] == "https://api.fish.audio/v1/tts"
    assert captured["auth"] == "Bearer fish-test-key-9999"
    assert captured["model"] == "s3-pro-free"
    assert captured["body"]["reference_id"] == "ref123abc"
    assert captured["body"]["prosody"]["speed"] == 1.2
    assert captured["body"]["language"] == "hi"  # hinglish -> hi (documented)
    assert captured["body"]["format"] == "mp3"
    client.delete(f"/api/voice/profiles/{v['id']}")


def test_fish_discovery_usage_and_errors_mocked():
    """GET /model discovery + GET /apikey/self scope check (no billing) +
    401/402/429 mapping. MOCKED transport."""
    def handler(request):
        path = request.url.path
        if path == "/model":
            assert request.url.params["language"] == "hi"
            return _httpx.Response(200, json={"total": 1, "items": [
                {"_id": "voice42", "title": "Hindi Narrator",
                 "languages": ["hi"]}]})
        if path == "/apikey/self":
            return _httpx.Response(200, json={
                "key_type": "scoped",
                "effective_scopes": ["tts:write", "models:read"]})
        return _httpx.Response(404, json={})

    v = _make_voice("fish_audio", "Fish Disc", language="hi",
                    api_key="fish-key-1111")
    _vc.TRANSPORT = _mock_transport(handler)
    try:
        r = client.get(f"/api/voice/profiles/{v['id']}/voices")
        assert r.json()["voices"][0]["id"] == "voice42"
        assert r.json()["source"] == "api"
        r = client.post(f"/api/voice/profiles/{v['id']}/test-connection")
        assert r.json()["ok"] is True
        assert r.json()["effective_scopes"] == ["tts:write", "models:read"]
        assert "latency_ms" in r.json()
    finally:
        _vc.TRANSPORT = None
    client.delete(f"/api/voice/profiles/{v['id']}")

    for status, code in ((401, "invalid_key"), (402, "insufficient_credit"),
                         (429, "rate_limited")):
        v = _make_voice("fish_audio", f"Fish {status}", api_key="bad-key")
        _vc.TRANSPORT = _mock_transport(
            lambda req, s=status: _httpx.Response(s, text="err"))
        try:
            r = client.post(f"/api/voice/profiles/{v['id']}/preview",
                            json={"text": "hi"})
            assert r.status_code == 502 and r.json()["code"] == code, r.text
        finally:
            _vc.TRANSPORT = None
        client.delete(f"/api/voice/profiles/{v['id']}")


def test_voice_missing_key_honest_and_no_silent_fallback():
    v = _make_voice("fish_audio", "Fish No Key")
    r = client.post(f"/api/voice/profiles/{v['id']}/preview", json={"text": "hi"})
    assert r.status_code == 503 and r.json()["code"] == "missing_key"
    r = client.post(f"/api/voice/profiles/{v['id']}/test-connection")
    assert r.json()["ok"] is False and r.json()["code"] == "missing_key"
    r = client.post("/api/voice/tts/stream",
                    json={"text": "hi", "profile_id": v["id"]})
    assert r.status_code == 503 and r.json()["code"] == "missing_key"
    client.delete(f"/api/voice/profiles/{v['id']}")


def test_voice_is_fish_only():
    """User rule: voice = ek hi API (Fish). Non-Fish profile creation is
    refused; STT is forced to browser; presets expose Fish only."""
    for engine in ("elevenlabs", "cartesia", "deepgram", "openai_speech",
                   "google_speech", "azure_speech", "edge", "browser",
                   "custom_voice"):
        r = client.post("/api/voice/profiles",
                        json={"name": "X", "provider": engine})
        assert r.status_code == 400, (engine, r.text)
        assert "Fish Audio" in r.text
    presets = client.get("/api/presets").json()
    assert [v["key"] for v in presets["voices"]] == ["fish_audio"]
    v = _make_voice("fish_audio", "Fish STT", stt_provider="deepgram")
    assert v["stt_provider"] == "browser"
    client.delete(f"/api/voice/profiles/{v['id']}")


def test_cloud_voice_construction_mocked():
    """Dormant optional engines (removed from UI per user rule) still build
    correct requests if ever re-enabled. Direct profile dicts, MOCKED
    transport — profile creation via API is Fish-only (test above)."""
    import asyncio as _asyncio
    from app import crypto as _crypto
    cases = [
        ("elevenlabs", {"voice_name": "elvoice1"},
         "https://api.elevenlabs.io/v1/text-to-speech/elvoice1", "xi-api-key"),
        ("cartesia", {"voice_name": "cart1"},
         "https://api.cartesia.ai/tts/bytes", "x-api-key"),
        ("deepgram", {"voice_name": "aura-2-thalia-en"},
         "https://api.deepgram.com/v1/speak?model=aura-2-thalia-en", "authorization"),
        ("openai_speech", {"voice_name": "nova"},
         "https://api.openai.com/v1/audio/speech", "authorization"),
        ("google_speech", {"voice_name": "hi-IN-Wavenet-A", "language": "hi"},
         "https://texttospeech.googleapis.com/v1/text:synthesize", "x-goog-api-key"),
        ("azure_speech", {"voice_name": "hi-IN-SwaraNeural",
                          "extra": {"region": "centralindia"}},
         "https://centralindia.tts.speech.microsoft.com/cognitiveservices/v1",
         "ocp-apim-subscription-key"),
    ]
    for engine, kw, url, header in cases:
        captured = {}

        def handler(request, c=captured):
            c["url"] = str(request.url)
            c["headers"] = {k.lower(): v for k, v in request.headers.items()}
            if "googleapis" in str(request.url):
                import base64 as _b64
                return _httpx.Response(200, json={
                    "audioContent": _b64.b64encode(b"G-AUDIO").decode()})
            return _httpx.Response(200, content=b"AUDIO")

        import json as _j
        profile = {"provider": engine, "voice_name": "", "language": "en",
                   "speed": 1.0, "pitch": 1.0, "stability": 0.5,
                   "emotion": "neutral", "endpoint": "",
                   "encrypted_key": _crypto.encrypt("cloud-key-2222"),
                   "extra": "{}", **kw}
        if isinstance(profile.get("extra"), dict):
            profile["extra"] = _j.dumps(profile["extra"])
        _vc.TRANSPORT = _mock_transport(handler)
        try:
            audio, media, eng = _asyncio.run(
                _vc.synthesize(profile, "hello"))
            assert audio, engine
            assert captured["url"] == url, (engine, captured["url"])
            assert header in captured["headers"], (engine, captured["headers"])
        finally:
            _vc.TRANSPORT = None


def test_fish_voice_model_independence():
    """Changing AI model never moves Fish voice; changing voice never moves
    model (extends v1 independence test to the primary TTS)."""
    p = make_provider("FishIndepProvider")
    v = _make_voice("fish_audio", "Fish Indep", voice_name="refXYZ",
                    api_key="fish-key-3333")
    client.put("/api/agents/voice", json={"provider_id": p["id"],
                                          "voice_profile_id": v["id"]})
    p2 = make_provider("FishIndepOther")
    client.put("/api/agents/voice", json={"provider_id": p2["id"],
                                          "model_id": "other-model"})
    agent = [a for a in client.get("/api/agents").json() if a["id"] == "voice"][0]
    assert agent["voice_profile_id"] == v["id"]
    profile = [x for x in client.get("/api/voice/profiles").json()
               if x["id"] == v["id"]][0]
    assert profile["voice_name"] == "refXYZ" and profile["provider"] == "fish_audio"
    client.put("/api/agents/voice", json={"provider_id": None, "model_id": "",
                                          "voice_profile_id": None})
    client.delete(f"/api/voice/profiles/{v['id']}")
    client.delete(f"/api/providers/{p['id']}")
    client.delete(f"/api/providers/{p2['id']}")


def test_provider_self_test_blocked_without_key():
    r = client.post("/api/providers", json={
        "name": "Groq NoKey", "kind": "openai_compatible",
        "base_url": "https://api.groq.com/openai/v1",
        "model_id": "llama-3.3-70b-versatile"})
    pid = r.json()["id"]
    out = client.post(f"/api/providers/{pid}/self-test").json()
    assert out["status"] == "BLOCKED" and out["ok"] is False
    assert "key" in out["reason"].lower()
    client.delete(f"/api/providers/{pid}")


def test_provider_error_mapping_mocked():
    """401/429/timeout mapping via mocked transport (not live)."""
    p = make_provider("ErrMap")
    for status, code in ((401, "invalid_key"), (429, "rate_limited")):
        providers.TRANSPORT = _mock_transport(
            lambda req, s=status: _httpx.Response(s, text="nope"))
        try:
            out = client.post(f"/api/providers/{p['id']}/test-connection").json()
            assert out["ok"] is False and out["code"] == code
        finally:
            providers.TRANSPORT = None

    def timeout_handler(request):
        raise _httpx.ConnectTimeout("slow", request=request)
    providers.TRANSPORT = _mock_transport(timeout_handler)
    try:
        out = client.post(f"/api/providers/{p['id']}/test-connection").json()
        assert out["ok"] is False and out["code"] in ("timeout", "provider_error")
    finally:
        providers.TRANSPORT = None
    client.delete(f"/api/providers/{p['id']}")


def test_browser_agent_real_playwright():
    """REAL Playwright Chromium against a local test page (file:// in the
    allowed dir): open/click/type/fill-form/screenshot/tabs/download/read."""
    page_html = (Path(__file__).resolve().parent.parent / "static"
                 / "test-page.html").read_text()
    (config.ALLOWED_DIR / "dl.txt").write_text("download-me")
    page_html = page_html.replace('href="/static/manifest.json"', 'href="dl.txt"')
    (config.ALLOWED_DIR / "test-page.html").write_text(page_html)
    # Serve allowed dir over localhost HTTP: blob/file downloads do not fire
    # download events in headless Chromium; real HTTP downloads do.
    import functools as _ft
    import http.server as _hs
    import threading as _th
    _srv = _hs.ThreadingHTTPServer(("127.0.0.1", 0), _ft.partial(
        _hs.SimpleHTTPRequestHandler, directory=str(config.ALLOWED_DIR)))
    _th.Thread(target=_srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{_srv.server_address[1]}/test-page.html"

    async def scenario():
        out = {}
        out["open"] = await _agents.run_agent_action(
            "browser", "browser_open", {"url": url})
        out["click"] = await _agents.run_agent_action(
            "browser", "browser_click", {"selector": "#clickBtn",
                                         "expect_text": "clicked"})
        out["type"] = await _agents.run_agent_action(
            "browser", "browser_type", {"selector": "#nameInput",
                                        "text": "VENOM"})
        out["form"] = await _agents.run_agent_action(
            "browser", "browser_fill_form",
            {"fields": {"#cityInput": "Pune"}, "submit_selector": "#submitBtn"},
            confirmed=True)
        out["shot"] = await _agents.run_agent_action(
            "browser", "browser_screenshot", {"name": "test-shot.png"})
        out["tabs"] = await _agents.run_agent_action(
            "browser", "browser_new_tab", {"url": url})
        out["tablist"] = await _agents.run_agent_action(
            "browser", "browser_tabs", {})
        out["download"] = await _agents.run_agent_action(
            "browser", "browser_download", {"selector": "#dlLink"})
        out["read"] = await _agents.run_agent_action(
            "browser", "browser_read", {})
        out["scroll"] = await _agents.run_agent_action(
            "browser", "browser_scroll", {"amount": 800})
        return out

    try:
        out = _asyncio.run(scenario())
    finally:
        _asyncio.run(_agents.run_agent_action("browser", "browser_close", {}))
        _srv.shutdown()
    assert out["open"]["result"]["title"] == "VENOM Browser Test Page"
    assert out["click"]["result"]["expect_text_found"] is True
    assert out["type"]["result"]["typed_value_verified"] is True
    assert out["form"]["result"]["submitted"] is True
    assert out["form"]["result"]["filled_verified"]["#cityInput"] == "Pune"
    assert out["shot"]["result"]["size_bytes"] > 1000
    assert len(out["tablist"]["result"]["tabs"]) == 2
    assert out["download"]["result"]["size_bytes"] == len("download-me")
    assert "VENOM browser-agent" in out["read"]["result"]["text"]
    assert out["scroll"]["result"]["scroll_y"] > 0
    # form submit without confirmation refused; bad URL refused
    async def refused():
        try:
            await _agents.run_agent_action(
                "browser", "browser_fill_form",
                {"fields": {"#nameInput": "x"}, "submit_selector": "#submitBtn"})
            return "not-refused"
        except Exception as e:  # noqa: BLE001
            return str(e)
    assert "confirmed" in _asyncio.run(refused())


def test_browser_url_validation():
    from app import browser_agent as _ba
    for bad in ("javascript:alert(1)", "file:///etc/passwd", "ftp://x/y", ""):
        try:
            _ba.validate_url(bad)
            raise AssertionError(f"accepted bad url {bad}")
        except _ba.BrowserError:
            pass
    assert _ba.validate_url("https://example.com/page")


def test_agents_delegation_memory_rules_and_logs():
    # main -> system delegation
    r = client.post("/api/agents/main/action", json={
        "action": "delegate",
        "params": {"agent_id": "system", "action": "system_info", "params": {}}})
    assert r.status_code == 200, r.text
    assert r.json()["result"]["delegated_to"] == "system"
    assert r.json()["result"]["sub_result"]["result"]["cpu_count"] >= 1
    # memory access rule: deny for coding agent (it has no memory tool, use memory agent)
    db.execute("UPDATE agents SET permissions=? WHERE id='memory'",
               (_json.dumps({"memory": "deny"}),))
    try:
        r = client.post("/api/agents/memory/action", json={
            "action": "memory_search", "params": {"query": "x"}})
        assert r.status_code == 403
    finally:
        db.execute("UPDATE agents SET permissions='{}' WHERE id='memory'")
    # failure is audit-logged
    before = len(client.get("/api/logs?limit=500").json())
    client.post("/api/agents/files/action", json={
        "action": "list_files", "params": {"path": "../.."}})
    logs = client.get("/api/logs?limit=500").json()
    assert len(logs) > before
    assert any("failed" in l["message"] for l in logs)
    # automation cancellation via agent
    t = client.post("/api/tasks", json={"title": "Cancel me",
                                        "due_at": db.now() + 3600}).json()
    r = client.post("/api/agents/automation/action", json={
        "action": "cancel_task", "params": {"task_id": t["id"]}})
    assert r.json()["result"]["cancelled"] == t["id"]
    tasks = {x["id"]: x for x in client.get("/api/tasks").json()}
    assert tasks[t["id"]]["status"] == "cancelled"


def test_security_headers_auth_and_ssrf(monkeypatch):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "access-control-allow-origin" not in r.headers  # same-origin only
    # SSRF: private fetch refused
    r = client.post("/api/agents/browser/action", json={
        "action": "fetch_url", "params": {"url": "http://127.0.0.1:8765/api/health"}})
    assert "private" in r.json()["result"]["error"]
    r = client.post("/api/agents/browser/action", json={
        "action": "fetch_url", "params": {"url": "http://169.254.169.254/latest/"}})
    assert "private" in r.json()["result"]["error"]
    # symlink escape from allowed dir refused
    link = config.ALLOWED_DIR / "escape_link"
    try:
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to("/etc")
        r = client.post("/api/agents/files/action", json={
            "action": "list_files", "params": {"path": "escape_link"}})
        assert r.status_code == 400
    finally:
        if link.is_symlink():
            link.unlink()
    # auth token enforcement + rate limit
    monkeypatch.setattr(config, "AUTH_TOKEN", "test-token-123")
    try:
        assert client.get("/api/health").status_code == 401
        assert client.get("/api/health", headers={
            "Authorization": "Bearer test-token-123"}).status_code == 200
        for _ in range(25):
            client.get("/api/health", headers={"Authorization": "Bearer wrong"})
        assert client.get("/api/health", headers={
            "Authorization": "Bearer wrong"}).status_code == 429
    finally:
        from app import main as _main
        _main._auth_failures.clear()


def test_companion_actions_mocked_subprocess(monkeypatch):
    """All companion actions' command construction with mocked subprocess.
    MOCKED — not a real Arch desktop test."""
    import importlib.util as _ilu
    spec = _ilu.spec_from_file_location(
        "venom_companion",
        Path(__file__).resolve().parent.parent / "companion" / "venom_companion.py")
    comp = _ilu.module_from_spec(spec)
    spec.loader.exec_module(comp)
    calls = []

    def fake_run(cmd, timeout=15):
        calls.append(cmd)
        joined = " ".join(cmd)
        if "get-volume" in joined:
            return 0, "Volume: 0.50"
        if "get-sink-volume" in joined:
            return 0, "front-left: 50%"
        if cmd[0] == "pgrep":
            return 0, "1234"
        if "getactivewindow" in joined:
            return 0, "Firefox"
        if "search" in joined:
            return 0, "win1"
        if "brightnessctl" in joined:
            return 0, "intel_backlight,backlight,500,50%,1000"
        if "nmcli" in joined:
            return 0, "enabled:connected"
        if "bluetoothctl" in joined and "show" in joined:
            return 0, "Powered: yes"
        if "playerctl" in joined and "status" in joined:
            return 0, "Playing"
        if "playerctl" in joined:
            return 0, "Artist - Song"
        if cmd[0] == "ps":
            return 0, "PID COMM\n1 init"
        if cmd[0] in ("grim", "spectacle"):
            Path(cmd[-1]).parent.mkdir(parents=True, exist_ok=True)
            Path(cmd[-1]).write_bytes(b"PNGDATA")
            return 0, ""
        return 0, "ok"

    monkeypatch.setattr(comp, "run", fake_run)
    monkeypatch.setattr(comp.shutil, "which", lambda t: f"/usr/bin/{t}")
    monkeypatch.setattr(comp.subprocess, "Popen",
                        lambda *a, **k: type("P", (), {"pid": 1})())
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")

    env = comp.execute_task("environment", {})
    assert env["screenshot_tool"] == "spectacle"  # KDE Wayland correct tool
    assert env["window_tool"] == "kdotool"
    assert comp.execute_task("system_stats", {})["cpu_count"] >= 1
    assert comp.execute_task("processes", {})["top"]
    assert comp.execute_task("open_app", {"app": "firefox"})["running"] is True
    assert comp.execute_task("close_app", {"app": "firefox"})["still_running"] is True
    assert comp.execute_task("window", {"action": "list"})["tool"] == "kdotool"
    w = comp.execute_task("window", {"action": "activate", "title": "Firefox"})
    assert w["verified"] is True
    assert "Volume" in comp.execute_task("volume", {"level": 50})["volume_state"]
    comp.execute_task("volume", {"level": "up"})
    assert any("5%+" in " ".join(c) for c in calls)
    assert comp.execute_task("brightness", {"level": 50})["brightness_state"]
    assert comp.execute_task("wifi_status", {})["wifi"]
    assert comp.execute_task("wifi_toggle", {"on": True})["requested"] == "on"
    assert comp.execute_task("bluetooth_status", {})["bluetooth"]
    assert comp.execute_task("bluetooth_toggle", {"on": True})["requested"] == "on"
    assert comp.execute_task("media", {"action": "play"})["status"] == "Playing"
    shot = comp.execute_task("screenshot", {})
    assert shot["size_bytes"] == len(b"PNGDATA")
    assert any(c[0] == "spectacle" for c in calls)  # KDE: spectacle, not grim
    assert comp.execute_task("list_files", {"path": "."})["entries"] is not None
    assert "matches" in comp.execute_task("search_files", {"query": "venom-zzz"})
    # allowlist + destructive refusals
    for action, params in (("run_command", {"cmd": "ls"}),
                           ("open_app", {"app": "rm"}),
                           ("system_stats", {"x": "rm -rf /"})):
        try:
            comp.execute_task(action, params)
            raise AssertionError(f"{action} not refused")
        except RuntimeError:
            pass
    assert "run_command" not in comp.ACTIONS
    assert len(comp.ACTIONS) == 17  # 16 + notify (Go companion parity, 2026-12-24)


def test_pwa_manifest_and_shell():
    m = client.get("/static/manifest.json").json()
    assert m["name"].startswith("ITACHI") and m["display"] == "standalone"
    assert m["icons"] and m["start_url"] == "/"
    sw = client.get("/static/sw.js").text
    assert "venom-v1.1" in sw and "/api/" in sw
    html = client.get("/").text
    assert 'name="viewport"' in html and "Fish Audio" in html
    assert client.get("/static/test-page.html").status_code == 200
    assert client.get("/api/browser/status").json()["running"] is False
    assert client.get("/api/health").json()["version"] == __version__
