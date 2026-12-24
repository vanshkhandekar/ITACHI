"""Reference-feature tests: doctor, dry-run, ITACHI Vision, research
sources, day planner, action replay. Mocked transport where labelled;
no live API verification (no real keys in this environment)."""
import os
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="itachi-test-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import config, db, planner, tools  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")
FAKE_KEY = "gsk-fakefakefakefake1234567890"


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    yield


def _png(width=4, height=3) -> bytes:
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _pair_device(name="Ref Laptop"):
    r = client.post("/api/devices", json={"name": name, "platform": "Arch"})
    assert r.status_code == 200, r.text
    return r.json()


# --- doctor -----------------------------------------------------------------
def test_doctor_endpoint_no_secrets():
    # Seed a provider with a (fake) key + Fish profile without key.
    p = client.post("/api/providers", json={
        "name": "Doctor Groq", "kind": "openai_compatible",
        "base_url": "https://api.groq.com/openai/v1",
        "model_id": "llama-3.3-70b-versatile", "api_key": FAKE_KEY}).json()
    try:
        r = client.get("/api/doctor")
        assert r.status_code == 200
        body = r.json()
        names = {c["name"] for c in body["checks"]}
        assert {"Python", "Database", "AI providers",
                "Fish Audio (one voice API)", "Arch companion",
                "Browser agent (Playwright)", "API auth token",
                "Network exposure", "Emergency stop"} <= names
        assert all(c["status"] in ("green", "yellow", "red", "grey")
                   for c in body["checks"])
        assert all(c["icon"] in ("🟢", "🟡", "🔴", "⚪")
                   for c in body["checks"])
        assert FAKE_KEY not in r.text  # secret value never printed
        assert set(body["summary"]) == {"green", "yellow", "red", "grey"}
    finally:
        client.delete(f"/api/providers/{p['id']}")


def test_doctor_cli_module_importable():
    from app import doctor
    result = doctor.run_checks()
    assert result["checks"] and "never prints secret" in result["note"]


# --- dry-run ----------------------------------------------------------------
def test_dry_run_lifecycle_never_executes():
    dev = _pair_device()
    try:
        # High-impact action planned WITHOUT confirmation (dry-run only).
        r = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "wifi_toggle",
            "params": {"on": False}, "confirmed": False, "dry_run": True})
        assert r.status_code == 200, r.text
        task = r.json()
        assert task["status"] == "dry_run" and task["dry_run"] == 1
        assert task["plan"]["executed"] is False
        assert "re-read" in task["plan"]["verification"]
        # Companion poll must never receive it.
        poll = client.get("/api/companion/poll", headers={
            "Authorization": f"Bearer {dev['pairing_token']}"}).json()
        assert task["id"] not in {t["id"] for t in poll["tasks"]}
        # Terminal: cannot cancel a dry-run.
        assert client.post(
            f"/api/device-tasks/{task['id']}/cancel").status_code == 409
        # Audit-logged as dry-run.
        logs = client.get("/api/logs?limit=50").json()
        assert any("DRY-RUN" in l["message"] for l in logs)
        # Destructive category refused even as dry-run.
        r = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "run_command",
            "params": {}, "dry_run": True})
        assert r.status_code == 403
    finally:
        client.delete(f"/api/devices/{dev['id']}")


def test_companion_dry_run_executes_nothing():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "companion"))
    import venom_companion as companion
    plan = companion.execute_task("volume", {"level": 50}, dry_run=True)
    assert plan["executed"] is False and "re-read" in plan["verification"]
    with pytest.raises(RuntimeError):
        companion.execute_task("run_command", {}, dry_run=True)


