"""ITACHI 0.4.9 — voice/text eye-switch commands.

User: "Itachi activate Rinnegan / Rinnegan chalu kar / start kar"
bolne se eye switch ho, toggle/settings se bhi. Parser variants
(English + Hinglish + Devanagari transcript + mis-hearings), question
guard, endpoint persistence, JS mirror wiring.
Run: .venv/bin/python -m pytest tests/test_049.py -q"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test049-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import __version__, db, eye_commands  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    yield
    client.post("/api/settings/ui/reset")


def test_version_current():
    assert __version__ in ("0.5.0", "0.5.1", "0.5.5", "0.5.6", "0.5.7", "0.5.8", "0.5.9", "0.5.10", "0.5.11", "0.5.12", "0.5.13", "0.5.14", "0.5.15", "0.5.17", "0.6.0", "0.6.2", "0.6.4", "0.6.5", "0.7.0", "0.7.2", "0.8.0", "0.8.2", "0.8.3", "0.8.4")
    assert client.get("/api/health").json()["version"] == __version__
    assert f">{__version__}</span>" in client.get("/").text


@pytest.mark.parametrize("text,style", [
    ("Itachi activate Rinnegan", "rinnegan"),
    ("Hey Itachi, activate Rinnegan", "rinnegan"),
    ("Rinnegan activate karo", "rinnegan"),
    ("Rinnegan chalu kar", "rinnegan"),
    ("rinnegan start kar", "rinnegan"),
    ("Rinnegan on karo", "rinnegan"),
    ("activate Sharingan", "sharingan"),
    ("Sharingan chalu karo", "sharingan"),
    ("switch to Rinnegan", "rinnegan"),
    ("switch from sharingan to rinnegan", "rinnegan"),
    ("sharingan hata ke rinnegan lagao", "rinnegan"),
    ("eye change karo rinnegan", "rinnegan"),
    ("Itachi Rinnegan", "rinnegan"),
    ("renegan activate kar", "rinnegan"),      # mis-hearing
    ("regenag chalu kar", "rinnegan"),          # user's spelling
    ("sharigan start karo", "sharingan"),       # mis-hearing
    ("इताची रिनेगन एक्टिवेट करो", "rinnegan"),   # Devanagari transcript
    ("रिनेंगन चालू कर", "rinnegan"),
    ("शरिंगन शुरू करो", "sharingan"),
    ("Rinnegan band karo", "sharingan"),        # deactivate -> other eye
    ("sharingan off karo", "rinnegan"),
])
def test_parser_variants(text, style):
    parsed = eye_commands.parse_eye_command(text)
    assert parsed and parsed["eye_style"] == style, text
    assert parsed["confirmation"].endswith("activated.")


@pytest.mark.parametrize("text", [
    "Rinnegan kya hai?",
    "Itachi, rinnegan kya hai",
    "sharingan ke baare me batao",
    "rinnegan par baat karo",          # talk about it != activate
    "what is the sharingan",
    "system status batao",
    "activate karo",                    # no eye named
    "",
])
def test_parser_no_false_switch(text):
    assert eye_commands.parse_eye_command(text) is None, text


def test_eye_command_endpoint_persists():
    r = client.post("/api/voice/eye-command",
                    json={"text": "Itachi activate Rinnegan"}).json()
    assert r["matched"] is True and r["eye_style"] == "rinnegan"
    assert client.get("/api/settings/ui").json()["eye_style"] == "rinnegan"
    r = client.post("/api/voice/eye-command",
                    json={"text": "sharingan chalu kar"}).json()
    assert r["matched"] is True and r["eye_style"] == "sharingan"
    assert client.get("/api/settings/ui").json()["eye_style"] == "sharingan"
    r = client.post("/api/voice/eye-command",
                    json={"text": "rinnegan kya hai"}).json()
    assert r["matched"] is False
    assert client.get("/api/settings/ui").json()["eye_style"] == "sharingan"


def test_js_mirror_and_toggle_wiring():
    js = (ROOT / "static" / "app.js").read_text()
    html = (ROOT / "static" / "index.html").read_text()
    assert "function parseEyeCommand" in js
    assert "handleEyeCommand(text, fromVoice)" in js  # chat intercept
    assert "parseEyeCommand(text)" in js              # wake bare command
    assert 'id="rinneganToggle"' in html              # toggle in settings
    assert "setEyeStyleToggle" in js and "setEyeStyleToggle" in html
    assert "activate Rinnegan" in html                # English hint text
