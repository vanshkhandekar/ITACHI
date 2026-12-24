#!/usr/bin/env python3
"""Backup / restore / rollback test (§17, §18.19) — temp dirs only.

Exercises the mechanism ITACHI relies on, without touching real data:
1. Create a SQLite DB with WAL (same shape as app/db.py) + a config file.
2. Backup = sqlite3 online-backup API copy + SHA-256 manifest (JSON).
3. Mutate/corrupt the live DB, restore from backup, verify rows + checksum.
4. Rollback: keep pre-restore copy as .bak; simulate a bad restore
   (checksum mismatch) and verify the live file is left untouched and the
   .bak can be put back.
5. Tamper detection: flip a byte in a backup copy -> manifest check fails.

This tests the backup mechanism on synthetic data (labelled SYNTHETIC).
It does not prove a production backup schedule exists — see
INSTALL_UPDATE.md / GAP_MATRIX_040.md for that honest status.
Exit 0 = all checks pass.
"""
import hashlib, json, shutil, sqlite3, sys, tempfile
from pathlib import Path

def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

RESULTS=[]
def check(name: str, cond: bool, results=RESULTS) -> None:
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}  {name}")

def main() -> int:
    results = RESULTS
    with tempfile.TemporaryDirectory(prefix="itachi-backup-test-") as td:
        base = Path(td)
        live, backup_dir = base / "venom.db", base / "backup"
        backup_dir.mkdir()
        con = sqlite3.connect(live)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("CREATE TABLE memory (id INTEGER PRIMARY KEY, text TEXT)")
        con.executemany("INSERT INTO memory(text) VALUES (?)",
                        [("alpha",), ("beta",), ("gamma",)])
        con.commit()

        # 1-2. Online backup + manifest
        backup = backup_dir / "venom.db"
        dst = sqlite3.connect(backup)
        con.backup(dst)
        dst.close(); con.close()
        manifest = {"files": {"venom.db": sha256(backup)}, "synthetic": True}
        (backup_dir / "manifest.json").write_text(json.dumps(manifest))
        check("backup created + manifest written", backup.exists())

        # 3. Mutate live, restore, verify
        con = sqlite3.connect(live)
        con.execute("DELETE FROM memory"); con.commit(); con.close()
        pre_restore_bak = base / "venom.db.bak"
        shutil.copy2(live, pre_restore_bak)          # rollback point
        manifest_ok = sha256(backup) == json.loads(
            (backup_dir / "manifest.json").read_text())["files"]["venom.db"]
        check("manifest checksum verifies before restore", manifest_ok)
        if manifest_ok:
            shutil.copy2(backup, live)
        con = sqlite3.connect(live)
        rows = [r[0] for r in con.execute("SELECT text FROM memory ORDER BY id")]
        con.close()
        check("restore brings back all rows", rows == ["alpha", "beta", "gamma"])

        # 4. Bad restore attempt (tampered backup) must not touch live
        tampered = backup_dir / "tampered.db"
        data = bytearray(backup.read_bytes()); data[len(data) // 2] ^= 0xFF
        tampered.write_bytes(bytes(data))
        check("tampered backup fails checksum",
              sha256(tampered) != manifest["files"]["venom.db"])
        live_before = sha256(live)
        if sha256(tampered) == manifest["files"]["venom.db"]:
            shutil.copy2(tampered, live)  # must never run
        check("live untouched after rejected restore", sha256(live) == live_before)

        # 5. Rollback to pre-restore .bak (the mutated/empty state)
        shutil.copy2(pre_restore_bak, live)
        con = sqlite3.connect(live)
        n = con.execute("SELECT COUNT(*) FROM memory").fetchone()[0]
        con.close()
        check("rollback to .bak restores pre-restore state", n == 0)

    failed = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} PASS (SYNTHETIC data, temp dirs only)")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
