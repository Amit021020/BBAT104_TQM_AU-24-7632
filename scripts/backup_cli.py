"""CLI Backup, Verification & Restore Utility (Q01 Downtime/Contingency SOP)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import BaseConfig
from app.services.backup_service import (
    create_backup,
    list_backups,
    restore_from_backup,
    verify_backup_record,
)


def main():
    parser = argparse.ArgumentParser(description="CareCore HMS Q01 Backup & Recovery CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_bak = sub.add_parser("backup", help="Create a verified SQLite backup")
    p_bak.add_argument("--type", default="MANUAL", choices=["AUTO", "MANUAL"])
    p_bak.add_argument("--notes", default="CLI backup")

    sub.add_parser("list", help="List recorded backups")

    p_ver = sub.add_parser("verify", help="Verify backup checksum and SQLite integrity")
    p_ver.add_argument("backup_id", type=int)

    p_res = sub.add_parser("restore", help="Safely restore DB from a verified backup")
    p_res.add_argument("backup_id", type=int)
    p_res.add_argument("--reason", required=True, help="Mandatory justification")

    args = parser.parse_args()
    db_path = BaseConfig.DATABASE_PATH
    backup_dir = BaseConfig.BACKUP_DIR

    if args.cmd == "backup":
        res = create_backup(db_path, backup_dir, backup_type=args.type, notes=args.notes)
    elif args.cmd == "list":
        res = list_backups(db_path)
    elif args.cmd == "verify":
        res = verify_backup_record(db_path, args.backup_id)
    else:
        actor = {"id": None, "username": "cli-admin", "primary_role": "ADMIN"}
        res = restore_from_backup(db_path, backup_dir, args.backup_id, actor, reason=args.reason)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
