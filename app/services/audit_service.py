"""Q01 Append-only, SHA-256 hash-chained Audit Log & Error Log service."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.db.connection import get_connection, rows_to_dicts, transaction

GENESIS_HASH = "0" * 64


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _compute_entry_hash(
    prev_hash: str,
    event_time: str,
    user_id: int | None,
    username: str,
    user_role: str,
    action: str,
    entity_type: str,
    entity_id: str | None,
    outcome: str,
    details: str,
) -> str:
    payload = "|".join([
        prev_hash,
        event_time,
        "" if user_id is None else str(user_id),
        username,
        user_role,
        action,
        entity_type,
        "" if entity_id is None else str(entity_id),
        outcome,
        details,
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_audit_event(
    conn: sqlite3.Connection,
    *,
    action: str,
    entity_type: str,
    entity_id: str | int | None = None,
    user_id: int | None = None,
    username: str = "system",
    user_role: str = "SYSTEM",
    outcome: str = "SUCCESS",
    ip_address: str = "",
    details: str | dict | None = None,
) -> str:
    """Append a tamper-evident hash-chained audit record inside caller's connection."""
    event_time = _utc_now()
    detail_str = (
        json.dumps(details, sort_keys=True, ensure_ascii=False)
        if isinstance(details, dict)
        else (details or "")
    )
    ent_id = None if entity_id is None else str(entity_id)

    row = conn.execute("SELECT entry_hash FROM audit_logs ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = row["entry_hash"] if row else GENESIS_HASH

    entry_hash = _compute_entry_hash(
        prev_hash, event_time, user_id, username, user_role,
        action, entity_type, ent_id, outcome, detail_str,
    )
    conn.execute(
        """
        INSERT INTO audit_logs (
            event_time, user_id, username, user_role, action,
            entity_type, entity_id, outcome, ip_address, details,
            prev_hash, entry_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_time, user_id, username, user_role, action,
            entity_type, ent_id, outcome, ip_address, detail_str,
            prev_hash, entry_hash,
        ),
    )
    return entry_hash


def log_audit(
    db_path: str | Path,
    *,
    action: str,
    entity_type: str,
    entity_id: str | int | None = None,
    actor: dict | None = None,
    outcome: str = "SUCCESS",
    ip_address: str = "",
    details: str | dict | None = None,
) -> str:
    """Standalone helper writing a single atomic hash-chained audit record."""
    with transaction(db_path) as conn:
        return append_audit_event(
            conn,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            user_id=actor.get("id") if actor else None,
            username=actor.get("username", "anonymous") if actor else "system",
            user_role=actor.get("primary_role", "ANONYMOUS") if actor else "SYSTEM",
            outcome=outcome,
            ip_address=ip_address,
            details=details,
        )


def verify_audit_chain(db_path: str | Path) -> dict:
    """Recompute every SHA-256 link in audit_logs to detect any tampering."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id ASC").fetchall()

    expected_prev = GENESIS_HASH
    checked = 0
    for row in rows:
        checked += 1
        if row["prev_hash"] != expected_prev:
            return {
                "intact": False,
                "checked_entries": checked,
                "broken_at_id": row["id"],
                "reason": "prev_hash chain link mismatch",
            }
        recomputed = _compute_entry_hash(
            row["prev_hash"],
            row["event_time"],
            row["user_id"],
            row["username"],
            row["user_role"],
            row["action"],
            row["entity_type"],
            row["entity_id"],
            row["outcome"],
            row["details"] or "",
        )
        if recomputed != row["entry_hash"]:
            return {
                "intact": False,
                "checked_entries": checked,
                "broken_at_id": row["id"],
                "reason": "entry_hash payload mismatch (content tampered)",
            }
        expected_prev = row["entry_hash"]

    return {
        "intact": True,
        "checked_entries": checked,
        "broken_at_id": None,
        "latest_hash": expected_prev if checked > 0 else GENESIS_HASH,
    }


def list_audit_logs(
    db_path: str | Path,
    *,
    action: str | None = None,
    entity_type: str | None = None,
    outcome: str | None = None,
    username: str | None = None,
    limit: int = 100,
) -> list[dict]:
    clauses: list[str] = []
    params: list = []
    if action:
        clauses.append("action LIKE ?")
        params.append(f"%{action.strip().upper()}%")
    if entity_type:
        clauses.append("entity_type = ?")
        params.append(entity_type.strip().upper())
    if outcome:
        clauses.append("outcome = ?")
        params.append(outcome.strip().upper())
    if username:
        clauses.append("username LIKE ?")
        params.append(f"%{username.strip().lower()}%")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(min(max(int(limit), 1), 500))
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM audit_logs {where} ORDER BY id DESC LIMIT ?",
            params,
        ).fetchall()
    return rows_to_dicts(rows)


def record_system_error(
    db_path: str | Path,
    *,
    module: str,
    error: Exception,
    request_path: str = "",
    user_id: int | None = None,
    severity: str = "ERROR",
) -> str:
    """Persist a structured system error and return a safe user-facing correlation ID."""
    correlation_id = f"ERR-{uuid.uuid4().hex[:10].upper()}"
    stack_tail = "".join(traceback.format_exception(type(error), error, error.__traceback__))[-1500:]
    try:
        with transaction(db_path) as conn:
            conn.execute(
                """
                INSERT INTO system_error_logs (
                    correlation_id, occurred_at, severity, module, error_type,
                    message, stack_summary, request_path, user_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    correlation_id,
                    _utc_now(),
                    severity if severity in {"WARNING", "ERROR", "CRITICAL"} else "ERROR",
                    module[:80],
                    type(error).__name__,
                    str(error)[:500],
                    stack_tail,
                    request_path[:200],
                    user_id,
                ),
            )
    except Exception:
        # Never mask an outer exception if logging DB itself is temporarily locked
        pass
    return correlation_id


def list_error_logs(db_path: str | Path, limit: int = 100) -> list[dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT e.*, u.username
            FROM system_error_logs e
            LEFT JOIN users u ON u.id = e.user_id
            ORDER BY e.id DESC
            LIMIT ?
            """,
            (min(max(int(limit), 1), 300),),
        ).fetchall()
    return rows_to_dicts(rows)


def resolve_error_log(db_path: str | Path, error_id: int, actor: dict) -> dict:
    with transaction(db_path) as conn:
        row = conn.execute("SELECT * FROM system_error_logs WHERE id = ?", (error_id,)).fetchone()
        if row is None:
            from app.services.exceptions import NotFoundError
            raise NotFoundError("Error log record not found.")
        now = _utc_now()
        conn.execute(
            "UPDATE system_error_logs SET resolved = 1, resolved_at = ?, resolved_by = ? WHERE id = ?",
            (now, actor["id"], error_id),
        )
        append_audit_event(
            conn,
            action="ERROR_LOG_RESOLVE",
            entity_type="SYSTEM_ERROR_LOG",
            entity_id=row["correlation_id"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            details=f"Marked {row['correlation_id']} resolved",
        )
    return {"id": error_id, "resolved": True, "resolved_at": now}
