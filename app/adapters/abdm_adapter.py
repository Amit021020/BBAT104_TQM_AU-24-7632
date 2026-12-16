"""P4 Interoperability Prototype Adapter: ABDM / HL7 FHIR R4 Bundle Exporter.

NOTE: This module is a documented prototype adapter demonstrating ABDM-ready
data separation (internal UHID vs optional synthetic ABHA identifier) and
structured FHIR R4 JSON export. It does NOT connect to a live ABDM sandbox.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.services.validators import validate_abha


def export_patient_fhir_bundle(patient: dict, timeline: dict) -> dict:
    """Build a synthetic HL7 FHIR R4 Collection Bundle for a patient summary."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    identifiers = [
        {
            "use": "official",
            "system": "urn:carecore-hms:uhid",
            "value": patient["uhid"],
        }
    ]
    if patient.get("abha_id"):
        normalized = validate_abha(patient["abha_id"])
        identifiers.append(
            {
                "use": "secondary",
                "system": "https://healthid.abdm.gov.in",
                "value": normalized,
            }
        )

    patient_resource = {
        "resourceType": "Patient",
        "id": str(patient["id"]),
        "identifier": identifiers,
        "name": [{"text": patient["full_name"]}],
        "gender": patient["gender"].lower(),
        "birthDate": patient["dob"],
        "telecom": [{"system": "phone", "value": patient["phone"]}],
    }

    entries = [{"resource": patient_resource}]

    for enc in timeline.get("encounters", []):
        entries.append(
            {
                "resource": {
                    "resourceType": "Encounter",
                    "id": f"enc-{enc['id']}",
                    "status": "finished" if enc["status"] == "COMPLETED" else "in-progress",
                    "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB", "display": "Outpatient"},
                    "subject": {"reference": f"Patient/{patient['id']}"},
                    "period": {"start": enc["started_at"], "end": enc.get("completed_at")},
                    "reasonCode": [{"text": enc["chief_complaint"]}],
                }
            }
        )

    for dg in timeline.get("diagnoses", []):
        entries.append(
            {
                "resource": {
                    "resourceType": "Condition",
                    "id": f"cond-{dg['id']}",
                    "code": {
                        "coding": [{"system": "http://hl7.org/fhir/sid/icd-10", "code": dg["icd_code"], "display": dg["diagnosis_name"]}]
                    },
                    "subject": {"reference": f"Patient/{patient['id']}"},
                    "recordedDate": dg["recorded_at"],
                }
            }
        )

    for lo in timeline.get("lab_orders", []):
        if lo["status"] != "RELEASED":
            continue
        for item in lo.get("items", []):
            if item.get("result_value") is None:
                continue
            entries.append(
                {
                    "resource": {
                        "resourceType": "DiagnosticReport",
                        "id": f"lab-{lo['id']}-{item['id']}",
                        "status": "final",
                        "code": {"text": item["test_name"]},
                        "subject": {"reference": f"Patient/{patient['id']}"},
                        "issued": lo.get("released_at") or now_iso,
                        "conclusion": f"{item['result_value']} {item.get('unit', '')} ({item.get('flag', 'NORMAL')})",
                    }
                }
            )

    return {
        "resourceType": "Bundle",
        "type": "collection",
        "timestamp": now_iso,
        "meta": {
            "source": "CareCore-HMS-P4-Prototype-Adapter",
            "note": "Synthetic academic interoperability export; not live ABDM certified.",
        },
        "total": len(entries),
        "entry": entries,
    }
