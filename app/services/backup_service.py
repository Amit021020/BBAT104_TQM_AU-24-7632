"""Q01 Auto-Backup, SHA-256 Checksum Integrity Verification & Safe Restore Service."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from app.db.connection import get_connection, rows_to_dicts, transaction
from app.services.audit_service import append_audit_event
from app.services.exceptions import IntegrityRecoveryError, NotFoundError, ValidationError


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sqlite_integrity(db_path: Path) -> tuple[bool, str]:
    """Run SQLite PRAGMA integrity_check on a database or backup file."""
    if not db_path.exists():
        return False, "File does not exist"
    try:
        conn = sqlite3.connect(str(db_path), timeout=5.0)
        try:
            row = conn.execute("PRAGMA integrity_check;").fetchone()
            result = row[0] if row else "no result"
            return (result == "ok"), str(result)
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        return False, f"SQLite error: {exc}"


def _restrict_permissions(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def create_backup(
    db_path: str | Path,
    backup_dir: str | Path,
    *,
    backup_type: str = "MANUAL",
    actor: dict | None = None,
    notes: str = "",
    retention_count: int = 14,
) -> dict:
    """Create a consistent SQLite online backup with SHA-256 checksum and integrity check."""
    src_path = Path(db_path)
    out_dir = Path(backup_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not src_path.exists():
        raise NotFoundError("Source database file does not exist.")

    stamp = _utc_now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"carecore_{backup_type.lower()}_{stamp}.db"
    dest_path = out_dir / filename
    sidecar = out_dir / f"{filename}.sha256"

    # Use SQLite online backup API so WAL transactions remain consistent
    src_conn = sqlite3.connect(str(src_path), timeout=15.0)
    dst_conn = sqlite3.connect(str(dest_path), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    _restrict_permissions(dest_path)
    ok, check_msg = verify_sqlite_integrity(dest_path)
    checksum = _sha256_file(dest_path)
    sidecar.write_text(f"{checksum}  {filename}\n", encoding="utf-8")
    _restrict_permissions(sidecar)
    size_bytes = dest_path.stat().st_size
    status = "VERIFIED" if ok else "FAILED"
    now_iso = _utc_iso()

    with transaction(src_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO backup_logs (
                backup_filename, backup_path, backup_type, size_bytes,
                sha256_checksum, integrity_status, notes, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                filename, str(dest_path), backup_type, size_bytes,
                checksum, status, notes or check_msg, actor["id"] if actor else None, now_iso,
            ),
        )
        log_id = cur.lastrowid
        append_audit_event(
            conn,
            action=f"BACKUP_{backup_type}",
            entity_type="BACKUP",
            entity_id=filename,
            user_id=actor["id"] if actor else None,
            username=actor["username"] if actor else "scheduler",
            user_role=actor["primary_role"] if actor else "SYSTEM",
            outcome="SUCCESS" if ok else "FAILED",
            details={"size_bytes": size_bytes, "sha256": checksum[:16] + "...", "integrity": check_msg},
        )

    _prune_old_backups(out_dir, retention_count)
    return {
        "id": log_id,
        "backup_filename": filename,
        "backup_path": str(dest_path),
        "backup_type": backup_type,
        "size_bytes": size_bytes,
        "sha256_checksum": checksum,
        "integrity_status": status,
        "integrity_message": check_msg,
        "created_at": now_iso,
    }


def _prune_old_backups(backup_dir: Path, keep_count: int) -> None:
    """Prune oldest AUTO backup files beyond retention limit (never remove PRE_RESTORE snapshots automatically)."""
    if keep_count <= 0:
        return
    auto_files = sorted(
        [p for p in backup_dir.glob("carecore_auto_*.db") if p.is_file()],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for stale in auto_files[keep_count:]:
        sidecar = backup_dir / f"{stale.name}.sha256"
        try:
            stale.unlink(missing_ok=True)
            sidecar.unlink(missing_ok=True)
        except OSError:
            pass


def verify_backup_record(db_path: str | Path, backup_id: int) -> dict:
    """Verify an existing backup file against its stored SHA-256 checksum & PRAGMA integrity."""
    with get_connection(db_path) as conn:
        rec = conn.execute("SELECT * FROM backup_logs WHERE id = ?", (backup_id,)).fetchone()
    if rec is None:
        raise NotFoundError("Backup record not found.")

    file_path = Path(rec["backup_path"])
    if not file_path.exists():
        return {"id": backup_id, "valid": False, "reason": "Backup file missing on disk"}

    actual_hash = _sha256_file(file_path)
    hash_ok = actual_hash == rec["sha256_checksum"]
    sqlite_ok, msg = verify_sqlite_integrity(file_path)
    return {
        "id": backup_id,
        "backup_filename": rec["backup_filename"],
        "valid": bool(hash_ok and sqlite_ok),
        "checksum_match": hash_ok,
        "expected_checksum": rec["sha256_checksum"],
        "actual_checksum": actual_hash,
        "sqlite_integrity": msg,
    }


def restore_from_backup(
    db_path: str | Path,
    backup_dir: str | Path,
    backup_id: int,
    actor: dict,
    *,
    reason: str = "",
) -> dict:
    """Safely restore SQLite DB from a verified backup after saving a PRE_RESTORE snapshot."""
    target_path = Path(db_path)
    if not reason or len(reason.strip()) < 5:
        raise ValidationError("Provide a restore justification (minimum 5 characters).")

    verification = verify_backup_record(target_path, backup_id)
    if not verification["valid"]:
        raise IntegrityRecoveryError(
            "Restore blocked: backup failed checksum or SQLite integrity verification.",
            details=verification,
        )

    with get_connection(target_path) as conn:
        rec = conn.execute("SELECT * FROM backup_logs WHERE id = ?", (backup_id,)).fetchone()
    backup_file = Path(rec["backup_path"])

    # Safety net: capture current DB state before overwriting
    pre_snapshot = create_backup(
        target_path,
        backup_dir,
        backup_type="PRE_RESTORE",
        actor=actor,
        notes=f"Auto safety snapshot before restoring {rec['backup_filename']}",
        retention_count=0,
    )

    # Restore via SQLite online backup API (safe with WAL mode)
    src_conn = sqlite3.connect(str(backup_file), timeout=15.0)
    dst_conn = sqlite3.connect(str(target_path), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    ok, msg = verify_sqlite_integrity(target_path)
    if not ok:
        # Roll back immediately from pre-restore snapshot
        rb_src = sqlite3.connect(pre_snapshot["backup_path"], timeout=15.0)
        rb_dst = sqlite3.connect(str(target_path), timeout=15.0)
        try:
            rb_src.backup(rb_dst)
        finally:
            rb_dst.close()
            rb_src.close()
        raise IntegrityRecoveryError(f"Post-restore integrity check failed ({msg}); rolled back automatically.")

    with transaction(target_path) as conn:
        append_audit_event(
            conn,
            action="DATABASE_RESTORE",
            entity_type="BACKUP",
            entity_id=rec["backup_filename"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            outcome="SUCCESS",
            details={
                "restored_from": rec["backup_filename"],
                "pre_restore_snapshot": pre_snapshot["backup_filename"],
                "reason": reason.strip(),
            },
        )
        # Ensure restored DB also notes the restore log cleanly
        conn.execute(
            """
            INSERT OR IGNORE INTO backup_logs (
                backup_filename, backup_path, backup_type, size_bytes,
                sha256_checksum, integrity_status, notes, created_by, created_at
            ) VALUES (?, ?, 'RESTORE', ?, ?, 'RESTORED', ?, ?, ?)
            """,
            (
                f"restore_event_{_utc_now().strftime('%Y%m%d_%H%M%S_%f')}",
                str(backup_file),
                rec["size_bytes"],
                rec["sha256_checksum"],
                f"Restored from {rec['backup_filename']}: {reason.strip()}",
                actor["id"],
                _utc_iso(),
            ),
        )

    return {
        "restored": True,
        "source_backup": rec["backup_filename"],
        "pre_restore_snapshot": pre_snapshot["backup_filename"],
        "post_restore_integrity": msg,
    }


def list_backups(db_path: str | Path, limit: int = 50) -> list[dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT b.*, u.username AS created_by_name
            FROM backup_logs b
            LEFT JOIN users u ON u.id = b.created_by
            ORDER BY b.id DESC
            LIMIT ?
            """,
            (min(max(int(limit), 1), 200),),
        ).fetchall()
    items = rows_to_dicts(rows)
    for item in items:
        item["file_exists"] = Path(item["backup_path"]).exists()
    return items


class AutoBackupScheduler:
    """Lightweight background daemon performing periodic verified SQLite backups."""

    def __init__(self, db_path: Path, backup_dir: Path, interval_minutes: int = 30, retention_count: int = 14):
        self.db_path = Path(db_path)
        self.backup_dir = Path(backup_dir)
        self.interval_seconds = max(60, int(interval_minutes) * 60)
        self.retention_count = retention_count
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="carecore-auto-backup")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _run(self) -> None:
        while not self._stop_event.wait(self.interval_seconds):
            try:
                if self.db_path.exists():
                    create_backup(
                        self.db_path,
                        self.backup_dir,
                        backup_type="AUTO",
                        notes="Scheduled automated Q01 backup",
                        retention_count=self.retention_count,
                    )
            except Exception:
                # Keep daemon alive across transient locks
                time.sleep(5)
