import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import lab_mode

def test_surface_and_hypotheses_skip_tried():
    obs = ["login form with session cookie", "profile id=5 comment box"]
    s = lab_mode.attack_surface(obs)
    assert s["count"] >= 3
    h = lab_mode.hypotheses(obs, tried=["auth"])
    ids = [x["id"] for x in h["hypotheses"]]
    assert "auth" not in ids and all(x["status"] == "UNVERIFIED" for x in h["hypotheses"])

def test_progressive_hints_no_fabrication():
    assert lab_mode.hint("idor", 0)["level_name"] == "nudge"
    assert lab_mode.hint("idor", 99)["level"] == 4
    assert lab_mode.hint("idor", 2)["fabricated_solution"] is False

def test_verify_requires_evidence():
    assert lab_mode.verify_finding("IDOR", [])["status"] == "UNVERIFIED"
    v = lab_mode.verify_finding("IDOR", ["GET /api/user/6 as user B -> 200"])
    assert v["status"] == "CONFIRMED" and v["secrets_in_evidence"] is False
    v2 = lab_mode.verify_finding("x", ["Cookie: session=abc"])
    assert v2["redact_before_report"] is True
