"""Unified Step 3a: model gateway/profiles tests.

Provider HTTP is mocked at providers._chat_once (labelled mocked);
routing/profile/usage logic under test is the real code.
Run: .venv/bin/python -m pytest tests/test_step3a_gateway.py -q
"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test3a-gw-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, gateway, providers  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")
SECRET = "sk-step3a-secret-key-1234567890"


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    yield
    # Restore shared state for other test files.
    client.post("/api/gateway/mode", json={"mode": "personal"})
    db.execute("UPDATE agent_model_assignments SET profile_id=NULL, "
               "provider_id=NULL")
    db.execute("UPDATE agents SET provider_id=NULL, model_id=''")
    gateway._cooldowns.clear()
    gateway._fail_streak.clear()


@pytest.fixture(autouse=True)
def clean_gateway_state():
    gateway._cooldowns.clear()
    gateway._fail_streak.clear()
    yield


def make_provider(name, **kw):
    body = {"name": name, "kind": "openai_compatible",
            "base_url": "https://api.example.com/v1", "model_id": "m-" + name,
            "api_key": SECRET, **kw}
    r = client.post("/api/providers", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def make_profile(name="P", **kw):
    r = client.post("/api/gateway/profiles", json={"name": name, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def add_member(pid, provider_id, role="member", **kw):
    r = client.post(f"/api/gateway/profiles/{pid}/members",
                    json={"provider_id": provider_id, "role": role, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def assign_main(profile_id):
    r = client.put("/api/gateway/agents/main/model",
                   json={"profile_id": profile_id})
    assert r.status_code == 200, r.text


def test_builtin_profiles_and_mode_selector():
    gw = client.get("/api/gateway/profiles").json()
    kinds = {p["kind"] for p in gw["profiles"]}
    assert {"personal", "cyber", "hybrid"} <= kinds
    r = client.post("/api/gateway/mode", json={"mode": "cyber"})
    assert r.json()["profile"]["kind"] == "cyber"
    assert client.get("/api/status").json()["active_mode"] == "cyber"
    client.post("/api/gateway/mode", json={"mode": "personal"})
    # Builtin profiles cannot be deleted.
    personal = [p for p in gw["profiles"] if p["kind"] == "personal"][0]
    assert client.delete(
        f"/api/gateway/profiles/{personal['id']}").status_code == 400


def test_credential_referenced_by_multiple_profiles_not_copied():
    prov = make_provider("RefProv")
    key_id = prov["keys"][0]["id"]
    p1, p2 = make_profile("RefP1"), make_profile("RefP2")
    add_member(p1["id"], prov["id"], role="primary", key_id=key_id)
    view = add_member(p2["id"], prov["id"], role="primary", key_id=key_id)
    assert view["members"][0]["key_id"] == key_id
    # Secret never duplicated: still exactly one provider_keys row, and the
    # secret value appears nowhere in profile payloads.
    assert db.row("SELECT COUNT(*) c FROM provider_keys WHERE provider_id=?",
                  (prov["id"],))["c"] == 1
    assert SECRET not in str(client.get("/api/gateway/profiles").json())
    # A key_id from another provider is refused.
    other = make_provider("RefOther")
    r = client.post(f"/api/gateway/profiles/{p1['id']}/members",
                    json={"provider_id": other["id"], "key_id": key_id})
    assert r.status_code == 400


def test_disabled_provider_never_routed(monkeypatch):
    calls = []

    async def fake(provider, key, messages, model_override=""):
        calls.append(provider["name"])
        return "hello from " + provider["name"]

    monkeypatch.setattr(providers, "_chat_once", fake)
    disabled = make_provider("DisabledPrimary", enabled=False)
    enabled = make_provider("EnabledFallback")
    prof = make_profile("DisabledTest")
    add_member(prof["id"], disabled["id"], role="primary")
    add_member(prof["id"], enabled["id"], role="fallback")
    assign_main(prof["id"])
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 200, r.text
    assert r.json()["provider"] == "EnabledFallback"
    assert "DisabledPrimary" not in calls  # never even attempted
    assert any("disabled" in s["reason"] for s in r.json()["skipped"])
    # All members disabled -> honest 503, still no call.
    client.put(f"/api/providers/{enabled['id']}", json={
        "name": "EnabledFallback", "kind": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "model_id": "m-EnabledFallback", "enabled": False})
    calls.clear()
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 503 and calls == []


def test_manual_selection_only_primary_and_fallbacks(monkeypatch):
    calls = []

    async def fake(provider, key, messages, model_override=""):
        calls.append(provider["name"])
        raise providers.ProviderError("HTTP 500", 500)

    monkeypatch.setattr(providers, "_chat_once", fake)
    primary = make_provider("ManualPrimary")
    member = make_provider("ManualMember")
    prof = make_profile("ManualTest", selection_mode="manual")
    add_member(prof["id"], primary["id"], role="primary")
    add_member(prof["id"], member["id"], role="member")
    assign_main(prof["id"])
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 502
    assert calls == ["ManualPrimary"]  # member never auto-tried in manual


def test_fallback_preserves_task_context(monkeypatch):
    seen = {}

    async def fake(provider, key, messages, model_override=""):
        seen[provider["name"]] = [dict(m) for m in messages]
        if provider["name"] == "CtxPrimary":
            raise providers.ProviderError("HTTP 500", 500)
        return "fallback reply"

    monkeypatch.setattr(providers, "_chat_once", fake)
    primary = make_provider("CtxPrimary")
    fallback = make_provider("CtxFallback")
    prof = make_profile("CtxTest")
    add_member(prof["id"], primary["id"], role="primary")
    add_member(prof["id"], fallback["id"], role="fallback")
    assign_main(prof["id"])
    history = [{"role": "user", "content": "mera naam test hai"},
               {"role": "assistant", "content": "noted"}]
    r = client.post("/api/chat", json={"message": "ab batao",
                                       "history": history})
    assert r.status_code == 200, r.text
    assert seen["CtxPrimary"] == seen["CtxFallback"]  # identical context
    contents = [m["content"] for m in seen["CtxFallback"]]
    assert "mera naam test hai" in contents and "ab batao" in contents
    assert r.json()["attempts"] and r.json()["fallbacks_tried"]


def test_scope_routing_toggles(monkeypatch):
    async def fake(provider, key, messages, model_override=""):
        return "ok " + provider["name"]

    monkeypatch.setattr(providers, "_chat_once", fake)
    personal_prov = make_provider("ScopePersonal", scope="personal")
    cyber = [p for p in client.get("/api/gateway/profiles").json()["profiles"]
             if p["kind"] == "cyber"][0]
    add_member(cyber["id"], personal_prov["id"], role="primary")
    assign_main(cyber["id"])
    # Toggle off (default): personal-scope provider excluded from cyber.
    r = client.get("/api/gateway/resolve", params={"agent_id": "main"})
    assert not any(c["provider"] == "ScopePersonal"
                   for c in r.json()["candidates"])
    assert any("scope" in s["reason"] for s in r.json()["skipped"])
    # Toggle on: included.
    client.put(f"/api/gateway/profiles/{cyber['id']}",
               json={"routing": {"use_personal_in_cyber": True}})
    r = client.get("/api/gateway/resolve", params={"agent_id": "main"})
    assert any(c["provider"] == "ScopePersonal"
               for c in r.json()["candidates"])
    client.put(f"/api/gateway/profiles/{cyber['id']}",
               json={"routing": {"use_personal_in_cyber": False}})
    client.delete(f"/api/gateway/profiles/{cyber['id']}/members/"
                  f"{personal_prov['id']}")


def test_rate_limit_cooldown_and_backoff(monkeypatch):
    calls, sleeps = [], []

    async def fake(provider, key, messages, model_override=""):
        calls.append(provider["name"])
        if provider["name"] == "RateLimited":
            raise providers.ProviderError("HTTP 429", 429, retry_after=3)
        return "ok"

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(providers, "_chat_once", fake)
    monkeypatch.setattr(gateway, "SLEEP", fake_sleep)
    limited = make_provider("RateLimited")
    backup = make_provider("RateBackup")
    prof = make_profile("RateTest")
    add_member(prof["id"], limited["id"], role="primary")
    add_member(prof["id"], backup["id"], role="fallback")
    assign_main(prof["id"])
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 200 and r.json()["provider"] == "RateBackup"
    assert gateway.cooldown_remaining(limited["id"]) > 0  # Retry-After kept
    assert any(a.get("code") == "rate_limited" for a in r.json()["attempts"])
    # Next chat: auto routing puts the cooled-down provider last.
    calls.clear()
    r = client.post("/api/chat", json={"message": "hi again"})
    assert r.json()["provider"] == "RateBackup"
    assert calls[0] == "RateBackup"


def test_all_rate_limited_waits_with_backoff(monkeypatch):
    attempts = {"n": 0}
    sleeps = []

    async def fake(provider, key, messages, model_override=""):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise providers.ProviderError("HTTP 429", 429, retry_after=2)
        return "recovered"

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(providers, "_chat_once", fake)
    monkeypatch.setattr(gateway, "SLEEP", fake_sleep)
    solo = make_provider("SoloLimited")
    prof = make_profile("SoloTest")
    add_member(prof["id"], solo["id"], role="primary")
    assign_main(prof["id"])
    r1 = client.post("/api/chat", json={"message": "hi"})
    assert r1.status_code == 502  # first: 429, no fallback exists
    r2 = client.post("/api/chat", json={"message": "hi"})
    assert r2.status_code == 200 and r2.json()["reply"] == "recovered"
    assert sleeps and sleeps[0] == pytest.approx(2, abs=0.1)


def test_usage_tokens_latency_and_cost_honesty(monkeypatch):
    async def fake(provider, key, messages, model_override=""):
        return "priced reply", {"prompt_tokens": 1000,
                                "completion_tokens": 500,
                                "total_tokens": 1500}

    monkeypatch.setattr(providers, "_chat_once", fake)
    prov = make_provider("PricedProv")
    prof = make_profile("PriceTest")
    add_member(prof["id"], prov["id"], role="primary")
    assign_main(prof["id"])
    r = client.post("/api/chat", json={"message": "hi"})
    usage = r.json()["usage"]
    assert usage["total_tokens"] == 1500
    assert usage["tokens_source"] == "provider"
    assert usage["cost_usd"] is None  # no pricing -> honest null
    assert usage["pricing_known"] is False
    # Configure pricing: 1000 in @ $2/1M + 500 out @ $4/1M = $0.004
    client.put("/api/gateway/pricing", json={
        "provider_id": prov["id"], "model_id": "m-PricedProv",
        "input_per_1m": 2.0, "output_per_1m": 4.0})
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.json()["usage"]["cost_usd"] == pytest.approx(0.004)
    stats = client.get("/api/gateway/usage").json()
    row = [u for u in stats["per_provider"]
           if u["provider_name"] == "PricedProv"][0]
    assert row["requests"] >= 2 and row["total_tokens"] >= 3000
    assert row["avg_latency_ms"] is not None
    assert row["cost_unknown_requests"] >= 1  # the unpriced first call


def test_estimated_tokens_labelled(monkeypatch):
    async def fake(provider, key, messages, model_override=""):
        return "no usage reported by this provider"

    monkeypatch.setattr(providers, "_chat_once", fake)
    prov = make_provider("EstimateProv")
    prof = make_profile("EstimateTest")
    add_member(prof["id"], prov["id"], role="primary")
    assign_main(prof["id"])
    r = client.post("/api/chat", json={"message": "hello there"})
    assert r.json()["usage"]["tokens_source"] == "estimated"
    assert r.json()["usage"]["total_tokens"] > 0


def test_per_agent_assignment_and_cyber_placeholders():
    # Step 3b superseded placeholders: the 13 cyber agents are real.
    registry = client.get("/api/gateway/agents").json()["agents"]
    cyber = [a for a in registry if a.get("kind") == "cyber"]
    assert len(cyber) == 13
    assert all(a["status"] in ("active", "disabled") for a in cyber)
    cyber = [p for p in client.get("/api/gateway/profiles").json()["profiles"]
             if p["kind"] == "cyber"][0]
    prov = make_provider("CyberAssignProv", scope="cyber")
    r = client.put("/api/gateway/agents/cyber-recon/model",
                   json={"profile_id": cyber["id"],
                         "provider_id": prov["id"], "model_id": "sec-model"})
    assert r.status_code == 200, r.text
    resolved = client.get("/api/gateway/resolve",
                          params={"agent_id": "cyber-recon"}).json()
    assert resolved["candidates"][0]["provider"] == "CyberAssignProv"
    assert resolved["candidates"][0]["model"] == "sec-model"
    # Unknown agent refused.
    assert client.put("/api/gateway/agents/nope/model",
                      json={}).status_code == 400


def test_health_check_skips_disabled(monkeypatch):
    checked = []

    async def fake_fetch(provider):
        checked.append(provider["name"])
        return ["m1"]

    monkeypatch.setattr(providers, "fetch_models", fake_fetch)
    on = make_provider("HealthOn")
    off = make_provider("HealthOff", enabled=False)
    r = client.post("/api/gateway/health-check")
    assert r.status_code == 200
    results = {x["provider"]: x for x in r.json()["results"]}
    assert results["HealthOn"]["status"] == "ok"
    assert results["HealthOff"]["status"] == "disabled"
    assert "HealthOff" not in checked


def test_data_sharing_strips_context(monkeypatch):
    seen = {}

    async def fake(provider, key, messages, model_override=""):
        seen[provider["name"]] = [m["content"] for m in messages]
        return "ok"

    monkeypatch.setattr(providers, "_chat_once", fake)
    client.put("/api/personal/custom-instructions",
               json={"text": "SECRET-CUSTOM-INSTRUCTION", "enabled": True})
    try:
        sharing = make_provider("SharingProv", data_sharing=True)
        private = make_provider("PrivateProv", data_sharing=False)
        prof = make_profile("ShareTest")
        add_member(prof["id"], sharing["id"], role="primary")
        assign_main(prof["id"])
        client.post("/api/chat", json={"message": "hi"})
        assert any("SECRET-CUSTOM-INSTRUCTION" in c
                   for c in seen["SharingProv"])
        prof2 = make_profile("NoShareTest")
        add_member(prof2["id"], private["id"], role="primary")
        assign_main(prof2["id"])
        r = client.post("/api/chat", json={"message": "hi"})
        assert not any("SECRET-CUSTOM-INSTRUCTION" in c
                       for c in seen["PrivateProv"])
        assert r.json()["context_shared"] is False
    finally:
        client.put("/api/personal/custom-instructions",
                   json={"text": "", "enabled": False})
