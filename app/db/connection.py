"""SQLite connection management with WAL mode, foreign keys, and atomic transactions."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

# Serialize writes gracefully in multi-threaded dev/test concurrency
_DB_WRITE_LOCK = threading.RLock()


def connect_db(db_path: str | Path) -> sqlite3.Connection:
    """Open a configured SQLite connection with integrity PRAGMAs enabled."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


@contextmanager
def get_connection(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Yield a short-lived SQLite connection that closes cleanly."""
    conn = connect_db(db_path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Execute work inside an atomic BEGIN IMMEDIATE transaction with auto-rollback.

    Guarantees Q01 Error Recovery: partial multi-table mutations never persist
    when an exception or validation failure occurs mid-operation.
    """
    with _DB_WRITE_LOCK:
        conn = connect_db(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            yield conn
            conn.commit()
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict]:
    """Convert SQLite Row objects into plain dictionaries."""
    return [dict(r) for r in rows]


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    """Convert a single SQLite Row object into a dictionary, or None."""
    return dict(row) if row is not None else None