# --- vision -----------------------------------------------------------------
def test_vision_without_key_honest_blocked_and_ask_first():
    # Ensure no usable provider (disable/delete all with keys).
    for p in client.get("/api/providers").json():
        client.delete(f"/api/providers/{p['id']}")
    png = _png(6, 5)
    # Ask-first gate: no confirmation -> 409, image not analysed.
    r = client.post("/api/vision/analyze",
                    files={"file": ("shot.png", png, "image/png")},
                    data={"ask_first": "true", "confirmed": "false"})
    assert r.status_code == 409
    assert r.json()["status"] == "needs_confirmation"
    # Confirmed: metadata real, AI honestly BLOCKED, not stored.
    r = client.post("/api/vision/analyze",
                    files={"file": ("shot.png", png, "image/png")},
                    data={"ask_first": "true", "confirmed": "true"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "BLOCKED" and body["analysis"] is None
    assert body["metadata"]["format"] == "png"
    assert body["metadata"]["width"] == 6 and body["metadata"]["height"] == 5
    assert body["stored"] is False
    assert "BLOCKED" in body["reason"]
    # Status endpoint honest too.
    v = client.get("/api/vision/status").json()
    assert v["state"][0] == "yellow" and "explicit" in v["privacy"].lower()


def test_vision_analyze_task_missing_screenshot_blocked():
    r = client.post("/api/vision/analyze-task", json={
        "task_id": "nope", "confirmed": True, "ask_first": True})
    assert r.status_code == 404 and r.json()["status"] == "BLOCKED"


# --- research sources ---------------------------------------------------------
def test_research_sources_extraction(monkeypatch):
    import asyncio

    import httpx
    from app import agents

    html = """<html><head><title>Test Article</title>
    <meta property="og:description" content="A useful snippet.">
    <meta property="og:image" content="/img/cover.png"></head>
    <body><p>Hello research world, this is the body text.</p></body></html>"""

    real_client = httpx.AsyncClient

    def handler(request):
        return httpx.Response(200, text=html)

    monkeypatch.setattr(
        tools.httpx, "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler),
                                 **{k: v for k, v in kw.items()
                                    if k != "transport"}))
    fetched = asyncio.run(tools.fetch_url("https://example.com/article"))
    assert fetched["title"] == "Test Article"
    assert fetched["snippet"] == "A useful snippet."
    assert fetched["image"] == "https://example.com/img/cover.png"
    assert fetched["sources"][0]["url"] == "https://example.com/article"

    out = asyncio.run(agents.run_agent_action(
        "research", "save_report", {"url": "https://example.com/article"}))
    res = out["result"]
    assert res["sources"][0]["image"].endswith("/img/cover.png")
    saved = client.get("/api/memory?q=Test Article").json()
    assert saved and "Sources:" in saved[0]["content"]
    assert "https://example.com/article" in saved[0]["content"]


# --- day planner --------------------------------------------------------------
def test_day_planner_logic():
    now = time.time()
    start = now - (now % 86400)  # approx; planner uses local day bounds
    tasks = [
        {"title": "Old overdue", "status": "pending", "due_at": now - 90000},
        {"title": "Today task", "status": "pending", "due_at": now + 600},
        {"title": "Future task", "status": "pending", "due_at": now + 90000},
        {"title": "Undated", "status": "pending", "due_at": None},
        {"title": "Done one", "status": "done", "due_at": now},
    ]
    memories = [
        {"title": "Morning preference", "kind": "preference",
         "content": "Chai first", "tags": ""},
        {"title": "Random fact", "kind": "fact", "content": "x", "tags": ""},
        {"title": "Pinned note", "kind": "fact", "content": "y",
         "tags": "important"},
    ]
    plan = planner.build_plan(tasks, memories, now)
    kinds = [i["kind"] for i in plan["items"]]
    assert kinds[0] == "overdue"
    assert "today" in kinds and "memory" in kinds and "undated" in kinds
    titles = [i["title"] for i in plan["items"]]
    assert "Done one" not in titles and "Random fact" not in titles
    assert "Morning preference" in titles and "Pinned note" in titles
    assert plan["method"] == "rule-based"
    assert plan["counts"]["upcoming"] >= 1
    _ = start  # (bounds handled inside planner)


def test_planner_endpoints_ai_blocked_without_key():
    for p in client.get("/api/providers").json():
        client.delete(f"/api/providers/{p['id']}")
    r = client.get("/api/planner/today")
    assert r.status_code == 200 and r.json()["method"] == "rule-based"
    r = client.post("/api/planner/plan", json={"use_ai": True})
    assert r.status_code == 200
    assert r.json()["ai"]["status"] == "BLOCKED"
    assert "items" in r.json()  # rule-based plan still returned


# --- replay -------------------------------------------------------------------
def test_action_replay_timeline_and_filter():
    dev = _pair_device("Replay Laptop")
    try:
        dry = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "volume",
            "params": {"level": 40}, "dry_run": True}).json()
        real = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "system_stats",
            "params": {}}).json()
        poll = client.get("/api/companion/poll", headers={
            "Authorization": f"Bearer {dev['pairing_token']}"}).json()
        assert real["id"] in {t["id"] for t in poll["tasks"]}
        done = client.post("/api/companion/complete", headers={
            "Authorization": f"Bearer {dev['pairing_token']}"}, json={
            "task_id": real["id"], "ok": True,
            "result": {"ram_available": "8Gi", "verified": True}})
        assert done.status_code == 200

        replay = client.get("/api/replay").json()
        by_id = {t["id"]: t for t in replay["device_tasks"]}
        steps = [s["step"] for s in by_id[real["id"]]["steps"]]
        assert steps == ["queued", "running", "done"]
        assert by_id[real["id"]]["verified"] is True
        assert by_id[dry["id"]]["steps"][0]["step"] == "dry_run_planned"
        assert by_id[dry["id"]]["dry_run"] is True

        filtered = client.get("/api/replay?status=dry_run").json()
        assert filtered["device_tasks"]
        assert all(t["status"] == "dry_run"
                   for t in filtered["device_tasks"])
        by_source = client.get("/api/replay?source=DRY-RUN").json()
        assert any("DRY-RUN" in l["message"] for l in by_source["logs"])
    finally:
        client.delete(f"/api/devices/{dev['id']}")


