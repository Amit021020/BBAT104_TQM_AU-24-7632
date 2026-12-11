from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

from app.database.db import get_connection


def hash_password(password):
    return generate_password_hash(password)

def create_user(data):
    conn = get_connection()

    try:
        role = data["role"]

        if role not in {"Admin", "Doctor", "Staff"}:
            raise ValueError("Invalid user role.")

        password_hash = hash_password(data["password"])

        must_change = int(role in {"Doctor", "Staff"})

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
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            (
                data["username"].strip(),
                password_hash,
                role,
                datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                data.get("is_active", 1),
                must_change,
            ),
        )

        user_id = cursor.lastrowid

        conn.commit()

        return user_id

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()
    conn = get_connection()
    cursor = conn.cursor()

    password_hash = hash_password(data["password"])

    cursor.execute(
        """
        INSERT INTO users
        (username, password_hash, role, created_at, is_active)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            data["username"],
            password_hash,
            data["role"],
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            data.get("is_active", 1),
        ),
    )

    user_id = cursor.lastrowid

    conn.commit()
    conn.close()

    return user_id


def get_all_users():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM users
        ORDER BY id
        """
    )

    users = cursor.fetchall()

    conn.close()

    return users


def update_user(user_id, data):
    conn = get_connection()

    try:
        role = data["role"]

        if role not in {"Admin", "Doctor", "Staff"}:
            raise ValueError("Invalid user role.")

        password_hash = hash_password(data["password"])

        must_change = int(role in {"Doctor", "Staff"})

        cursor = conn.execute(
            """
            UPDATE users
            SET username = ?,
                password_hash = ?,
                role = ?,
                is_active = ?,
                must_change_password = ?,
                session_version = session_version + 1
            WHERE id = ?
            """,
            (
                data["username"].strip(),
                password_hash,
                role,
                data.get("is_active", 1),
                must_change,
                user_id,
            ),
        )

        updated = cursor.rowcount > 0

        conn.commit()

        return updated

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()
    conn = get_connection()
    cursor = conn.cursor()

    password_hash = hash_password(data["password"])

    cursor.execute(
        """
        UPDATE users
        SET username = ?,
            password_hash = ?,
            role = ?,
            is_active = ?
        WHERE id = ?
        """,
        (
            data["username"],
            password_hash,
            data["role"],
            data.get("is_active", 1),
            user_id,
        ),
    )

    updated = cursor.rowcount > 0

    conn.commit()
    conn.close()

    return updated


def delete_user(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        DELETE FROM users
        WHERE id = ?
        """,
        (user_id,),
    )

    deleted = cursor.rowcount > 0

    conn.commit()
    conn.close()

    return deleted


def authenticate_user(username, password):
    """Authenticate an active user securely."""

    conn = get_connection()

    try:
        row = conn.execute(
            """
            SELECT id,
                   username,
                   password_hash,
                   role,
                   is_active,
                   must_change_password,
                   session_version
            FROM users
            WHERE username = ?
            """,
            (username.strip(),),
        ).fetchone()

        if row is None:
            return None

        if not row["is_active"]:
            return None

        if not check_password_hash(
            row["password_hash"],
            password,
        ):
            return None

        return {
            "id": row["id"],
            "username": row["username"],
            "role": row["role"],
            "must_change_password": row["must_change_password"],
            "session_version": row["session_version"],
        }

    finally:
        conn.close()

    """Authenticate an active user using the stored password hash."""

    conn = get_connection()

    try:
        row = conn.execute(
            """
            SELECT id, username, password_hash, role, is_active
            FROM users
            WHERE username = ?
            """,
            (username.strip(),),
        ).fetchone()

        if row is None:
            return None

        if not row["is_active"]:
            return None

        if not check_password_hash(row["password_hash"], password):
            return None

        return {
            "id": row["id"],
            "username": row["username"],
            "role": row["role"],
        }

    finally:
        conn.close()
