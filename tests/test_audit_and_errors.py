"""Q01 Immutable Audit Hash-Chain, Trigger Protection, Rollback & Error Log tests."""

from __future__ import annotations

import sqlite3

import pytest

from app.db.connection import get_connection, transaction
from app.services import audit_service


def test_audit_log_triggers_block_update_and_delete(app):
    db_path = app.config["DATABASE_PATH"]
    with get_connection(db_path) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE audit_logs SET details = 'tampered' WHERE id = 1")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM audit_logs WHERE id = 1")


def test_audit_hash_chain_intact_and_detects_tampering(app):
    db_path = app.config["DATABASE_PATH"]
    audit_service.log_audit(db_path, action="TEST_EVENT", entity_type="UNIT", entity_id="1", details="Verify chain")
    res = audit_service.verify_audit_chain(db_path)
    assert res["intact"] is True
    assert res["checked_entries"] >= 2

    # Simulate privileged attacker dropping trigger to mutate row — hash-chain catches it!
    with get_connection(db_path) as conn:
        conn.execute("DROP TRIGGER trg_audit_no_update")
        conn.execute("UPDATE audit_logs SET details = 'evil_edit' WHERE id = 1")
        conn.commit()
    tampered = audit_service.verify_audit_chain(db_path)
    assert tampered["intact"] is False
    assert tampered["broken_at_id"] == 1


def test_atomic_transaction_rolls_back_on_error(app):
    db_path = app.config["DATABASE_PATH"]
    with get_connection(db_path) as conn:
        before_cnt = conn.execute("SELECT COUNT(*) AS c FROM departments").fetchone()["c"]
    with pytest.raises(RuntimeError):
        with transaction(db_path) as conn:
            conn.execute("INSERT INTO departments (code, name) VALUES ('TMP', 'Temp Dept')")
            raise RuntimeError("Simulated mid-transaction crash")
    with get_connection(db_path) as conn:
        after_cnt = conn.execute("SELECT COUNT(*) AS c FROM departments").fetchone()["c"]
    assert before_cnt == after_cnt


def test_error_logging_records_correlation_id(app):
    cid = audit_service.record_system_error(
        app.config["DATABASE_PATH"],
        module="unit_test",
        error=ValueError("Simulated error"),
        request_path="/api/test",
    )
    assert cid.startswith("ERR-")
    logs = audit_service.list_error_logs(app.config["DATABASE_PATH"])
    assert any(e["correlation_id"] == cid for e in logs)