# --- system info real cores/network -------------------------------------------
def test_system_info_cores_and_network_shape():
    info = tools.system_info()
    assert isinstance(info["cpu_cores"], list)
    for c in info["cpu_cores"]:
        assert 0 <= c["busy_pct"] <= 100
    assert "network" in info and "available" in info["network"]
    _ = config  # silence unused


# --- Sharingan orb + voice-reactive animation (static shell checks) ----------
def test_orb_eye_and_voice_reactive_hooks():
    js = client.get("/static/app.js").text
    # approved 3-tomoe eye everywhere; Mangekyo morph removed per user
    # decision 2026-12-24 ("YHI rkh") — no drawMangekyo may remain
    assert "drawSharingan" in js and "drawMangekyo" not in js
    assert "orbstate" in js and "(preview)" in js  # dev-only forced state
    # real audio paths: mic stream + server-TTS element analysers
    assert "startMicAnalyser" in js and "attachTtsAnalyser" in js
    assert "createAnalyser" in js
    # synthetic fallbacks are labelled, never claimed as real amplitude
    assert "synthetic envelope" in js and "preview (simulated)" in js
    # waves: ripples + circular waveform share one amplitude source
    assert "ripples" in js and "orbState.bins" in js and "drawWave" in js
    # speechSynthesis word-boundary pulses
    assert "onboundary" in js and "wordPulse" in js


def test_live_background_original_canvas_scene():
    html = client.get("/").text
    js = client.get("/static/app.js").text
    css = client.get("/static/style.css").text
    assert 'id="liveBg"' in html and 'id="bgMode"' in html
    assert "drawLiveBg" in js and "drawSilhouette" in js
    assert "itachi_bg" in js  # persisted toggle/intensity
    assert "#liveBg" in css and "position:fixed" in css
    # original canvas art only — never the reference image itself
    assert "pin.it" not in js and "pinterest" not in js.lower()
    assert "pin.it" not in html and "pinterest" not in html.lower()


# --- reliability/security phase: companion token + task lifecycle ----------
def test_companion_token_expiry_and_revocation():
    expired = client.post("/api/devices", json={
        "name": "Expired", "platform": "linux", "expires_days": -1}).json()
    r = client.get("/api/companion/poll",
                   headers={"Authorization": f"Bearer {expired['pairing_token']}"})
    assert r.status_code == 401 and "expired" in r.json()["detail"]
    valid = client.post("/api/devices", json={
        "name": "Valid30", "platform": "linux", "expires_days": 30}).json()
    assert valid["token_expires_at"] > time.time()
    r = client.get("/api/companion/poll",
                   headers={"Authorization": f"Bearer {valid['pairing_token']}"})
    assert r.status_code == 200
    # Revocation = delete device; token immediately stops working.
    client.delete(f"/api/devices/{valid['id']}")
    r = client.get("/api/companion/poll",
                   headers={"Authorization": f"Bearer {valid['pairing_token']}"})
    assert r.status_code == 401
    client.delete(f"/api/devices/{expired['id']}")


def test_stale_running_requeue_and_idempotent_complete():
    dev = _pair_device("Reliability Laptop")
    try:
        hdr = {"Authorization": f"Bearer {dev['pairing_token']}"}
        task = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "system_stats",
            "confirmed": True}).json()
        poll = client.get("/api/companion/poll", headers=hdr).json()
        assert [t["id"] for t in poll["tasks"]] == [task["id"]]
        # Simulate companion crash: stuck running with old started_at.
        db.execute("UPDATE device_tasks SET started_at=? WHERE id=?",
                   (time.time() - 999, task["id"]))
        poll2 = client.get("/api/companion/poll", headers=hdr).json()
        assert [t["id"] for t in poll2["tasks"]] == [task["id"]]  # re-queued
        done = client.post("/api/companion/complete", headers=hdr, json={
            "task_id": task["id"], "ok": True, "result": {"cpu": 1}}).json()
        assert done["status"] == "done"
        # Duplicate complete must not overwrite the recorded result.
        dup = client.post("/api/companion/complete", headers=hdr, json={
            "task_id": task["id"], "ok": False,
            "result": {"error": "overwrite"}}).json()
        assert "Duplicate" in dup["note"] and dup["status"] == "done"
        row = db.row("SELECT status,result FROM device_tasks WHERE id=?",
                     (task["id"],))
        assert row["status"] == "done" and "overwrite" not in row["result"]
        # High-impact action without confirmation is refused.
        r = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "wifi_toggle",
            "params": {"on": True}, "confirmed": False})
        assert r.status_code == 403
    finally:
        client.delete(f"/api/devices/{dev['id']}")
