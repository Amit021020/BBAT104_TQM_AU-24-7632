"""CareCore HMS Flask application factory with security headers, CSRF, RBAC, and error recovery."""

from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request, session

from app.config import BaseConfig
from app.db.migrate import init_schema
from app.db.seed import seed_database
from app.services.audit_service import record_system_error
from app.services.auth_service import get_user_profile
from app.services.backup_service import AutoBackupScheduler
from app.services.exceptions import CareCoreError

_SCHEDULER: AutoBackupScheduler | None = None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def create_app(config_object=BaseConfig, *, seed_demo: bool = True) -> Flask:
    """Create and configure the modular CareCore HMS Flask application."""
    app = Flask(
        __name__,
        template_folder=str(Path(__file__).parent / "templates"),
        static_folder=str(Path(__file__).parent / "static"),
    )
    app.config.from_object(config_object)

    db_path = Path(app.config["DATABASE_PATH"])
    backup_dir = Path(app.config["BACKUP_DIR"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=True)

    init_schema(db_path)
    if seed_demo:
        seed_database(db_path)

    # Register blueprints
    from app.routes.appointment_routes import appointment_bp
    from app.routes.auth_routes import auth_bp
    from app.routes.billing_routes import billing_bp
    from app.routes.clinical_routes import clinical_bp
    from app.routes.lab_routes import lab_bp
    from app.routes.page_routes import page_bp
    from app.routes.patient_routes import patient_bp
    from app.routes.quality_routes import quality_bp

    app.register_blueprint(page_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(patient_bp)
    app.register_blueprint(appointment_bp)
    app.register_blueprint(clinical_bp)
    app.register_blueprint(lab_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(quality_bp)

    @app.before_request
    def _load_session_and_csrf():
        # Ensure per-session CSRF token
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(24)
        g.csrf_token = session["csrf_token"]
        g.user = None

        uid = session.get("user_id")
        if uid is not None:
            last_seen = session.get("last_activity")
            timeout_min = int(app.config.get("SESSION_TIMEOUT_MINUTES", 30))
            if last_seen:
                try:
                    last_dt = datetime.fromisoformat(last_seen)
                    if (_utc_now() - last_dt) > timedelta(minutes=timeout_min):
                        session.clear()
                        session["csrf_token"] = secrets.token_hex(24)
                        g.csrf_token = session["csrf_token"]
                        if request.path.startswith("/api/"):
                            return jsonify({"error": "SESSION_EXPIRED", "message": "Session timed out. Please sign in again."}), 401
                        return None
                except ValueError:
                    session.clear()
                    return None
            profile = get_user_profile(db_path, int(uid))
            if profile and profile["is_active"]:
                g.user = profile
                session["last_activity"] = _utc_now().isoformat()
            else:
                session.clear()

        # Verify CSRF on mutating requests (exempt login JSON only? No — login form/API also sends token!)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and not app.config.get("WTF_CSRF_DISABLED", False):
            # Allow disabled only when explicitly set; tests pass real CSRF tokens via helper
            sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
            if not sent and request.is_json:
                body = request.get_json(silent=True) or {}
                sent = body.get("csrf_token")
            if not sent or not secrets.compare_digest(str(sent), str(session.get("csrf_token", ""))):
                if request.path.startswith("/api/"):
                    return jsonify({"error": "CSRF_INVALID", "message": "Missing or invalid CSRF token. Refresh and retry."}), 403
                return render_template("error.html", code=403, title="Security Check Failed", message="Missing or invalid CSRF token. Please refresh and retry."), 403

    @app.after_request
    def _security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; "
            "font-src 'self' data:; "
            "frame-ancestors 'none';"
        )
        return response

    @app.context_processor
    def _inject_template_globals():
        return {
            "current_user": getattr(g, "user", None),
            "csrf_token": getattr(g, "csrf_token", ""),
            "app_name": app.config["APP_NAME"],
            "app_version": app.config["APP_VERSION"],
        }

    # Standardized Q01 Error Recovery Handlers (never leak stack traces)
    @app.errorhandler(CareCoreError)
    def _handle_domain_error(err: CareCoreError):
        if request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json":
            return (
                jsonify({
                    "error": err.error_code,
                    "message": err.message,
                    "field_errors": err.field_errors,
                    "details": err.details,
                }),
                err.status_code,
            )
        return (
            render_template(
                "error.html",
                code=err.status_code,
                title=err.error_code.replace("_", " ").title(),
                message=err.message,
            ),
            err.status_code,
        )

    @app.errorhandler(404)
    def _handle_404(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "NOT_FOUND", "message": "Requested endpoint does not exist."}), 404
        return render_template("error.html", code=404, title="Page Not Found", message="The requested page could not be found."), 404

    @app.errorhandler(Exception)
    def _handle_unexpected(err: Exception):
        user_id = g.user["id"] if getattr(g, "user", None) else None
        cid = record_system_error(
            db_path,
            module=request.blueprint or "app",
            error=err,
            request_path=request.path,
            user_id=user_id,
            severity="ERROR",
        )
        if request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json":
            return (
                jsonify({
                    "error": "INTERNAL_ERROR",
                    "correlation_id": cid,
                    "message": f"An unexpected error occurred and was safely logged (Ref: {cid}). No partial data was committed.",
                }),
                500,
            )
        return (
            render_template(
                "error.html",
                code=500,
                title="Unexpected Error Recovered",
                message=f"Your request encountered an issue and was rolled back safely. Reference ID: {cid}",
            ),
            500,
        )

    # Start Q01 background auto-backup scheduler (skip in testing/reloader parent)
    global _SCHEDULER
    if (
        app.config.get("AUTO_BACKUP_ENABLED")
        and not app.config.get("TESTING")
        and os.environ.get("WERKZEUG_RUN_MAIN", "true") == "true"
    ):
        _SCHEDULER = AutoBackupScheduler(
            db_path=db_path,
            backup_dir=backup_dir,
            interval_minutes=app.config.get("AUTO_BACKUP_INTERVAL_MINUTES", 30),
            retention_count=app.config.get("BACKUP_RETENTION_COUNT", 14),
        )
        _SCHEDULER.start()

    return app
