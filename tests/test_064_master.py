"""0.6.4: body limit, CI gate, feature matrix honesty."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def test_oversized_body_rejected(client=None):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as c:
        r=c.post("/api/chat", content=b"x"*25_000_001, headers={"content-type":"application/json"})
        assert r.status_code==413, r.status_code
def test_ci_has_gate_and_secret_scan():
    s=(ROOT/".github/workflows/ci.yml").read_text()
    assert "release_gate.py" in s and "possible secret" in s
def test_feature_matrix_no_10of10_claim():
    s=(ROOT/"docs/FEATURE_MATRIX_064.md").read_text()
    assert "10/10 NOT claimed" in s and "68.7MB" in s and "NOT TESTED" in s
