from app.services.reliable_operation_service import (
    execute_reliable_operation,
)
from app.database.db import get_connection


def create_bill(data, role="Admin", user_id=None):
    """Create a new bill."""

    def operation(connection):
        cursor = connection.execute(
            """
            INSERT INTO bills (
                patient_id,
                amount,
                payment_status,
                bill_date
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                data["patient_id"],
                data["amount"],
                data.get("payment_status", "Pending"),
                data["bill_date"],
            ),
        )

        return cursor.lastrowid

    result = execute_reliable_operation(
        operation=operation,
        role=role,
        permission="create_bills",
        module="bill",
        operation_name="create",
        data=data,
        user_id=user_id,
    )

    if not result["success"]:
        return result

    return result["result"]


def get_all_bills(role="Admin"):
    """Return all bills ordered by ID."""

    if role not in ("Admin", "Staff"):
        return {
            "success": False,
            "message": "User does not have permission to view bills.",
        }

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            SELECT *
            FROM bills
            ORDER BY id
            """
        )

        return cursor.fetchall()

    finally:
        connection.close()


def update_bill(
    bill_id,
    data,
    role="Admin",
    user_id=None,
):
    """Update an existing bill."""

    def operation(connection):
        cursor = connection.execute(
            """
            UPDATE bills
            SET
                patient_id = ?,
                amount = ?,
                payment_status = ?,
                bill_date = ?
            WHERE id = ?
            """,
            (
                data["patient_id"],
                data["amount"],
                data.get("payment_status", "Pending"),
                data["bill_date"],
                bill_id,
            ),
        )

        return cursor.rowcount > 0

    result = execute_reliable_operation(
        operation=operation,
        role=role,
        permission="update_bills",
        module="bill",
        operation_name="update",
        data=data,
        record_id=bill_id,
        user_id=user_id,
    )

    if not result["success"]:
        return result

    return result["result"]


def delete_bill(
    bill_id,
    role="Admin",
    user_id=None,
):
    """Delete a bill."""

    def operation(connection):
        cursor = connection.execute(
            """
            DELETE FROM bills
            WHERE id = ?
            """,
            (bill_id,),
        )

        return cursor.rowcount > 0

    result = execute_reliable_operation(
        operation=operation,
        role=role,
        permission="delete_bills",
        module="bill",
        operation_name="delete",
        record_id=bill_id,
        user_id=user_id,
        data=None,
    )

    if not result["success"]:
        return result

    return result["result"]

def get_bill_details(role="Admin", search="", status=""):
    """
    Retrieve billing records with patient details.
    Supports searching and payment status filtering.
    """

    if role not in ("Admin", "Staff"):
        return {
            "success": False,
            "message": "Permission denied.",
        }

    connection = get_connection()

    try:
        query = """
            SELECT
                b.id,
                b.patient_id,
                b.amount,
                b.payment_status,
                b.bill_date,
                p.name AS patient_name,
                p.patient_code
            FROM bills b
            INNER JOIN patients p
                ON b.patient_id = p.id
            WHERE 1 = 1
        """

        parameters = []

        if search:
            query += """
                AND (
                    p.name LIKE ?
                    OR p.patient_code LIKE ?
                    OR CAST(b.id AS TEXT) LIKE ?
                )
            """

            search_value = f"%{search}%"

            parameters.extend([search_value] * 3)

        if status:
            query += " AND b.payment_status = ?"
            parameters.append(status)

        query += """
            ORDER BY b.bill_date DESC, b.id DESC
        """

        return connection.execute(
            query,
            parameters,
        ).fetchall()

    finally:
        connection.close()


def get_billing_statistics(role="Admin"):
    """Return overall hospital billing statistics."""

    if role not in ("Admin", "Staff"):
        return {
            "success": False,
            "message": "Permission denied.",
        }

    connection = get_connection()

    try:
        row = connection.execute(
            """
            SELECT
                COUNT(*) AS total_bills,

                COALESCE(SUM(amount), 0)
                    AS total_billed,

                COALESCE(SUM(
                    CASE
                        WHEN payment_status = 'Paid'
                        THEN amount
                        ELSE 0
                    END
                ), 0) AS total_revenue,

                COALESCE(SUM(
                    CASE
                        WHEN payment_status = 'Pending'
                        THEN amount
                        ELSE 0
                    END
                ), 0) AS pending_amount,

                COUNT(
                    CASE
                        WHEN payment_status = 'Paid'
                        THEN 1
                    END
                ) AS paid_bills,

                COUNT(
                    CASE
                        WHEN payment_status = 'Pending'
                        THEN 1
                    END
                ) AS pending_bills

            FROM bills
            """
        ).fetchone()

        return {
            "total_bills": row["total_bills"],
            "total_billed": round(row["total_billed"], 2),
            "total_revenue": round(row["total_revenue"], 2),
            "pending_amount": round(row["pending_amount"], 2),
            "paid_bills": row["paid_bills"],
            "pending_bills": row["pending_bills"],
        }

    finally:
        connection.close()

def get_bill_by_id(bill_id, role="Admin"):
    """Retrieve a bill with its associated patient details."""

    if role not in ("Admin", "Staff"):
        return {
            "success": False,
            "message": "Permission denied.",
        }

    connection = get_connection()

    try:
        return connection.execute(
            """
            SELECT
                b.id,
                b.patient_id,
                b.amount,
                b.payment_status,
                b.bill_date,
                p.name AS patient_name,
                p.patient_code
            FROM bills b
            INNER JOIN patients p
                ON b.patient_id = p.id
            WHERE b.id = ?
            """,
            (bill_id,),
        ).fetchone()

    finally:
        connection.close()


def mark_bill_as_paid(bill_id, role="Admin", user_id=None):
    """Mark a pending bill as paid using reliable operations."""

    def operation(connection):

        cursor = connection.execute(
            """
            UPDATE bills
            SET payment_status = 'Paid'
            WHERE id = ?
            AND payment_status = 'Pending'
            """,
            (bill_id,),
        )

        return cursor.rowcount > 0

    result = execute_reliable_operation(
        operation=operation,
        role=role,
        permission="update_bills",
        module="bill",
        operation_name="update",
        record_id=bill_id,
        user_id=user_id,
        data=None,
    )

    if not result["success"]:
        return result

    return result["result"]
