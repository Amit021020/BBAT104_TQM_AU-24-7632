"""Q01 Authentication, bcrypt hashing, account lockout, and server-side RBAC."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

import bcrypt
from flask import current_app, g, jsonify, redirect, request, session, url_for

from app.db.connection import get_connection, rows_to_dicts, transaction
from app.services.audit_service import append_audit_event, log_audit
from app.services.exceptions import (
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.services.validators import require_text, validate_email, validate_password, validate_username


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_password(plain_password: str) -> str:
    """Hash a password with bcrypt and per-user random salt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a password against its stored bcrypt hash in constant time."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))
    except ValueError:
        return False


def _load_user_profile(conn, user_id: int) -> dict | None:
    user = conn.execute(
        """
        SELECT id, username, full_name, email, is_active, failed_attempts,
               locked_until, last_login_at, created_at, updated_at
        FROM users WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    if user is None:
        return None
    roles = [
        r["code"]
        for r in conn.execute(
            """
            SELECT r.code FROM roles r
            JOIN user_roles ur ON ur.role_id = r.id
            WHERE ur.user_id = ?
            ORDER BY r.code
            """,
            (user_id,),
        ).fetchall()
    ]
    perms = [
        p["code"]
        for p in conn.execute(
            """
            SELECT DISTINCT p.code FROM permissions p
            JOIN role_permissions rp ON rp.permission_id = p.id
            JOIN user_roles ur ON ur.role_id = rp.role_id
            WHERE ur.user_id = ?
            ORDER BY p.code
            """,
            (user_id,),
        ).fetchall()
    ]
    doc = conn.execute("SELECT id, department_id FROM doctors WHERE user_id = ?", (user_id,)).fetchone()
    pat = conn.execute("SELECT id, uhid FROM patients WHERE portal_user_id = ?", (user_id,)).fetchone()
    profile = dict(user)
    profile["roles"] = roles
    profile["primary_role"] = roles[0] if roles else "UNKNOWN"
    profile["permissions"] = perms
    profile["doctor_id"] = doc["id"] if doc else None
    profile["doctor_department_id"] = doc["department_id"] if doc else None
    profile["patient_id"] = pat["id"] if pat else None
    profile["patient_uhid"] = pat["uhid"] if pat else None
    return profile


def get_user_profile(db_path: str | Path, user_id: int) -> dict | None:
    with get_connection(db_path) as conn:
        return _load_user_profile(conn, user_id)


def authenticate_user(
    db_path: str | Path,
    username_raw: str,
    password_raw: str,
    *,
    max_failed_attempts: int = 5,
    lockout_minutes: int = 10,
    ip_address: str = "",
) -> dict:
    """Authenticate user with lockout defense and immutable audit logging."""
    username = (username_raw or "").strip().lower()
    if not username or not password_raw:
        raise ValidationError("Username and password are required.")

    now = _utc_now()
    now_iso = _utc_iso(now)
    auth_error_msg: str | None = None
    profile: dict | None = None

    with transaction(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            append_audit_event(
                conn,
                action="LOGIN_FAILED",
                entity_type="AUTH",
                entity_id=username,
                username=username,
                user_role="UNKNOWN",
                outcome="DENIED",
                ip_address=ip_address,
                details="Unknown username",
            )
            auth_error_msg = "Invalid username or password."
        else:
            user_id = row["id"]
            role_row = conn.execute(
                "SELECT r.code FROM roles r JOIN user_roles ur ON ur.role_id = r.id WHERE ur.user_id = ? LIMIT 1",
                (user_id,),
            ).fetchone()
            primary_role = role_row["code"] if role_row else "UNKNOWN"

            if not row["is_active"]:
                append_audit_event(
                    conn,
                    action="LOGIN_BLOCKED",
                    entity_type="AUTH",
                    entity_id=user_id,
                    user_id=user_id,
                    username=username,
                    user_role=primary_role,
                    outcome="DENIED",
                    ip_address=ip_address,
                    details="Inactive account",
                )
                auth_error_msg = "This account is deactivated. Contact System Administrator."
            elif row["locked_until"] and datetime.fromisoformat(row["locked_until"].replace("Z", "+00:00")) > now:
                locked_dt = datetime.fromisoformat(row["locked_until"].replace("Z", "+00:00"))
                remaining_min = max(1, int((locked_dt - now).total_seconds() // 60) + 1)
                append_audit_event(
                    conn,
                    action="LOGIN_LOCKED",
                    entity_type="AUTH",
                    entity_id=user_id,
                    user_id=user_id,
                    username=username,
                    user_role=primary_role,
                    outcome="DENIED",
                    ip_address=ip_address,
                    details=f"Account locked for {remaining_min}m more",
                )
                auth_error_msg = (
                    f"Account temporarily locked after repeated failures. Try again in {remaining_min} minute(s)."
                )
            elif not verify_password(password_raw, row["password_hash"]):
                new_attempts = int(row["failed_attempts"]) + 1
                locked_until = None
                detail = f"Bad password (attempt {new_attempts}/{max_failed_attempts})"
                if new_attempts >= max_failed_attempts:
                    locked_until = _utc_iso(now + timedelta(minutes=lockout_minutes))
                    detail = f"Account locked until {locked_until}"
                conn.execute(
                    "UPDATE users SET failed_attempts = ?, locked_until = ?, updated_at = ? WHERE id = ?",
                    (new_attempts, locked_until, now_iso, user_id),
                )
                append_audit_event(
                    conn,
                    action="LOGIN_FAILED",
                    entity_type="AUTH",
                    entity_id=user_id,
                    user_id=user_id,
                    username=username,
                    user_role=primary_role,
                    outcome="DENIED",
                    ip_address=ip_address,
                    details=detail,
                )
                auth_error_msg = (
                    f"Account locked for {lockout_minutes} minutes after {max_failed_attempts} failed attempts."
                    if locked_until
                    else "Invalid username or password."
                )
            else:
                # Success: reset failure counter & record login
                conn.execute(
                    "UPDATE users SET failed_attempts = 0, locked_until = NULL, last_login_at = ?, updated_at = ? WHERE id = ?",
                    (now_iso, now_iso, user_id),
                )
                append_audit_event(
                    conn,
                    action="LOGIN_SUCCESS",
                    entity_type="AUTH",
                    entity_id=user_id,
                    user_id=user_id,
                    username=username,
                    user_role=primary_role,
                    outcome="SUCCESS",
                    ip_address=ip_address,
                    details="Authenticated successfully",
                )
                profile = _load_user_profile(conn, user_id)

    # Raise AFTER transaction commits so failed_attempts, locked_until & LOGIN_FAILED audit persist!
    if auth_error_msg is not None:
        raise AuthenticationError(auth_error_msg)

    return profile


def list_users_and_roles(db_path: str | Path) -> dict:
    with get_connection(db_path) as conn:
        users = rows_to_dicts(
            conn.execute(
                """
                SELECT u.id, u.username, u.full_name, u.email, u.is_active,
                       u.failed_attempts, u.locked_until, u.last_login_at, u.created_at,
                       GROUP_CONCAT(r.code, ',') AS role_codes
                FROM users u
                LEFT JOIN user_roles ur ON ur.user_id = u.id
                LEFT JOIN roles r ON r.id = ur.role_id
                GROUP BY u.id
                ORDER BY u.id
                """
            ).fetchall()
        )
        for u in users:
            u["roles"] = u["role_codes"].split(",") if u["role_codes"] else []
        roles = rows_to_dicts(conn.execute("SELECT * FROM roles ORDER BY code").fetchall())
    return {"users": users, "roles": roles}


def create_user(db_path: str | Path, payload: dict, actor: dict, ip_address: str = "") -> dict:
    username = validate_username(payload.get("username"))
    full_name = require_text(payload.get("full_name"), "Full name", min_len=2, max_len=100)
    email = validate_email(payload.get("email"), required=True)
    password = validate_password(payload.get("password"))
    role_code = (payload.get("role_code") or "").strip().upper()
    if not role_code:
        raise ValidationError("Role is required.", field_errors={"role_code": "Required"})

    now_iso = _utc_iso()
    pwd_hash = hash_password(password)

    with transaction(db_path) as conn:
        role = conn.execute("SELECT id, code FROM roles WHERE code = ?", (role_code,)).fetchone()
        if role is None:
            raise ValidationError(f"Unknown role code: {role_code}")
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?", (username, email)
        ).fetchone()
        if existing:
            raise ConflictError("A user with that username or email already exists.")
        cur = conn.execute(
            """
            INSERT INTO users (username, full_name, email, password_hash, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (username, full_name, email, pwd_hash, now_iso, now_iso),
        )
        user_id = cur.lastrowid
        conn.execute(
            "INSERT INTO user_roles (user_id, role_id, assigned_at) VALUES (?, ?, ?)",
            (user_id, role["id"], now_iso),
        )
        append_audit_event(
            conn,
            action="USER_CREATE",
            entity_type="USER",
            entity_id=user_id,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details={"created_username": username, "role": role_code},
        )
        return _load_user_profile(conn, user_id)


def update_user_status_or_unlock(
    db_path: str | Path,
    target_user_id: int,
    payload: dict,
    actor: dict,
    ip_address: str = "",
) -> dict:
    now_iso = _utc_iso()
    with transaction(db_path) as conn:
        target = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
        if target is None:
            raise NotFoundError("User not found.")

        updates: list[str] = []
        params: list = []
        actions_taken: dict = {}

        if "is_active" in payload:
            new_active = 1 if bool(payload["is_active"]) else 0
            if target_user_id == actor["id"] and new_active == 0:
                raise ValidationError("You cannot deactivate your own active administrator account.")
            updates.append("is_active = ?")
            params.append(new_active)
            actions_taken["is_active"] = bool(new_active)

        if payload.get("unlock"):
            updates.append("failed_attempts = 0")
            updates.append("locked_until = NULL")
            actions_taken["unlocked"] = True

        if payload.get("reset_password"):
            new_pwd = validate_password(payload["reset_password"])
            updates.append("password_hash = ?")
            params.append(hash_password(new_pwd))
            updates.append("failed_attempts = 0")
            updates.append("locked_until = NULL")
            actions_taken["password_reset"] = True

        if updates:
            updates.append("updated_at = ?")
            params.append(now_iso)
            params.append(target_user_id)
            conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)

        if payload.get("role_code"):
            role_code = payload["role_code"].strip().upper()
            role = conn.execute("SELECT id, code FROM roles WHERE code = ?", (role_code,)).fetchone()
            if role is None:
                raise ValidationError(f"Unknown role code: {role_code}")
            if target_user_id == actor["id"] and role_code != "ADMIN":
                raise ValidationError("You cannot remove your own ADMIN role.")
            conn.execute("DELETE FROM user_roles WHERE user_id = ?", (target_user_id,))
            conn.execute(
                "INSERT INTO user_roles (user_id, role_id, assigned_at) VALUES (?, ?, ?)",
                (target_user_id, role["id"], now_iso),
            )
            actions_taken["role_code"] = role_code

        append_audit_event(
            conn,
            action="USER_UPDATE",
            entity_type="USER",
            entity_id=target_user_id,
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details=actions_taken,
        )
        return _load_user_profile(conn, target_user_id)


