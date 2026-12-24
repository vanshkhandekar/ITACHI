"""Unified Step 3a: personal AI controls tests (memory, reminders,
notifications, custom instructions, conversation search, integrations)."""
import os
import sys
import tempfile
import time
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test3a-personal-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, providers  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    yield
    client.put("/api/memory/retention",
               json={"auto_expire_days": 0, "extraction_mode": "approved"})
    client.put("/api/personal/custom-instructions",
               json={"text": "", "enabled": False})
    db.execute("UPDATE agent_model_assignments SET profile_id=NULL, "
               "provider_id=NULL")
    db.execute("UPDATE agents SET provider_id=NULL, model_id=''")


def test_memory_inspect_edit_delete():
    m = client.post("/api/memory", json={
        "title": "Inspect me", "content": "v1", "kind": "fact",
        "tags": "t", "pinned": True}).json()
    got = client.get(f"/api/memory/{m['id']}").json()
    assert got["content"] == "v1" and got["pinned"] == 1
    assert client.get("/api/memory/does-not-exist").status_code == 404
    edited = client.put(f"/api/memory/{m['id']}", json={
        "title": "Inspect me", "content": "v2", "kind": "fact",
        "tags": "t", "pinned": False}).json()
    assert edited["content"] == "v2" and edited["pinned"] == 0
    client.delete(f"/api/memory/{m['id']}")
    assert client.get(f"/api/memory/{m['id']}").status_code == 404
    # Export route not shadowed by /api/memory/{mid}.
    assert client.get("/api/memory/export").status_code == 200


def test_retention_expiry_pinned_survives():
    now = time.time()
    expired = client.post("/api/memory", json={
        "title": "Expired entry", "content": "old",
        "expires_at": now - 10}).json()
    pinned = client.post("/api/memory", json={
        "title": "Pinned expired", "content": "keep",
        "expires_at": now - 10, "pinned": True}).json()
    aged = client.post("/api/memory", json={
        "title": "Aged entry", "content": "old2"}).json()
    db.execute("UPDATE memory SET updated_at=? WHERE id=?",
               (now - 40 * 86400, aged["id"]))
    client.put("/api/memory/retention",
               json={"auto_expire_days": 30, "extraction_mode": "approved"})
    r = client.post("/api/memory/retention/run").json()
    assert r["removed"] >= 2
    assert client.get(f"/api/memory/{expired['id']}").status_code == 404
    assert client.get(f"/api/memory/{aged['id']}").status_code == 404
    assert client.get(f"/api/memory/{pinned['id']}").status_code == 200
    client.put("/api/memory/retention", json={"auto_expire_days": 0})
    client.delete(f"/api/memory/{pinned['id']}")


def test_extraction_modes_off_explicit_approved():
    # OFF: nothing saved, nothing queued.
    client.put("/api/memory/retention", json={"extraction_mode": "off"})
    r = client.post("/api/memory/extract",
                    json={"text": "remember: my city is Pune"}).json()
    assert r["saved"] == [] and r["pending"] == []
    # EXPLICIT: only explicit remember-phrases saved directly.
    client.put("/api/memory/retention", json={"extraction_mode": "explicit"})
    r = client.post("/api/memory/extract",
                    json={"text": "my city is Pune"}).json()
    assert r["saved"] == []  # non-explicit fact NOT saved indiscriminately
    r = client.post("/api/memory/extract",
                    json={"text": "remember: my city is Pune"}).json()
    assert len(r["saved"]) == 1
    assert r["saved"][0]["source"].startswith("explicit")
    # APPROVED: candidate queued, saved only after approval.
    client.put("/api/memory/retention", json={"extraction_mode": "approved"})
    r = client.post("/api/memory/extract",
                    json={"text": "I prefer short answers"}).json()
    assert r["saved"] == [] and len(r["pending"]) == 1
    cid = r["pending"][0]["id"]
    assert any(c["id"] == cid for c in
               client.get("/api/memory/candidates").json())
    approved = client.post(f"/api/memory/candidates/{cid}/approve").json()
    assert approved["saved_memory"]["source"].startswith("approved")
    # Reject path.
    r = client.post("/api/memory/extract",
                    json={"text": "I like long answers"}).json()
    cid2 = r["pending"][0]["id"]
    client.post(f"/api/memory/candidates/{cid2}/reject")
    assert not any(c["id"] == cid2 for c in
                   client.get("/api/memory/candidates").json())
    assert client.post(
        f"/api/memory/candidates/{cid2}/approve").status_code == 400


