"""FINAL acceptance suite — master prompt §19 tests 1-10 (+ voice /
cross-device checks), Unified final phase 2026-12-24.

Honest labels (§17): VM/integration results here are NOT physical-hardware
validation. Real Chrome on the laptop, real mic/speaker, wake-word on a
device, Android PWA install, Windows and KDE Wayland are NOT TESTED (no
such hardware in this VM; laptop access not granted). Live provider/Fish
calls are NOT TESTED (no user keys in the VM dashboard) — those paths use
labelled mocked transports and assert request construction + routing only.
Everything else runs the real code: real Playwright Chromium, real local
HTTP servers, real pytest subprocess, real companion binary, real threads.
"""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-accept-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOW_LOCAL_LAB_TARGETS", "1")  # authorized local-lab tests (0.4.2)
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import (agents, automation, browser_agent, config, cyber, db,  # noqa: E402
                 orchestration, personal, providers, reports, resources,
                 tools, voice, voice_cloud)
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    cyber.ensure_agents()
    db.set_setting("emergency_stop", "0")
    resources.set_mode("balanced")
    yield
    db.set_setting("emergency_stop", "0")
    resources.set_mode("balanced")


def _serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


# --- TEST 1: Chrome open site ------------------------------------------------
# VM: Playwright Chromium opens a real local page, title read back.
# NOT TESTED: real Chrome on the user's laptop (no laptop access).
def test_01_browser_open_site_read_title():
    class Page(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = (b"<html><head><title>ITACHI Acceptance Site</title>"
                    b"</head><body><h1>hello</h1></body></html>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

    srv, base = _serve(Page)

    async def go():
        try:
            opened = await browser_agent.run(
                "browser_open", {"url": base + "/"})
            assert opened["title"] == "ITACHI Acceptance Site", opened
            assert opened["http_status"] == 200 and opened["verified"]
            status = await browser_agent.run("browser_status", {})
            assert status["running"] and status["title"] == opened["title"]
            print(f"\n[T1 VM] Chromium opened {base}/ title="
                  f"{opened['title']!r} status=200")
        finally:
            await browser_agent.run("browser_close", {})

    try:
        asyncio.run(go())
    finally:
        srv.shutdown()


# --- TEST 2: bug find + fix + tests ------------------------------------------
def test_02_coding_agent_fix_bug_tests_green_diff():
    proj = config.ALLOWED_DIR / "acceptance_bugproj"
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "calc.py").write_text(
        "def add(a, b):\n    return a - b  # seeded bug\n")
    (proj / "test_calc.py").write_text(
        "from calc import add\n\n\ndef test_add():\n"
        "    assert add(2, 3) == 5\n")

    async def go():
        red = await agents.run_agent_action(
            "coding", "run_tests", {"path": "acceptance_bugproj"})
        assert red["result"]["ok"] is False, red  # bug reproduced
        fixed = await agents.run_agent_action(
            "coding", "edit_file",
            {"path": "acceptance_bugproj/calc.py",
             "old_text": "return a - b  # seeded bug",
             "new_text": "return a + b"}, confirmed=True)
        result = fixed["result"]
        assert result["ok"] and result["changed"] and result["backup"]
        assert "-    return a - b" in result["diff"]
        assert "+    return a + b" in result["diff"]
        green = await agents.run_agent_action(
            "coding", "run_tests", {"path": "acceptance_bugproj"})
        assert green["result"]["ok"] is True, green
        assert "1 passed" in green["result"]["output"]
        print(f"\n[T2 VM] red->green, diff:\n{result['diff']}")

    asyncio.run(go())


# --- TEST 3: CPU/RAM report vs budgets ---------------------------------------
def test_03_cpu_ram_report_backend_and_companion():
    resources.process_metrics()  # prime CPU delta
    time.sleep(0.2)
    report = resources.report()
    backend = report["backend_process"]
    system = report["system"]
    assert backend["rss_mb"] and 0 < backend["rss_mb"] < 500, backend
    assert system["ram_total_mb"] > 0 and system["cpu_count"] >= 1
    assert "companion" in report and "15 MB" in report["companion"]["note"]

    # Real companion binary, paired to a real uvicorn backend, idle RSS.
    binary = ROOT / "companion-go" / "dist" / "itachi-companion-linux-amd64"
    if not binary.exists():
        pytest.skip("companion binary not present (NOT TESTED)")
    import socket

    import uvicorn
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    device = client.post("/api/devices", json={
        "name": "acceptance-companion", "platform": "linux"}).json()
    home = tempfile.mkdtemp(prefix="accept-home-")
    env = {**os.environ, "HOME": home,
           "XDG_CONFIG_HOME": str(Path(home) / ".config")}
    proc = None
    try:
        pair = subprocess.run(
            [str(binary), "-pair"], input=device["pairing_token"] + "\n",
            capture_output=True, text=True, env=env, timeout=15)
        assert pair.returncode == 0, pair.stderr
        proc = subprocess.Popen(
            [str(binary), "-headless", "-server",
             f"http://127.0.0.1:{port}"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, env=env)
        time.sleep(2.5)
        assert proc.poll() is None, "companion exited early"
        rss_mb = None
        for line in Path(f"/proc/{proc.pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                rss_mb = int(line.split()[1]) / 1024
        assert rss_mb is not None and rss_mb <= 30, rss_mb  # hard budget
        devices = client.get("/api/devices").json()
        mine = [d for d in devices if d["id"] == device["id"]][0]
        assert mine["last_seen_at"], "companion never polled the backend"
        print(f"\n[T3 VM] backend RSS {backend['rss_mb']} MB CPU "
              f"{backend['cpu_percent_since_last_call']}% | companion idle "
              f"RSS {rss_mb:.1f} MB (budget <=15 target / <=30 hard) | "
              f"system RAM avail {system['ram_available_mb']} MB, "
              f"cores {system['cpu_count']}, load {system['load_avg_1m']}")
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        client.delete(f"/api/devices/{device['id']}")
        server.should_exit = True
        thread.join(timeout=5)


# --- TEST 4: reminder ---------------------------------------------------------
def test_04_reminder_due_notification_delivered():
    task = automation.create_task(
        "acceptance: assignment complete karna hai",
        due_at=db.now() - 5)
    ran = asyncio.run(automation.run_due())
    mine = [r for r in ran if r["id"] == task["id"]]
    assert mine and mine[0]["status"] == "done", ran
    notes = personal.list_notifications(status="unread")
    delivered = [n for n in notes["notifications"]
                 if n.get("task_id") == task["id"]]
    assert delivered and "assignment" in delivered[0]["body"], notes
    row = db.row("SELECT status, run_count FROM tasks WHERE id=?",
                 (task["id"],))
    assert row["status"] == "done" and row["run_count"] == 1
    print(f"\n[T4 VM] reminder due->done, notification delivered: "
          f"{delivered[0]['title']!r}")


# --- TEST 5: authorized security assessment -----------------------------------
def test_05_authorized_assessment_scope_enforced_findings():
    hits = {"n": 0}

    class Vuln(BaseHTTPRequestHandler):
        server_version = "AcceptVuln/1.0"
        sys_version = ""

        def log_message(self, *a):
            pass

        def do_GET(self):
            hits["n"] += 1
            body = b"<html><body>acceptance vuln app</body></html>"
            self.send_response(200)
            self.send_header("Set-Cookie", "session=abc; Path=/")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

    srv, base = _serve(Vuln)
    try:
        target = cyber.register_target(
            "acceptance-local-lab", base_url=base,
            authorization="own local acceptance fixture")
        # Scope enforced BEFORE any network call.
        before = hits["n"]
        with pytest.raises(cyber.ScopeError):
            cyber.assert_in_scope(target, "http://example.com/")
        with pytest.raises(cyber.ScopeError):
            cyber.fetch(target, "http://127.0.0.1:9/out-of-scope-port")
        assert hits["n"] == before, "out-of-scope request hit the network"
        result = cyber.run_agent("cyber-web", target["id"], "passive")
        assert result["findings"], result
        titles = [f["title"] for f in result["findings"]]
        assert any("cookie" in t.lower() or "header" in t.lower()
                   or "cors" in t.lower() for t in titles), titles
        assert result["skipped"], "passive mode must record skipped active"
        print(f"\n[T5 VM] scope refused pre-network; "
              f"{len(result['findings'])} findings: {titles}")
    finally:
        srv.shutdown()


# --- TEST 6: verify + approved fix + retest FIXED + PDF -----------------------
def test_06_verify_fix_retest_pdf_report():
    fixture = config.ALLOWED_DIR / "acceptance_cyber_fixture"
    fixture.mkdir(parents=True, exist_ok=True)
    (fixture / "settings.py").write_text("DEBUG = True\n")
    target = cyber.register_target(
        "acceptance-config-fixture", local_path=str(fixture),
        authorization="own local acceptance fixture")
    cyber.run_agent("cyber-config", target["id"], "passive")
    finding = [f for f in cyber.list_findings(target["id"])
               if f["check_id"] == "config-debug"][0]

    verified = cyber.verify_findings(target["id"], [finding["id"]])
    assert "CONFIRMED" in verified["results"][finding["id"]], verified
    assert cyber.get_finding(finding["id"])["status"] == "CONFIRMED"

    plans = cyber.create_remediation_plans(target["id"])
    plan = [p for p in plans if p["finding_id"] == finding["id"]][0]
    assert plan["apply_kind"] == "local_file"
    with pytest.raises(cyber.ApprovalRequired):
        cyber.apply_remediation(plan["id"])  # never before approval
    cyber.decide_remediation(plan["id"], approve=True)
    applied = cyber.apply_remediation(plan["id"])
    assert applied["status"] == "applied", applied
    assert "DEBUG = False" in (fixture / "settings.py").read_text()
    assert (fixture / "settings.py.itachi-bak").exists()

    retest = cyber.retest_findings(target["id"], [finding["id"]])
    assert "FIXED" in retest["results"][finding["id"]], retest
    assert cyber.get_finding(finding["id"])["status"] == "FIXED"

    report = reports.generate_report(target["id"])
    pdf = Path(report["pdf_path"]).read_bytes()
    assert pdf.startswith(b"%PDF") and b"%%EOF" in pdf[-64:]
    assert b"/Type /Page" in pdf and len(pdf) > 1000
    html = Path(report["html_path"]).read_text(encoding="utf-8")
    assert "acceptance-config-fixture" in html
    print(f"\n[T6 VM] CONFIRMED->approved fix->FIXED; PDF "
          f"{report['pdf_path']} ({len(pdf)} bytes, parses)")


# --- TEST 7: fallback provider -------------------------------------------------
# Mocked transport labelled: live keys are not in the VM dashboard, so a
# live-provider run is NOT TESTED. Routing + identical context are real.
def test_07_fallback_provider_same_context(monkeypatch):
    seen = {}

    async def fake_chat_once(provider, key, messages, model_override=""):
        seen[provider["name"]] = json.loads(json.dumps(messages))
        if provider["name"] == "AcceptPrimary":
            raise providers.ProviderError("HTTP 500", 500)
        return "fallback jawab, same context"

    monkeypatch.setattr(providers, "_chat_once", fake_chat_once)
    created = []
    try:
        for name, order, primary in (("AcceptPrimary", 1, True),
                                     ("AcceptFallback", 2, False)):
            r = client.post("/api/providers", json={
                "name": name, "kind": "openai_compatible",
                "base_url": "https://api.example.com/v1",
                "model_id": "m-accept", "api_key": "sk-accept-fake",
                "is_primary": primary, "fallback_order": order})
            assert r.status_code == 200, r.text
            created.append(r.json()["id"])
        r = client.post("/api/chat", json={
            "message": "acceptance fallback check",
            "history": [{"role": "user", "content": "pehle wala context"},
                        {"role": "assistant", "content": "samajh gaya"}]})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["reply"] == "fallback jawab, same context"
        assert body["provider"] == "AcceptFallback"
        assert body["fallbacks_tried"]
        assert seen["AcceptPrimary"] == seen["AcceptFallback"], \
            "fallback must receive byte-identical context"
        print("\n[T7 VM mocked transport] primary 500 -> fallback answered, "
              "context identical; live provider NOT TESTED (no VM keys)")
    finally:
        for pid in created:
            client.delete(f"/api/providers/{pid}")


# --- TEST 8: Hindi/English voice ----------------------------------------------
# Fish construction via labelled mock transport + browser wiring in app.js.
# NOT TESTED: real mic/speaker, wake-word device, live Fish synthesis
# (no Fish key in the VM dashboard — never faked).
def test_08_voice_hindi_english_wiring_and_fish_construction(monkeypatch):
    import httpx
    captured = []

    def handler(request):
        captured.append({
            "url": str(request.url),
            "model": request.headers.get("model"),
            "auth": request.headers.get("authorization", "")[:7],
            "body": json.loads(request.content)})
        return httpx.Response(200, content=b"FAKE-MP3-BYTES",
                              headers={"Content-Type": "audio/mpeg"})

    monkeypatch.setattr(voice_cloud, "TRANSPORT",
                        httpx.MockTransport(handler))
    created = []
    try:
        for lang, text, expect in (
                ("hinglish", "Namaste, main ITACHI hoon", "hi"),
                ("en", "Hello, I am ITACHI", "en")):
            r = client.post("/api/voice/profiles", json={
                "name": f"accept-fish-{lang}", "provider": "fish_audio",
                "voice_name": "accept-ref-id", "language": lang,
                "api_key": "fish-accept-fake-key",
                "extra": {"model_id": "s3-pro-free"}})
            assert r.status_code == 200, r.text
            created.append(r.json()["id"])
            profile = db.row("SELECT * FROM voice_profiles WHERE id=?",
                             (r.json()["id"],))
            t0 = time.perf_counter()
            audio, media, engine = asyncio.run(
                voice.synthesize_profile(profile, text))
            latency_ms = (time.perf_counter() - t0) * 1000
            assert audio == b"FAKE-MP3-BYTES" and engine == "fish_audio"
            assert media == "audio/mpeg"
            call = captured[-1]
            assert call["url"].endswith("/v1/tts")
            assert call["model"] == "s3-pro-free"
            assert call["auth"] == "Bearer "
            assert call["body"]["language"] == expect
            assert call["body"]["reference_id"] == "accept-ref-id"
            print(f"\n[T8 VM mocked transport] Fish {lang}->"
                  f"{expect} construction ok, mock latency "
                  f"{latency_ms:.1f} ms (NOT live synthesis latency)")
        # Missing key is honest, never silent fallback / fake audio.
        r = client.post("/api/voice/profiles", json={
            "name": "accept-fish-nokey", "provider": "fish_audio",
            "language": "hi"})
        created.append(r.json()["id"])
        profile = db.row("SELECT * FROM voice_profiles WHERE id=?",
                         (r.json()["id"],))
        with pytest.raises(voice_cloud.VoiceError) as exc:
            asyncio.run(voice.synthesize_profile(profile, "test"))
        assert exc.value.code == "missing_key"
    finally:
        for vid in created:
            client.delete(f"/api/voice/profiles/{vid}")

    # Browser voice wiring (code review asserted): STT, TTS, barge-in
    # interrupt, wake-word phrase, mic analyser (level/VAD-adjacent).
    js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    for needle in ("SpeechRecognition", "speechSynthesis",
                   "stopSpeaking();  // barge-in", "(?:hey )?(?:itachi|venom)",
                   "getUserMedia", "AnalyserNode", "hi-IN"):
        assert needle in js, f"voice wiring missing: {needle}"
    print("[T8 code] browser STT/TTS/barge-in/wake-phrase/mic-analyser "
          "wiring present; real mic/speaker/wake-word device NOT TESTED")


# --- TEST 9: multi-agent live progress -----------------------------------------
def test_09_multi_agent_live_progress_observable():
    run = orchestration.create_run("acceptance multi-agent", [
        {"name": "recon-echo", "agent_id": "main", "handler": "echo",
         "params": {"message": "step-one", "context_key": "one"}},
        {"name": "slow-work", "agent_id": "system", "handler": "sleep",
         "params": {"seconds": 1.5}, "depends_on": [0]},
        {"name": "report-echo", "agent_id": "main", "handler": "echo",
         "params": {"message": "step-three"}, "depends_on": [1]},
    ], kind="custom")
    observed_mid_run = False
    deadline = time.time() + 10
    while time.time() < deadline:
        current = orchestration.get_run(run["id"])
        activity = orchestration.activity()
        if current["status"] == "running":
            steps = {s["name"]: s for s in current["steps"]}
            if steps["recon-echo"]["status"] == "done" and \
                    steps["slow-work"]["status"] == "running":
                assert 0 < current["progress"] < 1
                assert steps["recon-echo"]["log"], "step log not observable"
                assert any(r["id"] == run["id"]
                           for r in activity["runs"])
                observed_mid_run = True
                break
        time.sleep(0.05)
    assert observed_mid_run, "live progress never observable mid-run"
    final = orchestration.wait_run(run["id"], timeout=15)
    assert final["status"] == "done" and final["progress"] == 1, final
    assert final["context"].get("one") == "step-one"
    print(f"\n[T9 VM] mid-run progress+logs observable; final done "
          f"progress=1, agents={[s['agent_id'] for s in final['steps']]}")


# --- TEST 10: cancel background task, verify stopped ---------------------------
def test_10_cancel_background_task_verified_stopped():
    run = orchestration.create_run("acceptance cancel", [
        {"name": "long-sleep", "agent_id": "system", "handler": "sleep",
         "params": {"seconds": 6}},
        {"name": "must-not-run", "agent_id": "main", "handler": "echo",
         "params": {"message": "side-effect", "context_key": "ran"},
         "depends_on": [0]},
    ], kind="custom")
    time.sleep(0.4)
    assert orchestration.get_run(run["id"])["status"] == "running"
    orchestration.cancel_run(run["id"])
    final = orchestration.wait_run(run["id"], timeout=10)
    assert final["status"] == "cancelled", final
    steps = {s["name"]: s for s in final["steps"]}
    assert steps["must-not-run"]["status"] == "cancelled"
    assert "ran" not in final["context"], "cancelled run had side effects"
    time.sleep(0.5)  # nothing revives after cancellation
    again = orchestration.get_run(run["id"])
    assert again["status"] == "cancelled" and "ran" not in again["context"]

    # Scheduled background task cancel: due time passes, nothing fires.
    task = automation.create_task("acceptance cancelled reminder",
                                  due_at=db.now() - 1)
    db.execute("UPDATE tasks SET status='cancelled' WHERE id=?",
               (task["id"],))
    ran = asyncio.run(automation.run_due())
    assert not [r for r in ran if r["id"] == task["id"]]
    notes = personal.list_notifications(limit=50)["notifications"]
    assert not [n for n in notes if n.get("task_id") == task["id"]]
    print("\n[T10 VM] orchestration cancelled mid-sleep, dependent step "
          "cancelled, zero side effects; cancelled reminder never fired")


# --- Cross-device / PWA (final-phase check 3) ----------------------------------
# NOT TESTED: physical Android install/mic. Metadata + APIs verified here.
def test_11_cross_device_pwa_pairing_cloud_vs_local():
    manifest = json.loads((ROOT / "static" / "manifest.json")
                          .read_text(encoding="utf-8"))
    assert manifest["name"].startswith("ITACHI") and manifest["short_name"]
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/" and manifest["icons"]
    assert manifest["theme_color"] and manifest["background_color"]
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    assert 'rel="manifest"' in index
    sw = (ROOT / "static" / "sw.js").read_text(encoding="utf-8")
    assert 'startsWith("/api/")' in sw, "API must stay network-only in SW"
    js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    assert "serviceWorker" in js and "Laptop disconnected" in js
    assert "Local-only" in js  # cloud vs local distinction is surfaced

    device = client.post("/api/devices", json={
        "name": "acceptance-phone-check", "platform": "android-pwa"}).json()
    try:
        assert device["pairing_token"]
        listed = client.get("/api/devices").json()
        mine = [d for d in listed if d["id"] == device["id"]][0]
        assert "token_hash" not in mine and "pairing_token" not in mine
        bad = client.get("/api/companion/poll",
                         headers={"Authorization": "Bearer wrong-token"})
        assert bad.status_code == 401
        status = client.get("/api/status").json()
        assert "devices" in status and "supabase" in status
        assert status["supabase"]["mode"].startswith("local") or \
            status["supabase"]["mode"]
        print("\n[XD VM] PWA manifest/SW/install metadata ok; pairing "
              "token shown once, hash never listed, bad token 401; "
              "cloud-vs-local + laptop state surfaced in UI/API; "
              "physical Android NOT TESTED")
    finally:
        client.delete(f"/api/devices/{device['id']}")
