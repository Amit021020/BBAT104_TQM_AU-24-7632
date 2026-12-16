# 04 — Security, Privacy, Recovery SOP, Testing Evidence & References

**System:** CareCore HMS (`BBAT104_TQM_AU-24-7632-v2`)  
**Quality Goal:** Q01 — Improve Reliability  

---

## 1. Security & Privacy Architecture

| Security Control | Implementation Details |
|---|---|
| **Unique Accounts** | Zero shared logins; 12 seeded synthetic users spanning all 9 hospital roles. |
| **Password Hashing** | Salted `bcrypt` hashes (`rounds=10`) via `app/services/auth_service.py`; zero plaintext passwords stored in DB. |
| **Brute-Force Defense** | Automatic account lockout after **5 consecutive failed logins** for **10 minutes**; admin unlock audited. |
| **Session Hygiene** | `HttpOnly`, `SameSite=Lax` cookies; **30-minute idle session timeout** enforced server-side. |
| **CSRF Protection** | Per-session cryptographic CSRF token required on every `POST`, `PUT`, `PATCH`, `DELETE` request. |
| **Server-Side RBAC** | `@require_roles(...)` enforced on every route/API; **separation of duties** blocks Admin from authoring clinical diagnoses and Patient from viewing other patients or unverified lab reports. |
| **SQL Injection & XSS** | 100% parameterized SQLite queries; Jinja2 auto-escaping; safe `HMS.esc()` DOM rendering; strict `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`. |
| **Data Minimization** | Strictly **synthetic data only**; no Aadhaar numbers stored; internal permanent `UHID` separated from optional synthetic `ABHA`. |
| **Auditability** | Append-only SHA-256 hash-chained `audit_logs` protected by SQLite `BEFORE UPDATE` & `BEFORE DELETE` triggers. |

---

## 2. Backup, Restore & Downtime Contingency SOP

### 2.1 Automated Backup Policy (RPO ≤ 30 min, RTO ≤ 2 min)
- Background daemon (`AutoBackupScheduler`) runs SQLite's **online backup API** every 30 minutes (safe during active WAL writes).
- Every backup writes a `.sha256` sidecar checksum and runs `PRAGMA integrity_check` immediately.
- Backup files receive restrictive permissions (`0600`) and are retained up to **14 rolling AUTO snapshots** (pre-restore snapshots are preserved separately).

### 2.2 Safe Recovery Procedure (UI or CLI)
1. Identify the target verified backup via **Q01 Reliability Center** (`/reliability`) or `python scripts/backup_cli.py list`.
2. Run checksum + SQLite verification (`Verify` button or `python scripts/backup_cli.py verify <ID>`).
3. Provide a mandatory justification and trigger restore. CareCore HMS **automatically creates a `PRE_RESTORE` snapshot**, restores via SQLite online backup API, re-runs `PRAGMA integrity_check`, and rolls back automatically if verification fails.
4. Confirm audit hash-chain integrity (`Verify Hash Chain`) and resume operations.

### 2.3 Unplanned Downtime Contingency Workflow
- Switch front desk immediately to numbered paper contingency OPD slips recording arrival time, name/DOB, complaints, and token.
- Record timestamped vitals/orders/cash receipts manually on carbon duplicates.
- Restore latest verified backup on a clean node, run `verify`, verify application `/health`, and transcribe contingency entries back with original event timestamps + contingency audit notes.

---

## 3. Automated Testing & Verification Matrix (All 10 Doc 2 Test Types)

Run the full automated suite anytime with:
```bash
.venv/bin/pytest -v
```

