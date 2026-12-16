"""Patient & Identity Service: UHID generation, duplicate prevention, and timeline."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

from app.adapters.abdm_adapter import export_patient_fhir_bundle
from app.db.connection import get_connection, transaction
from app.repositories import patient_repo
from app.services.audit_service import append_audit_event
from app.services.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.services.validators import (
    VALID_BLOOD_GROUPS,
    VALID_GENDERS,
    require_text,
    validate_abha,
    validate_dob,
    validate_email,
    validate_enum,
    validate_phone,
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_duplicates(db_path: str | Path, payload: dict) -> list[dict]:
    phone = validate_phone(payload.get("phone"))
    full_name = require_text(payload.get("full_name"), "Full name", min_len=2, max_len=120)
    dob = validate_dob(payload.get("dob"))
    abha_id = validate_abha(payload.get("abha_id"))
    with get_connection(db_path) as conn:
        return patient_repo.find_potential_duplicates(conn, phone=phone, full_name=full_name, dob=dob, abha_id=abha_id)


def register_patient(db_path: str | Path, payload: dict, actor: dict, ip_address: str = "") -> dict:
    full_name = require_text(payload.get("full_name"), "Full name", min_len=2, max_len=120)
    dob = validate_dob(payload.get("dob"))
    gender = validate_enum(payload.get("gender"), VALID_GENDERS, "gender")
    phone = validate_phone(payload.get("phone"))
    email = validate_email(payload.get("email"), required=False)
    abha_id = validate_abha(payload.get("abha_id"))
    blood_group = (payload.get("blood_group") or "").strip() or None
    if blood_group:
        validate_enum(blood_group, VALID_BLOOD_GROUPS, "blood_group")
    address = (payload.get("address") or "").strip()[:250]
    emergency_raw = (payload.get("emergency_contact") or "").strip()
    emergency_contact = validate_phone(emergency_raw, "emergency_contact") if emergency_raw else ""
    known_allergies = (payload.get("known_allergies") or "").strip()[:250]
    consent_given = 1 if payload.get("consent_given", True) in (True, 1, "1", "true", "on") else 0
    if not consent_given:
        raise ValidationError("Patient consent must be recorded before registration (NABH PRE).")

    override_reason = (payload.get("duplicate_override_reason") or "").strip()
    reg_started = (payload.get("registration_started") or "").strip() or _utc_iso()
    now_iso = _utc_iso()
    year = date.today().year

    with transaction(db_path) as conn:
        dupes = patient_repo.find_potential_duplicates(conn, phone=phone, full_name=full_name, dob=dob, abha_id=abha_id)
        if abha_id and any(d.get("abha_id") == abha_id for d in dupes):
            raise ConflictError(
                f"ABHA ID {abha_id} is already registered to another patient.",
                details={"duplicates": dupes},
            )
        if dupes and len(override_reason) < 5:
            raise ConflictError(
                "Potential duplicate patient record found. Verify existing UHID or provide an override reason (min 5 chars).",
                details={"duplicates": dupes},
            )

        seq = patient_repo.next_uhid_sequence(conn, year)
        uhid = f"UHID-{year}-{seq:05d}"

        cur = conn.execute(
            """
            INSERT INTO patients (
                uhid, full_name, dob, gender, phone, email, address, blood_group,
                emergency_contact, known_allergies, abha_id, consent_given,
                consent_recorded_at, registration_started, duplicate_override_reason,
                created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uhid, full_name, dob, gender, phone, email, address, blood_group,
                emergency_contact, known_allergies, abha_id, consent_given,
                now_iso, reg_started, override_reason if dupes else None,
                actor["id"], now_iso, now_iso,
            ),
        )
        patient_id = cur.lastrowid
        conn.execute(
            "INSERT INTO patient_identifiers (patient_id, id_type, id_value, is_verified, created_at) VALUES (?, 'UHID', ?, 1, ?)",
            (patient_id, uhid, now_iso),
        )
        if abha_id:
            conn.execute(
                "INSERT INTO patient_identifiers (patient_id, id_type, id_value, is_verified, created_at) VALUES (?, 'ABHA_SYNTHETIC', ?, 1, ?)",
                (patient_id, abha_id, now_iso),
            )

        append_audit_event(
            conn,
            action="PATIENT_REGISTER",
            entity_type="PATIENT",
            entity_id=uhid,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"full_name": full_name, "duplicate_override": bool(dupes), "override_reason": override_reason or None},
        )
        return patient_repo.get_patient_by_id(conn, patient_id)


