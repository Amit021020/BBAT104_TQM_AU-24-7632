"""Appointments, Doctors, Schedules & Live Queue API routes."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from app.services import appointment_service
from app.services.auth_service import require_login, require_roles

appointment_bp = Blueprint("appointments", __name__, url_prefix="/api")


@appointment_bp.get("/master/departments-doctors")
@require_login
def master_data():
    return jsonify(appointment_service.get_master_data(current_app.config["DATABASE_PATH"]))


@appointment_bp.get("/doctors/<int:doctor_id>/slots")
@require_login
def doctor_slots(doctor_id: int):
    date_str = request.args.get("date", "")
    return jsonify(appointment_service.get_available_slots(current_app.config["DATABASE_PATH"], doctor_id, date_str))


@appointment_bp.get("/appointments")
@require_roles("ADMIN", "RECEPTIONIST", "DOCTOR", "NURSE", "HOSPITAL_MANAGER", "PATIENT")
def list_appointments():
    appt_date = request.args.get("date") or None
    status = request.args.get("status") or None
    doc_raw = request.args.get("doctor_id")
    doctor_id = int(doc_raw) if doc_raw and doc_raw.isdigit() else None
    items = appointment_service.list_appointments(
        current_app.config["DATABASE_PATH"],
        actor=g.user,
        appt_date=appt_date,
        doctor_id=doctor_id,
        status=status,
    )
    return jsonify({"appointments": items})


@appointment_bp.post("/appointments")
@require_roles("ADMIN", "RECEPTIONIST", "PATIENT")
def create_appointment():
    data = request.get_json(silent=True) or {}
    apt = appointment_service.book_appointment(
        current_app.config["DATABASE_PATH"],
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"appointment": apt}), 201


@appointment_bp.patch("/appointments/<int:appointment_id>/status")
@require_roles("ADMIN", "RECEPTIONIST", "DOCTOR", "NURSE", "PATIENT")
def transition_status(appointment_id: int):
    data = request.get_json(silent=True) or {}
    apt = appointment_service.transition_appointment_status(
        current_app.config["DATABASE_PATH"],
        appointment_id,
        data.get("status", ""),
        g.user,
        reason=data.get("reason", ""),
        ip_address=request.remote_addr or "",
    )
    return jsonify({"appointment": apt})


@appointment_bp.get("/queue")
@require_roles("ADMIN", "RECEPTIONIST", "DOCTOR", "NURSE", "HOSPITAL_MANAGER")
def get_queue():
    qdate = request.args.get("date") or None
    doc_raw = request.args.get("doctor_id")
    doctor_id = int(doc_raw) if doc_raw and doc_raw.isdigit() else None
    items = appointment_service.list_queue(current_app.config["DATABASE_PATH"], queue_date=qdate, doctor_id=doctor_id)
    return jsonify({"queue": items})
