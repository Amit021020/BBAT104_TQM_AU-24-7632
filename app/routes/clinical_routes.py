"""Clinical Consultation, Vitals, Diagnosis, Prescription & Follow-Up API routes."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from app.services import consultation_service
from app.services.auth_service import require_login, require_roles

clinical_bp = Blueprint("clinical", __name__, url_prefix="/api")


@clinical_bp.get("/catalogs")
@require_login
def get_catalogs():
    return jsonify(consultation_service.list_catalogs(current_app.config["DATABASE_PATH"]))


@clinical_bp.get("/encounters")
@require_roles("ADMIN", "DOCTOR", "NURSE", "HOSPITAL_MANAGER")
def list_encounters():
    items = consultation_service.list_encounters(current_app.config["DATABASE_PATH"], g.user)
    return jsonify({"encounters": items})


@clinical_bp.get("/encounters/<int:encounter_id>")
@require_roles("ADMIN", "DOCTOR", "NURSE")
def get_encounter(encounter_id: int):
    return jsonify({"encounter": consultation_service.get_encounter(current_app.config["DATABASE_PATH"], encounter_id)})


@clinical_bp.post("/appointments/<int:appointment_id>/start-encounter")
@require_roles("DOCTOR", "NURSE")
def start_encounter(appointment_id: int):
    enc = consultation_service.start_encounter_from_appointment(
        current_app.config["DATABASE_PATH"],
        appointment_id,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"encounter": enc}), 201


@clinical_bp.post("/encounters/<int:encounter_id>/vitals")
@require_roles("DOCTOR", "NURSE")
def add_vitals(encounter_id: int):
    data = request.get_json(silent=True) or {}
    rec = consultation_service.record_vitals(
        current_app.config["DATABASE_PATH"],
        encounter_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"vitals": rec}), 201


@clinical_bp.post("/encounters/<int:encounter_id>/diagnoses")
@require_roles("DOCTOR")
def add_diagnosis(encounter_id: int):
    data = request.get_json(silent=True) or {}
    dg = consultation_service.add_diagnosis(
        current_app.config["DATABASE_PATH"],
        encounter_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"diagnosis": dg}), 201


@clinical_bp.patch("/encounters/<int:encounter_id>/soap")
@require_roles("DOCTOR")
def update_soap(encounter_id: int):
    data = request.get_json(silent=True) or {}
    enc = consultation_service.save_soap_and_complete(
        current_app.config["DATABASE_PATH"],
        encounter_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"encounter": enc})


@clinical_bp.post("/encounters/<int:encounter_id>/prescriptions")
@require_roles("DOCTOR")
def add_prescription(encounter_id: int):
    data = request.get_json(silent=True) or {}
    rx = consultation_service.create_prescription(
        current_app.config["DATABASE_PATH"],
        encounter_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"prescription": rx}), 201


@clinical_bp.post("/encounters/<int:encounter_id>/followups")
@require_roles("DOCTOR")
def add_followup(encounter_id: int):
    data = request.get_json(silent=True) or {}
    fu = consultation_service.schedule_follow_up(
        current_app.config["DATABASE_PATH"],
        encounter_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"follow_up": fu}), 201


@clinical_bp.post("/encounters/<int:encounter_id>/lab-orders")
@require_roles("DOCTOR")
def order_labs(encounter_id: int):
    data = request.get_json(silent=True) or {}
    lo = consultation_service.create_lab_order(
        current_app.config["DATABASE_PATH"],
        encounter_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"lab_order": lo}), 201
