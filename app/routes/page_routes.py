"""Server-rendered page routes for CareCore HMS UI."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, redirect, render_template, url_for

from app.services.auth_service import require_login, require_roles

page_bp = Blueprint("pages", __name__)


@page_bp.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "service": current_app.config["APP_NAME"],
        "version": current_app.config["APP_VERSION"],
    })


@page_bp.get("/")
def index():
    if getattr(g, "user", None):
        return redirect(url_for("pages.dashboard"))
    return redirect(url_for("pages.login_page"))


@page_bp.get("/login")
def login_page():
    if getattr(g, "user", None):
        return redirect(url_for("pages.dashboard"))
    return render_template("login.html")


@page_bp.get("/dashboard")
@require_login
def dashboard():
    return render_template("dashboard.html", active_page="dashboard")


@page_bp.get("/patients")
@require_roles("ADMIN", "RECEPTIONIST", "DOCTOR", "NURSE", "LAB_TECH", "CASHIER", "HOSPITAL_MANAGER")
def patients_page():
    return render_template("patients.html", active_page="patients")


@page_bp.get("/patients/<int:patient_id>")
@require_login
def patient_detail_page(patient_id: int):
    return render_template("patient_detail.html", active_page="patients", patient_id=patient_id)


@page_bp.get("/appointments")
@require_roles("ADMIN", "RECEPTIONIST", "DOCTOR", "NURSE", "HOSPITAL_MANAGER", "PATIENT")
def appointments_page():
    return render_template("appointments.html", active_page="appointments")


@page_bp.get("/queue")
@require_roles("ADMIN", "RECEPTIONIST", "DOCTOR", "NURSE", "HOSPITAL_MANAGER")
def queue_page():
    return render_template("queue.html", active_page="queue")


@page_bp.get("/consultations")
@require_roles("ADMIN", "DOCTOR", "NURSE")
def consultations_page():
    return render_template("consultations.html", active_page="consultations")


@page_bp.get("/billing")
@require_roles("ADMIN", "CASHIER", "RECEPTIONIST", "HOSPITAL_MANAGER", "PATIENT")
def billing_page():
    return render_template("billing.html", active_page="billing")


@page_bp.get("/lab")
@require_roles("ADMIN", "DOCTOR", "NURSE", "LAB_TECH", "HOSPITAL_MANAGER", "PATIENT")
def lab_page():
    return render_template("lab.html", active_page="lab")


@page_bp.get("/quality")
@require_roles("ADMIN", "QUALITY_MANAGER", "HOSPITAL_MANAGER")
def quality_page():
    return render_template("quality.html", active_page="quality")


@page_bp.get("/reliability")
@require_roles("ADMIN", "QUALITY_MANAGER", "HOSPITAL_MANAGER")
def reliability_page():
    return render_template("reliability.html", active_page="reliability")


@page_bp.get("/admin/users")
@require_roles("ADMIN")
def admin_users_page():
    return render_template("admin_users.html", active_page="admin_users")


@page_bp.get("/manual")
@require_login
def manual_page():
    return render_template("manual.html", active_page="manual")
