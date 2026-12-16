"""Laboratory Service: Payment-gated & Verification-gated 10-state diagnostic workflow."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.db.connection import get_connection, transaction
from app.repositories import clinical_repo
from app.services.audit_service import append_audit_event
from app.services.exceptions import ForbiddenError, NotFoundError, StateTransitionError, ValidationError
from app.services.validators import require_text

# Doc 2 Section 10.3 Controlled Lab State Machine
LAB_TRANSITIONS: dict[str, set[str]] = {
    "ORDERED": {"BILLING_PENDING", "CANCELLED"},
    "BILLING_PENDING": {"PAID", "CANCELLED"},
    "PAID": {"SAMPLE_PENDING", "COLLECTED", "CANCELLED"},
    "SAMPLE_PENDING": {"COLLECTED", "CANCELLED"},
    "COLLECTED": {"ACCEPTED", "CANCELLED"},
    "ACCEPTED": {"PROCESSING"},
    "PROCESSING": {"VERIFIED"},
    "VERIFIED": {"RELEASED"},
    "RELEASED": set(),
    "CANCELLED": set(),
}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def list_lab_orders(db_path: str | Path, actor: dict, status: str | None = None) -> list[dict]:
    roles = set(actor["roles"])
    patient_id = actor.get("patient_id") if roles == {"PATIENT"} else None
    released_only = roles == {"PATIENT"}
    with get_connection(db_path) as conn:
        return clinical_repo.list_lab_orders(
            conn, patient_id=patient_id, status=status, released_only=released_only
        )


def transition_lab_order(
    db_path: str | Path,
    lab_order_id: int,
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
        lo = conn.execute(
            """
            SELECT lo.*, b.status AS bill_status, b.bill_number
            FROM lab_orders lo
            LEFT JOIN bills b ON b.id = lo.bill_id
            WHERE lo.id = ?
            """,
            (lab_order_id,),
        ).fetchone()
        if lo is None:
            raise NotFoundError("Lab order not found.")

        current = lo["status"]

        # Hard Payment Gate (SR-LAB-001)
        if target in {"SAMPLE_PENDING", "COLLECTED", "ACCEPTED", "PROCESSING", "VERIFIED", "RELEASED"}:
            if current == "BILLING_PENDING" or (lo["bill_status"] not in {"PAID", "WAIVED", None}):
                raise StateTransitionError(
                    f"PAYMENT GATE BLOCKED: Lab order {lo['order_number']} cannot advance to {target} while bill {lo['bill_number']} is '{lo['bill_status']}'. Collect payment or obtain an authorized waiver."
                )

        # Hard Verification Gate (SR-LAB-002)
        if target == "RELEASED" and current != "VERIFIED":
            raise StateTransitionError(
                f"VERIFICATION GATE BLOCKED: Unverified results cannot be released (current status: {current})."
            )

        if target not in LAB_TRANSITIONS.get(current, set()):
            allowed = ", ".join(sorted(LAB_TRANSITIONS.get(current, set()))) or "None (terminal)"
            raise StateTransitionError(
                f"Invalid lab transition {current} -> {target}. Allowed: {allowed}."
            )

        # Ensure every order item has a recorded result before VERIFIED
        if target == "VERIFIED":
            item_cnt = conn.execute("SELECT COUNT(*) AS c FROM lab_order_items WHERE lab_order_id = ?", (lab_order_id,)).fetchone()["c"]
            res_cnt = conn.execute("SELECT COUNT(*) AS c FROM lab_results WHERE lab_order_id = ?", (lab_order_id,)).fetchone()["c"]
            if res_cnt < item_cnt:
                raise ValidationError(
                    f"Cannot verify order: {res_cnt}/{item_cnt} test results entered. Enter all results first."
                )
            conn.execute(
                "UPDATE lab_results SET verified_by = ?, verified_at = ? WHERE lab_order_id = ?",
                (actor["id"], now_iso, lab_order_id),
            )

        ts_col = {
            "PAID": "authorized_at",
            "COLLECTED": "collected_at",
            "ACCEPTED": "accepted_at",
            "PROCESSING": "processing_at",
            "VERIFIED": "verified_at",
            "RELEASED": "released_at",
        }.get(target)
        extra_sql = f", {ts_col} = ?" if ts_col else ""
        params: list = [target, now_iso]
        if ts_col:
            params.append(now_iso)
        if target == "VERIFIED":
            extra_sql += ", verified_by = ?"
            params.append(actor["id"])
        params.append(lab_order_id)

        conn.execute(f"UPDATE lab_orders SET status = ?, updated_at = ?{extra_sql} WHERE id = ?", params)

        append_audit_event(
            conn,
            action="LAB_ORDER_STATUS",
            entity_type="LAB_ORDER",
            entity_id=lo["order_number"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"from": current, "to": target, "reason": cleaned_reason or None},
        )
        return clinical_repo.list_lab_orders(conn, patient_id=lo["patient_id"])[0]


def authorize_payment_waiver(
    db_path: str | Path,
    lab_order_id: int,
    reason: str,
    actor: dict,
    ip_address: str = "",
) -> dict:
    """Allow Hospital Manager / Admin to authorize an emergency payment waiver with audit trail."""
    if not (set(actor["roles"]) & {"ADMIN", "HOSPITAL_MANAGER"}):
        raise ForbiddenError("Only Hospital Manager or System Administrator can authorize a payment waiver.")
    cleaned_reason = require_text(reason, "Waiver reason", min_len=5, max_len=250)
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        lo = conn.execute("SELECT * FROM lab_orders WHERE id = ?", (lab_order_id,)).fetchone()
        if lo is None:
            raise NotFoundError("Lab order not found.")
        if lo["status"] != "BILLING_PENDING":
            raise StateTransitionError(f"Waiver applies only to BILLING_PENDING orders (current: {lo['status']}).")
        if lo["bill_id"]:
            conn.execute(
                "UPDATE bills SET status = 'WAIVED', reason = ?, updated_at = ? WHERE id = ?",
                (cleaned_reason, now_iso, lo["bill_id"]),
            )
        conn.execute(
            "UPDATE lab_orders SET status = 'PAID', waiver_reason = ?, waived_by = ?, authorized_at = ?, updated_at = ? WHERE id = ?",
            (cleaned_reason, actor["id"], now_iso, now_iso, lab_order_id),
        )
        append_audit_event(
            conn,
            action="LAB_PAYMENT_WAIVER",
            entity_type="LAB_ORDER",
            entity_id=lo["order_number"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"reason": cleaned_reason},
        )
        return clinical_repo.list_lab_orders(conn, patient_id=lo["patient_id"])[0]


def enter_lab_result(
    db_path: str | Path,
    lab_order_id: int,
    payload: dict,
    actor: dict,
    ip_address: str = "",
) -> dict:
    """Enter or amend a lab test result with automatic reference-range flagging."""
    try:
        order_item_id = int(payload.get("lab_order_item_id"))
    except (TypeError, ValueError) as exc:
        raise ValidationError("Valid lab_order_item_id is required.") from exc
    result_value = require_text(str(payload.get("result_value") or ""), "Result value", min_len=1, max_len=120)
    remarks = (payload.get("remarks") or "").strip()[:250]
    amend_reason = (payload.get("amend_reason") or "").strip()[:200]
    now_iso = _utc_iso()

    with transaction(db_path) as conn:
        lo = conn.execute("SELECT * FROM lab_orders WHERE id = ?", (lab_order_id,)).fetchone()
        if lo is None:
            raise NotFoundError("Lab order not found.")
        if lo["status"] not in {"PROCESSING", "VERIFIED"}:
            raise StateTransitionError(
                f"Results can only be entered while order is PROCESSING (current: {lo['status']})."
            )

        item = conn.execute(
            """
            SELECT loi.*, t.unit, t.ref_min, t.ref_max
            FROM lab_order_items loi
            JOIN lab_test_catalog t ON t.id = loi.lab_test_id
            WHERE loi.id = ? AND loi.lab_order_id = ?
            """,
            (order_item_id, lab_order_id),
        ).fetchone()
        if item is None:
            raise NotFoundError("Lab order item not found.")

        numeric_val = None
        flag = "NORMAL"
        ref_range = ""
        if item["ref_min"] is not None and item["ref_max"] is not None:
            ref_range = f"{item['ref_min']} - {item['ref_max']}"
        try:
            numeric_val = float(result_value)
            if item["ref_min"] is not None and numeric_val < float(item["ref_min"]):
                flag = "LOW"
            elif item["ref_max"] is not None and numeric_val > float(item["ref_max"]):
                flag = "HIGH"
                if numeric_val >= float(item["ref_max"]) * 1.5:
                    flag = "CRITICAL"
        except ValueError:
            numeric_val = None

        existing = conn.execute(
            "SELECT * FROM lab_results WHERE lab_order_item_id = ?", (order_item_id,)
        ).fetchone()
        if existing:
            if len(amend_reason) < 5:
                raise ValidationError("Provide an amendment reason (min 5 chars) when modifying an entered result.")
            conn.execute(
                """
                UPDATE lab_results
                SET result_value = ?, numeric_value = ?, flag = ?, remarks = ?,
                    amendment_count = amendment_count + 1, last_amend_reason = ?,
                    entered_by = ?, entered_at = ?
                WHERE id = ?
                """,
                (result_value, numeric_val, flag, remarks, amend_reason, actor["id"], now_iso, existing["id"]),
            )
            action = "LAB_RESULT_AMEND"
        else:
            conn.execute(
                """
                INSERT INTO lab_results (
                    lab_order_item_id, lab_order_id, result_value, numeric_value,
                    unit, ref_range, flag, remarks, entered_by, entered_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_item_id, lab_order_id, result_value, numeric_val,
                    item["unit"], ref_range, flag, remarks, actor["id"], now_iso,
                ),
            )
            action = "LAB_RESULT_ENTER"

        append_audit_event(
            conn,
            action=action,
            entity_type="LAB_ORDER",
            entity_id=lo["order_number"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"test": item["test_code"], "value": result_value, "flag": flag, "amend_reason": amend_reason or None},
        )
        orders = clinical_repo.list_lab_orders(conn, patient_id=lo["patient_id"])
        return next(o for o in orders if o["id"] == lab_order_id)
