"""Laboratory Orders & Verified Results API routes."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from app.services import lab_service
from app.services.auth_service import require_roles

lab_bp = Blueprint("lab", __name__, url_prefix="/api/lab-orders")


@lab_bp.get("")
@require_roles("ADMIN", "DOCTOR", "NURSE", "LAB_TECH", "HOSPITAL_MANAGER", "PATIENT")
def list_orders():
    status = request.args.get("status") or None
    orders = lab_service.list_lab_orders(current_app.config["DATABASE_PATH"], g.user, status=status)
    return jsonify({"lab_orders": orders})


@lab_bp.patch("/<int:lab_order_id>/status")
@require_roles("LAB_TECH", "ADMIN")
def transition_order(lab_order_id: int):
    data = request.get_json(silent=True) or {}
    order = lab_service.transition_lab_order(
        current_app.config["DATABASE_PATH"],
        lab_order_id,
        data.get("status", ""),
        g.user,
        reason=data.get("reason", ""),
        ip_address=request.remote_addr or "",
    )
    return jsonify({"lab_order": order})


@lab_bp.post("/<int:lab_order_id>/waiver")
@require_roles("ADMIN", "HOSPITAL_MANAGER")
def waive_payment(lab_order_id: int):
    data = request.get_json(silent=True) or {}
    order = lab_service.authorize_payment_waiver(
        current_app.config["DATABASE_PATH"],
        lab_order_id,
        data.get("reason", ""),
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"lab_order": order})


@lab_bp.post("/<int:lab_order_id>/results")
@require_roles("LAB_TECH")
def record_result(lab_order_id: int):
    data = request.get_json(silent=True) or {}
    order = lab_service.enter_lab_result(
        current_app.config["DATABASE_PATH"],
        lab_order_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"lab_order": order}), 201
