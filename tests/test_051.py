"""0.5.1 deep-completion regression: voice glitches found by audit."""
import asyncio
import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test051-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))

from app import automation, db, voice_commands as vc  # noqa: E402


def parse(text):
    return vc.parse_voice_command(text)


def test_question_guard_first():
    for text in ("mera naam kya hai", "screenshot kya hai",
                 "reminder kya hai", "quiet mode kya hai",
                 "teacher mode kya hai", "game mode kya hai",
                 "adaptive kya hai", "restore kya hai",
                 "kal 9 baje kya hoga", "wifi on kya hai",
                 "example.com security kya hai"):
        assert parse(text) is None, text


def test_negation_never_executes():
    for text in ("popup mat kholo", "rinnegan mat lagao",
                 "voice mat band karo", "order cancel karo",
                 "form submit mat karo", "wifi band mat karo",
                 "file delete mat karo test.txt"):
        assert parse(text) is None, text


def test_time_validation_no_500():
    out = parse("reminder lagao meeting 9:30 baje")
    assert out["command"] == "reminder"
    assert out["params"]["due_hour"] == 9
    assert out["params"]["due_minute"] == 30
    assert "9" not in out["params"]["content"]
    assert parse("kal 9:75 baje vs code kholo")["command"] == "clarification"
    assert parse("kal 25 baje vs code kholo")["command"] == "clarification"


def test_relative_schedule_not_immediate():
    out = parse("10 minutes baad volume 50 karo")
    assert out["command"] == "schedule_voice_task"
    assert out["params"]["minutes"] == 10
    out = parse("2 ghante baad volume 50 karo")
    assert out["params"]["minutes"] == 120


def test_activation_shielding():
    assert parse("activate emergency stop")["command"] == "emergency_stop"
    assert parse("activate settings")["command"] == "open_page"
    assert parse("popup band ho ja")["command"] == "popup"
    assert parse("voice band ho ja")["command"] == "voice_replies"
    assert parse("पूरा बंद हो जाओ")["params"]["state"] == "off"
    assert parse("बंद हो जा")["params"]["state"] == "sleep"


def test_pentest_ownership_and_status():
    out = parse("meri website example.com scan karo")
    assert out["needs_confirmation"] is True
    out = parse("scan status batao")
    assert out["command"] == "pentest_control"
    assert out["params"]["action"] == "status"


def test_shadowing_and_routing():
    assert parse("rinnegan wallpaper lagao")["params"]["bg_style"] == "rinnegan-eye"
    assert parse("focus page kholo")["params"]["page"] == "focus"
    assert parse("voice page kholo")["params"]["page"] == "voice"
    assert parse("course progress batao")["command"] == "course_progress"
    assert parse("netacad exam solve karo")["command"] == "course_guardrail"
    assert parse("terminal kholo")["params"]["action"] == "open_app"
    assert parse("downloads kholo")["params"]["action"] == "list_files"
    assert parse("open example.com")["command"] == "browser_open"
    assert parse("volume band kar")["params"]["device_params"]["level"] == "mute"
    out = parse("test folder banao")
    assert out["params"]["device_params"]["path"] == "test"
    assert parse("aaj ka plan batao")["command"] == "briefing"


def test_scheduled_tasks_execute():
    db.init_db()
    task = automation.create_task(
        "Scheduled: animation band kar", "voice_task",
        {"command_text": "animation band kar"}, due_at=db.now() - 1)
    results = asyncio.run(automation.run_due())
    assert results and "done" in results[0]["result"]
    from app import features045
    assert features045.get_ui_settings()["main_anim"] is False
    # destructive scheduled terminal never auto-runs
    automation.create_task(
        "Scheduled: terminal", "voice_task",
        {"command_text": "terminal me rm -rf / chalao"},
        due_at=db.now() - 1)
    results = asyncio.run(automation.run_due())
    assert "not auto-run" in results[0]["result"] or \
        "confirmation" in results[0]["result"]
