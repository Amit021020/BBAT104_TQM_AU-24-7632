
import sqlite3

import pytest

from werkzeug.security import check_password_hash

from app.database import db
from app.services import account_service as accounts
from app.services import user_service as users


@pytest.fixture
def security_db(tmp_path, monkeypatch):

    monkeypatch.setattr(
        db,
        "DATABASE_DIR",
        tmp_path,
    )

    monkeypatch.setattr(
        db,
        "DATABASE_PATH",
        tmp_path / "security_test.db",
    )

    db.initialize_database()

    # Isolate backup integration during service tests.
    if hasattr(accounts, "create_backup"):
        monkeypatch.setattr(
            accounts,
            "create_backup",
            lambda: str(tmp_path / "test_backup.db"),
        )

    admin_id = users.create_user({
        "username": "test_admin",
        "password": "AdminTest123!",
        "role": "Admin",
        "is_active": 1,
    })

    return admin_id


def create_account(admin_id, role="Doctor",
                   username="test_doctor"):

    return accounts.create_managed_user(
        admin_id,
        {
            "username": username,
            "password": "Temporary123!",
            "role": role,
        },
    )


def get_user(user_id):

    conn = db.get_connection()

    try:
        return conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    finally:
        conn.close()


def test_create_doctor_account(security_db):

    user_id = create_account(security_db)

    user = get_user(user_id)

    assert user["role"] == "Doctor"
    assert user["is_active"] == 1


def test_create_staff_account(security_db):

    user_id = create_account(
        security_db,
        role="Staff",
        username="test_staff",
    )

    assert get_user(user_id)["role"] == "Staff"


def test_temporary_password_flag(security_db):

    user_id = create_account(security_db)

    assert get_user(user_id)["must_change_password"] == 1


def test_password_is_hashed(security_db):

    user_id = create_account(security_db)

    stored = get_user(user_id)["password_hash"]

    assert stored != "Temporary123!"

    assert check_password_hash(
        stored,
        "Temporary123!",
    )


def test_duplicate_username_rejected(security_db):

    create_account(security_db)

    with pytest.raises(ValueError):
        create_account(security_db)


def test_invalid_role_rejected(security_db):

    with pytest.raises(ValueError):
        create_account(
            security_db,
            role="Unknown",
        )


def test_admin_creation_restricted(security_db):

    with pytest.raises(ValueError):
        create_account(
            security_db,
            role="Admin",
        )


def test_weak_password_rejected(security_db):

    with pytest.raises(ValueError):

        accounts.create_managed_user(
            security_db,
            {
                "username": "weak_user",
                "password": "123",
                "role": "Staff",
            },
        )


def test_non_admin_cannot_create_user(security_db):

    doctor_id = create_account(security_db)

    accounts.change_own_password(
        doctor_id,
        "Temporary123!",
        "NewPassword123!",
        "NewPassword123!",
    )

    with pytest.raises(PermissionError):

        create_account(
            doctor_id,
            role="Staff",
            username="unauthorized_staff",
        )


def test_temporary_password_authentication(security_db):

    create_account(security_db)

    user = users.authenticate_user(
        "test_doctor",
        "Temporary123!",
    )

    assert user is not None
    assert user["must_change_password"] == 1


def test_successful_password_change(security_db):

    user_id = create_account(security_db)

    accounts.change_own_password(
        user_id,
        "Temporary123!",
        "NewPassword123!",
        "NewPassword123!",
    )

    assert get_user(user_id)["must_change_password"] == 0

    assert users.authenticate_user(
        "test_doctor",
        "NewPassword123!",
    ) is not None


def test_incorrect_current_password(security_db):

    user_id = create_account(security_db)

    with pytest.raises(ValueError):

        accounts.change_own_password(
            user_id,
            "IncorrectPassword",
            "NewPassword123!",
            "NewPassword123!",
        )


def test_password_confirmation_mismatch(security_db):

    user_id = create_account(security_db)

    with pytest.raises(ValueError):

        accounts.change_own_password(
            user_id,
            "Temporary123!",
            "NewPassword123!",
            "DifferentPassword123!",
        )


def test_same_password_rejected(security_db):

    user_id = create_account(security_db)

    with pytest.raises(ValueError):

        accounts.change_own_password(
            user_id,
            "Temporary123!",
            "Temporary123!",
            "Temporary123!",
        )


def test_old_password_invalid_after_change(security_db):

    user_id = create_account(security_db)

    accounts.change_own_password(
        user_id,
        "Temporary123!",
        "NewPassword123!",
        "NewPassword123!",
    )

    assert users.authenticate_user(
        "test_doctor",
        "Temporary123!",
    ) is None


def test_admin_password_reset(security_db):

    user_id = create_account(security_db)

    accounts.reset_user_password(
        security_db,
        user_id,
        "ResetPassword123!",
    )

    assert get_user(user_id)["must_change_password"] == 1

    assert users.authenticate_user(
        "test_doctor",
        "ResetPassword123!",
    ) is not None


def test_session_version_increment(security_db):

    user_id = create_account(security_db)

    previous = get_user(user_id)["session_version"]

    accounts.reset_user_password(
        security_db,
        user_id,
        "ResetPassword123!",
    )

    assert (
        get_user(user_id)["session_version"]
        == previous + 1
    )


def test_deactivated_account_cannot_login(security_db):

    user_id = create_account(security_db)

    accounts.set_user_status(
        security_db,
        user_id,
        0,
    )

    assert get_user(user_id)["is_active"] == 0

    assert users.authenticate_user(
        "test_doctor",
        "Temporary123!",
    ) is None


def test_account_reactivation(security_db):

    user_id = create_account(security_db)

    accounts.set_user_status(
        security_db,
        user_id,
        0,
    )

    accounts.set_user_status(
        security_db,
        user_id,
        1,
    )

    assert get_user(user_id)["is_active"] == 1

    assert users.authenticate_user(
        "test_doctor",
        "Temporary123!",
    ) is not None


def test_account_audit_logging(security_db):

    user_id = create_account(security_db)

    conn = db.get_connection()

    try:
        log = conn.execute(
            """
            SELECT *
            FROM audit_logs
            WHERE module = 'users'
              AND record_id = ?
              AND action = 'CREATE'
            """,
            (user_id,),
        ).fetchone()

        assert log is not None
        assert log["user_id"] == security_db

        assert "Temporary123!" not in log["description"]

    finally:
        conn.close()