def change_own_password(db_path: str | Path, actor: dict, current_password: str, new_password: str, ip_address: str = "") -> None:
    validate_password(new_password)
    with transaction(db_path) as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (actor["id"],)).fetchone()
        if row is None or not verify_password(current_password or "", row["password_hash"]):
            raise AuthenticationError("Current password is incorrect.")
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (hash_password(new_password), _utc_iso(), actor["id"]),
        )
        append_audit_event(
            conn,
            action="PASSWORD_CHANGE",
            entity_type="USER",
            entity_id=actor["id"],
            user_id=actor["id"],
            username=actor["username"],
            user_role=actor["primary_role"],
            ip_address=ip_address,
            details="Self-service password updated",
        )


def _is_api_request() -> bool:
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def require_login(fn):
    """Ensure request has an authenticated, non-expired session."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if getattr(g, "user", None) is None:
            if _is_api_request():
                return jsonify({"error": "AUTHENTICATION_ERROR", "message": "Authentication required."}), 401
            return redirect(url_for("pages.login_page", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def require_roles(*allowed_roles: str):
    """Enforce server-side RBAC and log every denied attempt to AuditLog."""
    allowed_set = set(allowed_roles)

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = getattr(g, "user", None)
            if user is None:
                if _is_api_request():
                    return jsonify({"error": "AUTHENTICATION_ERROR", "message": "Authentication required."}), 401
                return redirect(url_for("pages.login_page", next=request.path))
            user_roles = set(user.get("roles", []))
            if not (user_roles & allowed_set):
                log_audit(
                    current_app.config["DATABASE_PATH"],
                    action="RBAC_DENIED",
                    entity_type="ENDPOINT",
                    entity_id=f"{request.method} {request.path}",
                    actor=user,
                    outcome="DENIED",
                    ip_address=request.remote_addr or "",
                    details={"required_roles": sorted(allowed_set), "user_roles": sorted(user_roles)},
                )
                if _is_api_request():
                    return (
                        jsonify({
                            "error": "FORBIDDEN",
                            "message": f"Access denied. Requires one of roles: {', '.join(sorted(allowed_set))}.",
                        }),
                        403,
                    )
                raise ForbiddenError(
                    f"Your role ({user['primary_role']}) is not authorized to access this page."
                )
            return fn(*args, **kwargs)
        return wrapper
    return decorator
