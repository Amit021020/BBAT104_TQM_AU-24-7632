"""Billing & Payment Service: Catalog pricing, atomic settlement, refunds, and lab payment-gate unlock."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

from app.db.connection import get_connection, transaction
from app.repositories import clinical_repo
from app.services.audit_service import append_audit_event
from app.services.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    StateTransitionError,
    ValidationError,
)
from app.services.validators import (
    VALID_PAYMENT_MODES,
    validate_amount,
    validate_enum,
    validate_positive_int,
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _next_bill_number(conn) -> str:
    year = date.today().year
    row = conn.execute(
        "SELECT bill_number FROM bills WHERE bill_number LIKE ? ORDER BY id DESC LIMIT 1",
        (f"BILL-{year}-%",),
    ).fetchone()
    if row is None:
        return f"BILL-{year}-00001"
    try:
        seq = int(row["bill_number"].split("-")[-1]) + 1
    except ValueError:
        seq = int(conn.execute("SELECT COUNT(*) AS c FROM bills").fetchone()["c"]) + 1
    return f"BILL-{year}-{seq:05d}"


def list_bills(db_path: str | Path, actor: dict, status: str | None = None) -> list[dict]:
    patient_id = actor.get("patient_id") if actor["roles"] == ["PATIENT"] else None
    with get_connection(db_path) as conn:
        return clinical_repo.list_bills(conn, patient_id=patient_id, status=status)


def create_bill(db_path: str | Path, payload: dict, actor: dict, ip_address: str = "") -> dict:
    """Create a bill deriving prices STRICTLY from ServiceCatalog (anti-tampering Poka-Yoke)."""
    try:
        patient_id = int(payload.get("patient_id"))
    except (TypeError, ValueError) as exc:
        raise ValidationError("Valid patient_id is required.") from exc
    items = payload.get("items") or []
    if not isinstance(items, list) or not items:
        raise ValidationError("Select at least one service item.")

    discount = validate_amount(payload.get("discount_amount", 0), "discount_amount", allow_zero=True)
    reason = (payload.get("reason") or "").strip()[:200]
    if discount > 0 and len(reason) < 3:
        raise ValidationError("A discount reason is required when applying a discount.")

    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        patient = conn.execute("SELECT id, uhid FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if patient is None:
            raise NotFoundError("Patient not found.")

        subtotal = 0.0
        resolved: list[tuple[int, str, str, int, float, float]] = []
        for raw in items:
            try:
                svc_id = int(raw.get("service_id"))
            except (TypeError, ValueError) as exc:
                raise ValidationError("Invalid service_id.") from exc
            qty = validate_positive_int(raw.get("quantity", 1), "quantity", min_val=1, max_val=50)
            svc = conn.execute(
                "SELECT * FROM service_catalog WHERE id = ? AND is_active = 1", (svc_id,)
            ).fetchone()
            if svc is None:
                raise NotFoundError(f"Service ID {svc_id} not found.")
            unit_price = float(svc["unit_price"])  # Server-authoritative tariff
            line_total = round(unit_price * qty, 2)
            subtotal += line_total
            resolved.append((svc["id"], svc["code"], svc["name"], qty, unit_price, line_total))

        subtotal = round(subtotal, 2)
        if discount > subtotal:
            raise ValidationError("Discount cannot exceed bill subtotal.")
        total = round(subtotal - discount, 2)
        bill_no = _next_bill_number(conn)

        b_cur = conn.execute(
            """
            INSERT INTO bills (
                bill_number, patient_id, subtotal, discount_amount, tax_amount,
                total_amount, paid_amount, status, reason, initiated_at, created_by, updated_at
            ) VALUES (?, ?, ?, ?, 0, ?, 0, 'PENDING', ?, ?, ?, ?)
            """,
            (bill_no, patient_id, subtotal, discount, total, reason, now_iso, actor["id"], now_iso),
        )
        bill_id = b_cur.lastrowid
        for sid, code, name, qty, uprice, ltotal in resolved:
            conn.execute(
                """
                INSERT INTO bill_items (bill_id, service_catalog_id, item_code, description, quantity, unit_price, line_total)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (bill_id, sid, code, name, qty, uprice, ltotal),
            )
        append_audit_event(
            conn,
            action="BILL_CREATE",
            entity_type="BILL",
            entity_id=bill_no,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"uhid": patient["uhid"], "subtotal": subtotal, "discount": discount, "total": total},
        )
        return clinical_repo.list_bills(conn, patient_id=patient_id)[0]


