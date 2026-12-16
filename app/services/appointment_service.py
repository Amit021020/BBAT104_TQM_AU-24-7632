"""Appointment Service: Schedule-derived dynamic slot engine & state machine."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.db.connection import get_connection, transaction
from app.repositories import appointment_repo
from app.services.audit_service import append_audit_event
from app.services.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    StateTransitionError,
    ValidationError,
)
from app.services.validators import (
    VALID_VISIT_TYPES,
    validate_enum,
    validate_iso_date,
    validate_time,
)

# Controlled OPD Appointment Lifecycle (Doc 2 Section 10.2)
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "REQUESTED": {"HELD", "CONFIRMED", "CANCELLED"},
    "HELD": {"CONFIRMED", "CANCELLED"},
    "CONFIRMED": {"CHECKED_IN", "CANCELLED", "NO_SHOW"},
    "CHECKED_IN": {"WAITING", "CANCELLED"},
    "WAITING": {"IN_CONSULTATION", "CANCELLED", "NO_SHOW"},
    "IN_CONSULTATION": {"COMPLETED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
    "NO_SHOW": set(),
}

REASON_REQUIRED_STATES = {"CANCELLED", "NO_SHOW"}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _generate_slots_from_schedules(schedules: list[dict]) -> list[str]:
    slots: list[str] = []
    for sched in schedules:
        sh, sm = map(int, sched["start_time"].split(":"))
        eh, em = map(int, sched["end_time"].split(":"))
        duration = int(sched["slot_duration_min"])
        cur = datetime(2000, 1, 1, sh, sm)
        end = datetime(2000, 1, 1, eh, em)
        while cur + timedelta(minutes=duration) <= end:
            slots.append(cur.strftime("%H:%M"))
            cur += timedelta(minutes=duration)
    return sorted(set(slots))


def get_master_data(db_path: str | Path) -> dict:
    with get_connection(db_path) as conn:
        return {
            "departments": appointment_repo.list_departments(conn),
            "doctors": appointment_repo.list_doctors(conn),
        }


def get_available_slots(db_path: str | Path, doctor_id: int, appt_date_raw: str) -> dict:
    appt_date = validate_iso_date(appt_date_raw, "appointment_date", allow_past=True)
    dow = date.fromisoformat(appt_date).weekday()
    with get_connection(db_path) as conn:
        doctor = appointment_repo.get_doctor(conn, doctor_id)
        if doctor is None:
            raise NotFoundError("Doctor not found.")
        schedules = appointment_repo.get_doctor_schedules(conn, doctor_id, day_of_week=dow)
        all_slots = _generate_slots_from_schedules(schedules)
        booked = appointment_repo.get_booked_slots(conn, doctor_id, appt_date)
    slot_items = [{"time": s, "available": s not in booked} for s in all_slots]
    return {
        "doctor": doctor,
        "appointment_date": appt_date,
        "slots": slot_items,
        "available_slots": [s for s in all_slots if s not in booked],
        "booked_slots": sorted(booked),
    }


def book_appointment(db_path: str | Path, payload: dict, actor: dict, ip_address: str = "") -> dict:
    try:
        doctor_id = int(payload.get("doctor_id"))
        patient_id = int(payload.get("patient_id") or (actor.get("patient_id") or 0))
    except (TypeError, ValueError) as exc:
        raise ValidationError("Valid patient_id and doctor_id are required.") from exc

    if "PATIENT" in actor["roles"] and patient_id != actor.get("patient_id"):
        raise ForbiddenError("Patients can only book appointments for themselves.")
    if patient_id <= 0:
        raise ValidationError("Patient is required.")

    appt_date = validate_iso_date(payload.get("appointment_date"), "appointment_date", allow_past=False)
    slot_time = validate_time(payload.get("slot_time"), "slot_time")
    visit_type = validate_enum(payload.get("visit_type") or "OPD", VALID_VISIT_TYPES, "visit_type")
    chief_complaint = (payload.get("chief_complaint") or "").strip()[:250]
    initial_status = (payload.get("status") or "CONFIRMED").strip().upper()
    if initial_status not in {"REQUESTED", "HELD", "CONFIRMED"}:
        raise ValidationError("Initial appointment status must be REQUESTED, HELD, or CONFIRMED.")
    if "PATIENT" in actor["roles"]:
        initial_status = "REQUESTED"

    dow = date.fromisoformat(appt_date).weekday()
    now_iso = _utc_iso()

    with transaction(db_path) as conn:
        patient = conn.execute("SELECT id, uhid, full_name FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if patient is None:
            raise NotFoundError("Patient not found.")
        doctor = appointment_repo.get_doctor(conn, doctor_id)
        if doctor is None or not doctor["is_active"]:
            raise NotFoundError("Active doctor not found.")

        schedules = appointment_repo.get_doctor_schedules(conn, doctor_id, day_of_week=dow)
        valid_slots = set(_generate_slots_from_schedules(schedules))
        if slot_time not in valid_slots:
            raise ValidationError(
                f"Slot {slot_time} is outside {doctor['full_name']}'s scheduled hours on {appt_date}.",
                field_errors={"slot_time": "Outside doctor schedule"},
            )

        try:
            cur = conn.execute(
                """
                INSERT INTO appointments (
                    patient_id, doctor_id, department_id, appointment_date, slot_time,
                    visit_type, chief_complaint, status, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patient_id, doctor_id, doctor["department_id"], appt_date, slot_time,
                    visit_type, chief_complaint, initial_status, actor["id"], now_iso, now_iso,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                f"Slot {slot_time} on {appt_date} is already booked for {doctor['full_name']}."
            ) from exc

        apt_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO appointment_status_history (appointment_id, from_status, to_status, reason, changed_by, changed_at)
            VALUES (?, NULL, ?, 'Appointment created', ?, ?)
            """,
            (apt_id, initial_status, actor["id"], now_iso),
        )
        append_audit_event(
            conn,
            action="APPOINTMENT_BOOK",
            entity_type="APPOINTMENT",
            entity_id=apt_id,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"uhid": patient["uhid"], "doctor": doctor["full_name"], "date": appt_date, "slot": slot_time},
        )
        row = appointment_repo.list_appointments(conn, appt_date=appt_date, doctor_id=doctor_id, limit=200)
        return next(r for r in row if r["id"] == apt_id)


def transition_appointment_status(
    db_path: str | Path,
    appointment_id: int,
    new_status_raw: str,
    actor: dict,
    *,
    reason: str = "",
    ip_address: str = "",
) -> dict:
    target = (new_status_raw or "").strip().upper()
    cleaned_reason = (reason or "").strip()[:250]
    now_iso = _utc_iso()

    with transaction(db_path) as conn:
        apt = conn.execute(
            """
            SELECT a.*, dept.code AS department_code, p.uhid
            FROM appointments a
            JOIN departments dept ON dept.id = a.department_id
            JOIN patients p ON p.id = a.patient_id
            WHERE a.id = ?
            """,
            (appointment_id,),
        ).fetchone()
        if apt is None:
            raise NotFoundError("Appointment not found.")

        if "PATIENT" in actor["roles"]:
            if apt["patient_id"] != actor.get("patient_id") or target != "CANCELLED":
                raise ForbiddenError("Patients may only cancel their own upcoming appointments.")

        current = apt["status"]
        allowed = ALLOWED_TRANSITIONS.get(current, set())
        if target not in allowed:
            raise StateTransitionError(
                f"Cannot transition appointment from {current} to {target}. Allowed: {', '.join(sorted(allowed)) or 'None (terminal)'}."
            )
        if target in REASON_REQUIRED_STATES and len(cleaned_reason) < 3:
            raise ValidationError(f"A reason is required when marking an appointment as {target}.")

        checked_in_at = apt["checked_in_at"]
        consult_start_at = apt["consult_start_at"]
        consult_end_at = apt["consult_end_at"]
        cancel_reason = apt["cancel_reason"]

        if target == "CHECKED_IN":
            checked_in_at = checked_in_at or now_iso
        elif target == "IN_CONSULTATION":
            consult_start_at = consult_start_at or now_iso
        elif target == "COMPLETED":
            consult_end_at = consult_end_at or now_iso
        elif target in REASON_REQUIRED_STATES:
            cancel_reason = cleaned_reason

        conn.execute(
            """
            UPDATE appointments
            SET status = ?, checked_in_at = ?, consult_start_at = ?,
                consult_end_at = ?, cancel_reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (target, checked_in_at, consult_start_at, consult_end_at, cancel_reason, now_iso, appointment_id),
        )
        conn.execute(
            """
            INSERT INTO appointment_status_history (appointment_id, from_status, to_status, reason, changed_by, changed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (appointment_id, current, target, cleaned_reason or f"Moved to {target}", actor["id"], now_iso),
        )

        # Auto-issue queue token upon CHECKED_IN and move queue state
        if target == "CHECKED_IN":
            existing_tok = conn.execute(
                "SELECT id FROM queue_tokens WHERE appointment_id = ?", (appointment_id,)
            ).fetchone()
            if existing_tok is None:
                row = conn.execute(
                    "SELECT COALESCE(MAX(token_number), 0) AS mx FROM queue_tokens WHERE department_id = ? AND queue_date = ?",
                    (apt["department_id"], apt["appointment_date"]),
                ).fetchone()
                next_num = int(row["mx"]) + 1
                label = f"{apt['department_code']}-{next_num:03d}"
                conn.execute(
                    """
                    INSERT INTO queue_tokens (
                        appointment_id, department_id, doctor_id, queue_date,
                        token_number, token_label, status, issued_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'WAITING', ?)
                    """,
                    (appointment_id, apt["department_id"], apt["doctor_id"], apt["appointment_date"], next_num, label, now_iso),
                )
        elif target == "IN_CONSULTATION":
            conn.execute(
                "UPDATE queue_tokens SET status = 'IN_CONSULTATION', called_at = COALESCE(called_at, ?) WHERE appointment_id = ?",
                (now_iso, appointment_id),
            )
        elif target == "COMPLETED":
            conn.execute(
                "UPDATE queue_tokens SET status = 'COMPLETED', completed_at = ? WHERE appointment_id = ?",
                (now_iso, appointment_id),
            )
        elif target in {"CANCELLED", "NO_SHOW"}:
            conn.execute(
                "UPDATE queue_tokens SET status = 'CANCELLED' WHERE appointment_id = ?",
                (appointment_id,),
            )

        append_audit_event(
            conn,
            action="APPOINTMENT_STATUS",
            entity_type="APPOINTMENT",
            entity_id=appointment_id,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"from": current, "to": target, "uhid": apt["uhid"], "reason": cleaned_reason or None},
        )
        items = appointment_repo.list_appointments(conn, appt_date=apt["appointment_date"], limit=200)
        return next(r for r in items if r["id"] == appointment_id)


def list_appointments(db_path: str | Path, *, actor: dict, appt_date: str | None = None, doctor_id: int | None = None, status: str | None = None) -> list[dict]:
    patient_id = actor.get("patient_id") if actor["roles"] == ["PATIENT"] else None
    if actor["roles"] == ["DOCTOR"] and doctor_id is None and actor.get("doctor_id"):
        doctor_id = actor["doctor_id"]
    with get_connection(db_path) as conn:
        return appointment_repo.list_appointments(
            conn, appt_date=appt_date, doctor_id=doctor_id, patient_id=patient_id, status=status
        )


def list_queue(db_path: str | Path, queue_date: str | None = None, doctor_id: int | None = None) -> list[dict]:
    qdate = validate_iso_date(queue_date or date.today().isoformat(), "queue_date", allow_past=True)
    with get_connection(db_path) as conn:
        items = appointment_repo.list_queue(conn, queue_date=qdate, doctor_id=doctor_id)
    now = datetime.now(timezone.utc)
    for item in items:
        ts = item.get("checked_in_at") or item.get("issued_at")
        if ts and item["status"] in ("WAITING", "CALLED"):
            try:
                started = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                item["wait_minutes"] = max(0, int((now - started).total_seconds() // 60))
            except ValueError:
                item["wait_minutes"] = 0
        else:
            item["wait_minutes"] = 0
    return items
