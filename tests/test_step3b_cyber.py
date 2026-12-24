"""Step 3b: cyber engine + reports + orchestration + skills.

Real local HTTP servers (vulnerable + clean), real fixture repo,
real orchestration threads. External-tool install is only tested at
the approval gate — never executed.
"""
import json
import os
import ssl
import sys
import tempfile
import threading
import time
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test3b-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOW_LOCAL_LAB_TARGETS", "1")  # authorized local-lab tests (0.4.2)
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import cyber, db, orchestration, reports, resources, skills  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, base_url="http://127.0.0.1")
HITS = {"vuln": 0, "clean": 0}


class VulnHandler(BaseHTTPRequestHandler):
    server_version = "VulnServer/1.2.3"
    sys_version = ""

    def log_message(self, *a):
        pass

    def do_GET(self):
        HITS["vuln"] += 1
        if self.path == "/":
            body = b"<html><body>vuln app</body></html>"
            self.send_response(200)
            self.send_header("Set-Cookie", "session=abc123; Path=/")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/.env":
            body = b"DB_PASSWORD=supersecretvalue\nAPI_KEY=xyz\n"
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/uploads/":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<title>Index of /uploads</title>files")
        elif self.path == "/openapi.json":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"openapi":"3.0.0","paths":{}}')
        else:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(
                b'Traceback (most recent call last):\n'
                b'  File "/srv/app.py", line 42, in handler\n'
                b'ValueError: boom')

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Allow", "GET, POST, TRACE")
        self.end_headers()


class CleanHandler(BaseHTTPRequestHandler):
    server_version = "CleanServer"
    sys_version = ""

    def log_message(self, *a):
        pass

    def do_GET(self):
        HITS["clean"] += 1
        if self.path == "/":
            self.send_response(200)
            for k, v in [
                    ("Content-Security-Policy", "default-src 'self'; "
                     "frame-ancestors 'none'"),
                    ("X-Content-Type-Options", "nosniff"),
                    ("X-Frame-Options", "DENY"),
                    ("Referrer-Policy", "no-referrer"),
                    ("Permissions-Policy", "camera=()"),
                    ("Set-Cookie", "session=abc; Path=/; HttpOnly; "
                     "Secure; SameSite=Lax")]:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b"<html><body>clean app</body></html>")
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not found")


def serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


@pytest.fixture(scope="module", autouse=True)
def setup_all():
    db.init_db()
    cyber.ensure_agents()
    skills.ensure_builtins()
    db.set_setting("emergency_stop", "0")
    yield
    resources.set_mode("balanced")
    db.set_setting("emergency_stop", "0")


@pytest.fixture(scope="module")
def vuln_url():
    srv, url = serve(VulnHandler)
    yield url
    srv.shutdown()


@pytest.fixture(scope="module")
def clean_url():
    srv, url = serve(CleanHandler)
    yield url
    srv.shutdown()


@pytest.fixture(scope="module")
def fixture_repo():
    root = Path(_tmp) / "fixture-repo"
    root.mkdir(exist_ok=True)
    (root / "app.py").write_text(
        "DEBUG = True\n"
        "AWS_KEY = 'AKIAIOSFODNN7EXAMPLE'\n"
        "api_key = 'kX9$mQ2!vR7#zL4&pW8@nB3'\n"
        "import requests\n"
        "requests.get('https://x.example', verify=False)\n")
    (root / "requirements.txt").write_text(
        "requests>=2.0\nflask==2.0.1\n")
    (root / "package.json").write_text(json.dumps(
        {"dependencies": {"lodash": "^4.17.20"}}))
    (root / "main.tf").write_text(
        'resource "aws_s3_bucket" "b" { acl = "public-read" }\n'
        'ingress { cidr_blocks = ["0.0.0.0/0"] }\n')
    (root / "AndroidManifest.xml").write_text(
        '<manifest><application android:debuggable="true" '
        'android:allowBackup="true"/></manifest>')
    (root / ".env").write_text("SECRET=fixture\n")
    return root


def test_registry_13_agents_model_assignable():
    agents = cyber.list_agents()
    assert len(agents) == 13
    for a in agents:
        assert a["responsibilities"] and a["tools"]["native"]
        assert a["limits"]["max_requests"] and a["output_format"]
    registry = client.get("/api/gateway/agents").json()["agents"]
    assert len([a for a in registry if a.get("kind") == "cyber"]) == 13


