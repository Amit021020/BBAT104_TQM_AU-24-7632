
from datetime import datetime

from app.database.db import get_connection

from app.services.backup_service import get_backups

from app.services.role_service import (
    get_all_roles,
    get_permissions,
    has_permission,
)


def get_backup_details(role):

    if not has_permission(role, "create_backups"):
        raise PermissionError("Permission denied.")

    backups = []

    for path in get_backups():

        try:
            metadata = path.stat()

            backups.append({
                "name": path.name,
                "size_kb": round(
                    metadata.st_size / 1024, 2
                ),
                "created_at": datetime.fromtimestamp(
                    metadata.st_mtime
                ).strftime("%Y-%m-%d %H:%M:%S"),
            })

        except FileNotFoundError:
            continue

    return backups


def get_reliability_statistics(role):

    if not has_permission(role, "view_audit_logs"):
        raise PermissionError("Permission denied.")

    backups = get_backup_details(role)

    connection = get_connection()

    try:

        row = connection.execute(
            """
            SELECT
                COUNT(*) AS total_logs,

                COUNT(
                    CASE
                        WHEN action = 'FAILED'
                        THEN 1
                    END
                ) AS failed_operations

            FROM audit_logs
            """
        ).fetchone()

        total_users = connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        return {
            "total_backups": len(backups),

            "backup_size_mb": round(
                sum(
                    backup["size_kb"]
                    for backup in backups
                ) / 1024,
                2,
            ),

            "latest_backup": (
                backups[0]["created_at"]
                if backups
                else "No backups available"
            ),

            "total_logs": row["total_logs"],

            "failed_operations": row[
                "failed_operations"
            ],

            "total_users": total_users,

            "total_roles": len(get_all_roles()),

            "quality_goals": 5,
        }

    finally:
        connection.close()


def get_filtered_audit_logs(
    role,
    module="",
    action="",
    search="",
    limit=100,
):

    if not has_permission(role, "view_audit_logs"):
        raise PermissionError("Permission denied.")

    connection = get_connection()

    try:

        query = """
            SELECT
                id,
                user_id,
                action,
                module,
                record_id,
                description,
                timestamp
            FROM audit_logs
            WHERE 1 = 1
        """

        parameters = []

        if module:
            query += " AND module = ?"
            parameters.append(module)

        if action:
            query += " AND action = ?"
            parameters.append(action)

        if search:

            query += """
                AND (
                    description LIKE ?
                    OR CAST(record_id AS TEXT) LIKE ?
                    OR CAST(user_id AS TEXT) LIKE ?
                )
            """

            value = f"%{search}%"

            parameters.extend([value] * 3)

        query += """
            ORDER BY id DESC
            LIMIT ?
        """

        parameters.append(
            max(1, min(int(limit), 500))
        )

        return connection.execute(
            query,
            parameters,
        ).fetchall()

    finally:
        connection.close()


def get_audit_filter_options(role):

    if not has_permission(role, "view_audit_logs"):
        raise PermissionError("Permission denied.")

    connection = get_connection()

    try:

        modules = connection.execute(
            """
            SELECT DISTINCT module
            FROM audit_logs
            ORDER BY module
            """
        ).fetchall()

        actions = connection.execute(
            """
            SELECT DISTINCT action
            FROM audit_logs
            ORDER BY action
            """
        ).fetchall()

        return {
            "modules": [
                row["module"] for row in modules
            ],
            "actions": [
                row["action"] for row in actions
            ],
        }

    finally:
        connection.close()


def get_role_permission_details(role):

    if not has_permission(role, "manage_users"):
        raise PermissionError("Permission denied.")

    return [
        {
            "role": name,
            "permissions": sorted(
                get_permissions(name)
            ),
        }
        for name in get_all_roles()
    ]
