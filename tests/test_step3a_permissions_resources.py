"""Unified Step 3a: permission categories + resource modes tests."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test3a-perm-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, permissions, resources, tools  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    yield
    # Restore defaults for other test files.
    client.put("/api/permissions", json={"policy": dict(
        permissions.DEFAULT_POLICY)})
    client.put("/api/permissions", json={"permissions": dict(
        db.DEFAULT_PERMISSIONS), "emergency_stop": False})
    client.put("/api/resources/mode", json={"mode": "balanced"})
    permissions._grants.clear()


@pytest.fixture(autouse=True)
def clean_grants():
    permissions._grants.clear()
    yield
    permissions._grants.clear()


def test_category_mapping_from_legacy_and_tiers():
    assert permissions.category_for(action="screenshot") == "READ"
    assert permissions.category_for(action="open_app") == "CONTROL"
    assert permissions.category_for(action="file_write") == "MODIFY"
    assert permissions.category_for(action="wifi_toggle") == "ELEVATED"
    assert permissions.category_for(action="run_command") == "DESTRUCTIVE"
    assert permissions.category_for(legacy="safe") == "READ"
    assert permissions.category_for(legacy="high_impact") == "ELEVATED"
    # T0-T3 mapping with real classifier output.
    assert permissions.category_for(
        tier_num=tools.classify_terminal("ls -la")["tier_num"]) == "READ"
    assert permissions.category_for(
        tier_num=tools.classify_terminal("mkdir build")["tier_num"]) == "MODIFY"
    assert permissions.category_for(
        tier_num=tools.classify_terminal(
            "sudo systemctl restart nginx")["tier_num"]) == "ELEVATED"
    assert permissions.category_for(
        tier_num=tools.classify_terminal("rm -rf /")["tier_num"]
    ) == "DESTRUCTIVE"
    view = client.get("/api/permissions").json()
    assert view["categories"] == ["READ", "CONTROL", "MODIFY",
                                  "ELEVATED", "DESTRUCTIVE"]
    assert view["tier_mapping"]["T3"] == "DESTRUCTIVE"
    assert view["device_action_categories"]["open_app"] == "CONTROL"


def test_migration_preserves_existing_settings():
    # Simulate a pre-3a install: only legacy settings exist.
    legacy = dict(db.DEFAULT_PERMISSIONS)
    legacy["high_impact"] = "deny"     # user had hardened this
    legacy["files_write"] = "auto"     # and loosened this
    db.set_setting("permissions", json.dumps(legacy))
    db.execute("DELETE FROM settings WHERE key='permission_policy'")
    policy = permissions.policy()
    assert policy["ELEVATED"] == "deny"       # preserved
    assert policy["MODIFY"] == "auto"         # preserved
    assert policy["DESTRUCTIVE"] == "deny"    # default preserved
    # Legacy setting itself untouched by migration.
    assert json.loads(db.get_setting("permissions"))["high_impact"] == "deny"
    # Restore defaults.
    db.set_setting("permissions", json.dumps(db.DEFAULT_PERMISSIONS))
    permissions.sync_from_legacy()
    assert permissions.policy() == permissions.DEFAULT_POLICY


def test_read_control_no_repeated_approval_session_grant():
    # Configure CONTROL=confirm: first needs confirm, then session grant.
    client.put("/api/permissions", json={"policy": {"CONTROL": "confirm"}})
    try:
        d1 = permissions.decide("CONTROL", confirmed=False, legacy="system")
        assert not d1["allowed"] and d1["needs"] == "confirm"
        d2 = permissions.decide("CONTROL", confirmed=True, legacy="system")
        assert d2["allowed"]
        d3 = permissions.decide("CONTROL", confirmed=False, legacy="system")
        assert d3["allowed"] and "Session grant" in d3["reason"]
        # Revoke -> asks again.
        client.post("/api/permissions/session-revoke",
                    json={"category": "CONTROL"})
        assert not permissions.decide(
            "CONTROL", confirmed=False, legacy="system")["allowed"]
    finally:
        client.put("/api/permissions", json={"policy": {"CONTROL": "auto"}})
        db.set_setting("permissions", json.dumps(db.DEFAULT_PERMISSIONS))
        permissions.sync_from_legacy()


def test_elevated_always_explicit_never_session_granted():
    # Even a (refused) session grant cannot bypass ELEVATED.
    grant = permissions.grant_session("ELEVATED")
    assert grant["granted"] is False
    dev = client.post("/api/devices", json={"name": "Perm Laptop"}).json()
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "wifi_toggle",
        "params": {"on": True}})
    assert r.status_code == 403  # explicit approval required
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "wifi_toggle",
        "params": {"on": True}, "confirmed": True})
    assert r.status_code == 200
    assert r.json()["permission_category"] == "ELEVATED"
    # Second time still asks (no session grant for ELEVATED).
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "wifi_toggle",
        "params": {"on": False}})
    assert r.status_code == 403
    # Open app (CONTROL) needs no approval at all by default.
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "open_app",
        "params": {"app": "firefox"}})
    assert r.status_code == 200
    assert r.json()["permission_category"] == "CONTROL"
    client.delete(f"/api/devices/{dev['id']}")


def test_destructive_deny_and_typed_confirm():
    dev = client.post("/api/devices", json={"name": "Destructive Laptop"}).json()
    # Default: DESTRUCTIVE deny, even confirmed.
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "run_command",
        "params": {"cmd": "ls"}, "confirmed": True})
    assert r.status_code == 403
    # User configures typed_confirm: exact phrase required.
    client.put("/api/permissions",
               json={"policy": {"DESTRUCTIVE": "typed_confirm"}})
    try:
        r = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "run_command",
            "params": {"cmd": "ls"}, "confirmed": True})
        assert r.status_code == 403
        r = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "run_command",
            "params": {"cmd": "ls"}, "confirmed": True,
            "typed_confirmation": "confirm"})  # wrong case/phrase
        assert r.status_code == 403
        r = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "run_command",
            "params": {"cmd": "ls"}, "confirmed": True,
            "typed_confirmation": "CONFIRM"})
        assert r.status_code == 200
        assert r.json()["permission_category"] == "DESTRUCTIVE"
        # Terminal T3 stays absolutely denied even with typed confirmation.
        r = client.post("/api/device-tasks", json={
            "device_id": dev["id"], "action": "term_run",
            "params": {"command": "rm -rf /"}, "confirmed": True,
            "typed_confirmation": "CONFIRM"})
        assert r.status_code == 403
    finally:
        client.put("/api/permissions",
                   json={"policy": {"DESTRUCTIVE": "deny"}})
        db.set_setting("permissions", json.dumps(db.DEFAULT_PERMISSIONS))
        permissions.sync_from_legacy()
        client.delete(f"/api/devices/{dev['id']}")


def test_terminal_tiers_through_queue():
    dev = client.post("/api/devices", json={"name": "Tier Laptop"}).json()
    # T0 read-only auto-runs (READ).
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "term_run",
        "params": {"command": "ls -la"}})
    assert r.status_code == 200
    assert r.json()["permission_category"] == "READ"
    # T2 elevated needs explicit approval.
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "term_run",
        "params": {"command": "sudo pacman -Syu"}})
    assert r.status_code == 403
    r = client.post("/api/device-tasks", json={
        "device_id": dev["id"], "action": "term_run",
        "params": {"command": "sudo pacman -Syu"}, "confirmed": True})
    assert r.status_code == 200
    assert r.json()["permission_category"] == "ELEVATED"
    client.delete(f"/api/devices/{dev['id']}")


def test_resource_modes_caps_and_gating():
    r = client.put("/api/resources/mode", json={"mode": "low"}).json()
    assert r["caps"]["max_concurrent_agents"] == 1
    assert r["caps"]["browser_enabled"] is False
    assert r["caps"]["ocr_enabled"] is False
    # Browser gated in low mode (status still honest).
    r = client.post("/api/agents/browser/action",
                    json={"action": "browser_open",
                          "params": {"url": "https://example.com"}})
    assert r.status_code == 400 and "Low Resource" in r.text
    r = client.get("/api/browser/status")
    assert r.status_code == 200
    # OCR gated in low mode.
    from app import vision
    out = vision.ocr_image(b"notanimage", "png")
    assert out["ocr_text"] is None and "Low Resource" in out["ocr_note"]
    # Balanced restores.
    r = client.put("/api/resources/mode", json={"mode": "balanced"}).json()
    assert r["caps"]["browser_enabled"] is True
    assert resources.caps()["max_concurrent_chats"] == 2
    r = client.put("/api/resources/mode", json={"mode": "advanced"}).json()
    assert r["caps"]["max_concurrent_agents"] == 4
    assert client.put("/api/resources/mode",
                      json={"mode": "turbo"}).status_code == 400
    client.put("/api/resources/mode", json={"mode": "balanced"})


def test_resource_report_real_metrics():
    report = client.get("/api/resources").json()
    proc = report["backend_process"]
    assert proc["rss_mb"] and proc["rss_mb"] > 5  # real measured RSS
    assert proc["pid"] > 0 and proc["uptime_s"] >= 0
    assert report["system"]["cpu_count"] >= 1
    assert report["concurrency"]["agents"]["cap"] == 2
    assert "15 MB" in report["companion"]["note"]
    activity = client.get("/api/activity").json()
    assert activity["resource_mode"] == "balanced"
    assert activity["backend"]["rss_mb"] > 5


def test_concurrency_gate_enforces_cap():
    async def scenario():
        client.put("/api/resources/mode", json={"mode": "low"})  # cap 1
        gate = resources.ConcurrencyGate("max_concurrent_agents")
        assert await gate.acquire(timeout_s=1) is True
        # Second acquire times out while the slot is held.
        assert await gate.acquire(timeout_s=0.2) is False
        gate.release()
        assert await gate.acquire(timeout_s=1) is True
        gate.release()
        assert gate.state()["peak"] == 1
        client.put("/api/resources/mode", json={"mode": "balanced"})

    asyncio.run(scenario())
