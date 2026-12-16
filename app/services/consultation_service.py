"""Clinical Consultation Service: Encounter, Vitals, Diagnosis, Safe Rx, Lab Orders & Follow-Ups."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from app.db.connection import get_connection, transaction
from app.repositories import clinical_repo
from app.services.audit_service import append_audit_event
from app.services.exceptions import ConflictError, NotFoundError, StateTransitionError, ValidationError
from app.services.validators import (
    require_text,
    validate_enum,
    validate_icd_code,
    validate_iso_date,
    validate_positive_int,
    validate_vitals,
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _next_seq(conn: sqlite3.Connection, table: str, col: str, prefix: str) -> str:
    year = date.today().year
    like = f"{prefix}-{year}-%"
    row = conn.execute(f"SELECT {col} FROM {table} WHERE {col} LIKE ? ORDER BY id DESC LIMIT 1", (like,)).fetchone()
    if row is None:
        return f"{prefix}-{year}-00001"
    try:
        seq = int(row[col].split("-")[-1]) + 1
    except ValueError:
        seq = int(conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]) + 1
    return f"{prefix}-{year}-{seq:05d}"


def list_catalogs(db_path: str | Path) -> dict:
    with get_connection(db_path) as conn:
        return {
            "medicines": clinical_repo.list_medicines(conn),
            "lab_tests": clinical_repo.list_lab_test_catalog(conn),
            "services": clinical_repo.list_service_catalog(conn),
        }


def list_encounters(db_path: str | Path, actor: dict) -> list[dict]:
    doc_filter = actor.get("doctor_id") if actor["roles"] == ["DOCTOR"] else None
    with get_connection(db_path) as conn:
        return clinical_repo.list_encounters(conn, doctor_id=doc_filter)


def get_encounter(db_path: str | Path, encounter_id: int) -> dict:
    with get_connection(db_path) as conn:
        enc = clinical_repo.get_encounter_full(conn, encounter_id)
    if enc is None:
        raise NotFoundError("Encounter not found.")
    return enc


def start_encounter_from_appointment(db_path: str | Path, appointment_id: int, actor: dict, ip_address: str = "") -> dict:
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        apt = conn.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,)).fetchone()
        if apt is None:
            raise NotFoundError("Appointment not found.")

        existing = conn.execute("SELECT id FROM encounters WHERE appointment_id = ?", (appointment_id,)).fetchone()
        if existing:
            return clinical_repo.get_encounter_full(conn, existing["id"])

        if apt["status"] not in {"CHECKED_IN", "WAITING", "IN_CONSULTATION"}:
            raise StateTransitionError(
                f"Appointment must be CHECKED_IN or WAITING to start an encounter (current: {apt['status']})."
            )

        prev_status = apt["status"]
        conn.execute(
            """
            UPDATE appointments
            SET status = 'IN_CONSULTATION',
                consult_start_at = COALESCE(consult_start_at, ?),
                updated_at = ?
            WHERE id = ?
            """,
            (now_iso, now_iso, appointment_id),
        )
        conn.execute(
            "UPDATE queue_tokens SET status = 'IN_CONSULTATION', called_at = COALESCE(called_at, ?) WHERE appointment_id = ?",
            (now_iso, appointment_id),
        )
        conn.execute(
            """
            INSERT INTO appointment_status_history (appointment_id, from_status, to_status, reason, changed_by, changed_at)
            VALUES (?, ?, 'IN_CONSULTATION', 'Encounter started', ?, ?)
            """,
            (appointment_id, prev_status, actor["id"], now_iso),
        )

        cur = conn.execute(
            """
            INSERT INTO encounters (
                appointment_id, patient_id, doctor_id, department_id, status,
                chief_complaint, started_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'IN_PROGRESS', ?, ?, ?, ?)
            """,
            (
                appointment_id, apt["patient_id"], apt["doctor_id"], apt["department_id"],
                apt["chief_complaint"] or "OPD Consultation", now_iso, now_iso, now_iso,
            ),
        )
        enc_id = cur.lastrowid
        append_audit_event(
            conn,
            action="ENCOUNTER_START",
            entity_type="ENCOUNTER",
            entity_id=enc_id,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"appointment_id": appointment_id, "patient_id": apt["patient_id"]},
        )
        return clinical_repo.get_encounter_full(conn, enc_id)


def record_vitals(db_path: str | Path, encounter_id: int, payload: dict, actor: dict, ip_address: str = "") -> dict:
    cleaned, has_alert, alert_summary = validate_vitals(payload)
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        enc = conn.execute("SELECT id, patient_id FROM encounters WHERE id = ?", (encounter_id,)).fetchone()
        if enc is None:
            raise NotFoundError("Encounter not found.")
        cur = conn.execute(
            """
            INSERT INTO vitals (
                encounter_id, systolic_bp, diastolic_bp, heart_rate, temperature_c,
                spo2_pct, respiratory_rate, weight_kg, height_cm,
                has_critical_alert, alert_summary, recorded_by, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                encounter_id, cleaned["systolic_bp"], cleaned["diastolic_bp"], cleaned["heart_rate"],
                cleaned["temperature_c"], cleaned["spo2_pct"], cleaned["respiratory_rate"],
                cleaned["weight_kg"], cleaned["height_cm"],
                1 if has_alert else 0, alert_summary, actor["id"], now_iso,
            ),
        )
        append_audit_event(
            conn,
            action="VITALS_RECORD",
            entity_type="ENCOUNTER",
            entity_id=encounter_id,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"critical_alert": has_alert, "alerts": alert_summary},
        )
        return {"id": cur.lastrowid, "has_critical_alert": has_alert, "alert_summary": alert_summary, **cleaned}


