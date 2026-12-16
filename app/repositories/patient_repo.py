"""Repository layer for Patients & Identifiers (parameterized SQL only)."""

from __future__ import annotations

import sqlite3

from app.db.connection import row_to_dict, rows_to_dicts


def find_potential_duplicates(conn: sqlite3.Connection, *, phone: str, full_name: str, dob: str, abha_id: str | None) -> list[dict]:
    """Match existing patients by phone, exact/similar name+DOB, or ABHA ID."""
    lower_name = full_name.strip().lower()
    first_token = lower_name.split()[0] if lower_name else ""
    clauses = ["phone = ?", "(LOWER(full_name) = ? AND dob = ?)"]
    params: list = [phone, lower_name, dob]
    if first_token and len(first_token) >= 3:
        clauses.append("(LOWER(full_name) LIKE ? AND dob = ?)")
        params.append(f"{first_token}%", )
        params.append(dob)
    if abha_id:
        clauses.append("abha_id = ?")
        params.append(abha_id)
    sql = f"""
        SELECT id, uhid, full_name, dob, gender, phone, abha_id, created_at
        FROM patients
        WHERE {' OR '.join(clauses)}
        ORDER BY id DESC LIMIT 10
    """
    return rows_to_dicts(conn.execute(sql, params).fetchall())


def next_uhid_sequence(conn: sqlite3.Connection, year: int) -> int:
    prefix = f"UHID-{year}-%"
    row = conn.execute(
        "SELECT uhid FROM patients WHERE uhid LIKE ? ORDER BY id DESC LIMIT 1",
        (prefix,),
    ).fetchone()
    if row is None:
        return 1
    try:
        return int(row["uhid"].split("-")[-1]) + 1
    except ValueError:
        return int(conn.execute("SELECT COUNT(*) AS cnt FROM patients").fetchone()["cnt"]) + 1


def search_patients(conn: sqlite3.Connection, query: str = "", limit: int = 50) -> list[dict]:
    q = query.strip()
    if q:
        like = f"%{q}%"
        rows = conn.execute(
            """
            SELECT * FROM patients
            WHERE uhid LIKE ? OR full_name LIKE ? OR phone LIKE ? OR COALESCE(abha_id, '') LIKE ?
            ORDER BY id DESC LIMIT ?
            """,
            (like, like, like, like, limit),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM patients ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return rows_to_dicts(rows)


def get_patient_by_id(conn: sqlite3.Connection, patient_id: int) -> dict | None:
    return row_to_dict(conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone())


def get_patient_timeline_rows(conn: sqlite3.Connection, patient_id: int) -> dict:
    appointments = rows_to_dicts(
        conn.execute(
            """
            SELECT a.*, d.full_name AS doctor_name, dept.name AS department_name,
                   q.token_label
            FROM appointments a
            JOIN doctors d ON d.id = a.doctor_id
            JOIN departments dept ON dept.id = a.department_id
            LEFT JOIN queue_tokens q ON q.appointment_id = a.id
            WHERE a.patient_id = ?
            ORDER BY a.appointment_date DESC, a.slot_time DESC
            """,
            (patient_id,),
        ).fetchall()
    )
    encounters = rows_to_dicts(
        conn.execute(
            """
            SELECT e.*, d.full_name AS doctor_name, dept.name AS department_name
            FROM encounters e
            JOIN doctors d ON d.id = e.doctor_id
            JOIN departments dept ON dept.id = e.department_id
            WHERE e.patient_id = ?
            ORDER BY e.started_at DESC
            """,
            (patient_id,),
        ).fetchall()
    )
    vitals = rows_to_dicts(
        conn.execute(
            """
            SELECT v.*, e.started_at AS encounter_date
            FROM vitals v
            JOIN encounters e ON e.id = v.encounter_id
            WHERE e.patient_id = ?
            ORDER BY v.recorded_at DESC
            """,
            (patient_id,),
        ).fetchall()
    )
    diagnoses = rows_to_dicts(
        conn.execute(
            """
            SELECT dg.*, e.started_at AS encounter_date
            FROM diagnoses dg
            JOIN encounters e ON e.id = dg.encounter_id
            WHERE e.patient_id = ?
            ORDER BY dg.recorded_at DESC
            """,
            (patient_id,),
        ).fetchall()
    )
    prescriptions = rows_to_dicts(
        conn.execute(
            """
            SELECT p.*, d.full_name AS doctor_name
            FROM prescriptions p
            JOIN doctors d ON d.id = p.doctor_id
            WHERE p.patient_id = ?
            ORDER BY p.issued_at DESC
            """,
            (patient_id,),
        ).fetchall()
    )
    for rx in prescriptions:
        rx["items"] = rows_to_dicts(
            conn.execute(
                """
                SELECT pi.*, m.generic_name, m.brand_name, m.strength, m.form
                FROM prescription_items pi
                JOIN medicines m ON m.id = pi.medicine_id
                WHERE pi.prescription_id = ?
                """,
                (rx["id"],),
            ).fetchall()
        )
    lab_orders = rows_to_dicts(
        conn.execute(
            """
            SELECT lo.*, d.full_name AS doctor_name, b.status AS bill_status
            FROM lab_orders lo
            JOIN doctors d ON d.id = lo.doctor_id
            LEFT JOIN bills b ON b.id = lo.bill_id
            WHERE lo.patient_id = ?
            ORDER BY lo.ordered_at DESC
            """,
            (patient_id,),
        ).fetchall()
    )
    for lo in lab_orders:
        lo["items"] = rows_to_dicts(
            conn.execute(
                """
                SELECT loi.*, lr.result_value, lr.unit, lr.ref_range, lr.flag,
                       lr.remarks, lr.verified_at
                FROM lab_order_items loi
                LEFT JOIN lab_results lr ON lr.lab_order_item_id = loi.id
                WHERE loi.lab_order_id = ?
                """,
                (lo["id"],),
            ).fetchall()
        )
    bills = rows_to_dicts(
        conn.execute(
            "SELECT * FROM bills WHERE patient_id = ? ORDER BY initiated_at DESC",
            (patient_id,),
        ).fetchall()
    )
    follow_ups = rows_to_dicts(
        conn.execute(
            """
            SELECT f.*, d.full_name AS doctor_name
            FROM follow_ups f
            JOIN doctors d ON d.id = f.doctor_id
            WHERE f.patient_id = ?
            ORDER BY f.follow_up_date DESC
            """,
            (patient_id,),
        ).fetchall()
    )
    return {
        "appointments": appointments,
        "encounters": encounters,
        "vitals": vitals,
        "diagnoses": diagnoses,
        "prescriptions": prescriptions,
        "lab_orders": lab_orders,
        "bills": bills,
        "follow_ups": follow_ups,
    }
