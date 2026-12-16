"""Quality KPIs, Defects, PDCA, Audit Trail, Error Logs & Backup/Restore API routes."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from flask import Blueprint, Response, current_app, g, jsonify, request, send_from_directory

from app.services import audit_service, backup_service, quality_service
from app.services.auth_service import require_login, require_roles

quality_bp = Blueprint("quality", __name__, url_prefix="/api")


@quality_bp.get("/dashboard/summary")
@require_login
def dashboard_summary():
    return jsonify(quality_service.get_dashboard_summary(current_app.config["DATABASE_PATH"], g.user))


@quality_bp.get("/quality/overview")
@require_roles("ADMIN", "QUALITY_MANAGER", "HOSPITAL_MANAGER")
def quality_overview():
    return jsonify(quality_service.list_quality_records(current_app.config["DATABASE_PATH"]))


@quality_bp.get("/quality/kpis")
@require_roles("ADMIN", "QUALITY_MANAGER", "HOSPITAL_MANAGER")
def get_kpis():
    return jsonify({"kpis": quality_service.compute_live_kpis(current_app.config["DATABASE_PATH"])})


@quality_bp.post("/quality/defects")
@require_login
def log_defect():
    data = request.get_json(silent=True) or {}
    rec = quality_service.create_defect(
        current_app.config["DATABASE_PATH"],
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"defect": rec}), 201


@quality_bp.patch("/quality/defects/<int:defect_id>")
@require_roles("ADMIN", "QUALITY_MANAGER")
def update_defect(defect_id: int):
    data = request.get_json(silent=True) or {}
    rec = quality_service.update_defect_status(
        current_app.config["DATABASE_PATH"],
        defect_id,
        data.get("status", ""),
        data.get("resolution_note", ""),
        g.user,
    )
    return jsonify({"defect": rec})


@quality_bp.post("/quality/pdca")
@require_roles("ADMIN", "QUALITY_MANAGER")
def create_pdca():
    data = request.get_json(silent=True) or {}
    rec = quality_service.create_pdca_action(current_app.config["DATABASE_PATH"], data, g.user)
    return jsonify({"pdca": rec}), 201


@quality_bp.post("/quality/incidents")
@require_login
def report_incident():
    data = request.get_json(silent=True) or {}
    rec = quality_service.create_incident(current_app.config["DATABASE_PATH"], data, g.user)
    return jsonify({"incident": rec}), 201


@quality_bp.get("/quality/charts/<path:filename>")
@require_roles("ADMIN", "QUALITY_MANAGER", "HOSPITAL_MANAGER", "DOCTOR")
def serve_chart(filename: str):
    charts_dir = Path(current_app.config["CHARTS_DIR"])
    return send_from_directory(str(charts_dir), filename)


# --- Q01 Reliability Endpoints ---
@quality_bp.get("/reliability/audit")
@require_roles("ADMIN", "QUALITY_MANAGER", "HOSPITAL_MANAGER")
def audit_logs():
    raw_limit = request.args.get("limit", "120")
    try:
        limit = min(max(int(raw_limit), 1), 500)
    except ValueError:
        limit = 120
    logs = audit_service.list_audit_logs(
        current_app.config["DATABASE_PATH"],
        action=request.args.get("action"),
        entity_type=request.args.get("entity_type"),
        outcome=request.args.get("outcome"),
        username=request.args.get("username"),
        limit=limit,
    )
    return jsonify({"audit_logs": logs})


@quality_bp.get("/reliability/audit/verify")
@require_roles("ADMIN", "QUALITY_MANAGER", "HOSPITAL_MANAGER")
def verify_audit():
    return jsonify(audit_service.verify_audit_chain(current_app.config["DATABASE_PATH"]))


@quality_bp.get("/reliability/audit/export")
@require_roles("ADMIN", "QUALITY_MANAGER")
def export_audit_csv():
    logs = audit_service.list_audit_logs(current_app.config["DATABASE_PATH"], limit=500)
    buf = io.StringIO()
    if logs:
        writer = csv.DictWriter(buf, fieldnames=list(logs[0].keys()))
        writer.writeheader()
        writer.writerows(logs)
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=carecore_audit_log.csv"},
    )


@quality_bp.get("/reliability/errors")
@require_roles("ADMIN", "QUALITY_MANAGER")
def error_logs():
    return jsonify({"error_logs": audit_service.list_error_logs(current_app.config["DATABASE_PATH"])})


@quality_bp.patch("/reliability/errors/<int:error_id>/resolve")
@require_roles("ADMIN")
def resolve_error(error_id: int):
    return jsonify(audit_service.resolve_error_log(current_app.config["DATABASE_PATH"], error_id, g.user))


@quality_bp.get("/reliability/backups")
@require_roles("ADMIN", "QUALITY_MANAGER", "HOSPITAL_MANAGER")
def list_backups():
    return jsonify({"backups": backup_service.list_backups(current_app.config["DATABASE_PATH"])})


@quality_bp.post("/reliability/backups")
@require_roles("ADMIN")
def run_backup():
    data = request.get_json(silent=True) or {}
    rec = backup_service.create_backup(
        current_app.config["DATABASE_PATH"],
        current_app.config["BACKUP_DIR"],
        backup_type="MANUAL",
        actor=g.user,
        notes=(data.get("notes") or "Manual backup created from System Logs & Backups").strip()[:200],
        retention_count=current_app.config["BACKUP_RETENTION_COUNT"],
    )
    return jsonify({"backup": rec}), 201


@quality_bp.get("/reliability/backups/<int:backup_id>/verify")
@require_roles("ADMIN", "QUALITY_MANAGER")
def verify_backup(backup_id: int):
    return jsonify(backup_service.verify_backup_record(current_app.config["DATABASE_PATH"], backup_id))


@quality_bp.post("/reliability/backups/<int:backup_id>/restore")
@require_roles("ADMIN")
def restore_backup(backup_id: int):
    data = request.get_json(silent=True) or {}
    res = backup_service.restore_from_backup(
        current_app.config["DATABASE_PATH"],
        current_app.config["BACKUP_DIR"],
        backup_id,
        g.user,
        reason=data.get("reason", ""),
    )
    return jsonify(res)