def test_scope_enforcement_before_network(vuln_url):
    with pytest.raises(ValueError, match="authorization"):
        cyber.register_target("evil", base_url="https://example.com")
    target = cyber.register_target("scope-test", base_url=vuln_url)
    before = HITS["vuln"]
    with pytest.raises(cyber.ScopeError):
        cyber.fetch(target, "http://127.0.0.1:9/admin")
    with pytest.raises(cyber.ScopeError):
        cyber.fetch(target, "https://example.com/")
    assert HITS["vuln"] == before  # refused before any network call
    r = client.post("/api/cyber/targets", json={
        "name": "no-auth", "base_url": "https://example.com"})
    assert r.status_code == 400


def test_vulnerable_server_findings_confirmed(vuln_url):
    target = cyber.register_target("vuln-lab", base_url=vuln_url,
                                   allow_active=True)
    result = cyber.run_agent("cyber-web", target["id"], mode="active")
    checks = {f["check_id"]: f for f in result["findings"]}
    for cid in ("missing-csp", "cookie-no-httponly",
                "cookie-no-samesite", "cors-wildcard-credentials",
                "error-disclosure", "exposed-env-file",
                "directory-listing", "version-disclosure"):
        assert cid in checks, f"{cid} missing from {sorted(checks)}"
        assert checks[cid]["status"] == "CONFIRMED", cid
        assert checks[cid]["cvss"] and checks[cid]["cwe"]
    env = checks["exposed-env-file"]
    assert env["severity"] == "CRITICAL"
    assert "supersecretvalue" not in json.dumps(env["evidence"])
    assert "DB_PASSWORD" in env["evidence"]["variable_names"]
    # passive mode does not run active probes
    result2 = cyber.run_agent("cyber-web", target["id"], mode="passive")
    assert any("passive" in s for s in result2["skipped"])


def test_active_refused_without_approval(vuln_url):
    target = cyber.register_target("vuln-passive-only",
                                   base_url=vuln_url,
                                   allow_active=False)
    result = cyber.run_agent("cyber-web", target["id"], mode="active")
    assert any("REFUSED" in s for s in result["skipped"])
    assert not any(f["check_id"] == "exposed-env-file"
                   for f in result["findings"])


def test_clean_server_no_false_confirmed(clean_url):
    target = cyber.register_target("clean-lab", base_url=clean_url,
                                   allow_active=True)
    result = cyber.scan_target(target["id"], mode="active")
    confirmed = [f for f in result["findings"]
                 if f["status"] == "CONFIRMED"]
    assert confirmed == [], [(f["check_id"], f["title"])
                             for f in confirmed]


def test_api_and_network_agents(vuln_url):
    target = cyber.register_target("vuln-api", base_url=vuln_url)
    api = cyber.run_agent("cyber-api", target["id"])
    checks = {f["check_id"] for f in api["findings"]}
    assert "openapi-exposed" in checks
    assert "dangerous-http-methods" in checks
    net = cyber.run_agent("cyber-network", target["id"])
    assert net["observations"]["ports"][0]["open"] is True
    recon = cyber.run_agent("cyber-recon", target["id"])
    assert recon["observations"]["fingerprint"]["server"]


def test_tls_check_self_signed_lab():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    import datetime
    key = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,
                                         "127.0.0.1")])
    cert = (x509.CertificateBuilder().subject_name(name)
            .issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime.now(
                datetime.timezone.utc))
            .not_valid_after(datetime.datetime.now(
                datetime.timezone.utc) + datetime.timedelta(days=365))
            .sign(key, hashes.SHA256()))
    cert_p, key_p = Path(_tmp) / "c.pem", Path(_tmp) / "k.pem"
    cert_p.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_p.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption()))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), CleanHandler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert_p, key_p)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"https://127.0.0.1:{srv.server_address[1]}"
        target = cyber.register_target("tls-lab", base_url=url)
        findings, obs = cyber.check_tls(target)
        assert obs["tls_version"].startswith("TLSv1.")
        assert obs["self_signed"] is True
        assert obs["cert_days_remaining"] > 300
        assert not any(f["check_id"] == "tls-expired" for f in findings)
    finally:
        srv.shutdown()


