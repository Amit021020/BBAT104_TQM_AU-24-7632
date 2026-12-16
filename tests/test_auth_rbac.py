"""Auth, bcrypt hashing, CSRF, lockout, and server-side 9-role RBAC negative tests."""

from __future__ import annotations

from app.db.connection import get_connection


def test_passwords_stored_as_bcrypt_hashes(app):
    with get_connection(app.config["DATABASE_PATH"]) as conn:
        rows = conn.execute("SELECT username, password_hash FROM users").fetchall()
    assert len(rows) >= 9
    for r in rows:
        assert r["password_hash"].startswith("$2b$") or r["password_hash"].startswith("$2a$")
        assert "Admin@123" not in r["password_hash"]
    with get_connection(app.config["DATABASE_PATH"]) as conn:
        role_codes = {r["code"] for r in conn.execute("SELECT code FROM roles").fetchall()}
    assert role_codes == {"ADMIN", "RECEPTIONIST", "DOCTOR", "CASHIER", "LAB_TECH", "PATIENT"}


def test_csrf_missing_rejected(client):
    res = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"}, include_csrf=False)
    assert res.status_code == 403
    assert res.get_json()["error"] == "CSRF_INVALID"


def test_unauthenticated_api_returns_401(client):
    assert client.get("/api/patients").status_code == 401
    assert client.get("/api/reliability/backups").status_code == 401


def test_account_lockout_and_admin_unlock(make_client):
    c = make_client()
    for _ in range(5):
        r = c.login("cashier", "WrongPwd99")
        assert r.status_code == 401
    locked = c.login("cashier", "Cashier@123")
    assert locked.status_code == 401
    assert "locked" in locked.get_json()["message"].lower()

    admin = make_client("admin", "Admin@123")
    users = admin.get("/api/admin/users").get_json()["users"]
    cashier_id = next(u["id"] for u in users if u["username"] == "cashier")
    res_unlock = admin.patch(f"/api/admin/users/{cashier_id}", json={"unlock": True})
    assert res_unlock.status_code == 200

    assert c.login("cashier", "Cashier@123").status_code == 200


def test_role_scoped_dashboards_do_not_leak_unrelated_data(make_client):
    patient = make_client("patient.aarav", "Patient@123")
    pd = patient.get("/api/dashboard/summary").get_json()
    assert pd["role"] == "PATIENT"
    assert set(pd["counts"].keys()) == {"upcoming_appointments", "pending_bills", "released_reports", "total_visits"}
    assert "revenue" not in pd["counts"]
    assert "patients" not in pd["counts"]
    assert "reliability" not in pd
    assert "kpis" not in pd

    cashier = make_client("cashier", "Cashier@123")
    cd = cashier.get("/api/dashboard/summary").get_json()
    assert cd["role"] == "CASHIER"
    assert "patients" not in cd["counts"]
    assert "reliability" not in cd

    doc = make_client("dr.mehta", "Doctor@123")
    dd = doc.get("/api/dashboard/summary").get_json()
    assert dd["role"] == "DOCTOR"
    assert "revenue" not in dd["counts"]
    assert "reliability" not in dd

    rec = make_client("reception", "Recep@123")
    rd = rec.get("/api/dashboard/summary").get_json()
    assert rd["role"] == "RECEPTIONIST"
    assert "revenue" not in rd["counts"]
    assert "reliability" not in rd

    lab = make_client("labtech", "LabTech@123")
    ld = lab.get("/api/dashboard/summary").get_json()
    assert ld["role"] == "LAB_TECH"
    assert "revenue" not in ld["counts"]
    assert "patients" not in ld["counts"]

    admin = make_client("admin", "Admin@123")
    ad = admin.get("/api/dashboard/summary").get_json()
    assert ad["role"] == "ADMIN"
    assert "patients" in ad["counts"]
    assert "kpis" in ad
    assert "reliability" in ad


def test_rbac_denies_unauthorized_roles_server_side(make_client):
    reception = make_client("reception", "Recep@123")
    assert reception.post("/api/encounters/1/diagnoses", json={"icd_code": "J06.9", "diagnosis_name": "Unauthorized test"}).status_code == 403
    assert reception.get("/api/admin/users").status_code == 403
    assert reception.post("/api/reliability/backups", json={}).status_code == 403

    cashier = make_client("cashier", "Cashier@123")
    assert cashier.get("/api/encounters").status_code == 403
    assert cashier.post("/api/encounters/1/prescriptions", json={"items": []}).status_code == 403

    # Separation of duties: Admin cannot author clinical diagnoses
    admin = make_client("admin", "Admin@123")
    assert admin.post("/api/encounters/1/diagnoses", json={"icd_code": "I10", "diagnosis_name": "Hypertension"}).status_code == 403

    # Patient isolation: Patient cannot read another patient's record
    patient = make_client("patient.aarav", "Patient@123")
    assert patient.get("/api/patients/2/timeline").status_code == 403
    assert patient.get("/api/patients/1/timeline").status_code == 200
    assert patient.get("/api/patients").status_code == 403

    # Verify denials were captured in audit_logs
    audits = admin.get("/api/reliability/audit?action=RBAC_DENIED&outcome=DENIED").get_json()["audit_logs"]
    assert len(audits) >= 4
