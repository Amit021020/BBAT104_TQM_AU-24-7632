"""Authentication & Admin User Management API routes."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, current_app, g, jsonify, request, session

from app.services import auth_service
from app.services.audit_service import log_audit
from app.services.auth_service import require_login, require_roles

auth_bp = Blueprint("auth", __name__, url_prefix="/api")


@auth_bp.get("/auth/csrf")
def get_csrf():
    return jsonify({"csrf_token": g.csrf_token})


@auth_bp.post("/auth/login")
def login():
    data = request.get_json(silent=True) or request.form.to_dict()
    profile = auth_service.authenticate_user(
        current_app.config["DATABASE_PATH"],
        data.get("username", ""),
        data.get("password", ""),
        max_failed_attempts=current_app.config["MAX_FAILED_LOGINS"],
        lockout_minutes=current_app.config["LOCKOUT_MINUTES"],
        ip_address=request.remote_addr or "",
    )
    session["user_id"] = profile["id"]
    session["last_activity"] = datetime.now(timezone.utc).isoformat()
    return jsonify({"user": profile, "csrf_token": session["csrf_token"]})


@auth_bp.post("/auth/logout")
def logout():
    user = getattr(g, "user", None)
    if user:
        log_audit(
            current_app.config["DATABASE_PATH"],
            action="LOGOUT",
            entity_type="AUTH",
            entity_id=user["id"],
            actor=user,
            ip_address=request.remote_addr or "",
            details="User signed out",
        )
    session.clear()
    return jsonify({"logged_out": True})


@auth_bp.get("/auth/me")
@require_login
def me():
    return jsonify({"user": g.user})


@auth_bp.post("/auth/change-password")
@require_login
def change_password():
    data = request.get_json(silent=True) or {}
    auth_service.change_own_password(
        current_app.config["DATABASE_PATH"],
        g.user,
        data.get("current_password", ""),
        data.get("new_password", ""),
        ip_address=request.remote_addr or "",
    )
    return jsonify({"updated": True})


@auth_bp.get("/admin/users")
@require_roles("ADMIN")
def list_users():
    return jsonify(auth_service.list_users_and_roles(current_app.config["DATABASE_PATH"]))


@auth_bp.post("/admin/users")
@require_roles("ADMIN")
def create_user():
    data = request.get_json(silent=True) or {}
    user = auth_service.create_user(
        current_app.config["DATABASE_PATH"],
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"user": user}), 201


@auth_bp.patch("/admin/users/<int:user_id>")
@require_roles("ADMIN")
def update_user(user_id: int):
    data = request.get_json(silent=True) or {}
    user = auth_service.update_user_status_or_unlock(
        current_app.config["DATABASE_PATH"],
        user_id,
        data,
        g.user,
        ip_address=request.remote_addr or "",
    )
    return jsonify({"user": user})
