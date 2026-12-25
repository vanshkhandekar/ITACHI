"""0.5.1 backend glitch fixes: pentest hostname/score honesty, Fish-only
voice preview (no edge-tts fallback, no raw SSL errors), calendar/email
disconnected status, honest MCP label.

Run: .venv/bin/python -m pytest tests/test_051_backend.py -q
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test051-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
import pytest  # noqa: E402

from app import crypto, cyber, db, pentest, personal, skills, voice_cloud  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    pentest._init()
    yield


# --------------------------------------------------------------- pentest host
@pytest.mark.parametrize("url", [
    "exa mple.com", "https://exam ple.com/", "https://example.com/a b",
    "not a host", "exa_mple.com", ".example.com", "example..com",
    "-example.com", "example-.com", "example.123", "2130706433",
    "0x7f000001", "0177.0.0.1", "https://example.com:0",
    "https://example.com:99999", "ftp://example.com",
    "https://user:pass@example.com", "", "https://",
])
def test_pentest_invalid_hostname_rejected(url):
    before = {s["id"] for s in pentest.list_scans(100)}
    with pytest.raises(ValueError):
        pentest.start_scan(url, ownership_confirmed=True, sync=True)
    assert {s["id"] for s in pentest.list_scans(100)} == before


@pytest.mark.parametrize("url,origin", [
    ("example.com", "https://example.com:443"),
    ("https://sub.example.co.uk:8443/path", "https://sub.example.co.uk:8443"),
    ("http://localhost:8000", "http://localhost:8000"),
    ("http://127.0.0.1:8000", "http://127.0.0.1:8000"),
    ("http://[::1]:8000", "http://[::1]:8000"),
    ("https://münchen.de", "https://xn--mnchen-3ya.de:443"),
])
def test_pentest_valid_hostname_accepted(url, origin):
    assert pentest.origin_of(pentest._domain_of(url)) == origin


# ------------------------------------------------------------- pentest score
def test_security_score_suppressed_when_blocked_or_no_agent_ran():
    score, verdict = pentest.security_score(
        [], {"complete": False, "blocked": True,
             "blocked_reason": "private target, lab flag off"})
    assert score is None and "no security score" in verdict
    score, verdict = pentest.security_score(
        [], {"complete": False, "agents_succeeded": 0,
             "failed": ["Refused: out of scope"]})
    assert score is None and "BLOCKED/INCOMPLETE" in verdict
    # Some checks ran but coverage incomplete: provisional capped number.
    score, verdict = pentest.security_score(
        [], {"complete": False, "agents_succeeded": 3,
             "skipped": ["intrusive probes not run"]})
    assert score == 69 and "INCOMPLETE COVERAGE" in verdict
    score, verdict = pentest.security_score([], {"complete": True})
    assert score == 100 and verdict.startswith("GOOD")


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:9", "http://localhost:9", "http://192.168.1.1",
    "https://[::1]:8443",
])
def test_private_target_without_lab_flag_blocked_no_score_no_report(
        url, monkeypatch):
    monkeypatch.delenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", raising=False)
    s = pentest.start_scan(url, ownership_confirmed=True, sync=True)
    assert s["status"] == "blocked", s
    assert s["score"] is None
    assert not s["report_id"]
    assert "no security score" in s["verdict"]
    assert s["coverage"]["blocked"] is True
    assert s["coverage"]["agents_succeeded"] == 0
    assert s["agents"] and s["agents"][0]["status"] == "blocked"
    assert "not scanned" in s["phase"]
    # History view agrees (no numeric score / report there either).
    row = next(r for r in pentest.list_scans(100) if r["id"] == s["id"])
    assert row["score"] is None and not row["report_id"]


def test_metadata_target_blocked_even_with_lab_flag(monkeypatch):
    monkeypatch.setenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", "1")
    s = pentest.start_scan("http://169.254.169.254",
                           ownership_confirmed=True, sync=True)
    assert s["status"] == "blocked"
    assert s["score"] is None and not s["report_id"]


def test_dns_failure_blocked_without_lab_hint(monkeypatch):
    def no_dns(host, port):
        raise cyber.ScopeError(f"DNS resolution failed for {host}")

    monkeypatch.setattr(cyber, "resolve_validated", no_dns)
    s = pentest.start_scan("https://nonexistent.example",
                           ownership_confirmed=True, sync=True)
    assert s["status"] == "blocked"
    assert s["score"] is None and not s["report_id"]
    assert "VENOM_ALLOW_LOCAL_LAB_TARGETS" not in s["error"]


def test_all_agents_refused_score_and_report_suppressed(monkeypatch):
    monkeypatch.setattr(pentest, "_preflight_block_reason",
                        lambda domain, port: "")
    monkeypatch.setattr(pentest, "_check_dns",
                        lambda scan, host: {"host": host})

    def refused(*a, **kw):
        raise cyber.ScopeError("Refused: target out of scope")

    monkeypatch.setattr(cyber, "run_agent", refused)
    monkeypatch.setattr(pentest, "_discover", refused)
    s = pentest.start_scan("https://example.com",
                           ownership_confirmed=True, sync=True)
    assert s["status"] == "blocked", s
    assert s["score"] is None and not s["report_id"]
    assert s["coverage"]["agents_succeeded"] == 0
    assert "no security score" in s["verdict"]
    # Skipped-probe / verification bookkeeping steps may be "done";
    # they must not turn this into an assessed scan.
    assert any(a["status"] == "done" and not a.get("substantive", True)
               for a in s["agents"])


def test_all_agents_failed_incomplete_no_score(monkeypatch):
    monkeypatch.setattr(pentest, "_preflight_block_reason",
                        lambda domain, port: "")
    monkeypatch.setattr(pentest, "_check_dns",
                        lambda scan, host: {"host": host})

    def timed_out(*a, **kw):
        raise TimeoutError("connection timed out")

    monkeypatch.setattr(cyber, "run_agent", timed_out)
    monkeypatch.setattr(pentest, "_discover", timed_out)
    s = pentest.start_scan("https://example.org",
                           ownership_confirmed=True, sync=True)
    assert s["status"] == "failed", s
    assert s["score"] is None and not s["report_id"]
    assert s["coverage"]["agents_succeeded"] == 0


def test_legacy_blocked_row_score_suppressed_on_read(monkeypatch):
    monkeypatch.delenv("VENOM_ALLOW_LOCAL_LAB_TARGETS", raising=False)
    s = pentest.start_scan("http://10.0.0.5:8080",
                           ownership_confirmed=True, sync=True)
    assert s["status"] == "blocked"
    # Simulate a pre-fix row that presented a score/report as done.
    db.execute("UPDATE pentest_scans SET status='done', score=88, "
               "report_id='legacy-report' WHERE id=?", (s["id"],))
    got = pentest.get_scan(s["id"])
    assert got["score"] is None and got["report_id"] == ""
    row = next(r for r in pentest.list_scans(100) if r["id"] == s["id"])
    assert row["score"] is None and row["report_id"] == ""


# --------------------------------------------------------------------- voice
def test_voice_preview_no_fish_profile_honest_setup_error():
    for profile in (None, {}, {"provider": "edge"},
                    {"provider": "browser"},
                    {"provider": "elevenlabs",
                     "encrypted_key": crypto.encrypt("k")}):
        with pytest.raises(voice_cloud.VoiceError) as exc:
            asyncio.run(voice_cloud.preview_voice(profile, "hi"))
        assert exc.value.code == "no_fish_profile"
        assert exc.value.status == 503
        assert "Fish Audio" in str(exc.value)
        assert "does not fall back" in str(exc.value)


def test_voice_preview_fish_profile_without_key():
    with pytest.raises(voice_cloud.VoiceError) as exc:
        asyncio.run(voice_cloud.preview_voice(
            {"provider": "fish_audio", "encrypted_key": ""}, "hi"))
    assert exc.value.code == "missing_key"
    assert "does not fall back" in str(exc.value)


def test_voice_synthesize_never_edge_tts():
    for profile in ({}, {"provider": "edge"}, {"provider": "browser"}):
        with pytest.raises(voice_cloud.VoiceError) as exc:
            asyncio.run(voice_cloud.synthesize(profile, "hi"))
        assert exc.value.code == "no_fish_profile"


def test_voice_preview_fish_profile_synthesizes(monkeypatch):
    def handler(request):
        assert request.url.path == "/v1/tts"
        return httpx.Response(200, content=b"FISH-AUDIO",
                              headers={"content-type": "audio/mpeg"})

    monkeypatch.setattr(voice_cloud, "TRANSPORT",
                        httpx.MockTransport(handler))
    profile = {"provider": "fish_audio", "voice_name": "voice-1",
               "language": "hi", "speed": 1.0,
               "encrypted_key": crypto.encrypt("test-key"),
               "extra": json.dumps({"model_id": "s3-pro-free"})}
    audio, media, engine = asyncio.run(
        voice_cloud.preview_voice(profile, "Hello ITACHI"))
    assert (audio, media, engine) == (b"FISH-AUDIO", "audio/mpeg",
                                      "fish_audio")


def test_voice_preview_no_key_no_fallback():
    with pytest.raises(voice_cloud.VoiceError) as exc:
        asyncio.run(voice_cloud.preview_free_fish_voice(
            "", "voice-1", "hi"))
    assert exc.value.code == "missing_key"
    assert "does not fall back" in str(exc.value)


@pytest.mark.parametrize("raw,code,needle", [
    ("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: "
     "self signed certificate", "tls_failed", "could not be verified"),
    ("[Errno -2] Name or service not known (getaddrinfo failed)",
     "dns_failed", "DNS"),
    ("[Errno 111] Connection refused", "connection_failed", "refused"),
])
def test_voice_connection_errors_sanitized(monkeypatch, raw, code, needle):
    def handler(request):
        raise httpx.ConnectError(raw, request=request)

    monkeypatch.setattr(voice_cloud, "TRANSPORT",
                        httpx.MockTransport(handler))
    with pytest.raises(voice_cloud.VoiceError) as exc:
        asyncio.run(voice_cloud.preview_free_fish_voice(
            "test-key", "voice-1", "hi"))
    assert exc.value.code == code
    assert needle in str(exc.value)
    # Raw transport detail must not reach the toast.
    assert "CERTIFICATE_VERIFY_FAILED" not in str(exc.value)
    assert "Errno" not in str(exc.value)
    assert "SSL:" not in str(exc.value)


# --------------------------------------------------------- calendar / email
@pytest.mark.parametrize("name,env", [
    ("calendar", "VENOM_CALENDAR_ICS_URL"),
    ("email", "VENOM_EMAIL_IMAP_HOST"),
])
def test_integration_status_disconnected_even_if_configured(
        name, env, monkeypatch):
    monkeypatch.setenv(env, "configured-value")
    st = personal.integration_status(name)
    assert st["status"] == "disconnected"
    assert st["configured"] is True
    assert st["connected"] is False
    assert "awaiting_implementation" not in json.dumps(st)
    assert "does not read" in st["detail"]


@pytest.mark.parametrize("name", ["calendar", "email"])
def test_integration_status_disconnected_unconfigured(name, monkeypatch):
    for key in ("VENOM_CALENDAR_ICS_URL", "VENOM_CALENDAR_TOKEN",
                "VENOM_EMAIL_IMAP_HOST", "VENOM_EMAIL_ADDRESS"):
        monkeypatch.delenv(key, raising=False)
    st = personal.integration_status(name)
    assert st["status"] == "disconnected"
    assert st["configured"] is False and st["connected"] is False
    assert "does not read" in st["detail"]


def test_integration_status_unknown_rejected():
    with pytest.raises(ValueError):
        personal.integration_status("sms")


# ------------------------------------------------------------------ skills
def test_mcp_label_honest_external_client_not_implemented():
    status = skills.mcp_status()
    assert status["mcp_compatible_listing"] is True
    assert status["external_mcp_client"] is False
    assert status["status"] == "not_connected"
    assert "not implemented" in status["label"]
    listing = skills.mcp_tools_list()
    assert listing["external_mcp_client"] is False
    assert listing["mcp_status"] == "not_connected"
    assert "external MCP" in listing["label"]
    assert "not implemented" in listing["note"]


def test_mcp_call_is_itachi_skill_broker_only():
    skills.install_skill({
        "id": "mcp-label-test", "name": "MCP Label Test",
        "version": "1.0.0", "description": "echo", "permissions": [],
        "tools": [{"name": "echo", "operation": "echo",
                   "description": "Echo",
                   "input_schema": {"type": "object", "properties": {
                       "text": {"type": "string"}}}}]})
    try:
        skills.set_skill_enabled("mcp-label-test", True)
        call = skills.mcp_call("mcp-label-test.echo", {"text": "yo"})
        assert "yo" in call["content"][0]["text"]
        assert call["_meta"]["itachi/external_mcp_client"] is False
    finally:
        skills.remove_skill("mcp-label-test")