def add_diagnosis(db_path: str | Path, encounter_id: int, payload: dict, actor: dict, ip_address: str = "") -> dict:
    icd = validate_icd_code(payload.get("icd_code"))
    dname = require_text(payload.get("diagnosis_name"), "Diagnosis name", min_len=3, max_len=160)
    dtype = validate_enum(payload.get("diagnosis_type") or "PRIMARY", {"PRIMARY", "SECONDARY", "PROVISIONAL"}, "diagnosis_type")
    notes = (payload.get("notes") or "").strip()[:300]
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        enc = conn.execute("SELECT id FROM encounters WHERE id = ?", (encounter_id,)).fetchone()
        if enc is None:
            raise NotFoundError("Encounter not found.")
        cur = conn.execute(
            """
            INSERT INTO diagnoses (encounter_id, icd_code, diagnosis_name, diagnosis_type, notes, recorded_by, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (encounter_id, icd, dname, dtype, notes, actor["id"], now_iso),
        )
        append_audit_event(
            conn,
            action="DIAGNOSIS_ADD",
            entity_type="ENCOUNTER",
            entity_id=encounter_id,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"icd_code": icd, "diagnosis_name": dname},
        )
        return {"id": cur.lastrowid, "icd_code": icd, "diagnosis_name": dname, "diagnosis_type": dtype}


def save_soap_and_complete(db_path: str | Path, encounter_id: int, payload: dict, actor: dict, ip_address: str = "") -> dict:
    now_iso = _utc_iso()
    complete = bool(payload.get("complete", False))
    with transaction(db_path) as conn:
        enc = conn.execute("SELECT * FROM encounters WHERE id = ?", (encounter_id,)).fetchone()
        if enc is None:
            raise NotFoundError("Encounter not found.")

        subj = (payload.get("subjective_notes", enc["subjective_notes"]) or "").strip()[:1000]
        obj = (payload.get("objective_notes", enc["objective_notes"]) or "").strip()[:1000]
        assess = (payload.get("assessment_notes", enc["assessment_notes"]) or "").strip()[:1000]
        plan = (payload.get("plan_notes", enc["plan_notes"]) or "").strip()[:1000]

        new_status = "COMPLETED" if complete else enc["status"]
        completed_at = enc["completed_at"] or (now_iso if complete else None)

        conn.execute(
            """
            UPDATE encounters
            SET subjective_notes = ?, objective_notes = ?, assessment_notes = ?,
                plan_notes = ?, status = ?, completed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (subj, obj, assess, plan, new_status, completed_at, now_iso, encounter_id),
        )
        if complete and enc["appointment_id"]:
            conn.execute(
                """
                UPDATE appointments
                SET status = 'COMPLETED', consult_end_at = COALESCE(consult_end_at, ?), updated_at = ?
                WHERE id = ? AND status = 'IN_CONSULTATION'
                """,
                (now_iso, now_iso, enc["appointment_id"]),
            )
            conn.execute(
                "UPDATE queue_tokens SET status = 'COMPLETED', completed_at = COALESCE(completed_at, ?) WHERE appointment_id = ?",
                (now_iso, enc["appointment_id"]),
            )
            conn.execute(
                """
                INSERT INTO appointment_status_history (appointment_id, from_status, to_status, reason, changed_by, changed_at)
                VALUES (?, 'IN_CONSULTATION', 'COMPLETED', 'Consultation finalized', ?, ?)
                """,
                (enc["appointment_id"], actor["id"], now_iso),
            )
            # Auto-create consultation bill if none exists yet for this encounter
            existing_bill = conn.execute(
                "SELECT id FROM bills WHERE encounter_id = ?", (encounter_id,)
            ).fetchone()
            if existing_bill is None:
                doc = conn.execute("SELECT consultation_fee, full_name FROM doctors WHERE id = ?", (enc["doctor_id"],)).fetchone()
                fee = float(doc["consultation_fee"]) if doc else 500.0
                bill_no = _next_seq(conn, "bills", "bill_number", "BILL")
                b_cur = conn.execute(
                    """
                    INSERT INTO bills (
                        bill_number, patient_id, encounter_id, subtotal, discount_amount,
                        tax_amount, total_amount, paid_amount, status, initiated_at, created_by, updated_at
                    ) VALUES (?, ?, ?, ?, 0, 0, ?, 0, 'PENDING', ?, ?, ?)
                    """,
                    (bill_no, enc["patient_id"], encounter_id, fee, fee, now_iso, actor["id"], now_iso),
                )
                conn.execute(
                    """
                    INSERT INTO bill_items (bill_id, item_code, description, quantity, unit_price, line_total)
                    VALUES (?, 'CONSULT', ?, 1, ?, ?)
                    """,
                    (b_cur.lastrowid, f"OPD Consultation — {doc['full_name'] if doc else 'Doctor'}", fee, fee),
                )

        append_audit_event(
            conn,
            action="ENCOUNTER_COMPLETE" if complete else "ENCOUNTER_NOTE_UPDATE",
            entity_type="ENCOUNTER",
            entity_id=encounter_id,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"status": new_status},
        )
        return clinical_repo.get_encounter_full(conn, encounter_id)


