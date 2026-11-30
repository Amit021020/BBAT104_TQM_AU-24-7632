
import logging

from app.database.db import get_connection


logger = logging.getLogger(__name__)


def run_database_operation(operation, *args):
    """Execute a database operation with rollback protection."""

    conn = None

    try:

        conn = get_connection()

        result = operation(conn, *args)

        conn.commit()

        return {
            "success": True,
            "result": result,
            "error": None,
        }

    except Exception:

        if conn is not None:

            try:
                conn.rollback()

            except Exception:
                logger.exception(
                    "Database rollback failed."
                )

        logger.exception(
            "Database operation failed."
        )

        return {
            "success": False,
            "result": None,
            "error": "Database operation failed.",
        }

    finally:

        if conn is not None:
            conn.close()


def handle_database_error(error):
    """Return a safe database error response."""

    logger.error(
        "Database error: %s",
        error,
    )

    return {
        "success": False,
        "message": "Database operation failed.",
        "error": "Database operation failed.",
    }
