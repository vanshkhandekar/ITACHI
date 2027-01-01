"""ITACHI 0.5.0 — complete voice access, transformation FX, free voices.

Run: .venv/bin/python -m pytest tests/test_050.py -q
"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test050-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import __version__, db, voice_cloud, voice_commands  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")
ROOT = Path(__file__).resolve().parent.parent
P = voice_commands.parse_voice_command


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    yield
    client.post("/api/settings/ui/reset")


def test_version_050():
    assert __version__ in ("0.5.0", "0.5.1", "0.5.5", "0.5.6", "0.5.7", "0.5.8", "0.5.9", "0.5.10", "0.5.11", "0.5.12", "0.5.13", "0.5.14", "0.5.15", "0.5.17", "0.6.0", "0.6.2", "0.6.4", "0.6.5", "0.7.0", "0.7.2", "0.8.0", "0.8.2", "0.8.3", "0.8.4")
    assert client.get("/api/health").json()["version"] == __version__
    assert f">{__version__}</span>" in client.get("/").text


@pytest.mark.parametrize("text,cmd", [
    ("Deep Focus on kar", "deep_focus"), ("popup band kar", "popup"),
    ("main animation off karo", "animation"),
    ("popup animation chalu kar", "animation"),
    ("wallpaper change kar", "wallpaper"),
    ("voice band kar", "voice_replies"),
    ("emergency stop", "emergency_stop"),
    ("pentest kholo", "open_page"), ("agents kholo", "open_page"),
    ("system status batao", "system_status"),
    ("morning briefing sunao", "briefing"),
    ("screenshot lo aur dekho", "screenshot_vision"),
    ("meri screen par kya hai", "screenshot_vision"),
    ("yaad rakho mera project ITACHI hai", "remember"),
    ("reminder lagao paani peena 5 minute me", "health_reminder"),
    ("example.com ka pentest scan karo", "pentest_scan"),
    ("scan pause karo", "pentest_control"),
    ("VS Code kholo", "pc_open_app"),
    ("vs code me project kholo ~/projects/itachi", "pc_open_app"),
    ("spotify kholo", "pc_device"), ("chrome band kar", "pc_device"),
    ("volume 50 karo", "pc_device"), ("brightness kam karo", "pc_device"),
    ("wifi band kar", "pc_device"), ("wifi status", "pc_device"),
    ("gaana chalao", "pc_device"), ("next gaana", "pc_device"),
    ("clipboard padho", "pc_device"),
    ("downloads folder dikhao", "pc_device"),
    ("report file dhundo", "pc_device"),
    ("file delete karo test.txt", "pc_device"),
    ("terminal me git status chalao", "pc_device"),
    ("browser me example.com kholo", "browser_open"),
    ("theme cyan kar do", "ui_setting"), ("lite mode on kar", "ui_setting"),
    ("font bada karo", "ui_setting"),
    ("voice commands dikhao", "voice_command_list"),
    ("window minimize karo", "pc_device"),
    ("notification bhejo hello", "pc_device"),
    ("memory me project dhundo", "memory_search"),
    ("Rinnegan chalu kar", "eye_style"),
])
def test_parser_commands(text, cmd):
    parsed = P(text)
    assert parsed and parsed["command"] == cmd, (text, parsed)


@pytest.mark.parametrize("text", [
    "pentest kya hai", "animation kaise kaam karta hai",
    "spotify kya hai", "briefing kya hoti hai", "rinnegan par baat karo",
    "aaj mausam kaisa hai", "",
])
def test_parser_no_false_positive(text):
    assert P(text) is None, text


def test_confirmation_gates():
    assert P("emergency stop")["needs_confirmation"] is True
    assert P("confirm emergency stop")["needs_confirmation"] is False
    assert P("example.com scan karo")["needs_confirmation"] is True
    assert P("meri website example.com scan karo confirm")[
        "needs_confirmation"] is False
    assert P("wifi band kar")["needs_confirmation"] is True
    assert P("clipboard padho")["needs_confirmation"] is True
    assert P("file delete karo x.txt")["needs_confirmation"] is True
    assert P("volume 50 karo")["needs_confirmation"] is False


def test_command_endpoint_executes_and_audits():
    r = client.post("/api/voice/command",
                    json={"text": "animation band kar"}).json()
    assert r["matched"] and r["permission_tier"] == "CONTROL"
    ui = client.get("/api/settings/ui").json()
    assert ui["main_anim"] is False and ui["mini_anim"] is False
    client.post("/api/voice/command", json={"text": "animation chalu kar"})
    r = client.post("/api/voice/command",
                    json={"text": "yaad rakho test memory 050"}).json()
    assert r["memory_id"]
    assert client.get("/api/memory", params={"q": "test memory 050"}).json()
    r = client.post("/api/voice/command",
                    json={"text": "reminder lagao paani 5 minute me"}).json()
    assert r["task"]["title"] == "paani" and r["due_at"]
    r = client.post("/api/voice/command",
                    json={"text": "morning briefing"}).json()
    assert "pending tasks" in r["briefing"]
    r = client.post("/api/voice/command",
                    json={"text": "theme cyan kar do"}).json()
    assert client.get("/api/settings/ui").json()["theme"] == "cyan"
    hist = client.get("/api/history").json()["entries"]
    assert any(e["event"] == "voice_command" for e in hist)


def test_terminal_tiers():
    r = client.post("/api/voice/command",
                    json={"text": "terminal me rm -rf / chalao"}).json()
    assert r.get("refused") is True
    r = client.post("/api/voice/command",
                    json={"text": "terminal me git status chalao"}).json()
    assert r["matched"] and not r.get("refused")
    assert r["terminal_tier"]["tier_num"] <= 1


def test_transform_fx_setting():
    ui = client.get("/api/settings/ui").json()
    assert ui["eye_transform_fx"] is True and ui["popup_visible"] is True
    client.put("/api/settings/ui", json={"eye_transform_fx": False})
    assert client.get("/api/settings/ui").json()["eye_transform_fx"] is False
    client.post("/api/settings/ui/reset")


def _mock_fish(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.path == "/model":
            return httpx.Response(200, json={"total": 2, "items": [
                {"_id": "voice-abc", "title": "Aksu", "languages": ["hi"]},
                {"_id": voice_cloud.NEEL_REFERENCE_ID, "title": "neel",
                 "languages": ["hi"]}]})
        if request.url.path == "/v1/tts":
            assert request.headers.get("model") == "s3-pro-free"
            return httpx.Response(200, content=b"FAKE-MP3-AUDIO",
                                  headers={"content-type": "audio/mpeg"})
        return httpx.Response(404, json={})

    monkeypatch.setattr(voice_cloud, "TRANSPORT",
                        httpx.MockTransport(handler))
    return calls


def test_free_voices_fetch_preview_select(monkeypatch):
    _mock_fish(monkeypatch)
    r = client.post("/api/voice/free-voices",
                    json={"api_key": "test-key", "language": "hi"}).json()
    assert r["free_only"] is True and r["model"] == "s3-pro-free"
    assert r["voices"][0]["name"] == "neel"
    assert r["voices"][0]["preselected"] is True
    assert all(v["free"] for v in r["voices"])
    r = client.post("/api/voice/free-voices/preview",
                    json={"api_key": "test-key",
                          "reference_id": "voice-abc",
                          "text": "Hello ITACHI"})
    assert r.status_code == 200 and r.content == b"FAKE-MP3-AUDIO"
    assert r.headers["x-itachi-tts-model"] == "s3-pro-free"
    r = client.post("/api/voice/free-voices/select",
                    json={"api_key": "test-key",
                          "reference_id": voice_cloud.NEEL_REFERENCE_ID,
                          "name": "neel"}).json()
    assert r["selected"]["is_default"] == 1
    assert r["selected"]["voice_name"] == voice_cloud.NEEL_REFERENCE_ID
    assert "s3-pro-free" in r["selected"]["extra"]
    # no key anywhere -> honest error, no fake list
    db.execute("DELETE FROM voice_profiles")
    r = client.post("/api/voice/free-voices", json={})
    assert r.status_code == 400


def test_js_html_wiring():
    js = (ROOT / "static" / "app.js").read_text()
    html = (ROOT / "static" / "index.html").read_text()
    mini = (ROOT / "static" / "mini.html").read_text()
    for needle in ("handleVoiceCommand", "triggerEyeTransform",
                   "fetchFreeVoices", "previewFreeVoice",
                   "selectFreeVoice", "pendingVoiceConfirm",
                   "queueVoiceDevice", "looksLikeVoiceCommand"):
        assert needle in js, needle
    for needle in ('id="freeVoiceList"', 'id="voiceCommandList"',
                   'id="eyeTransformToggle"', "Fetch free voices",
                   "Voice commands — complete access"):
        assert needle in html, needle
    assert "transformAt" in mini and "popup_visible" in mini
    # companion VS Code project path (home-jailed)
    go = (ROOT / "companion-go" / "adapter_linux.go").read_text()
    assert "HomeJailed(path)" in go


@pytest.mark.parametrize("text,state", [
    ("Itachi activate", "listening"), ("activate itachi", "listening"),
    ("jaag jao", "listening"), ("Itachi deactivate", "sleep"),
    ("band ho ja", "sleep"), ("so jao", "sleep"),
    ("pura band ho ja", "off"),
])
def test_activation_parser(text, state):
    parsed = P(text)
    assert parsed["command"] == "activation"
    assert parsed["params"]["state"] == state


def test_activation_distinct_from_eye_and_emergency():
    assert P("activate Rinnegan")["command"] == "eye_style"
    assert P("emergency stop")["command"] == "emergency_stop"
    r = client.post("/api/voice/command",
                    json={"text": "Itachi activate"}).json()
    assert r["settings"]["activation_state"] == "listening"
    r = client.post("/api/voice/command",
                    json={"text": "band ho ja"}).json()
    assert r["settings"]["activation_state"] == "sleep"
    ui = client.get("/api/settings/ui").json()
    assert ui["sleep_timeout_seconds"] == 120
    assert ui["continuous_conversation"] is True
    js = (ROOT / "static" / "app.js").read_text()
    for needle in ("setActivation", "startActivationRecognizer",
                   "ACTIVATE_RE", "armSleepTimer", "activationState"):
        assert needle in js, needle
    html = (ROOT / "static" / "index.html").read_text()
    assert 'id="activationState"' in html
    assert 'id="uiSleepTimeout"' in html


@pytest.mark.parametrize("text,cmd", [
    ("mera naam Cyber Franky hai", "ui_setting"),
    ("galat hai, mera naam Franky hai", "correction"),
    ("humne kya baat ki thi", "conversation_recall"),
    ("quiet mode on kar", "ui_setting"),
    ("game mode on kar", "work_mode"), ("work mode chalu kar", "work_mode"),
    ("aaj kya kiya", "today_activity"),
    ("meri routine batao", "routines"),
    ("meri pasand batao", "preferences"),
    ("shortcut banao kaam shuru matlab vs code kholo", "shortcut_create"),
    ("backup lo", "backup"), ("restore karo", "restore"),
    ("phone notification on karo", "phone_notifications"),
    ("translate karo tum kaise ho", "translate"),
    ("padh ke sunao notes.txt", "read_aloud"),
    ("screen par nishan lagao settings", "annotate"),
    ("calendar dikhao", "integration_status"),
    ("note banao kal meeting hai", "note_create"),
    ("adaptive animation on kar", "ui_setting"),
])
def test_persona_parser(text, cmd):
    parsed = P(text)
    assert parsed and parsed["command"] == cmd, (text, parsed)


def test_persona_mood_name_memory():
    from app import persona
    assert persona.detect_mood("bahut gussa aa raha hai") == "angry"
    assert persona.detect_mood("aaj mast din hai 🔥") == "happy"
    ctx = persona.persona_context("pareshan hoon")
    assert "Cyber Franky" in ctx and "stressed" in ctx
    r = client.post("/api/voice/command",
                    json={"text": "galat hai, naam Franky hai"}).json()
    assert r["memory_id"]
    r = client.post("/api/voice/command",
                    json={"text": "aaj kya kiya"}).json()
    assert "Today:" in r["summary"]
    r = client.post("/api/voice/command",
                    json={"text": "shortcut banao test shortcut matlab "
                                  "system status batao"}).json()
    assert r["memory_id"]
    r = client.post("/api/voice/command",
                    json={"text": "test shortcut"}).json()
    assert r["command"] == "system_status"
    r = client.post("/api/voice/command",
                    json={"text": "backup lo"}).json()
    assert r["backup"]["file"]
    bundle = client.get("/api/backup/bundle").json()
    assert bundle["settings"]["user_name"]
    r = client.post("/api/backup/restore-bundle", json=bundle).json()
    assert r["restored_memory"] >= 1
    remote = client.get("/api/remote/status").json()
    assert "Tailscale" in remote["setup"]
    cal = client.post("/api/voice/command",
                      json={"text": "calendar dikhao"}).json()
    assert cal["integration"]["status"] in (
        "disconnected", "awaiting_implementation")
    js = (ROOT / "static" / "app.js").read_text()
    for needle in ("notifyWorkDone", "quiet_mode", "aur phir",
                   "clarification", "adaptive", "itachi-annotate"):
        assert needle in js, needle


@pytest.mark.parametrize("text,cmd", [
    ("kal 9 baje vs code kholo", "schedule_voice_task"),
    ("10 minute baad system status batao", "schedule_voice_task"),
    ("photo dekh ke batao", "photo_vision"),
    ("code me galti pakdo", "review_mistakes"),
    ("teacher mode on kar", "teacher"),
    ("kaam baanto research karo", "delegate"),
    ("purani baat dhundo cricket", "conversation_search"),
    ("netacad course kholo", "course_open"),
    ("course practice sawaal do", "course_practice"),
])
def test_learn_parser(text, cmd):
    parsed = P(text)
    assert parsed and parsed["command"] == cmd, (text, parsed)


def test_schedule_and_course_guardrail():
    r = client.post("/api/voice/command",
                    json={"text": "10 minute baad system status batao"}).json()
    assert r["task"]["action"] == "voice_task"
    r = client.post("/api/voice/command",
                    json={"text": "netacad course kholo"}).json()
    assert "no impersonation" in r["guardrail"]
    html = (ROOT / "static" / "index.html").read_text()
    assert "graded exam" in html


@pytest.mark.parametrize("text,cmd", [
    ("form bharo", "form_fill"), ("shopping compare karo phone",
     "shopping_compare"), ("order karo", "shopping_order"),
    ("video saar batao", "video_summary"),
    ("code likho calculator", "code_write"),
    ("code chalao", "code_run"), ("code sudharo", "code_fix"),
])
def test_help_parser(text, cmd):
    parsed = P(text)
    assert parsed and parsed["command"] == cmd, (text, parsed)


def test_order_and_submit_need_confirmation():
    assert P("order karo")["needs_confirmation"] is True
    assert P("form submit karo")["needs_confirmation"] is True


@pytest.mark.parametrize("text,cmd", [
    ("khana order karo", "food_booking"),
    ("hotel booking dhundo", "travel"),
    ("paise ka hisaab batao", "money"),
    ("dawai reminder lagao", "health_reminder"),
])
def test_life_parser(text, cmd):
    parsed = P(text)
    assert parsed and parsed["command"] == cmd, (text, parsed)
