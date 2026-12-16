"""Repository layer for Clinical Encounters, Lab Orders, Billing, and Quality."""

from __future__ import annotations

import sqlite3

from app.db.connection import row_to_dict, rows_to_dicts


def list_medicines(conn: sqlite3.Connection) -> list[dict]:
    return rows_to_dicts(conn.execute("SELECT * FROM medicines WHERE is_active = 1 ORDER BY generic_name").fetchall())


def list_service_catalog(conn: sqlite3.Connection) -> list[dict]:
    return rows_to_dicts(conn.execute("SELECT * FROM service_catalog WHERE is_active = 1 ORDER BY category, name").fetchall())


def list_lab_test_catalog(conn: sqlite3.Connection) -> list[dict]:
    return rows_to_dicts(conn.execute("SELECT * FROM lab_test_catalog WHERE is_active = 1 ORDER BY category, name").fetchall())


def list_encounters(conn: sqlite3.Connection, *, doctor_id: int | None = None, limit: int = 50) -> list[dict]:
    clauses: list[str] = []
    params: list = []
    if doctor_id:
        clauses.append("e.doctor_id = ?")
        params.append(doctor_id)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT e.*, p.uhid, p.full_name AS patient_name, p.known_allergies, p.gender, p.dob,
               d.full_name AS doctor_name, dept.name AS department_name,
               a.appointment_date, a.slot_time
        FROM encounters e
        JOIN patients p ON p.id = e.patient_id
        JOIN doctors d ON d.id = e.doctor_id
        JOIN departments dept ON dept.id = e.department_id
        LEFT JOIN appointments a ON a.id = e.appointment_id
        {where}
        ORDER BY e.id DESC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return rows_to_dicts(rows)


def get_encounter_full(conn: sqlite3.Connection, encounter_id: int) -> dict | None:
    enc = row_to_dict(
        conn.execute(
            """
            SELECT e.*, p.uhid, p.full_name AS patient_name, p.known_allergies, p.dob, p.gender, p.phone,
                   d.full_name AS doctor_name, dept.name AS department_name, dept.code AS department_code
            FROM encounters e
            JOIN patients p ON p.id = e.patient_id
            JOIN doctors d ON d.id = e.doctor_id
            JOIN departments dept ON dept.id = e.department_id
            WHERE e.id = ?
            """,
            (encounter_id,),
        ).fetchone()
    )
    if enc is None:
        return None
    enc["vitals"] = rows_to_dicts(
        conn.execute("SELECT * FROM vitals WHERE encounter_id = ? ORDER BY recorded_at DESC", (encounter_id,)).fetchall()
    )
    enc["diagnoses"] = rows_to_dicts(
        conn.execute("SELECT * FROM diagnoses WHERE encounter_id = ? ORDER BY recorded_at DESC", (encounter_id,)).fetchall()
    )
    rxs = rows_to_dicts(
        conn.execute("SELECT * FROM prescriptions WHERE encounter_id = ? ORDER BY issued_at DESC", (encounter_id,)).fetchall()
    )
    for rx in rxs:
        rx["items"] = rows_to_dicts(
            conn.execute(
                """
                SELECT pi.*, m.generic_name, m.brand_name, m.strength, m.form, m.allergy_group
                FROM prescription_items pi
                JOIN medicines m ON m.id = pi.medicine_id
                WHERE pi.prescription_id = ?
                """,
                (rx["id"],),
            ).fetchall()
        )
    enc["prescriptions"] = rxs
    enc["lab_orders"] = list_lab_orders(conn, encounter_id=encounter_id)
    enc["follow_ups"] = rows_to_dicts(
        conn.execute("SELECT * FROM follow_ups WHERE encounter_id = ? ORDER BY follow_up_date ASC", (encounter_id,)).fetchall()
    )
    return enc


def list_bills(conn: sqlite3.Connection, *, patient_id: int | None = None, status: str | None = None, limit: int = 80) -> list[dict]:
    clauses: list[str] = []
    params: list = []
    if patient_id:
        clauses.append("b.patient_id = ?")
        params.append(patient_id)
    if status:
        clauses.append("b.status = ?")
        params.append(status.upper())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    bills = rows_to_dicts(
        conn.execute(
            f"""
            SELECT b.*, p.uhid, p.full_name AS patient_name, p.phone AS patient_phone
            FROM bills b
            JOIN patients p ON p.id = b.patient_id
            {where}
            ORDER BY b.id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    )
    for b in bills:
        b["items"] = rows_to_dicts(
            conn.execute("SELECT * FROM bill_items WHERE bill_id = ? ORDER BY id ASC", (b["id"],)).fetchall()
        )
        b["payments"] = rows_to_dicts(
            conn.execute("SELECT * FROM payments WHERE bill_id = ? ORDER BY paid_at DESC", (b["id"],)).fetchall()
        )
        b["balance_due"] = round(max(0.0, float(b["total_amount"]) - float(b["paid_amount"])), 2)
    return bills


def list_lab_orders(
    conn: sqlite3.Connection,
    *,
    encounter_id: int | None = None,
    patient_id: int | None = None,
    status: str | None = None,
    released_only: bool = False,
    limit: int = 80,
) -> list[dict]:
    clauses: list[str] = []
    params: list = []
    if encounter_id:
        clauses.append("lo.encounter_id = ?")
        params.append(encounter_id)
    if patient_id:
        clauses.append("lo.patient_id = ?")
        params.append(patient_id)
    if status:
        clauses.append("lo.status = ?")
        params.append(status.upper())
    if released_only:
        clauses.append("lo.status = 'RELEASED'")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    orders = rows_to_dicts(
        conn.execute(
            f"""
            SELECT lo.*, p.uhid, p.full_name AS patient_name, d.full_name AS doctor_name,
                   b.bill_number, b.status AS bill_status, b.total_amount AS bill_total,
                   b.paid_amount AS bill_paid, u.username AS verified_by_name
            FROM lab_orders lo
            JOIN patients p ON p.id = lo.patient_id
            JOIN doctors d ON d.id = lo.doctor_id
            LEFT JOIN bills b ON b.id = lo.bill_id
            LEFT JOIN users u ON u.id = lo.verified_by
            {where}
            ORDER BY lo.id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    )
    for lo in orders:
        lo["items"] = rows_to_dicts(
            conn.execute(
                """
                SELECT loi.*, t.sample_type, t.unit, t.ref_min, t.ref_max, t.target_tat_min,
                       lr.id AS result_id, lr.result_value, lr.numeric_value, lr.flag,
                       lr.remarks, lr.entered_at, lr.verified_at, lr.amendment_count
                FROM lab_order_items loi
                JOIN lab_test_catalog t ON t.id = loi.lab_test_id
                LEFT JOIN lab_results lr ON lr.lab_order_item_id = loi.id
                WHERE loi.lab_order_id = ?
                """,
                (lo["id"],),
            ).fetchall()
        )
    return orders
