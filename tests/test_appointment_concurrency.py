"""Schedule-derived slots, off-hours rejection, state machine & threaded concurrency tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from app.services import appointment_service
from app.services.exceptions import ConflictError


def test_dynamic_slots_and_off_schedule_rejected(make_client):
    rec = make_client("reception", "Recep@123")
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    slots_res = rec.get(f"/api/doctors/1/slots?date={tomorrow}")
    assert slots_res.status_code == 200
    assert "09:00" in slots_res.get_json()["available_slots"]

    # Off-hours booking (03:00) rejected
    bad = rec.post("/api/appointments", json={
        "patient_id": 1, "doctor_id": 1, "appointment_date": tomorrow, "slot_time": "03:00",
    })
    assert bad.status_code == 400
    assert "outside" in bad.get_json()["message"].lower()


def test_concurrent_double_booking_allows_exactly_one(app):
    target_date = (date.today() + timedelta(days=3)).isoformat()
    db_path = app.config["DATABASE_PATH"]
    actor = {"id": 2, "username": "reception", "primary_role": "RECEPTIONIST", "roles": ["RECEPTIONIST"]}

    def attempt(patient_id: int):
        try:
            appointment_service.book_appointment(
                db_path,
                {"patient_id": patient_id, "doctor_id": 1, "appointment_date": target_date, "slot_time": "14:20"},
                actor,
            )
            return "BOOKED"
        except ConflictError:
            return "CONFLICT"

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(attempt, [1, 2, 3, 4, 5, 6]))

    assert outcomes.count("BOOKED") == 1
    assert outcomes.count("CONFLICT") == 5


def test_appointment_state_machine_enforces_rules(make_client):
    rec = make_client("reception", "Recep@123")
    target_date = (date.today() + timedelta(days=2)).isoformat()
    apt = rec.post("/api/appointments", json={
        "patient_id": 2, "doctor_id": 2, "appointment_date": target_date, "slot_time": "09:40",
    }).get_json()["appointment"]

    # Illegal jump CONFIRMED -> COMPLETED
    assert rec.patch(f"/api/appointments/{apt['id']}/status", json={"status": "COMPLETED"}).status_code == 409
    # Cancel without reason rejected
    assert rec.patch(f"/api/appointments/{apt['id']}/status", json={"status": "CANCELLED", "reason": ""}).status_code == 400
    # Valid check-in issues token
    ci = rec.patch(f"/api/appointments/{apt['id']}/status", json={"status": "CHECKED_IN"})
    assert ci.status_code == 200
    assert ci.get_json()["appointment"]["token_label"].startswith("CAR-")
