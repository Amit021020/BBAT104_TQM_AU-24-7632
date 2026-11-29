
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import uuid4


BASE_DIR = Path(__file__).resolve().parents[2]

DATABASE_PATH = BASE_DIR / "database" / "hospital.db"
BACKUP_DIR = BASE_DIR / "backups"


def create_backup():
    """Create a consistent SQLite database backup."""

    BACKUP_DIR.mkdir(
        parents=True,
        exist_ok=True,
        mode=0o700,
    )

    if not DATABASE_PATH.is_file():
        raise FileNotFoundError(
            "Database file not found."
        )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    unique_id = uuid4().hex[:8]

    backup_name = (
        f"hospital_backup_{timestamp}_{unique_id}.db"
    )

    backup_path = BACKUP_DIR / backup_name

    temporary_path = BACKUP_DIR / (
        backup_name + ".tmp"
    )

    source = None
    destination = None

    try:

        source = sqlite3.connect(
            DATABASE_PATH.as_uri() + "?mode=ro",
            uri=True,
            timeout=10,
        )

        destination = sqlite3.connect(
            temporary_path,
            timeout=10,
        )

        os.chmod(temporary_path, 0o600)

        source.backup(destination)

        integrity = destination.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                "Backup integrity verification failed."
            )

        destination.close()
        destination = None

        source.close()
        source = None

        temporary_path.replace(backup_path)

        return backup_path

    finally:

        if destination is not None:
            destination.close()

        if source is not None:
            source.close()

        if temporary_path.exists():
            temporary_path.unlink()


def get_backups():
    """Return available backups, newest first."""

    BACKUP_DIR.mkdir(
        parents=True,
        exist_ok=True,
        mode=0o700,
    )

    return sorted(
        (
            path
            for path in BACKUP_DIR.glob(
                "hospital_backup_*.db"
            )
            if path.is_file()
            and not path.is_symlink()
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )


def restore_backup(backup_path):
    """
    Restore a verified backup.

    Maintenance operation only.
    Stop the web application before calling this function.
    """

    backup_path = Path(backup_path).resolve()

    if backup_path.parent != BACKUP_DIR.resolve():
        raise ValueError(
            "Invalid backup location."
        )

    if not backup_path.is_file():
        raise FileNotFoundError(
            "Backup file not found."
        )

    if not DATABASE_PATH.is_file():
        raise FileNotFoundError(
            "Database file not found."
        )

    source = sqlite3.connect(
        backup_path.as_uri() + "?mode=ro",
        uri=True,
    )

    try:

        integrity = source.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                "Backup integrity verification failed."
            )

        # Preserve the current database before restoration.
        create_backup()

        destination = sqlite3.connect(
            DATABASE_PATH,
            timeout=10,
        )

        try:
            source.backup(destination)
        finally:
            destination.close()

        return True

    finally:
        source.close()
