import sqlite3
from app import production072 as p

def test_provider_failure_kinds():
    assert p.classify_provider_failure(401, "bad")["kind"] == "invalid_key"
    assert p.classify_provider_failure(429, "insufficient_quota billing")["kind"] == "quota_exhausted"
    assert p.classify_provider_failure(429, "slow down")["kind"] == "rate_limited"
    assert p.classify_provider_failure(404, "model not found")["kind"] == "model_not_found"
    assert p.classify_provider_failure(503, "")["retryable"] is True
    assert p.classify_provider_failure(400, "")["fallback_eligible"] is False
    r = p.classify_provider_failure(401, "key sk-abcdefgh12345678 rejected")
    assert "sk-abcdefgh" not in r["detail_redacted"]

def _mkdb(path):
    con = sqlite3.connect(str(path))
    con.execute("CREATE TABLE memory(id TEXT, title TEXT)")
    con.execute("INSERT INTO memory VALUES('1','hello')")
    con.execute("CREATE TABLE settings(k TEXT, v TEXT)")
    con.commit(); con.close()

def test_backup_restore_verify(tmp_path):
    src = tmp_path / "venom-test.db"; _mkdb(src)
    v = p.verify_db_backup(src)
    assert v["ok"] and v["core_row_counts"]["memory"] == 1 and v["sha256"]
    dest = tmp_path / "restored.db"
    r = p.restore_db_backup(src, dest)
    assert r["ok"] and r["row_counts_match"]
    # existing dest refused without force
    assert p.restore_db_backup(src, dest)["ok"] is False
    # corrupted source rejected, dest untouched
    bad = tmp_path / "bad.db"; bad.write_bytes(b"not sqlite at all" * 10)
    dest2 = tmp_path / "r2.db"
    r2 = p.restore_db_backup(bad, dest2)
    assert r2["ok"] is False and not dest2.exists()

def test_lab_benchmark_tiers():
    b = p.lab_benchmark()
    for tier in ("beginner", "intermediate", "advanced", "expert"):
        t = b["tiers"][tier]
        assert t["state"] in ("SOLVED", "PARTIALLY SOLVED", "NOT SOLVED")
        assert t["failed_approach_skipped"] and t["evidence_gate"]
    assert "not a real lab" in b["tiers"]["expert"]["environment"]