| Test Type (Doc 2 §18) | Scenario Tested | Automated Test File | Result |
|---|---|---|---|
| **1. Functional** | Register patient (UHID + ABHA), book slot, check in, vitals, SOAP, Rx, lab, bill, pay, timeline, FHIR R4 | `tests/test_opd_workflow_integration.py` | Verified in pytest |
| **2. Negative** | Unpaid lab order blocked (`HTTP 409`), unverified lab release blocked (`HTTP 409`), allergy conflict Rx blocked (`HTTP 409`), duplicate settlement blocked (`HTTP 409`), off-hours slot rejected (`HTTP 400`) | `tests/test_opd_workflow_integration.py`, `tests/test_appointment_concurrency.py` | Verified in pytest |
| **3. Role / RBAC** | Receptionist denied clinical diagnosis/admin/backup (`403`), Cashier denied encounters (`403`), Admin denied diagnosis authoring (`403`), Patient isolated to own records (`403` on other ID) | `tests/test_auth_rbac.py` | Verified in pytest |
| **4. Validation** | Invalid phone, future DOB, malformed ABHA, missing consent, inverted BP (systolic ≤ diastolic), missing cancel/refund reason | `tests/test_patient_validation.py`, `tests/test_opd_workflow_integration.py` | Verified in pytest |
| **5. Workflow** | Appointment illegal jump (`CONFIRMED → COMPLETED`) blocked; lab 9-state gate enforced; PDCA requires Check/Act notes before closing | `tests/test_appointment_concurrency.py`, `tests/test_kpi_sqc.py` | Verified in pytest |
| **6. Integration** | Doctor lab order atomically creates `BILLING_PENDING` draft bill; Cashier payment atomically unlocks lab order to `PAID`; completed encounter appears in Patient Timeline & FHIR R4 Bundle | `tests/test_opd_workflow_integration.py` | Verified in pytest |
| **7. Data Integrity** | Multiple encounters link to one immutable `UHID`; bcrypt hashes enforced; partial `UNIQUE` slot index; SQLite `CHECK` constraints | `tests/test_auth_rbac.py`, `tests/test_opd_workflow_integration.py` | Verified in pytest |
| **8. Concurrency** | 6 concurrent threads race to book the same doctor/date/slot → **exactly 1 booked, 5 cleanly rejected (`ConflictError`)** | `tests/test_appointment_concurrency.py` | Verified in pytest |
| **9. Audit** | RBAC denials logged; SQLite triggers block `UPDATE`/`DELETE` on `audit_logs`; hash-chain verifier detects simulated post-trigger tampering | `tests/test_audit_and_errors.py`, `tests/test_auth_rbac.py` | Verified in pytest |
| **10. Recovery** | Backup + SHA-256 verification; full restore drill rolls DB back while saving `PRE_RESTORE` snapshot; corrupted backup restore blocked (`422`); atomic transaction rollback on crash; `ERR-*` correlation ID logging | `tests/test_backup_recovery.py`, `tests/test_audit_and_errors.py` | Verified in pytest |

---

## 4. Limitations & Future Commercialisation Roadmap

### Current Academic Limitations
- Single-node SQLite database suited for academic/small-clinic demonstrations; high-volume hospitals require PostgreSQL + connection pooling + HA replication.
- Billing simulates counter settlements (`Cash`, `UPI`, `Card`) without live payment gateway webhooks or GST filing integration.
- `abdm_adapter.py` exports synthetic FHIR R4 JSON Bundles locally; it does not connect to the live NHA ABDM sandbox or perform HIE-CM consent exchanges.
- TLS/HTTPS termination and off-site encrypted backup vaults (e.g., S3 Object Lock) must be added before any real-world deployment.

### Phased Roadmap (P2 → P4)
- **P2 (Hospital Operations):** IPD Admission/Discharge/Transfer (ADT), Bed state machine (`Available → Reserved → Occupied → Cleaning → Blocked`), Nursing MAR, Pharmacy inventory with FEFO batch expiry tracking, insurance claims.
- **P3 (Enterprise):** OT & ICU scheduling, procurement/GRN inventory, PACS/DICOM imaging viewer, multi-hospital SaaS tenant isolation.
- **P4 (Live Interoperability & Compliance):** ABDM M1/M2/M3 sandbox integration, HPR/HFR registry sync, HL7 v2 lab analyzer interfaces, full DPDP Act 2023 privacy/retention audit, penetration testing.

---

## 5. References (With Official URLs & Access Date)

*All references accessed on **2026-12-16**.*

1. **NABH — Hospital Accreditation Programme:** https://nabh.co/programmes/hospitals-accreditation-programme-hco/
2. **NABH — 6th Edition Hospital Accreditation Standards (PDF):** https://portal.nabh.co/images/Standards/NABH%20Hospital%20Accreditation%20Standard%206th%20Edition%20January%202025.pdf
3. **NABH — Explore Standards:** https://nabh.co/explore-nabh-standards/
4. **NABH — Digital Health Standards:** https://nabh.co/digital-health-standards/
5. **NABH — Digital Toolkit for Hospitals:** https://nabh.co/digital-library/digital-toolkit-for-hospitals/
6. **NABH Case Study — Small Hospital, Big Leap: A Clinician-Built Digital Hospital:** https://nabh.co/case-study/small-hospital-big-leap-a-clinician-built-digital-hospital/
7. **ABDM — Official Portal (National Health Authority, India):** https://abdm.gov.in/
8. **ABDM — Building Blocks / ABHA Brochure (PDF):** https://abdm.gov.in/strapicms/uploads/ABHA_Brochure_Piano_final_b972459053.pdf
9. **ABDM — Promoting Interoperability in Digital Health (PDF):** https://abdm.gov.in/static/media/Session%202%20-%20Promoting%20Interoperability%20in%20Digital%20Health.5740ed1d8ec896443683.pdf
10. **ABDM — Hackathon / UHI Integration Use Cases:** https://abdm.gov.in/hackathon
11. **NIC e-Hospital — Government of India HMIS Portal:** https://ehospital.gov.in
12. **Bahmni — Open-Source Hospital Information System & EMR (OpenMRS / OpenELIS / Odoo):** https://www.bahmni.org/
