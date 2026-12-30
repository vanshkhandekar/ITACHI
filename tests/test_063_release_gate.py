"""0.6.5 P0: release truth gate, scope expiry/metadata, feature states."""
import time, pytest
from pathlib import Path
from app import __version__, professional
ROOT = Path(__file__).resolve().parent.parent
def test_canonical_version():
    assert __version__ == (ROOT/"VERSION").read_text().strip() == "0.8.1"
def test_readme_truth():
    r=(ROOT/"README.md").read_text()
    assert "version-0.8.1-" in r and "Current release: **0.8.1" in r
    assert "NOT built for 0.8.1" in r and "One-click downloads (latest release)" not in r
def test_gate_passes_and_status_generated():
    import importlib.util
    spec=importlib.util.spec_from_file_location("gate",ROOT/"scripts/release_gate.py")
    g=importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
    v,errs=g.check(); assert v=="0.8.1" and errs==[], errs
    assert "NOT TESTED" in (ROOT/"RELEASE_STATUS.md").read_text()
def test_feature_states_no_fake_ready():
    vals={s.value for s in professional.FeatureState}
    assert {"needs_permission","unsupported","error","not_tested"} <= vals
    assert "ready" not in vals
P={"allowed":["example.com","*.example.org","10.0.0.0/8"],"excluded":["bad.example.com"],"excluded_paths":[]}
def test_scope_wildcard_excluded():
    assert professional.authorize_target("https://a.example.org/x",P)["allowed"]
    with pytest.raises(PermissionError): professional.authorize_target("https://bad.example.com/",P)
    with pytest.raises(PermissionError): professional.authorize_target("https://evil.com/",P)
    with pytest.raises(PermissionError): professional.authorize_target("https://example.com/",None)
def test_scope_expired_and_metadata_and_private():
    with pytest.raises(PermissionError):
        professional.authorize_target("https://example.com/",{**P,"expires_at":time.time()-1})
    for u in ["http://169.254.169.254/latest/meta-data/","http://127.0.0.1/","http://[::1]/"]:
        with pytest.raises(PermissionError): professional.authorize_target(u,{**P,"allowed":["169.254.169.254","127.0.0.1","::1"]})
    assert professional.authorize_target("http://127.0.0.1:8000/",{"allowed":["127.0.0.1"],"excluded":[],"excluded_paths":[]},allow_local_lab=True)["private"]
