"""Patient & Identity API routes (UHID, duplicate check, timeline, FHIR export)."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from app.services import patient_service
from app.services.auth_service import require_login, require_roles

patient_bp = Blueprint("patients", __name__, url_prefix="/api/patients")


@patient_bp.get("")
@require_roles("ADMIN", "RECEPTIONIST", "DOCTOR", "NURSE", "LAB_TECH", "CASHIER", "HOSPITAL_MANAGER")
def list_patients():
    query = request.args.get("q", "")
    items = patient_service.search_patients(current_app.config["DATABASE_PATH"], query=query)
    return jsonify({"patients": items})


@patient_bp.post("/check-duplicate")
@require_roles("ADMIN", "RECEPTIONIST")
def check_duplicate():
    data = request.get_json(silent=True) or {}
    dupes = patient_service.check_duplicates(current_app.config["DATABASE_PATH"], data)
    return jsonify({"duplicates": dupes, "has_duplicates": bool(dupes)})


@patient_bp.post("")
@require_roles("ADMIN", "RECEPTIONIST")
def register_patient():
    data = request.get_json(silent=True) or {}
    patient = patient_service.register_patient(
        current_app.config["DATABASE_PATH"],
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"patient": patient}), 201


@patient_bp.get("/<int:patient_id>")
@require_login
def get_patient(patient_id: int):
    detail = patient_service.get_patient_detail(current_app.config["DATABASE_PATH"], patient_id, g.user)
    return jsonify(detail)


@patient_bp.get("/<int:patient_id>/timeline")
@require_login
def get_patient_timeline(patient_id: int):
    detail = patient_service.get_patient_detail(current_app.config["DATABASE_PATH"], patient_id, g.user)
    return jsonify(detail)


@patient_bp.patch("/<int:patient_id>")
@require_roles("ADMIN", "RECEPTIONIST")
def update_patient(patient_id: int):
    data = request.get_json(silent=True) or {}
    patient = patient_service.update_patient(
        current_app.config["DATABASE_PATH"],
        patient_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"patient": patient})


@patient_bp.get("/<int:patient_id>/fhir")
@require_roles("ADMIN", "DOCTOR", "HOSPITAL_MANAGER", "PATIENT")
def export_fhir(patient_id: int):
    bundle = patient_service.get_patient_fhir(current_app.config["DATABASE_PATH"], patient_id, g.user)
    return jsonify(bundle)
