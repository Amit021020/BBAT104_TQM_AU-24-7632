
import sqlite3

import pytest

from app.services import audit_service
from app.services import backup_service
from app.services import error_recovery_service
from app.services import reliable_operation_service

from app.services.validation_service import validate_bill
from app.services.role_service import has_permission


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):

    database_path = tmp_path / "test_hospital.db"
    backup_dir = tmp_path / "backups"

    def get_test_connection():

        conn = sqlite3.connect(database_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")

        return conn

    conn = get_test_connection()

    try:

        conn.executescript(
            """
            CREATE TABLE test_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL
            );

            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                module TEXT NOT NULL,
                record_id INTEGER,
                description TEXT,
                timestamp TEXT NOT NULL
            );
            """
        )

        conn.commit()

    finally:
        conn.close()

    monkeypatch.setattr(
        audit_service,
        "get_connection",
        get_test_connection,
    )

    monkeypatch.setattr(
        error_recovery_service,
        "get_connection",
        get_test_connection,
    )

    monkeypatch.setattr(
        backup_service,
        "DATABASE_PATH",
        database_path,
    )

    monkeypatch.setattr(
        backup_service,
        "BACKUP_DIR",
        backup_dir,
    )

    return get_test_connection


def count_records(get_connection, table):

    conn = get_connection()

    try:

        return conn.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

    finally:
        conn.close()


def insert_record(connection):

    cursor = connection.execute(
        """
        INSERT INTO test_records (name)
        VALUES (?)
        """,
        ("Test Record",),
    )

    return cursor.lastrowid


def execute_test_operation(operation, role="Admin"):

    return reliable_operation_service.execute_reliable_operation(
        operation=operation,
        role=role,
        permission="create_patients",
        module="patient",
        operation_name="create",
        data=None,
    )


# Q01.1 — Automatic Backup

def test_backup_creation(isolated_database):

    backup = backup_service.create_backup()

    assert backup.exists()
    assert backup.stat().st_size > 0


def test_unique_backup_names(isolated_database):

    first = backup_service.create_backup()
    second = backup_service.create_backup()

    assert first != second
    assert first.exists()
    assert second.exists()


def test_backup_integrity(isolated_database):

    backup = backup_service.create_backup()

    conn = sqlite3.connect(backup)

    try:

        result = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        assert result == "ok"

    finally:
        conn.close()


def test_backup_failure_prevents_write(
    isolated_database,
    monkeypatch,
):

    def failed_backup():

        raise RuntimeError(
            "Simulated backup failure."
        )

    monkeypatch.setattr(
        reliable_operation_service,
        "create_backup",
        failed_backup,
    )

    result = execute_test_operation(
        insert_record
    )

    assert result["success"] is False

    assert count_records(
        isolated_database,
        "test_records",
    ) == 0


# Q01.2 — Audit Logging

def test_successful_operation_creates_audit(
    isolated_database,
):

    result = execute_test_operation(
        insert_record
    )

    assert result["success"] is True

    assert count_records(
        isolated_database,
        "test_records",
    ) == 1

    logs = audit_service.get_all_audit_logs()

    assert len(logs) == 1
    assert logs[0]["action"] == "CREATE"
    assert logs[0]["record_id"] == result["result"]


def test_audit_failure_rolls_back_operation(
    isolated_database,
    monkeypatch,
):

    original_audit = audit_service.create_audit_log

    def failed_audit(*args, **kwargs):

        if kwargs.get("action") == "CREATE":

            raise RuntimeError(
                "Simulated audit failure."
            )

        return original_audit(*args, **kwargs)

    monkeypatch.setattr(
        reliable_operation_service,
        "create_audit_log",
        failed_audit,
    )

    result = execute_test_operation(
        insert_record
    )

    assert result["success"] is False

    assert count_records(
        isolated_database,
        "test_records",
    ) == 0

    logs = audit_service.get_all_audit_logs()

    assert len(logs) == 1
    assert logs[0]["action"] == "FAILED"


# Q01.3 — Input Validation

@pytest.mark.parametrize(
    "amount",
    [-100, "invalid", "NaN", "Infinity", "10.123"],
)
def test_invalid_bill_amounts(amount):

    errors = validate_bill({
        "patient_id": 1,
        "amount": amount,
        "payment_status": "Pending",
        "bill_date": "2025-01-01",
    })

    assert errors


def test_invalid_payment_status():

    errors = validate_bill({
        "patient_id": 1,
        "amount": 100,
        "payment_status": "Unknown",
        "bill_date": "2025-01-01",
    })

    assert errors


def test_valid_bill():

    errors = validate_bill({
        "patient_id": 1,
        "amount": "2500.50",
        "payment_status": "Pending",
        "bill_date": "2025-01-01",
    })

    assert errors == []


# Q01.4 — Error Recovery

def test_database_rollback(isolated_database):

    def failed_operation(connection):

        insert_record(connection)

        raise RuntimeError(
            "Simulated database failure."
        )

    result = execute_test_operation(
        failed_operation
    )

    assert result["success"] is False

    assert count_records(
        isolated_database,
        "test_records",
    ) == 0

    logs = audit_service.get_all_audit_logs()

    assert len(logs) == 1
    assert logs[0]["action"] == "FAILED"


def test_false_result_is_not_success(
    isolated_database,
):

    def no_change(connection):
        return False

    result = execute_test_operation(
        no_change
    )

    assert result["success"] is False

    logs = audit_service.get_all_audit_logs()

    assert len(logs) == 1
    assert logs[0]["action"] == "FAILED"


# Q01.5 — Role-Based Access Control

def test_admin_permissions():

    assert has_permission(
        "Admin",
        "create_backups",
    )

    assert has_permission(
        "Admin",
        "view_audit_logs",
    )


def test_doctor_billing_restriction():

    assert not has_permission(
        "Doctor",
        "create_bills",
    )


def test_staff_admin_restriction():

    assert not has_permission(
        "Staff",
        "manage_users",
    )


def test_unauthorized_operation(
    isolated_database,
):

    result = execute_test_operation(
        insert_record,
        role="Unknown",
    )

    assert result["success"] is False

    assert count_records(
        isolated_database,
        "test_records",
    ) == 0

    assert count_records(
        isolated_database,
        "audit_logs",
    ) == 0