def update_patient(db_path: str | Path, patient_id: int, payload: dict, actor: dict, ip_address: str = "") -> dict:
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        existing = patient_repo.get_patient_by_id(conn, patient_id)
        if existing is None:
            raise NotFoundError("Patient record not found.")

        full_name = require_text(payload.get("full_name", existing["full_name"]), "Full name", min_len=2, max_len=120)
        phone = validate_phone(payload.get("phone", existing["phone"]))
        email = validate_email(payload.get("email", existing.get("email")), required=False)
        address = (payload.get("address", existing.get("address") or "")).strip()[:250]
        known_allergies = (payload.get("known_allergies", existing.get("known_allergies") or "")).strip()[:250]
        bg_raw = (payload.get("blood_group", existing.get("blood_group") or "") or "").strip() or None
        if bg_raw:
            validate_enum(bg_raw, VALID_BLOOD_GROUPS, "blood_group")
        emerg_raw = (payload.get("emergency_contact", existing.get("emergency_contact") or "")).strip()
        emergency_contact = validate_phone(emerg_raw, "emergency_contact") if emerg_raw else ""

        conn.execute(
            """
            UPDATE patients
            SET full_name = ?, phone = ?, email = ?, address = ?,
                blood_group = ?, emergency_contact = ?, known_allergies = ?, updated_at = ?
            WHERE id = ?
            """,
            (full_name, phone, email, address, bg_raw, emergency_contact, known_allergies, now_iso, patient_id),
        )
        append_audit_event(
            conn,
            action="PATIENT_UPDATE",
            entity_type="PATIENT",
            entity_id=existing["uhid"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"updated_name": full_name, "allergies": known_allergies},
        )
        return patient_repo.get_patient_by_id(conn, patient_id)


def search_patients(db_path: str | Path, query: str = "", limit: int = 50) -> list[dict]:
    with get_connection(db_path) as conn:
        return patient_repo.search_patients(conn, query=query, limit=limit)


def _authorize_patient_access(patient_id: int, actor: dict) -> None:
    if "PATIENT" in actor["roles"] and actor.get("patient_id") != patient_id:
        raise ForbiddenError("Patients may access only their own records.")


def get_patient_detail(db_path: str | Path, patient_id: int, actor: dict) -> dict:
    _authorize_patient_access(patient_id, actor)
    with get_connection(db_path) as conn:
        patient = patient_repo.get_patient_by_id(conn, patient_id)
        if patient is None:
            raise NotFoundError("Patient not found.")
        timeline = patient_repo.get_patient_timeline_rows(conn, patient_id)

    # Filter restricted clinical details by role
    roles = set(actor["roles"])
    if roles == {"PATIENT"}:
        timeline["lab_orders"] = [lo for lo in timeline["lab_orders"] if lo["status"] == "RELEASED"]
    elif not (roles & {"DOCTOR", "NURSE", "ADMIN", "HOSPITAL_MANAGER", "PATIENT"}):
        timeline["encounters"] = []
        timeline["diagnoses"] = []
        timeline["prescriptions"] = []
        timeline["vitals"] = []

    return {"patient": patient, "timeline": timeline}


def get_patient_fhir(db_path: str | Path, patient_id: int, actor: dict) -> dict:
    detail = get_patient_detail(db_path, patient_id, actor)
    return export_patient_fhir_bundle(detail["patient"], detail["timeline"])