def test_file_scans_secret_dep_config_cloud_mobile(fixture_repo):
    target = cyber.register_target("fixture", local_path=str(fixture_repo))
    secrets = cyber.run_agent("cyber-source-code", target["id"])
    assert any("aws-access-key" in f["title"]
               for f in secrets["findings"])
    assert "AKIAIOSFODNN7EXAMPLE" not in json.dumps(
        [f["evidence"] for f in secrets["findings"]])
    config = cyber.run_agent("cyber-config", target["id"])
    cids = {f["check_id"] for f in config["findings"]}
    assert {"config-debug", "config-tls-verify-off",
            "config-committed-env"} <= cids
    cloud = cyber.run_agent("cyber-cloud", target["id"])
    assert {"cloud-public-bucket", "cloud-open-ingress"} <= \
        {f["check_id"] for f in cloud["findings"]}
    mobile = cyber.run_agent("cyber-mobile", target["id"])
    assert {"mobile-debuggable", "mobile-allow-backup"} <= \
        {f["check_id"] for f in mobile["findings"]}
    # dependency: heuristics labelled, no CVE claims without a DB
    deps = cyber.run_agent("cyber-dependency", target["id"])
    unpinned = [f for f in deps["findings"]
                if f["check_id"] == "dependency-unpinned"]
    assert unpinned and all(f["status"] == "UNVERIFIED"
                            for f in unpinned)
    assert "no local vuln DB" in deps["observations"]["vuln_db_note"]
    # with a local vuln DB, known-vuln matching fires
    vuln_db = Path(_tmp) / "vulns.json"
    vuln_db.write_text(json.dumps([{
        "package": "flask", "ecosystem": "pypi", "affected": "<2.2.0",
        "cve": "CVE-TEST-0001", "cvss": 7.5, "summary": "fixture"}]))
    deps2 = cyber.run_agent("cyber-dependency", target["id"],
                            params={"vuln_db_path": str(vuln_db)})
    known = [f for f in deps2["findings"]
             if f["check_id"] == "dependency-known-vuln"]
    assert known and known[0]["evidence"]["cve"] == "CVE-TEST-0001"


def test_remediation_approval_apply_retest_regression(fixture_repo):
    target = cyber.register_target("fix-lab",
                                   local_path=str(fixture_repo))
    cyber.run_agent("cyber-config", target["id"])
    plans = cyber.create_remediation_plans(target["id"])
    debug_plan = next(p for p in plans
                      if p["apply_kind"] == "local_file")
    with pytest.raises(cyber.ApprovalRequired):
        cyber.apply_remediation(debug_plan["id"])
    cyber.decide_remediation(debug_plan["id"], approve=True)
    applied = cyber.apply_remediation(debug_plan["id"])
    assert applied["status"] == "applied"
    assert "DEBUG = False" in (fixture_repo / "app.py").read_text()
    assert (fixture_repo / "app.py.itachi-bak").exists()
    finding = cyber.get_finding(debug_plan["finding_id"])
    cyber.retest_findings(target["id"], [finding["id"]])
    assert cyber.get_finding(finding["id"])["status"] == "FIXED"
    # regression: reintroduce and rescan
    text = (fixture_repo / "app.py").read_text().replace(
        "DEBUG = False", "DEBUG = True")
    (fixture_repo / "app.py").write_text(text)
    cyber.run_agent("cyber-config", target["id"])
    assert cyber.get_finding(finding["id"])["status"] == "REGRESSION"


def test_verification_reproduces(vuln_url):
    target = cyber.register_target("verify-lab", base_url=vuln_url)
    cyber.run_agent("cyber-web", target["id"])
    finding = next(f for f in cyber.list_findings(target["id"])
                   if f["check_id"] == "missing-csp")
    time.sleep(0.02)
    out = cyber.verify_findings(target["id"], [finding["id"]])
    assert "CONFIRMED" in out["results"][finding["id"]]
    assert cyber.get_finding(finding["id"])["verified_at"]


def test_external_tools_detect_and_install_gate():
    tools = cyber.detect_tools()
    assert {t["name"] for t in tools} == {
        "nmap", "nuclei", "semgrep", "gitleaks", "trivy", "nikto",
        "httpx", "subfinder", "ffuf", "katana", "zap"}
    for t in tools:
        assert t["health"] in ("ok", "error", "not_installed") or \
            t["health"].startswith("error")
    with pytest.raises(cyber.ApprovalRequired):
        cyber.install_tool("nmap")  # gate only — never executed here
    r = client.post("/api/cyber/tools/nmap/install", json={})
    assert r.status_code == 403


