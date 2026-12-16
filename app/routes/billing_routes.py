"""Billing, Payment Settlement, Refund & Reconciliation API routes."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from app.services import billing_service
from app.services.auth_service import require_roles

billing_bp = Blueprint("billing", __name__, url_prefix="/api/bills")


@billing_bp.get("")
@require_roles("ADMIN", "CASHIER", "RECEPTIONIST", "HOSPITAL_MANAGER", "PATIENT")
def list_bills():
    status = request.args.get("status") or None
    bills = billing_service.list_bills(current_app.config["DATABASE_PATH"], g.user, status=status)
    return jsonify({"bills": bills})


@billing_bp.get("/summary")
@require_roles("ADMIN", "CASHIER", "HOSPITAL_MANAGER")
def summary():
    return jsonify(billing_service.get_reconciliation_summary(current_app.config["DATABASE_PATH"]))


@billing_bp.post("")
@require_roles("ADMIN", "CASHIER")
def create_bill():
    data = request.get_json(silent=True) or {}
    bill = billing_service.create_bill(
        current_app.config["DATABASE_PATH"],
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"bill": bill}), 201


@billing_bp.post("/<int:bill_id>/pay")
@require_roles("CASHIER", "ADMIN")
def pay_bill(bill_id: int):
    data = request.get_json(silent=True) or {}
    bill = billing_service.record_payment(
        current_app.config["DATABASE_PATH"],
        bill_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"bill": bill})


@billing_bp.post("/<int:bill_id>/adjust")
@require_roles("CASHIER", "HOSPITAL_MANAGER", "ADMIN")
def adjust_bill(bill_id: int):
    data = request.get_json(silent=True) or {}
    bill = billing_service.refund_or_cancel_bill(
        current_app.config["DATABASE_PATH"],
        bill_id,
        data.get("action", ""),
        data.get("reason", ""),
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"bill": bill})
