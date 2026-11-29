from app.services.reliable_operation_service import (
    execute_reliable_operation,
)
from app.database.db import get_connection


def create_medical_record(data, role="Admin", user_id=None):
    """Create a new medical record."""

    def operation(connection):
        cursor = connection.execute(
            """
            INSERT INTO medical_records (
                patient_id,
                doctor_id,
                diagnosis,
                prescription,
                notes,
                record_date
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                data["patient_id"],
                data["doctor_id"],
                data["diagnosis"],
                data.get("prescription"),
                data.get("notes"),
                data["record_date"],
            ),
        )

        return cursor.lastrowid

    result = execute_reliable_operation(
        operation=operation,
        role=role,
        permission="create_medical_records",
        module="medical_record",
        operation_name="create",
        data=data,
        user_id=user_id,
    )

    if not result["success"]:
        return result

    return result["result"]


def get_all_medical_records(role="Admin"):
    """Return all medical records ordered by ID."""

    if role not in ("Admin", "Doctor"):
        return {
            "success": False,
            "message": (
                "User does not have permission "
                "to view medical records."
            ),
        }

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            SELECT *
            FROM medical_records
            ORDER BY id
            """
        )

        return cursor.fetchall()

    finally:
        connection.close()


def update_medical_record(
    record_id,
    data,
    role="Admin",
    user_id=None,
):
    """Update an existing medical record."""

    def operation(connection):
        cursor = connection.execute(
            """
            UPDATE medical_records
            SET
                patient_id = ?,
                doctor_id = ?,
                diagnosis = ?,
                prescription = ?,
                notes = ?,
                record_date = ?
            WHERE id = ?
            """,
            (
                data["patient_id"],
                data["doctor_id"],
                data["diagnosis"],
                data.get("prescription"),
                data.get("notes"),
                data["record_date"],
                record_id,
            ),
        )

        return cursor.rowcount > 0

    result = execute_reliable_operation(
        operation=operation,
        role=role,
        permission="update_medical_records",
        module="medical_record",
        operation_name="update",
        data=data,
        record_id=record_id,
        user_id=user_id,
    )

    if not result["success"]:
        return result

    return result["result"]


def delete_medical_record(
    record_id,
    role="Admin",
    user_id=None,
):
    """Delete a medical record."""

    def operation(connection):
        cursor = connection.execute(
            """
            DELETE FROM medical_records
            WHERE id = ?
            """,
            (record_id,),
        )

        return cursor.rowcount > 0

    result = execute_reliable_operation(
        operation=operation,
        role=role,
        permission="delete_medical_records",
        module="medical_record",
        operation_name="delete",
        record_id=record_id,
        user_id=user_id,
        data=None,
    )

    if not result["success"]:
        return result

    return result["result"]

def get_medical_record_details(role="Admin", search=""):
    """
    Retrieve medical records with patient and doctor names.
    """

    if role not in ("Admin", "Doctor"):
        return {
            "success": False,
            "message": "Permission denied.",
        }

    connection = get_connection()

    try:
        query = """
            SELECT
                mr.id,
                mr.patient_id,
                mr.doctor_id,
                mr.diagnosis,
                mr.prescription,
                mr.notes,
                mr.record_date,
                p.name AS patient_name,
                d.name AS doctor_name
            FROM medical_records mr
            INNER JOIN patients p
                ON mr.patient_id = p.id
            INNER JOIN doctors d
                ON mr.doctor_id = d.id
            WHERE 1 = 1
        """

        parameters = []

        if search:
            query += """
                AND (
                    p.name LIKE ?
                    OR d.name LIKE ?
                    OR mr.diagnosis LIKE ?
                )
            """

            search_value = f"%{search}%"
            parameters.extend([search_value] * 3)

        query += """
            ORDER BY mr.record_date DESC, mr.id DESC
        """

        return connection.execute(
            query,
            parameters,
        ).fetchall()

    finally:
        connection.close()

def get_medical_record_by_id(record_id, role="Admin"):
    """
    Retrieve one medical record with patient and doctor names.
    """

    if role not in ("Admin", "Doctor"):
        return {
            "success": False,
            "message": "Permission denied.",
        }

    connection = get_connection()

    try:
        return connection.execute(
            """
            SELECT
                mr.id,
                mr.patient_id,
                mr.doctor_id,
                mr.diagnosis,
                mr.prescription,
                mr.notes,
                mr.record_date,
                p.name AS patient_name,
                d.name AS doctor_name
            FROM medical_records mr
            JOIN patients p ON p.id = mr.patient_id
            JOIN doctors d ON d.id = mr.doctor_id
            WHERE mr.id = ?
            """,
            (record_id,),
        ).fetchone()

    finally:
        connection.close()

def get_patient_medical_history(patient_id, role="Admin"):
    """
    Retrieve a patient's medical records in reverse
    chronological order.
    """

    if role not in ("Admin", "Doctor"):
        return {
            "success": False,
            "message": "Permission denied.",
        }

    connection = get_connection()

    try:
        records = connection.execute(
            """
            SELECT
                mr.id,
                mr.patient_id,
                mr.doctor_id,
                mr.diagnosis,
                mr.prescription,
                mr.notes,
                mr.record_date,
                d.name AS doctor_name
            FROM medical_records mr
            INNER JOIN doctors d
                ON mr.doctor_id = d.id
            WHERE mr.patient_id = ?
            ORDER BY mr.record_date DESC, mr.id DESC
            """,
            (patient_id,),
        ).fetchall()

        return records

    finally:
        connection.close()