def test_report_html_and_pdf(vuln_url, fixture_repo):
    target = cyber.register_target("report-lab", base_url=vuln_url,
                                   local_path=str(fixture_repo),
                                   allow_active=True)
    cyber.scan_target(target["id"], mode="active")
    report = reports.generate_report(target["id"])
    html_text = Path(report["html_path"]).read_text()
    parser = HTMLParser()
    parser.feed(html_text)  # parses without error
    for needle in ("Scope", "Methodology", "Executive summary",
                   "Findings", "Limitations", "Tool versions",
                   "Assessment logs", "CVSS", "CWE"):
        assert needle in html_text, needle
    assert "supersecretvalue" not in html_text
    pdf = Path(report["pdf_path"]).read_bytes()
    assert pdf.startswith(b"%PDF-")
    assert pdf.count(b"/Type /Page") >= 1
    assert b"%%EOF" in pdf[-32:]


def test_hybrid_audit_pipeline_end_to_end(vuln_url, fixture_repo):
    target = cyber.register_target("hybrid-lab", base_url=vuln_url,
                                   local_path=str(fixture_repo),
                                   allow_active=False)
    run = orchestration.hybrid_audit_run(target["id"], mode="passive")
    run = orchestration.wait_run(run["id"], timeout=60)
    assert run["status"] == "awaiting_approval", run["status"]
    approval = next(s for s in run["steps"]
                    if s["handler"] == "approval")
    done_agents = {s["agent_id"] for s in run["steps"]
                   if s["status"] == "done"}
    assert {"cyber-recon", "cyber-web", "cyber-source-code",
            "cyber-verification"} <= done_agents
    assert run["context"]["target_id"] == target["id"]
    run = orchestration.approve_step(run["id"], approval["idx"], True)
    run = orchestration.wait_run(run["id"], timeout=60)
    assert run["status"] == "done", [(s["name"], s["status"], s["error"])
                                     for s in run["steps"]]
    assert run["progress"] == 1
    assert Path(run["context"]["pdf_path"]).exists()
    assert cyber.list_remediations(target["id"])


def test_orchestration_parallel_cap_cancel_retry_reassign():
    resources.set_mode("balanced")  # cap 2
    orchestration._peak_parallel = 0
    steps = [{"name": f"sleep-{i}", "agent_id": "main",
              "handler": "sleep", "params": {"seconds": 0.4}}
             for i in range(4)]
    run = orchestration.create_run("parallel test", steps)
    run = orchestration.wait_run(run["id"], timeout=30)
    assert run["status"] == "done"
    assert orchestration._peak_parallel <= 2
    assert orchestration._peak_parallel == 2  # really parallel
    # retry + reassign
    run2 = orchestration.create_run("retry test", [
        {"name": "flaky", "agent_id": "main", "handler": "fail_once"}])
    run2 = orchestration.wait_run(run2["id"], timeout=30)
    assert run2["status"] == "failed"
    run2 = orchestration.reassign_step(run2["id"], 0, "coding")
    assert run2["steps"][0]["agent_id"] == "coding"
    orchestration.retry_step(run2["id"], 0)
    run2 = orchestration.wait_run(run2["id"], timeout=30)
    assert run2["status"] == "done"
    assert run2["steps"][0]["attempts"] == 2
    # cancel
    run3 = orchestration.create_run("cancel test", [
        {"name": "slow", "agent_id": "main", "handler": "sleep",
         "params": {"seconds": 10}}])
    time.sleep(0.3)
    orchestration.cancel_run(run3["id"])
    run3 = orchestration.wait_run(run3["id"], timeout=30)
    assert run3["status"] == "cancelled"
    # registry enable/disable both kinds
    assert orchestration.set_agent_enabled(
        "cyber-web", False)["enabled"] is False
    assert orchestration.set_agent_enabled(
        "cyber-web", True)["enabled"] is True
    assert orchestration.set_agent_enabled(
        "research", False)["enabled"] is False
    orchestration.set_agent_enabled("research", True)


