"""Idempotent SQLite schema initialization and migration runner."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.db.connection import connect_db

SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"
CURRENT_VERSION = "001_initial_carecore_hms_schema"


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def init_schema(db_path: str | Path) -> None:
    """Create database tables, indexes, and triggers idempotently."""
    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    conn = connect_db(db_path)
    try:
        conn.executescript(sql)
        cur = conn.execute(
            "SELECT version FROM schema_migrations WHERE version = ?",
            (CURRENT_VERSION,),
        )
        if cur.fetchone() is None:
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
                (
                    CURRENT_VERSION,
                    utc_now_iso(),
                    "Normalized 3NF OPD schema with Q01 audit immutability triggers & slot locks",
                ),
            )
            conn.commit()
    finally:
        conn.close()
