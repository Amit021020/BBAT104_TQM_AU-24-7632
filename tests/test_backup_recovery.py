"""Q01 Automated Backup, SHA-256 Checksum, Corruption Detection & Safe Restore Drill tests."""

from __future__ import annotations

from pathlib import Path

from app.db.connection import get_connection
from app.services import backup_service


def test_backup_verify_corrupt_block_and_restore_drill(app, make_client):
    admin = make_client("admin", "Admin@123")
    db_path = app.config["DATABASE_PATH"]

    # 1. Create verified backup via API
    b_res = admin.post("/api/reliability/backups", json={"notes": "Pre-disaster snapshot"})
    assert b_res.status_code == 201
    bkp = b_res.get_json()["backup"]
    assert bkp["integrity_status"] == "VERIFIED"
    assert len(bkp["sha256_checksum"]) == 64

    # 2. Verify backup passes checksum + PRAGMA integrity_check
    ver = admin.get(f"/api/reliability/backups/{bkp['id']}/verify").get_json()
    assert ver["valid"] is True

    # 3. Add a record after backup, then restore and confirm DB rolled back to snapshot!
    with get_connection(db_path) as conn:
        conn.execute("INSERT INTO departments (code, name) VALUES ('DRL', 'Temp Drill Dept')")
        conn.commit()
        assert conn.execute("SELECT COUNT(*) AS c FROM departments WHERE code = 'DRL'").fetchone()["c"] == 1

    restore_res = admin.post(f"/api/reliability/backups/{bkp['id']}/restore", json={"reason": "Scheduled Q01 restore drill"})
    assert restore_res.status_code == 200
    assert restore_res.get_json()["restored"] is True
    assert restore_res.get_json()["pre_restore_snapshot"].startswith("carecore_pre_restore_")

    with get_connection(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) AS c FROM departments WHERE code = 'DRL'").fetchone()["c"] == 0

    # 4. Corrupt a second backup file -> restore MUST be blocked!
    b2 = backup_service.create_backup(db_path, app.config["BACKUP_DIR"], backup_type="MANUAL", notes="To corrupt")
    Path(b2["backup_path"]).write_bytes(b"CORRUPTED_DATA")
    ver2 = backup_service.verify_backup_record(db_path, b2["id"])
    assert ver2["valid"] is False
    blocked = admin.post(f"/api/reliability/backups/{b2['id']}/restore", json={"reason": "Should fail safely"})
    assert blocked.status_code == 422