def test_skills_install_run_permission_denial_and_escape():
    manifest = {"id": "sample-skill", "name": "Sample", "version":
                "1.0.0", "description": "test", "permissions": [],
                "tools": [{"name": "shout", "operation": "upper",
                           "description": "upper",
                           "input_schema": {"type": "object"}}]}
    skill = skills.install_skill(manifest)
    assert skill["enabled"] is False  # installs disabled, no grants
    with pytest.raises(skills.PermissionDenied):
        skills.run_tool("sample-skill", "shout", {"text": "hi"})
    skills.set_skill_enabled("sample-skill", True)
    out = skills.run_tool("sample-skill", "shout", {"text": "hi"})
    assert out["result"]["text"] == "HI"
    # update to a new version (history kept)
    skills.install_skill({**manifest, "version": "1.1.0"})
    assert skills.get_skill("sample-skill")["versions"] == \
        ["1.0.0", "1.1.0"]
    # permission denial: workspace-notes without grants
    skills.set_skill_enabled("workspace-notes", True)
    with pytest.raises(skills.PermissionDenied, match="files.write"):
        skills.run_tool("workspace-notes", "write_note",
                        {"filename": "a.txt", "content": "x"})
    skills.set_skill_enabled("workspace-notes", True,
                             ["files.read", "files.write"])
    skills.run_tool("workspace-notes", "write_note",
                    {"filename": "a.txt", "content": "hello"})
    assert skills.run_tool("workspace-notes", "read_note",
                           {"filename": "a.txt"})["result"]["content"] \
        == "hello"
    # path escape refused even with grants
    with pytest.raises(skills.PermissionDenied, match="escape"):
        skills.run_tool("workspace-notes", "read_note",
                        {"filename": "../../etc/passwd"})
    # malicious manifests refused at install
    with pytest.raises(skills.SkillError):
        skills.install_skill({**manifest, "id": "evil-1", "tools": [
            {"name": "x", "operation": "shell"}]})
    with pytest.raises(skills.SkillError):
        skills.install_skill({**manifest, "id": "evil-2",
                              "script": "import os; os.system('id')"})
    with pytest.raises(skills.SkillError):
        skills.install_skill({**manifest, "id": "evil-3",
                              "description": "os.system('id')"})
    # cannot grant undeclared permission
    with pytest.raises(skills.SkillError):
        skills.set_skill_enabled("sample-skill", True, ["files.read"])
    # MCP listing + call
    listing = skills.mcp_tools_list()
    assert any(t["name"] == "sample-skill.shout"
               for t in listing["tools"])
    call = skills.mcp_call("sample-skill.shout", {"text": "yo"})
    assert "YO" in call["content"][0]["text"]
    # remove
    skills.remove_skill("sample-skill")
    with pytest.raises(skills.SkillError):
        skills.get_skill("sample-skill")


def test_skill_from_run_draft_approve():
    run = orchestration.create_run("draft source", [
        {"name": "greet", "agent_id": "main", "handler": "echo",
         "params": {"message": "hello"}}])
    run = orchestration.wait_run(run["id"], timeout=30)
    assert run["status"] == "done"
    draft = skills.skill_from_run(run["id"], skill_id="draft-skill")
    assert draft["status"] == "draft"
    with pytest.raises(skills.SkillError):
        skills.set_skill_enabled("draft-skill", True)
    skills.approve_draft("draft-skill")
    skills.set_skill_enabled("draft-skill", True)
    out = skills.run_tool("draft-skill", "greet", {"text": "hi"})
    assert out["result"]["text"] == "hi"
    skills.remove_skill("draft-skill")


def test_api_smoke(vuln_url):
    assert len(client.get("/api/cyber/agents").json()["agents"]) == 13
    assert client.get("/api/cyber/tools").status_code == 200
    assert client.get("/api/skills").status_code == 200
    assert client.get("/api/skills/mcp/tools").status_code == 200
    assert client.get("/api/orchestration/agents").status_code == 200
    assert client.get("/api/orchestration/runs").status_code == 200
    r = client.post("/api/cyber/targets", json={
        "name": "api-lab", "base_url": vuln_url})
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    r = client.post(f"/api/cyber/targets/{tid}/scan",
                    json={"mode": "passive"})
    assert r.status_code == 200 and r.json()["findings"]
    r = client.post("/api/cyber/reports", json={"target_id": tid})
    assert r.status_code == 200 and Path(r.json()["pdf_path"]).exists()
    act = client.get("/api/activity").json()
    assert "orchestration" in act and "cyber_open_findings" in act
