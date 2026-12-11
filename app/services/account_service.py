import sqlite3
from datetime import datetime
from app.services.backup_service import create_backup
from werkzeug.security import (
    generate_password_hash,
    check_password_hash,
)

from app.database.db import get_connection
from app.services.validation_service import validate_user


def _timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def _create_security_backup(admin_id):
    """Authorize administrator before creating a backup."""

    conn = get_connection()

    try:
        _require_admin(conn, admin_id)

    finally:
        conn.close()

    backup = create_backup()

    if not backup:
        raise RuntimeError(
            "Database backup failed. Operation cancelled."
        )

    return backup

def _require_admin(conn, admin_id):
    admin = conn.execute(
        """
        SELECT role, is_active, must_change_password
        FROM users
        WHERE id = ?
        """,
        (admin_id,),
    ).fetchone()

    if (
        not admin
        or admin["role"] != "Admin"
        or not admin["is_active"]
        or admin["must_change_password"]
    ):
        raise PermissionError("Administrator access required.")


def _audit(conn, user_id, action, record_id, description):
    conn.execute(
        """
        INSERT INTO audit_logs
        (user_id, action, module, record_id,
         description, timestamp)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            action,
            "users",
            record_id,
            description,
            _timestamp(),
        ),
    )


def create_managed_user(admin_id, data):
    """Create a Doctor or Staff account."""

    errors = validate_user(data)

    if errors:
        raise ValueError(" ".join(errors))

    username = data["username"].strip()
    role = data["role"]

    if role not in {"Doctor", "Staff"}:
        raise ValueError(
            "Only Doctor and Staff accounts can be created."
        )

    password_hash = generate_password_hash(data["password"])
    _create_security_backup(admin_id)
    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        _require_admin(conn, admin_id)

        existing = conn.execute(
            "SELECT id FROM users WHERE username = ?",
            (username,),
        ).fetchone()

        if existing:
            raise ValueError("Username already exists.")

        cursor = conn.execute(
            """
            INSERT INTO users
            (
                username,
                password_hash,
                role,
                created_at,
                is_active,
                must_change_password,
                session_version
            )
            VALUES (?, ?, ?, ?, 1, 1, 0)
            """,
            (
                username,
                password_hash,
                role,
                _timestamp(),
            ),
        )

        user_id = cursor.lastrowid

        _audit(
            conn,
            admin_id,
            "CREATE",
            user_id,
            f"Created {role} account: {username}",
        )

        conn.commit()

        return user_id

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def reset_user_password(admin_id, user_id, temporary_password):
    """Reset a Doctor or Staff password."""

    if not 8 <= len(temporary_password) <= 128:
        raise ValueError(
            "Password must contain 8-128 characters."
        )

    password_hash = generate_password_hash(temporary_password)

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        _require_admin(conn, admin_id)

        user = conn.execute(
            """
            SELECT id, username, role, password_hash
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()

        if not user:
            raise ValueError("User does not exist.")

        if user["role"] not in {"Doctor", "Staff"}:
            raise PermissionError(
                "Cannot reset an administrator account."
            )

        if check_password_hash(
            user["password_hash"], temporary_password
        ):
            raise ValueError(
                "Temporary password must differ from the current password."
            )

        conn.execute(
            """
            UPDATE users
            SET password_hash = ?,
                must_change_password = 1,
                session_version = session_version + 1
            WHERE id = ?
            """,
            (password_hash, user_id),
        )

        _audit(
            conn,
            admin_id,
            "PASSWORD_RESET",
            user_id,
            f"Password reset for {user['username']}",
        )

        conn.commit()

        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def change_own_password(
    user_id,
    current_password,
    new_password,
    confirm_password,
):
    """Allow an authenticated user to change their password."""

    if new_password != confirm_password:
        raise ValueError("Passwords do not match.")

    if not 8 <= len(new_password) <= 128:
        raise ValueError(
            "Password must contain 8-128 characters."
        )

    if current_password == new_password:
        raise ValueError(
            "New password must differ from current password."
        )

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        user = conn.execute(
            """
            SELECT *
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()

        if not user or not user["is_active"]:
            raise PermissionError("Account is unavailable.")

        if not check_password_hash(
            user["password_hash"],
            current_password,
        ):
            raise ValueError("Current password is incorrect.")

        conn.execute(
            """
            UPDATE users
            SET password_hash = ?,
                must_change_password = 0,
                session_version = session_version + 1
            WHERE id = ?
            """,
            (
                generate_password_hash(new_password),
                user_id,
            ),
        )

        _audit(
            conn,
            user_id,
            "PASSWORD_CHANGE",
            user_id,
            "User changed their password.",
        )

        conn.commit()

        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def set_user_status(admin_id, user_id, is_active):
    """Activate or deactivate a Doctor or Staff account."""

    if is_active not in (0, 1):
        raise ValueError("Invalid account status.")

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        _require_admin(conn, admin_id)

        user = conn.execute(
            """
            SELECT username, role
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()

        if not user:
            raise ValueError("User does not exist.")

        if user["role"] not in {"Doctor", "Staff"}:
            raise PermissionError(
                "Cannot modify administrator status."
            )

        conn.execute(
            """
            UPDATE users
            SET is_active = ?,
                session_version = session_version + 1
            WHERE id = ?
            """,
            (is_active, user_id),
        )

        action = "ACTIVATE" if is_active else "DEACTIVATE"

        _audit(
            conn,
            admin_id,
            action,
            user_id,
            f"{action}: {user['username']}",
        )

        conn.commit()

        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_managed_users(admin_id):
    """Return accounts without exposing password hashes."""

    conn = get_connection()

    try:
        _require_admin(conn, admin_id)

        return conn.execute(
            """
            SELECT id, username, role, created_at,
                   is_active, must_change_password
            FROM users
            ORDER BY id DESC
            """
        ).fetchall()

    finally:
        conn.close()
