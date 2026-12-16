"""Repository layer for Departments, Doctors, Schedules, Appointments, and Queue."""

from __future__ import annotations

import sqlite3

from app.db.connection import row_to_dict, rows_to_dicts


def list_departments(conn: sqlite3.Connection) -> list[dict]:
    return rows_to_dicts(conn.execute("SELECT * FROM departments WHERE is_active = 1 ORDER BY name").fetchall())


def list_doctors(conn: sqlite3.Connection, department_id: int | None = None) -> list[dict]:
    if department_id:
        rows = conn.execute(
            """
            SELECT d.*, dept.name AS department_name, dept.code AS department_code
            FROM doctors d
            JOIN departments dept ON dept.id = d.department_id
            WHERE d.is_active = 1 AND d.department_id = ?
            ORDER BY d.full_name
            """,
            (department_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT d.*, dept.name AS department_name, dept.code AS department_code
            FROM doctors d
            JOIN departments dept ON dept.id = d.department_id
            WHERE d.is_active = 1
            ORDER BY dept.name, d.full_name
            """
        ).fetchall()
    return rows_to_dicts(rows)


def get_doctor(conn: sqlite3.Connection, doctor_id: int) -> dict | None:
    return row_to_dict(
        conn.execute(
            """
            SELECT d.*, dept.name AS department_name, dept.code AS department_code
            FROM doctors d
            JOIN departments dept ON dept.id = d.department_id
            WHERE d.id = ?
            """,
            (doctor_id,),
        ).fetchone()
    )


def get_doctor_schedules(conn: sqlite3.Connection, doctor_id: int, day_of_week: int | None = None) -> list[dict]:
    if day_of_week is not None:
        rows = conn.execute(
            """
            SELECT * FROM doctor_schedules
            WHERE doctor_id = ? AND day_of_week = ? AND is_active = 1
            ORDER BY start_time
            """,
            (doctor_id, day_of_week),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT * FROM doctor_schedules
            WHERE doctor_id = ? AND is_active = 1
            ORDER BY day_of_week, start_time
            """,
            (doctor_id,),
        ).fetchall()
    return rows_to_dicts(rows)


def get_booked_slots(conn: sqlite3.Connection, doctor_id: int, appt_date: str) -> set[str]:
    rows = conn.execute(
        """
        SELECT slot_time FROM appointments
        WHERE doctor_id = ? AND appointment_date = ? AND status NOT IN ('CANCELLED', 'NO_SHOW')
        """,
        (doctor_id, appt_date),
    ).fetchall()
    return {r["slot_time"] for r in rows}


def list_appointments(
    conn: sqlite3.Connection,
    *,
    appt_date: str | None = None,
    doctor_id: int | None = None,
    patient_id: int | None = None,
    status: str | None = None,
    limit: int = 100,
) -> list[dict]:
    clauses: list[str] = []
    params: list = []
    if appt_date:
        clauses.append("a.appointment_date = ?")
        params.append(appt_date)
    if doctor_id:
        clauses.append("a.doctor_id = ?")
        params.append(doctor_id)
    if patient_id:
        clauses.append("a.patient_id = ?")
        params.append(patient_id)
    if status:
        clauses.append("a.status = ?")
        params.append(status.upper())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT a.*, p.uhid, p.full_name AS patient_name, p.phone AS patient_phone,
               d.full_name AS doctor_name, dept.name AS department_name, dept.code AS department_code,
               q.token_label, q.token_number, e.id AS encounter_id
        FROM appointments a
        JOIN patients p ON p.id = a.patient_id
        JOIN doctors d ON d.id = a.doctor_id
        JOIN departments dept ON dept.id = a.department_id
        LEFT JOIN queue_tokens q ON q.appointment_id = a.id
        LEFT JOIN encounters e ON e.appointment_id = a.id
        {where}
        ORDER BY a.appointment_date DESC, a.slot_time ASC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return rows_to_dicts(rows)


def list_queue(conn: sqlite3.Connection, queue_date: str, doctor_id: int | None = None) -> list[dict]:
    clauses = ["q.queue_date = ?"]
    params: list = [queue_date]
    if doctor_id:
        clauses.append("q.doctor_id = ?")
        params.append(doctor_id)
    rows = conn.execute(
        f"""
        SELECT q.*, a.status AS appointment_status, a.slot_time, a.chief_complaint,
               a.checked_in_at, a.consult_start_at,
               p.id AS patient_id, p.uhid, p.full_name AS patient_name, p.known_allergies,
               d.full_name AS doctor_name, dept.name AS department_name, dept.code AS department_code,
               e.id AS encounter_id
        FROM queue_tokens q
        JOIN appointments a ON a.id = q.appointment_id
        JOIN patients p ON p.id = a.patient_id
        JOIN doctors d ON d.id = q.doctor_id
        JOIN departments dept ON dept.id = q.department_id
        LEFT JOIN encounters e ON e.appointment_id = a.id
        WHERE {' AND '.join(clauses)}
        ORDER BY q.token_number ASC
        """,
        params,
    ).fetchall()
    return rows_to_dicts(rows)
