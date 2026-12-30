import pathlib, pytest
from app.professional import *
from app import __version__
ROOT=pathlib.Path(__file__).resolve().parent.parent
def test_version(): assert __version__ == open("VERSION").read().strip()
def test_window_contract():
    assert window_transition("main","close")=="mini"
    assert window_transition("main","minimize")=="main"  # no mini
    assert window_transition("mini","click")=="main"
    assert window_transition("mini","hide")=="hidden"
    assert window_transition("exiting","exit")=="exiting"  # idempotent
    with pytest.raises(ValueError): window_transition("hidden","close")
def test_clamp_dpi():
    r=clamp_position(5000,-50,220,220,1920,1080,scale=1.5)
    assert r["x"]+r["width"]<=1920 and r["y"]==0
def test_scope_deny_before_network():
    prog={"allowed":["example.com"],"excluded":["admin.example.com"],"exact_hosts":False,"excluded_paths":[]}
    assert authorize_target("https://example.com/a",prog)["allowed"]
    for bad in ["https://evil.com/","https://admin.example.com/","https://127.0.0.1/","example.com"]:
        with pytest.raises(PermissionError): authorize_target(bad,prog)
    with pytest.raises(PermissionError): authorize_target("https://example.com/",None)
    lab={"allowed":["127.0.0.1"],"excluded":[],"exact_hosts":True,"excluded_paths":[]}
    assert authorize_target("http://127.0.0.1:8000/",lab,allow_local_lab=True)["private"]
def test_feature_status_no_fake_green():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app,base_url="http://127.0.0.1") as c:
        r=c.get("/api/feature-status"); assert r.status_code==200
        f={x["feature"]:x for x in r.json()["features"]}
        assert f["voice_fish"]["state"]=="not_tested"
        assert f["mini_eye"]["state"]=="not_tested"
        assert "sk-" not in r.text
def test_tokens_and_eye_lifecycle():
    css=(ROOT/"static/cinematic.css").read_text(); js=(ROOT/"static/app.js").read_text(); mini=(ROOT/"static/mini.html").read_text()
    for t in ["--itachi-bg:#070707","--itachi-red:#e50922","--itachi-violet:#8b65e8",":focus-visible","prefers-reduced-motion"]: assert t in css
    assert "hidden: loop stops" in js and "resume exactly one loop" in js
    assert "WINDOW_STATE" in mini and "prefers-reduced-motion" in mini
def test_incomplete_scan_not_clean_and_confirmed_needs_proof():
    from app.pentest_pro import verify_findings
    out=verify_findings([{"check_id":"x","status":"CONFIRMED","evidence":""}],lambda f:None)
    assert out[0]["status"]!="CONFIRMED"
