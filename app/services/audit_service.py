
from datetime import datetime

from app.database.db import get_connection


def create_audit_log(
    action,
    module,
    record_id=None,
    description=None,
    user_id=None,
    connection=None,
):
    """Create an audit log within an optional transaction."""

    owns_connection = connection is None

    conn = (
        get_connection()
        if owns_connection
        else connection
    )

    try:

        cursor = conn.execute(
            """
            INSERT INTO audit_logs (
                user_id,
                action,
                module,
                record_id,
                description,
                timestamp
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                action,
                module,
                record_id,
                description,
                datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
            ),
        )

        log_id = cursor.lastrowid

        if owns_connection:
            conn.commit()

        return log_id

    except Exception:

        if owns_connection:
            conn.rollback()

        raise

    finally:

        if owns_connection:
            conn.close()


def get_all_audit_logs():
    """Retrieve all audit records."""

    conn = get_connection()

    try:

        return conn.execute(
            """
            SELECT *
            FROM audit_logs
            ORDER BY id
            """
        ).fetchall()

    finally:
        conn.close()


def get_logs_by_module(module):
    """Retrieve audit records for a particular module."""

    conn = get_connection()

    try:

        return conn.execute(
            """
            SELECT *
            FROM audit_logs
            WHERE module = ?
            ORDER BY id
            """,
            (module,),
        ).fetchall()

    finally:
        conn.close()