def test_reminder_delivery_notification_and_task_controls():
    task = client.post("/api/tasks", json={
        "title": "Assignment complete karna hai", "action": "reminder",
        "due_at": time.time() - 5, "list_name": "Study",
        "priority": "high"}).json()
    assert task["list_name"] == "Study" and task["priority"] == "high"
    ran = client.post("/api/tasks/run-due").json()["ran"]
    assert any(t["id"] == task["id"] and t["status"] == "done" for t in ran)
    notifs = client.get("/api/notifications").json()
    mine = [n for n in notifs["notifications"]
            if n["task_id"] == task["id"]]
    assert mine and mine[0]["status"] == "unread"
    assert "Assignment" in mine[0]["body"]
    client.post(f"/api/notifications/{mine[0]['id']}/read")
    after = client.get("/api/notifications").json()
    assert [n for n in after["notifications"]
            if n["id"] == mine[0]["id"]][0]["status"] == "read"
    lists = client.get("/api/task-lists").json()["lists"]
    assert any(l["list_name"] == "Study" for l in lists)
    # Snooze / complete / cancel lifecycle.
    t2 = client.post("/api/tasks", json={
        "title": "Snooze me", "due_at": time.time() + 60}).json()
    snoozed = client.post(f"/api/tasks/{t2['id']}/snooze",
                          json={"minutes": 120}).json()
    assert snoozed["due_at"] > time.time() + 3600
    assert client.post(f"/api/tasks/{t2['id']}/complete").json(
    )["status"] == "done"
    assert client.post(f"/api/tasks/{t2['id']}/cancel").status_code == 409
    t3 = client.post("/api/tasks", json={"title": "Cancel me"}).json()
    assert client.post(f"/api/tasks/{t3['id']}/cancel").json(
    )["status"] == "cancelled"
    # Cancelled task never runs / never notifies.
    db.execute("UPDATE tasks SET due_at=? WHERE id=?",
               (time.time() - 5, t3["id"]))
    ran = client.post("/api/tasks/run-due").json()["ran"]
    assert not any(t["id"] == t3["id"] for t in ran)


def test_custom_instructions_injected_and_toggleable(monkeypatch):
    seen = {}

    async def fake(provider, key, messages, model_override=""):
        seen["messages"] = [m["content"] for m in messages]
        return "ok"

    monkeypatch.setattr(providers, "_chat_once", fake)
    prov = client.post("/api/providers", json={
        "name": "InstrProv", "kind": "openai_compatible",
        "base_url": "https://api.example.com/v1", "model_id": "m1",
        "api_key": "sk-instr-key"}).json()
    prof = client.post("/api/gateway/profiles",
                       json={"name": "InstrProfile"}).json()
    client.post(f"/api/gateway/profiles/{prof['id']}/members",
                json={"provider_id": prov["id"], "role": "primary"})
    client.put("/api/gateway/agents/main/model",
               json={"profile_id": prof["id"]})
    client.put("/api/personal/custom-instructions",
               json={"text": "Hamesha Hinglish me jawab do",
                     "enabled": True})
    client.post("/api/chat", json={"message": "hi"})
    assert any("Hamesha Hinglish" in c for c in seen["messages"])
    client.put("/api/personal/custom-instructions",
               json={"text": "Hamesha Hinglish me jawab do",
                     "enabled": False})
    client.post("/api/chat", json={"message": "hi"})
    assert not any("Hamesha Hinglish" in c for c in seen["messages"])


def test_conversation_search():
    db.execute("INSERT INTO conversations(id,role,content,agent_id,"
               "provider_name,created_at) VALUES(?,?,?,?,?,?)",
               (db.new_id(), "user", "unique-zebra-topic discussion",
                "main", "TestProv", time.time()))
    r = client.get("/api/conversations/search",
                   params={"q": "unique-zebra-topic"}).json()
    assert r["results"] and "zebra" in r["results"][0]["content"]
    r2 = client.get("/api/conversations",
                    params={"q": "unique-zebra-topic"}).json()
    assert r2 and r2[0]["provider_name"] == "TestProv"
    assert client.get("/api/conversations/search",
                      params={"q": "no-such-thing-xyz"}).json(
                      )["results"] == []


def test_calendar_email_honest_disconnected():
    for name in ("calendar", "email"):
        r = client.get(f"/api/integrations/{name}").json()
        assert r["configured"] is False
        assert r["status"] == "disconnected"
        assert "does not read" in r["detail"]
