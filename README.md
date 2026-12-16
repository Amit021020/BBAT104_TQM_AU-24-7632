# CareCore HMS — Reliability-Focused Hospital Management System

![Python](https://img.shields.io/badge/Python-3.11+-0f4c5c)
![Framework](https://img.shields.io/badge/Framework-Flask-0d9488)
![Database](https://img.shields.io/badge/Database-SQLite3%20(WAL)-0369a1)
![TQM Goal](https://img.shields.io/badge/Quality%20Goal-Q01%20Improve%20Reliability-059669)
![Tests](https://img.shields.io/badge/pytest-19%20Passed-059669)
![Excel](https://img.shields.io/badge/Deliverable-Stakeholder%20Req%20Workbook-1d4ed8)

> **BBAT104: Fundamentals of Total Quality Management (Academic Session 2026–27)**  
> **End-to-End OPD Digital Journey** engineered with **NABH 6th Edition–informed** workflows, **ABDM-ready** identity separation (`UHID` vs. synthetic `ABHA`), **live timestamp-derived KPIs**, **SQC charts**, and **5/5 Q01 Reliability Controls**.

---

## Student & Allotment Details

| Field | Value |
|---|---|
| **Student Name** | Amit Suyal |
| **Program / University** | B.Tech — Amrapali University |
| **Registration No.** | `AU-24-7632` |
| **Roll No.** | `2410301002` (Last digit `2` → **Hospital Management System**) |
| **Assigned Quality Goal** | **Q01 — Improve Reliability** |
| **Implemented Q01 Features** | **Auto Backup · Audit Log · Input Validation · Error Recovery · User Roles** |
| **Data Disclaimer** | **Strictly synthetic** academic data — zero real PHI/PII or Aadhaar numbers |

---

## System Architecture

![CareCore HMS Layered Modular Architecture](docs/diagrams/system_architecture.png)

Strict layered separation (`Browser UI → Flask Blueprints / Security / CSRF / RBAC → Domain Services & Poka-Yoke → Parameterized SQL Repositories → SQLite3 WAL + Verified Backups`). Zero raw SQL exists inside route handlers.

---

## 5/5 Assigned Q01 Reliability Features

| # | Feature | Implementation | Verification Evidence |
|---|---|---|---|
| **1** | **Auto Backup** | SQLite online backup API daemon (every 30 min) + manual trigger + `.sha256` sidecar checksum + `PRAGMA integrity_check` + retention pruning + safe restore w/ automatic `PRE_RESTORE` safety snapshot + CLI tool | `test_backup_recovery.py` |
| **2** | **Audit Log** | Append-only SHA-256 hash-chained `audit_logs` (`prev_hash → entry_hash`) protected physically by SQLite `BEFORE UPDATE` / `BEFORE DELETE` triggers + on-demand chain integrity verifier + CSV export | `test_audit_and_errors.py` |
| **3** | **Input Validation** | Centralized Poka-Yoke validators (`validators.py`) + SQLite `CHECK`/`UNIQUE` constraints: phone/DOB/ABHA/ICD-10/vitals bounds, pre-add fuzzy duplicate detection, atomic double-booking lock, allergy cross-check, payment-gated lab execution | `test_patient_validation.py`, `test_appointment_concurrency.py` |
| **4** | **Error Recovery** | Atomic `BEGIN IMMEDIATE` transaction wrapper rolling back partial writes on error, typed domain exceptions, `SystemErrorLog` with `ERR-*` correlation IDs, graceful HTML/JSON error pages (zero leaked stack traces) | `test_audit_and_errors.py` |
| **5** | **User Roles (RBAC)** | 9 unique hospital roles enforced **server-side** via `@require_roles(...)`, salted `bcrypt` hashes, 5-attempt lockout, 30-min idle session timeout, CSRF tokens, separation of duties (Admin cannot author clinical diagnoses; Patient sees only own records) | `test_auth_rbac.py` |

---

## End-to-End OPD Digital Journey (Implemented Scope: P0 + P1 + Q01)

`Patient Search & Duplicate Check → UHID Registration → DoctorSchedule Dynamic Slot Booking → Check-In & Daily Queue Token → Nurse Triage Vitals → Doctor Encounter (SOAP, ICD-10, Allergy-Checked Rx, Lab Order, Follow-Up) → Catalog Tariff Billing & Payment Settlement → Payment-Gated Lab Execution & Verified Report Release → Patient Longitudinal Timeline & Live Timestamp KPIs → FHIR R4 Bundle Export (P4 Prototype)`

*Enterprise modules (`IPD/Beds`, `Pharmacy FEFO`, `OT/ICU`, `PACS/DICOM`, live ABDM sandbox) are intentionally documented as P2–P4 roadmap phases rather than faked.*

---

## Quickstart

```bash
git clone https://github.com/Amit021020/BBAT104_TQM_AU-24-7632.git
cd BBAT104_TQM_AU-24-7632

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Initialize normalized SQLite schema, synthetic dataset & initial verified backup
python scripts/init_db.py

# Regenerate Stakeholder Excel Workbook & SQC PNG charts (optional; pre-built in repo)
python scripts/generate_excel.py
python sqc/generate_sqc_charts.py

# Run CareCore HMS
python run.py
# Open http://127.0.0.1:5000
```

Run automated tests (19 tests covering all 10 guideline test categories):
```bash
pytest -v
```

Backup / Restore CLI utility:
```bash
python scripts/backup_cli.py list
python scripts/backup_cli.py backup --type MANUAL --notes "Pre-demo snapshot"
python scripts/backup_cli.py verify <BACKUP_ID>
python scripts/backup_cli.py restore <BACKUP_ID> --reason "Recovery drill"
```

---

## Synthetic Demo Accounts (All 9 Roles)

| Role | Username | Password | Key Capability |
|---|---|---|---|
| System Administrator | `admin` | `Admin@123` | Users, RBAC, Audit Chain Verify, Backups & Restore |
| Receptionist | `reception` | `Recep@123` | Patient UHID, Duplicate Check, Slots, Check-In |
| Doctor | `dr.mehta` | `Doctor@123` | Queue, SOAP, Diagnoses, Allergy-Checked Rx, Lab Orders |
| Nurse | `nurse` | `Nurse@123` | Live Queue, Triage & Validated Vitals |
| Cashier / Billing | `cashier` | `Cashier@123` | Tariff-Locked Bills, Payments, Refunds, Reconciliation |
| Lab Technician | `labtech` | `LabTech@123` | Payment-Gated Lab Queue, Results, Verification & Release |
| Quality Manager | `quality` | `Quality@123` | Live KPIs, SQC Charts, Defect Checksheet, PDCA |
| Hospital Manager | `manager` | `Manager@123` | Executive Dashboard, TAT Compliance, Emergency Waiver |
| Patient | `patient.aarav` | `Patient@123` | Own Appointments, Bills & Released Lab Reports Only |

---

## Application Screenshots

| Sign-In (Unique `bcrypt` Accounts & Q01 Overview) | Operations Dashboard (Live KPIs & Dept Volume) |
|---|---|
| ![Login Screen](docs/screenshots/01_login.png) | ![Dashboard](docs/screenshots/02_dashboard.png) |

| Patients & Permanent UHID Registry | Appointments & Dynamic Slot Engine |
|---|---|
| ![Patients](docs/screenshots/03_patients.png) | ![Appointments](docs/screenshots/04_appointments.png) |

| Live OPD Queue & SLA Wait-Age Badges | Billing, Settlement & Reconciliation |
|---|---|
| ![Queue](docs/screenshots/05_queue.png) | ![Billing](docs/screenshots/06_billing.png) |

| Payment-Gated Lab Orders Queue | Q01 Reliability Command Center (Backups & Audit Chain) |
|---|---|
| ![Lab](docs/screenshots/07_lab.png) | ![Q01 Reliability Center](docs/screenshots/09_reliability.png) |

### Quality Intelligence, SQC Charts & PDCA View

![Quality & SQC Dashboard](docs/screenshots/08_quality.png)

---

## TQM & SQC Results Highlights

| Pareto Analysis (80/20 Rule) | FMEA Risk Reduction (−94.0% RPN) |
|---|---|
| ![Pareto Chart](sqc/charts/pareto_defects.png) | ![FMEA Comparison](sqc/charts/fmea_rpn_comparison.png) |

| Ishikawa (Fishbone) Root-Cause | Q01 Reliability Scorecard |
|---|---|
| ![Fishbone Diagram](sqc/charts/fishbone_ishikawa.png) | ![Q01 Scorecard](sqc/charts/reliability_scorecard.png) |

---

## Project Documentation & Artifacts

| Artifact | Link |
|---|---|
| **Stakeholder Requirements Workbook (7 Sheets, exact 11-col format)** | [docs/Stakeholder_Requirements_HMS.xlsx](docs/Stakeholder_Requirements_HMS.xlsx) |
| **01 — Project Charter, NABH/ABDM Literature Review, SRS & RTM** | [docs/01_SRS_and_Scope.md](docs/01_SRS_and_Scope.md) |
| **02 — As-Is/To-Be Workflows, State Machines, RBAC, Architecture & ERD** | [docs/02_Process_and_Architecture.md](docs/02_Process_and_Architecture.md) |
| **03 — SIPOC, CTQ Tree, FMEA Matrix, Pareto, Fishbone & PDCA Report** | [docs/03_TQM_FMEA_and_SQC_Report.md](docs/03_TQM_FMEA_and_SQC_Report.md) |
| **04 — Security, Backup/Recovery SOP, Test Evidence & References** | [docs/04_Security_Recovery_and_Testing.md](docs/04_Security_Recovery_and_Testing.md) |
| **05 — User Manual & 5-Minute Viva Defense Guide** | [docs/05_User_Manual_and_Viva_Guide.md](docs/05_User_Manual_and_Viva_Guide.md) |
| **SQC Data Inputs (Single Source of Truth)** | [sqc/defect_checksheet.csv](sqc/defect_checksheet.csv) · [sqc/fmea_data.csv](sqc/fmea_data.csv) · [sqc/pdca_log.csv](sqc/pdca_log.csv) |

---

## Disclaimer & Compliance Scope

CareCore HMS is **NABH-informed** and **ABDM-ready (schema + FHIR R4 prototype export)** for academic evaluation under BBAT104. It is **not** NABH-accredited, live ABDM-certified, or intended for production clinical care without full security auditing, TLS/HTTPS deployment, off-site encrypted backups, and DPDP Act compliance review.
