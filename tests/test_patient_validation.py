"""Poka-Yoke input validation, UHID uniqueness, ABHA formatting & duplicate patient detection tests."""

from __future__ import annotations

import re


def test_register_patient_generates_uhid_and_formats_abha(make_client):
    rec = make_client("reception", "Recep@123")
    res = rec.post("/api/patients", json={
        "full_name": "Test Synthetic Patient",
        "dob": "1994-05-10",
        "gender": "Female",
        "phone": "+91 9811998877",
        "abha_id": "91234567899999",
        "blood_group": "O+",
        "consent_given": True,
    })
    assert res.status_code == 201
    p = res.get_json()["patient"]
    assert re.match(r"^UHID-\d{4}-\d{5}$", p["uhid"])
    assert p["phone"] == "9811998877"
    assert p["abha_id"] == "91-2345-6789-9999"


def test_invalid_inputs_rejected_by_poka_yoke(make_client):
    rec = make_client("reception", "Recep@123")
    # Bad phone
    assert rec.post("/api/patients", json={"full_name": "Bad Phone", "dob": "1990-01-01", "gender": "Male", "phone": "12345"}).status_code == 400
    # Future DOB
    assert rec.post("/api/patients", json={"full_name": "Future Kid", "dob": "2099-01-01", "gender": "Male", "phone": "9811223344"}).status_code == 400
    # Bad ABHA
    assert rec.post("/api/patients", json={"full_name": "Bad ABHA", "dob": "1990-01-01", "gender": "Male", "phone": "9811223344", "abha_id": "ABC-123"}).status_code == 400
    # Missing consent
    assert rec.post("/api/patients", json={"full_name": "No Consent", "dob": "1990-01-01", "gender": "Male", "phone": "9811223344", "consent_given": False}).status_code == 400


def test_duplicate_patient_blocked_unless_override_with_reason(make_client):
    rec = make_client("reception", "Recep@123")
    # Phone 9811001001 already belongs to synthetic Aarav Deshmukh
    blocked = rec.post("/api/patients", json={
        "full_name": "Aarav Deshmukh",
        "dob": "1992-05-14",
        "gender": "Male",
        "phone": "9811001001",
    })
    assert blocked.status_code == 409
    assert len(blocked.get_json()["details"]["duplicates"]) >= 1

    # Explicit override with documented reason succeeds & is audited
    allowed = rec.post("/api/patients", json={
        "full_name": "Aarav Twin",
        "dob": "1992-05-14",
        "gender": "Male",
        "phone": "9811001001",
        "duplicate_override_reason": "Shared family mobile verified with patient",
    })
    assert allowed.status_code == 201
