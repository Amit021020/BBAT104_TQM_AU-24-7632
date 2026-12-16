"""Quality, SQC, PDCA, and Live Timestamp-Derived KPI Service."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

from app.db.connection import get_connection, rows_to_dicts, transaction
from app.services.audit_service import append_audit_event, verify_audit_chain
from app.services.exceptions import NotFoundError, ValidationError
from app.services.validators import (
    VALID_FISHBONE_BRANCHES,
    VALID_SEVERITIES,
    parse_iso_datetime,
    require_text,
    validate_enum,
    validate_iso_date,
    validate_positive_int,
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _avg_diff_minutes(pairs: list[tuple[str | None, str | None]]) -> float | None:
    diffs: list[float] = []
    for start_ts, end_ts in pairs:
        s = parse_iso_datetime(start_ts)
        e = parse_iso_datetime(end_ts)
        if s and e and e >= s:
            diffs.append((e - s).total_seconds() / 60.0)
    if not diffs:
        return None
    return round(sum(diffs) / len(diffs), 1)


def compute_live_kpis(db_path: str | Path) -> list[dict]:
    """Compute operational & Q01 reliability KPIs directly from database event timestamps."""
    with get_connection(db_path) as conn:
        thresholds = {
            r["kpi_code"]: dict(r)
            for r in conn.execute("SELECT * FROM kpi_thresholds").fetchall()
        }
        apt_rows = conn.execute(
            "SELECT checked_in_at, consult_start_at, consult_end_at, status FROM appointments"
        ).fetchall()
        pat_rows = conn.execute("SELECT registration_started, created_at FROM patients").fetchall()
        lab_rows = conn.execute("SELECT collected_at, ordered_at, verified_at FROM lab_orders").fetchall()
        bill_rows = conn.execute(
            "SELECT initiated_at, settled_at FROM bills WHERE settled_at IS NOT NULL"
        ).fetchall()
        bkp_rows = conn.execute("SELECT integrity_status FROM backup_logs WHERE backup_type IN ('AUTO','MANUAL')").fetchall()

    wait_avg = _avg_diff_minutes([(r["checked_in_at"], r["consult_start_at"]) for r in apt_rows])
    cycle_avg = _avg_diff_minutes([(r["consult_start_at"], r["consult_end_at"]) for r in apt_rows])
    reg_avg = _avg_diff_minutes([(r["registration_started"], r["created_at"]) for r in pat_rows])
    lab_avg = _avg_diff_minutes([(r["collected_at"] or r["ordered_at"], r["verified_at"]) for r in lab_rows])
    bill_avg = _avg_diff_minutes([(r["initiated_at"], r["settled_at"]) for r in bill_rows])

    closed_or_noshow = [r for r in apt_rows if r["status"] in {"COMPLETED", "NO_SHOW"}]
    no_show_count = sum(1 for r in closed_or_noshow if r["status"] == "NO_SHOW")
    no_show_pct = round((no_show_count / len(closed_or_noshow)) * 100.0, 1) if closed_or_noshow else 0.0

    bkp_verified = sum(1 for r in bkp_rows if r["integrity_status"] == "VERIFIED")
    bkp_pct = round((bkp_verified / len(bkp_rows)) * 100.0, 1) if bkp_rows else 100.0

    computed = {
        "OPD_WAIT_TIME": (wait_avg, sum(1 for r in apt_rows if r["checked_in_at"] and r["consult_start_at"])),
        "REG_TIME": (reg_avg, sum(1 for r in pat_rows if r["registration_started"])),
        "DOCTOR_CYCLE_TIME": (cycle_avg, sum(1 for r in apt_rows if r["consult_start_at"] and r["consult_end_at"])),
        "LAB_TAT": (lab_avg, sum(1 for r in lab_rows if r["verified_at"])),
        "BILLING_TAT": (bill_avg, len(bill_rows)),
        "NO_SHOW_RATE": (no_show_pct, len(closed_or_noshow)),
        "BACKUP_SUCCESS": (bkp_pct, len(bkp_rows)),
    }

    results: list[dict] = []
    for code, (val, sample_n) in computed.items():
        meta = thresholds.get(code, {"kpi_name": code, "unit": "", "threshold_value": 0.0, "direction": "MAX"})
        thresh = float(meta["threshold_value"])
        direction = meta["direction"]
        if val is None:
            status = "NO_DATA"
            breached = False
        elif direction == "MAX":
            breached = val > thresh
            status = "BREACH" if breached else "ON_TARGET"
        else:
            breached = val < thresh
            status = "BREACH" if breached else "ON_TARGET"
        results.append({
            "kpi_code": code,
            "kpi_name": meta["kpi_name"],
            "value": val,
            "unit": meta["unit"],
            "threshold": thresh,
            "direction": direction,
            "sample_size": sample_n,
            "breached": breached,
            "status": status,
        })
    return results


def get_dashboard_summary(db_path: str | Path, actor: dict) -> dict:
    today_str = date.today().isoformat()
    with get_connection(db_path) as conn:
        patient_count = conn.execute("SELECT COUNT(*) AS c FROM patients").fetchone()["c"]
        today_apts = conn.execute("SELECT COUNT(*) AS c FROM appointments WHERE appointment_date = ?", (today_str,)).fetchone()["c"]
        waiting_now = conn.execute("SELECT COUNT(*) AS c FROM queue_tokens WHERE queue_date = ? AND status = 'WAITING'", (today_str,)).fetchone()["c"]
        pending_labs = conn.execute("SELECT COUNT(*) AS c FROM lab_orders WHERE status NOT IN ('RELEASED','CANCELLED')").fetchone()["c"]
        pending_bills = conn.execute("SELECT COUNT(*) AS c FROM bills WHERE status IN ('PENDING','PARTIALLY_PAID')").fetchone()["c"]
        open_defects = conn.execute("SELECT COUNT(*) AS c FROM defect_logs WHERE status != 'Resolved'").fetchone()["c"]
        unresolved_errors = conn.execute("SELECT COUNT(*) AS c FROM system_error_logs WHERE resolved = 0").fetchone()["c"]
        revenue = conn.execute("SELECT ROUND(COALESCE(SUM(paid_amount), 0), 2) AS total FROM bills WHERE status != 'CANCELLED'").fetchone()["total"]
        latest_backup = conn.execute("SELECT backup_filename, integrity_status, created_at FROM backup_logs ORDER BY id DESC LIMIT 1").fetchone()
        audit_count = conn.execute("SELECT COUNT(*) AS c FROM audit_logs").fetchone()["c"]
        dept_volume = rows_to_dicts(
            conn.execute(
                """
                SELECT dept.name, COUNT(a.id) AS visits
                FROM departments dept
                LEFT JOIN appointments a ON a.department_id = dept.id
                GROUP BY dept.id
                ORDER BY visits DESC
                """
            ).fetchall()
        )

    chain = verify_audit_chain(db_path)
    kpis = compute_live_kpis(db_path)
    return {
        "counts": {
            "patients": patient_count,
            "today_appointments": today_apts,
            "waiting_now": waiting_now,
            "pending_labs": pending_labs,
            "pending_bills": pending_bills,
            "open_defects": open_defects,
            "unresolved_errors": unresolved_errors,
            "revenue": revenue,
            "audit_entries": audit_count,
        },
        "kpis": kpis,
        "dept_volume": dept_volume,
        "reliability": {
            "audit_intact": chain["intact"],
            "audit_checked": chain["checked_entries"],
            "latest_backup": dict(latest_backup) if latest_backup else None,
        },
        "role": actor["primary_role"],
    }


def list_quality_records(db_path: str | Path) -> dict:
    with get_connection(db_path) as conn:
        defects = rows_to_dicts(
            conn.execute("SELECT * FROM defect_logs ORDER BY occurrence_count DESC, id DESC").fetchall()
        )
        pdca = rows_to_dicts(conn.execute("SELECT * FROM pdca_actions ORDER BY cycle_id ASC").fetchall())
        incidents = rows_to_dicts(conn.execute("SELECT * FROM incident_reports ORDER BY id DESC").fetchall())
        thresholds = rows_to_dicts(conn.execute("SELECT * FROM kpi_thresholds ORDER BY kpi_code").fetchall())

    total_occ = sum(int(d["occurrence_count"]) for d in defects) or 1
    running = 0
    for d in defects:
        running += int(d["occurrence_count"])
        d["share_pct"] = round(int(d["occurrence_count"]) / total_occ * 100.0, 1)
        d["cumulative_pct"] = round(running / total_occ * 100.0, 1)

    return {
        "kpis": compute_live_kpis(db_path),
        "defects": defects,
        "pdca_actions": pdca,
        "incidents": incidents,
        "thresholds": thresholds,
    }


def create_defect(db_path: str | Path, payload: dict, actor: dict, ip_address: str = "") -> dict:
    category = require_text(payload.get("category"), "Category", min_len=3, max_len=100)
    sub_cause = require_text(payload.get("sub_cause"), "Sub-cause", min_len=3, max_len=200)
    module = require_text(payload.get("module"), "Module", min_len=2, max_len=80)
    severity = validate_enum(payload.get("severity"), VALID_SEVERITIES, "severity")
    branch = validate_enum(payload.get("fishbone_branch"), VALID_FISHBONE_BRANCHES, "fishbone_branch")
    count = validate_positive_int(payload.get("occurrence_count", 1), "occurrence_count", min_val=1, max_val=9999)
    pdca_cycle = (payload.get("pdca_cycle") or "").strip()[:30]
    resolution_note = (payload.get("resolution_note") or "").strip()[:300]
    now_iso = _utc_iso()
    today_str = date.today().isoformat()

    with transaction(db_path) as conn:
        cnt = conn.execute("SELECT COUNT(*) AS c FROM defect_logs").fetchone()["c"] + 1
        code = f"DEF-{cnt:03d}"
        cur = conn.execute(
            """
            INSERT INTO defect_logs (
                defect_code, logged_date, category, sub_cause, module, severity,
                fishbone_branch, occurrence_count, status, pdca_cycle, resolution_note,
                reported_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Open', ?, ?, ?, ?, ?)
            """,
            (code, today_str, category, sub_cause, module, severity, branch, count, pdca_cycle, resolution_note, actor["id"], now_iso, now_iso),
        )
        append_audit_event(
            conn,
            action="DEFECT_LOG",
            entity_type="DEFECT",
            entity_id=code,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"category": category, "severity": severity, "count": count},
        )
        return {"id": cur.lastrowid, "defect_code": code, "status": "Open"}


def update_defect_status(db_path: str | Path, defect_id: int, status: str, resolution_note: str, actor: dict) -> dict:
    valid_st = validate_enum(status, {"Open", "In Progress", "Monitoring", "Resolved"}, "status")
    note = (resolution_note or "").strip()[:300]
    if valid_st == "Resolved" and len(note) < 5:
        raise ValidationError("Resolution note (min 5 chars) is required to close a defect.")
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        row = conn.execute("SELECT * FROM defect_logs WHERE id = ?", (defect_id,)).fetchone()
        if row is None:
            raise NotFoundError("Defect record not found.")
        conn.execute(
            "UPDATE defect_logs SET status = ?, resolution_note = ?, updated_at = ? WHERE id = ?",
            (valid_st, note or row["resolution_note"], now_iso, defect_id),
        )
        append_audit_event(
            conn,
            action="DEFECT_UPDATE",
            entity_type="DEFECT",
            entity_id=row["defect_code"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            details={"status": valid_st, "note": note},
        )
    return {"id": defect_id, "status": valid_st}


def create_pdca_action(db_path: str | Path, payload: dict, actor: dict) -> dict:
    focus = require_text(payload.get("phase_focus"), "Focus area", min_len=3, max_len=140)
    plan_text = require_text(payload.get("plan_text"), "Plan", min_len=5, max_len=400)
    do_action = require_text(payload.get("do_action"), "Do action", min_len=5, max_len=400)
    before = require_text(payload.get("check_metric_before"), "Baseline metric", min_len=2, max_len=200)
    after = (payload.get("check_metric_after") or "").strip()[:200]
    act = (payload.get("act_decision") or "").strip()[:300]
    owner = require_text(payload.get("owner"), "Owner", min_len=2, max_len=100)
    due = validate_iso_date(payload.get("due_date"), "due_date", allow_past=True)
    status = validate_enum(payload.get("status") or "Planned", {"Planned", "Active", "Monitoring", "Completed"}, "status")
    if status == "Completed" and (len(after) < 3 or len(act) < 3):
        raise ValidationError("Completed PDCA cycles require Check (after metric) and Act decision notes.")
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        cnt = conn.execute("SELECT COUNT(*) AS c FROM pdca_actions").fetchone()["c"] + 1
        cid = f"PDCA-{cnt}"
        cur = conn.execute(
            """
            INSERT INTO pdca_actions (
                cycle_id, phase_focus, plan_text, do_action, check_metric_before,
                check_metric_after, act_decision, owner, due_date, status,
                created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (cid, focus, plan_text, do_action, before, after, act, owner, due, status, actor["id"], now_iso, now_iso),
        )
        append_audit_event(
            conn,
            action="PDCA_CREATE",
            entity_type="PDCA",
            entity_id=cid,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            details={"focus": focus, "status": status},
        )
        return {"id": cur.lastrowid, "cycle_id": cid, "status": status}


def create_incident(db_path: str | Path, payload: dict, actor: dict) -> dict:
    title = require_text(payload.get("title"), "Title", min_len=4, max_len=140)
    category = require_text(payload.get("category"), "Category", min_len=3, max_len=80)
    severity = validate_enum(payload.get("severity"), VALID_SEVERITIES, "severity")
    desc = require_text(payload.get("description"), "Description", min_len=5, max_len=500)
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        cnt = conn.execute("SELECT COUNT(*) AS c FROM incident_reports").fetchone()["c"] + 1
        code = f"INC-{cnt:03d}"
        cur = conn.execute(
            """
            INSERT INTO incident_reports (incident_code, title, category, severity, description, status, reported_by, reported_at)
            VALUES (?, ?, ?, ?, ?, 'Open', ?, ?)
            """,
            (code, title, category, severity, desc, actor["id"], now_iso),
        )
        append_audit_event(
            conn,
            action="INCIDENT_REPORT",
            entity_type="INCIDENT",
            entity_id=code,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            details={"title": title, "severity": severity},
        )
        return {"id": cur.lastrowid, "incident_code": code, "status": "Open"}
