"""Full end-to-end OPD integration test: Reg -> Apt -> Queue -> Vitals -> Rx Allergy -> Lab Gate -> Bill -> Verify -> Release -> Timeline -> FHIR."""

from __future__ import annotations

from datetime import date, timedelta


def test_full_end_to_end_opd_journey(make_client):
    rec = make_client("reception", "Recep@123")
    nurse = make_client("nurse", "Nurse@123")
    doc = make_client("dr.mehta", "Doctor@123")
    cashier = make_client("cashier", "Cashier@123")
    lab = make_client("labtech", "LabTech@123")

    # 1. Book appointment & check in for patient 1 (Aarav, allergic to Penicillin)
    apt_date = (date.today() + timedelta(days=4)).isoformat()
    apt = rec.post("/api/appointments", json={
        "patient_id": 1, "doctor_id": 1, "appointment_date": apt_date, "slot_time": "15:00",
        "chief_complaint": "Fever and sore throat",
    }).get_json()["appointment"]
    assert rec.patch(f"/api/appointments/{apt['id']}/status", json={"status": "CHECKED_IN"}).status_code == 200

    # 2. Nurse starts encounter & records vitals (invalid BP rejected first!)
    enc = nurse.post(f"/api/appointments/{apt['id']}/start-encounter").get_json()["encounter"]
    assert nurse.post(f"/api/encounters/{enc['id']}/vitals", json={"systolic_bp": 70, "diastolic_bp": 110}).status_code == 400
    v_res = nurse.post(f"/api/encounters/{enc['id']}/vitals", json={"systolic_bp": 122, "diastolic_bp": 78, "heart_rate": 84, "temperature_c": 38.1, "spo2_pct": 97})
    assert v_res.status_code == 201

    # 3. Doctor adds diagnosis & tests allergy guard (Amoxicillin = Penicillin allergy -> blocked!)
    assert doc.post(f"/api/encounters/{enc['id']}/diagnoses", json={"icd_code": "J06.9", "diagnosis_name": "Acute URI"}).status_code == 201
    meds = doc.get("/api/catalogs").get_json()["medicines"]
    amox_id = next(m["id"] for m in meds if m["generic_name"] == "Amoxicillin")
    para_id = next(m["id"] for m in meds if m["generic_name"] == "Paracetamol")

    blocked_rx = doc.post(f"/api/encounters/{enc['id']}/prescriptions", json={
        "items": [{"medicine_id": amox_id, "dose": "1 cap", "frequency": "TDS", "duration_days": 5}],
    })
    assert blocked_rx.status_code == 409
    assert "ALLERGY ALERT" in blocked_rx.get_json()["message"]

    safe_rx = doc.post(f"/api/encounters/{enc['id']}/prescriptions", json={
        "items": [{"medicine_id": para_id, "dose": "1 tab", "frequency": "BD", "duration_days": 3}],
    })
    assert safe_rx.status_code == 201

    # 4. Doctor orders lab test -> creates BILLING_PENDING + linked draft bill
    tests = doc.get("/api/catalogs").get_json()["lab_tests"]
    cbc_id = next(t["id"] for t in tests if t["code"] == "LAB-CBC")
    lo = doc.post(f"/api/encounters/{enc['id']}/lab-orders", json={"test_ids": [cbc_id], "priority": "URGENT"}).get_json()["lab_order"]
    assert lo["status"] == "BILLING_PENDING"
    item_id = lo["items"][0]["id"]

    # 5. Lab Tech payment gate negative test -> HTTP 409!
    gate_block = lab.patch(f"/api/lab-orders/{lo['id']}/status", json={"status": "COLLECTED"})
    assert gate_block.status_code == 409
    assert "PAYMENT GATE BLOCKED" in gate_block.get_json()["message"]

    # 6. Cashier settles bill -> overpayment rejected, exact payment unlocks lab order
    bill_id = lo["bill_id"]
    total = float(lo["bill_total"])
    assert cashier.post(f"/api/bills/{bill_id}/pay", json={"amount": total + 50, "payment_mode": "UPI"}).status_code == 400
    paid_res = cashier.post(f"/api/bills/{bill_id}/pay", json={"amount": total, "payment_mode": "UPI"})
    assert paid_res.status_code == 200
    assert paid_res.get_json()["bill"]["status"] == "PAID"
    # Duplicate settlement rejected
    assert cashier.post(f"/api/bills/{bill_id}/pay", json={"amount": 10, "payment_mode": "CASH"}).status_code == 409

    # 7. Lab progresses PAID -> COLLECTED -> ACCEPTED -> PROCESSING, enters result, blocks unverified release, verifies & releases!
    assert lab.patch(f"/api/lab-orders/{lo['id']}/status", json={"status": "COLLECTED"}).status_code == 200
    assert lab.patch(f"/api/lab-orders/{lo['id']}/status", json={"status": "ACCEPTED"}).status_code == 200
    assert lab.patch(f"/api/lab-orders/{lo['id']}/status", json={"status": "PROCESSING"}).status_code == 200
    assert lab.post(f"/api/lab-orders/{lo['id']}/results", json={"lab_order_item_id": item_id, "result_value": "7.5"}).status_code == 201
    # Direct PROCESSING -> RELEASED blocked!
    assert lab.patch(f"/api/lab-orders/{lo['id']}/status", json={"status": "RELEASED"}).status_code == 409
    assert lab.patch(f"/api/lab-orders/{lo['id']}/status", json={"status": "VERIFIED"}).status_code == 200
    assert lab.patch(f"/api/lab-orders/{lo['id']}/status", json={"status": "RELEASED"}).status_code == 200

    # 8. Complete encounter, follow-up, verify timeline & FHIR R4 export
    fdate = (date.today() + timedelta(days=10)).isoformat()
    assert doc.post(f"/api/encounters/{enc['id']}/followups", json={"follow_up_date": fdate, "instructions": "Review with report"}).status_code == 201
    assert doc.patch(f"/api/encounters/{enc['id']}/soap", json={"assessment_notes": "Stable", "complete": True}).status_code == 200

    tl = doc.get("/api/patients/1/timeline").get_json()["timeline"]
    assert any(e["id"] == enc["id"] and e["status"] == "COMPLETED" for e in tl["encounters"])
    fhir = doc.get("/api/patients/1/fhir").get_json()
    assert fhir["resourceType"] == "Bundle"
    assert any(e["resource"]["resourceType"] == "DiagnosticReport" for e in fhir["entry"])