def create_prescription(db_path: str | Path, encounter_id: int, payload: dict, actor: dict, ip_address: str = "") -> dict:
    """Create structured prescription with allergy conflict & duplicate drug Poka-Yoke."""
    items = payload.get("items") or []
    if not isinstance(items, list) or not items:
        raise ValidationError("Add at least one medicine to the prescription.")
    notes = (payload.get("notes") or "").strip()[:300]
    now_iso = _utc_iso()

    with transaction(db_path) as conn:
        enc = conn.execute(
            """
            SELECT e.*, p.known_allergies
            FROM encounters e
            JOIN patients p ON p.id = e.patient_id
            WHERE e.id = ?
            """,
            (encounter_id,),
        ).fetchone()
        if enc is None:
            raise NotFoundError("Encounter not found.")

        allergy_tokens = {
            t.strip().lower()
            for t in (enc["known_allergies"] or "").replace(";", ",").split(",")
            if t.strip()
        }
        seen_meds: set[int] = set()
        validated_items: list[dict] = []

        for raw in items:
            try:
                med_id = int(raw.get("medicine_id"))
            except (TypeError, ValueError) as exc:
                raise ValidationError("Select medicines strictly from the structured Medicine catalog.") from exc
            if med_id in seen_meds:
                raise ValidationError("Duplicate medicine detected in the same prescription.")
            seen_meds.add(med_id)

            med = conn.execute("SELECT * FROM medicines WHERE id = ? AND is_active = 1", (med_id,)).fetchone()
            if med is None:
                raise NotFoundError(f"Medicine ID {med_id} not found in active catalog.")

            med_allergy = (med["allergy_group"] or "").strip().lower()
            med_gen = med["generic_name"].strip().lower()
            conflict = bool(med_allergy and (med_allergy in allergy_tokens or med_gen in allergy_tokens))
            override = bool(raw.get("allergy_override", False))
            override_reason = (raw.get("override_reason") or "").strip()[:200]
            if conflict and (not override or len(override_reason) < 5):
                raise ConflictError(
                    f"ALLERGY ALERT: Patient has known allergy '{enc['known_allergies']}' conflicting with {med['generic_name']} ({med['allergy_group']}). Choose an alternative or provide a clinical override reason (min 5 chars).",
                    details={"medicine": med["generic_name"], "allergy_group": med["allergy_group"]},
                )

            validated_items.append({
                "medicine_id": med_id,
                "dose": require_text(raw.get("dose"), "Dose", min_len=1, max_len=60),
                "frequency": require_text(raw.get("frequency"), "Frequency", min_len=1, max_len=60),
                "duration_days": validate_positive_int(raw.get("duration_days"), "Duration (days)", min_val=1, max_val=365),
                "instructions": (raw.get("instructions") or "").strip()[:160],
                "allergy_override": 1 if (conflict and override) else 0,
                "override_reason": override_reason if (conflict and override) else "",
            })

        rx_cur = conn.execute(
            "INSERT INTO prescriptions (encounter_id, patient_id, doctor_id, notes, issued_at) VALUES (?, ?, ?, ?, ?)",
            (encounter_id, enc["patient_id"], enc["doctor_id"], notes, now_iso),
        )
        rx_id = rx_cur.lastrowid
        for vi in validated_items:
            conn.execute(
                """
                INSERT INTO prescription_items (
                    prescription_id, medicine_id, dose, frequency, duration_days,
                    instructions, allergy_override, override_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rx_id, vi["medicine_id"], vi["dose"], vi["frequency"],
                    vi["duration_days"], vi["instructions"], vi["allergy_override"], vi["override_reason"],
                ),
            )
        append_audit_event(
            conn,
            action="PRESCRIPTION_CREATE",
            entity_type="PRESCRIPTION",
            entity_id=rx_id,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"encounter_id": encounter_id, "items": len(validated_items)},
        )
        return {"id": rx_id, "encounter_id": encounter_id, "items_count": len(validated_items)}


def schedule_follow_up(db_path: str | Path, encounter_id: int, payload: dict, actor: dict, ip_address: str = "") -> dict:
    fdate = validate_iso_date(payload.get("follow_up_date"), "follow_up_date", allow_past=False)
    instructions = require_text(payload.get("instructions"), "Follow-up instructions", min_len=3, max_len=250)
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        enc = conn.execute("SELECT id, patient_id, doctor_id FROM encounters WHERE id = ?", (encounter_id,)).fetchone()
        if enc is None:
            raise NotFoundError("Encounter not found.")
        cur = conn.execute(
            """
            INSERT INTO follow_ups (encounter_id, patient_id, doctor_id, follow_up_date, instructions, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'SCHEDULED', ?)
            """,
            (encounter_id, enc["patient_id"], enc["doctor_id"], fdate, instructions, now_iso),
        )
        append_audit_event(
            conn,
            action="FOLLOW_UP_SCHEDULE",
            entity_type="FOLLOW_UP",
            entity_id=cur.lastrowid,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"follow_up_date": fdate},
        )
        return {"id": cur.lastrowid, "follow_up_date": fdate, "instructions": instructions}


def create_lab_order(db_path: str | Path, encounter_id: int, payload: dict, actor: dict, ip_address: str = "") -> dict:
    """Create a lab order AND atomically generate its linked BILLING_PENDING draft bill."""
    test_ids = payload.get("test_ids") or []
    if not isinstance(test_ids, list) or not test_ids:
        raise ValidationError("Select at least one laboratory test from the catalog.")
    priority = validate_enum(payload.get("priority") or "ROUTINE", {"ROUTINE", "URGENT"}, "priority")
    clinical_notes = (payload.get("clinical_notes") or "").strip()[:300]
    now_iso = _utc_iso()

    with transaction(db_path) as conn:
        enc = conn.execute("SELECT id, patient_id, doctor_id FROM encounters WHERE id = ?", (encounter_id,)).fetchone()
        if enc is None:
            raise NotFoundError("Encounter not found.")

        unique_ids: list[int] = []
        for raw_tid in test_ids:
            try:
                tid = int(raw_tid)
            except (TypeError, ValueError) as exc:
                raise ValidationError("Invalid lab test identifier.") from exc
            if tid not in unique_ids:
                unique_ids.append(tid)

        tests = []
        total_price = 0.0
        for tid in unique_ids:
            row = conn.execute("SELECT * FROM lab_test_catalog WHERE id = ? AND is_active = 1", (tid,)).fetchone()
            if row is None:
                raise NotFoundError(f"Lab test ID {tid} not found in active catalog.")
            tests.append(row)
            total_price += float(row["price"])
        total_price = round(total_price, 2)

        # Atomic linked bill creation (never trusts client-side prices!)
        bill_no = _next_seq(conn, "bills", "bill_number", "BILL")
        b_cur = conn.execute(
            """
            INSERT INTO bills (
                bill_number, patient_id, encounter_id, subtotal, discount_amount,
                tax_amount, total_amount, paid_amount, status, initiated_at, created_by, updated_at
            ) VALUES (?, ?, ?, ?, 0, 0, ?, 0, 'PENDING', ?, ?, ?)
            """,
            (bill_no, enc["patient_id"], encounter_id, total_price, total_price, now_iso, actor["id"], now_iso),
        )
        bill_id = b_cur.lastrowid
        for t in tests:
            conn.execute(
                """
                INSERT INTO bill_items (bill_id, item_code, description, quantity, unit_price, line_total)
                VALUES (?, ?, ?, 1, ?, ?)
                """,
                (bill_id, t["code"], f"Lab: {t['name']}", t["price"], t["price"]),
            )

        order_no = _next_seq(conn, "lab_orders", "order_number", "LAB")
        lo_cur = conn.execute(
            """
            INSERT INTO lab_orders (
                order_number, encounter_id, patient_id, doctor_id, bill_id,
                priority, clinical_notes, status, ordered_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'BILLING_PENDING', ?, ?)
            """,
            (order_no, encounter_id, enc["patient_id"], enc["doctor_id"], bill_id, priority, clinical_notes, now_iso, now_iso),
        )
        lo_id = lo_cur.lastrowid
        for t in tests:
            conn.execute(
                "INSERT INTO lab_order_items (lab_order_id, lab_test_id, test_code, test_name, price) VALUES (?, ?, ?, ?, ?)",
                (lo_id, t["id"], t["code"], t["name"], t["price"]),
            )

        append_audit_event(
            conn,
            action="LAB_ORDER_CREATE",
            entity_type="LAB_ORDER",
            entity_id=order_no,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"bill_number": bill_no, "tests": [t["code"] for t in tests], "total": total_price},
        )
        return clinical_repo.list_lab_orders(conn, encounter_id=encounter_id)[0]
