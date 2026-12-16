"""Standalone database initialization and synthetic seeding script."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import BaseConfig
from app.db.migrate import init_schema
from app.db.seed import seed_database
from app.services.backup_service import create_backup


def main():
    db_path = BaseConfig.DATABASE_PATH
    backup_dir = BaseConfig.BACKUP_DIR
    init_schema(db_path)
    seeded = seed_database(db_path)
    print(f"Database ready at {db_path} ({'seeded synthetic data' if seeded else 'already initialized'})")
    if seeded:
        bkp = create_backup(db_path, backup_dir, backup_type="AUTO", notes="Initial baseline backup after seed")
        print(f"Initial verified backup: {bkp['backup_filename']} (sha256={bkp['sha256_checksum'][:16]}...)")


if __name__ == "__main__":
    main()