def record_payment(db_path: str | Path, bill_id: int, payload: dict, actor: dict, ip_address: str = "") -> dict:
    amount = validate_amount(payload.get("amount"), "amount", allow_zero=False)
    mode = validate_enum((payload.get("payment_mode") or "").upper(), VALID_PAYMENT_MODES, "payment_mode")
    ref_no = (payload.get("reference_no") or "").strip()[:80]
    notes = (payload.get("notes") or "").strip()[:200]
    now_iso = _utc_iso()

    with transaction(db_path) as conn:
        bill = conn.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
        if bill is None:
            raise NotFoundError("Bill not found.")
        if bill["status"] in {"PAID", "CANCELLED", "REFUNDED", "WAIVED"}:
            raise ConflictError(f"Bill {bill['bill_number']} is already {bill['status']}; cannot accept duplicate payment.")

        remaining = round(float(bill["total_amount"]) - float(bill["paid_amount"]), 2)
        if amount > remaining + 0.001:
            raise ValidationError(f"Payment amount (₹{amount:.2f}) exceeds remaining balance (₹{remaining:.2f}).")

        new_paid = round(float(bill["paid_amount"]) + amount, 2)
        fully_paid = new_paid >= float(bill["total_amount"]) - 0.001
        new_status = "PAID" if fully_paid else "PARTIALLY_PAID"

        conn.execute(
            "INSERT INTO payments (bill_id, amount, payment_mode, reference_no, payment_type, notes, received_by, paid_at) VALUES (?, ?, ?, ?, 'PAYMENT', ?, ?, ?)",
            (bill_id, amount, mode, ref_no, notes, actor["id"], now_iso),
        )
        conn.execute(
            "UPDATE bills SET paid_amount = ?, status = ?, settled_at = ?, updated_at = ? WHERE id = ?",
            (new_paid, new_status, now_iso if fully_paid else bill["settled_at"], now_iso, bill_id),
        )

        # Unlock any linked LabOrder sitting in BILLING_PENDING once paid!
        unlocked_orders: list[str] = []
        if fully_paid:
            linked = conn.execute(
                "SELECT id, order_number FROM lab_orders WHERE bill_id = ? AND status = 'BILLING_PENDING'",
                (bill_id,),
            ).fetchall()
            for lo in linked:
                conn.execute(
                    "UPDATE lab_orders SET status = 'PAID', authorized_at = ?, updated_at = ? WHERE id = ?",
                    (now_iso, now_iso, lo["id"]),
                )
                unlocked_orders.append(lo["order_number"])

        append_audit_event(
            conn,
            action="PAYMENT_RECORD",
            entity_type="BILL",
            entity_id=bill["bill_number"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"amount": amount, "mode": mode, "new_status": new_status, "unlocked_labs": unlocked_orders},
        )
        bills = clinical_repo.list_bills(conn, patient_id=bill["patient_id"])
        return next(b for b in bills if b["id"] == bill_id)


def refund_or_cancel_bill(db_path: str | Path, bill_id: int, action: str, reason: str, actor: dict, ip_address: str = "") -> dict:
    cleaned_reason = (reason or "").strip()[:250]
    if len(cleaned_reason) < 5:
        raise ValidationError("Provide a justification (minimum 5 characters) for refund/cancellation.")
    action_up = (action or "").strip().upper()
    if action_up not in {"CANCEL", "REFUND"}:
        raise ValidationError("Action must be CANCEL or REFUND.")
    if not (set(actor["roles"]) & {"ADMIN", "HOSPITAL_MANAGER", "CASHIER"}):
        raise ForbiddenError("Not authorized to cancel or refund bills.")

    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        bill = conn.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
        if bill is None:
            raise NotFoundError("Bill not found.")
        if action_up == "CANCEL":
            if bill["status"] not in {"DRAFT", "PENDING"}:
                raise StateTransitionError(f"Only DRAFT or PENDING bills can be cancelled (current: {bill['status']}).")
            new_status = "CANCELLED"
            conn.execute(
                "UPDATE bills SET status = 'CANCELLED', reason = ?, updated_at = ? WHERE id = ?",
                (cleaned_reason, now_iso, bill_id),
            )
            conn.execute(
                "UPDATE lab_orders SET status = 'CANCELLED', updated_at = ? WHERE bill_id = ? AND status = 'BILLING_PENDING'",
                (now_iso, bill_id),
            )
        else:
            if bill["status"] not in {"PAID", "PARTIALLY_PAID"} or float(bill["paid_amount"]) <= 0:
                raise StateTransitionError("Refund requires a bill with recorded payments.")
            new_status = "REFUNDED"
            conn.execute(
                "INSERT INTO payments (bill_id, amount, payment_mode, payment_type, notes, received_by, paid_at) VALUES (?, ?, 'CASH', 'REFUND', ?, ?, ?)",
                (bill_id, bill["paid_amount"], cleaned_reason, actor["id"], now_iso),
            )
            conn.execute(
                "UPDATE bills SET status = 'REFUNDED', reason = ?, updated_at = ? WHERE id = ?",
                (cleaned_reason, now_iso, bill_id),
            )

        append_audit_event(
            conn,
            action=f"BILL_{action_up}",
            entity_type="BILL",
            entity_id=bill["bill_number"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"reason": cleaned_reason, "new_status": new_status},
        )
        bills = clinical_repo.list_bills(conn, patient_id=bill["patient_id"])
        return next(b for b in bills if b["id"] == bill_id)


def get_reconciliation_summary(db_path: str | Path) -> dict:
    with get_connection(db_path) as conn:
        by_mode = conn.execute(
            """
            SELECT payment_mode, payment_type, ROUND(SUM(amount), 2) AS total, COUNT(*) AS tx_count
            FROM payments GROUP BY payment_mode, payment_type
            """
        ).fetchall()
        totals = conn.execute(
            """
            SELECT
                ROUND(COALESCE(SUM(total_amount), 0), 2) AS gross_billed,
                ROUND(COALESCE(SUM(paid_amount), 0), 2) AS total_collected,
                SUM(CASE WHEN status = 'PENDING' OR status = 'PARTIALLY_PAID' THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN status = 'PAID' THEN 1 ELSE 0 END) AS paid_count
            FROM bills WHERE status != 'CANCELLED'
            """
        ).fetchone()
    return {
        "gross_billed": totals["gross_billed"],
        "total_collected": totals["total_collected"],
        "pending_count": totals["pending_count"] or 0,
        "paid_count": totals["paid_count"] or 0,
        "breakdown": [dict(r) for r in by_mode],
    }
