"""Timestamp-derived KPI, Defect Checksheet, Incident & PDCA workflow tests."""

from __future__ import annotations


def test_live_kpis_computed_from_timestamps(make_client):
    qm = make_client("quality", "Quality@123")
    res = qm.get("/api/quality/kpis")
    assert res.status_code == 200
    kpis = {k["kpi_code"]: k for k in res.get_json()["kpis"]}
    for required_code in ("OPD_WAIT_TIME", "REG_TIME", "DOCTOR_CYCLE_TIME", "LAB_TAT", "BILLING_TAT", "NO_SHOW_RATE"):
        assert required_code in kpis
        assert kpis[required_code]["sample_size"] > 0
        assert kpis[required_code]["value"] is not None


def test_defect_checksheet_and_pdca_lifecycle(make_client):
    qm = make_client("quality", "Quality@123")
    d = qm.post("/api/quality/defects", json={
        "category": "Queue Timeout Alert",
        "sub_cause": "Late triage reminder",
        "module": "M02 Queue",
        "severity": "Low",
        "fishbone_branch": "People",
        "occurrence_count": 3,
    })
    assert d.status_code == 201
    did = d.get_json()["defect"]["id"]

    # Closing without note rejected
    assert qm.patch(f"/api/quality/defects/{did}", json={"status": "Resolved", "resolution_note": ""}).status_code == 400
    # Closing with verification note succeeds
    assert qm.patch(f"/api/quality/defects/{did}", json={"status": "Resolved", "resolution_note": "Added SLA badge on queue board"}).status_code == 200

    # PDCA requires Check & Act when marking Completed
    assert qm.post("/api/quality/pdca", json={
        "phase_focus": "Test cycle", "plan_text": "Reduce wait", "do_action": "Add badge",
        "check_metric_before": "22 min", "owner": "Quality", "due_date": "2026-12-30", "status": "Completed",
    }).status_code == 400

    ok_pdca = qm.post("/api/quality/pdca", json={
        "phase_focus": "Test cycle", "plan_text": "Reduce wait", "do_action": "Add badge",
        "check_metric_before": "22 min", "check_metric_after": "15 min", "act_decision": "Standardize",
        "owner": "Quality", "due_date": "2026-12-30", "status": "Completed",
    })
    assert ok_pdca.status_code == 201
