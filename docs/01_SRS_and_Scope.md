# 01 — Project Charter, Literature Review, Scope, SRS & Traceability Matrix

**Project Name:** CareCore HMS — Reliability-Focused Hospital Management System (OPD Digital Journey)  
**Course:** BBAT104 — Fundamentals of Total Quality Management (Academic Session: 2026–27)  
**Student Name:** Amit Suyal  
**University / Program:** Amrapali University — B.Tech  
**Registration No.:** `AU-24-7632` | **Roll No.:** `2410301002` (Last digit `2` → Hospital Management System)  
**Assigned Quality Goal:** **Q01 — Improve Reliability**  
**Selected Q01 Features (5/5 Implemented):** Auto Backup, Audit Log, Input Validation, Error Recovery, User Roles  
**Repository:** `BBAT104_TQM_AU-24-7632-v2`  
**Document Access / Revision Date:** 2026-12-16  

---

## 1. Problem Statement & Project Objectives

Outpatient Departments (OPDs) in small and mid-sized hospitals frequently suffer from fragmented, paper-heavy, or poorly validated digital workflows. Common operational failures include:
- **Duplicate patient registrations** when front-desk staff lack fuzzy matching and unique permanent identifiers (`UHID`), splitting clinical history across multiple records.
- **Double-booked appointment slots** and bookings outside doctor schedules caused by hardcoded slot lists and missing concurrency locks.
- **Uncontrolled clinical/diagnostic hand-offs**, such as processing unpaid laboratory orders or releasing unverified diagnostic results.
- **Silent record edits and weak access control** using shared logins, destroying accountability and data integrity.
- **Data loss and downtime risk** due to missing automated backups, unverified backup archives, and lack of transaction rollback or exception recovery.
- **Absence of empirical quality metrics**, where teams count raw records instead of measuring timestamp-based KPIs such as OPD waiting time, Lab TAT, and Billing turnaround.

### Project Objectives
1. Implement **one coherent, end-to-end OPD Digital Journey** (Appointment → Patient Search/Registration → UHID → Check-in & Queue → Vitals & Doctor Consultation → Prescription & Lab Order → Billing/Payment → Payment-Gated Lab Execution & Verified Release → Follow-up & Patient Timeline).
2. Embed **all five Q01 Reliability features** directly into core architecture: **Auto Backup**, **Audit Log**, **Input Validation (Poka-Yoke)**, **Error Recovery**, and **User Roles (Server-Side RBAC)**.
3. Ensure **full forward and backward traceability**: Stakeholder Voice → Requirement (`SR-*`) → Process → Risk (FMEA) → Poka-Yoke Control → Database Entity → UI Screen → KPI → Automated Test Case.
4. Apply TQM & SQC tools (**SIPOC**, **CTQ Tree**, **FMEA**, **Checksheet**, **Pareto 80/20**, **Fishbone/Ishikawa**, **PDCA**) backed by empirical operational and defect data.

---

## 2. Literature Review

### 2.1 Research Scope Buckets

| Area | Investigated Standards / Sources | Translated Design Impact |
|---|---|---|
| **Hospital Quality (NABH 6th Ed.)** | 10 chapters: `AAC`, `COP`, `MOM`, `PRE`, `HIC/IPC`, `PSQ`, `ROM`, `FMS`, `HRM`, `IMS` | Inform registration continuity (`AAC`), structured SOAP/allergy checks (`COP`/`MOM`), consent & patient access (`PRE`), KPI/RCA/CAPA (`PSQ`/`ROM`), RBAC (`HRM`), integrity/backup/audit (`IMS`). |
| **Indian Digital Health (ABDM)** | `ABHA` (14-digit national ID), `PHR`, `HPR`, `HFR`, `UHI`, FHIR R4, consent model | Separate internal `UHID` (primary key) from optional synthetic `ABHA` attribute; never store Aadhaar as PK; provide FHIR R4 export adapter prototype. |
| **Digital HIS/EMR Benchmarks** | NIC e-Hospital, Bahmni (OpenMRS + OpenELIS + Odoo), NABH Digital Hospital Case Study | Adopt schedule-driven slots, draft-bill→payment→lab gate, integrated clinical timeline, quality dashboards, audit trails, and verified backups. |
| **Clinical OPD Workflows** | Registration, triage/vitals, consultation, diagnostic ordering, billing, release | Enforce stateful transitions with timestamped status history and mandatory cancellation/override reasons. |
| **Software Engineering** | Layered architecture, 3NF ERD, server-side RBAC, REST controllers | Browser → Routes/API → Auth/RBAC + CSRF → Service/Rules → Repository → SQLite (`WAL`, `FK=ON`). |
| **Quality Engineering** | Poka-Yoke, FMEA (RPN = S×O×D), Pareto, Fishbone, Checksheets, PDCA | Prevent invalid data/state transitions at source; track defects empirically; drive PDCA cycle verification. |
| **Security & Privacy** | Password hashing, session timeout, least privilege, auditability, backup/restore | `bcrypt` salted hashes, server-side RBAC, immutable hash-chained audit trail, synthetic-only academic data. |

> **Important Compliance Note:** CareCore HMS is **NABH-informed** and **ABDM-ready (schema & adapter prototype)**. It does *not* claim official NABH accreditation, live ABDM sandbox certification, or commercial regulatory compliance. All records are strictly **synthetic** academic data.

### 2.2 NABH 6th Edition Chapter Mapping (Checklist)

| NABH Chapter | Focus Area | CareCore HMS Concrete Requirement |
|---|---|---|
| **AAC** — Access, Assessment & Continuity | Registration, appointment, continuity | Unique `UHID`, duplicate check, schedule-based slots, follow-up tracking (`SR-PAT-001..003`, `SR-APT-001..004`) |
| **COP** — Care of Patients | Clinical notes, vitals, orders | Encounter SOAP notes, validated vitals ranges, ordered diagnostic tracking (`SR-CLN-001..004`) |
| **MOM** — Management of Medication | Prescription safety, allergy checks | Structured medicine catalog, mandatory dosage/frequency/duration, allergy conflict warning (`SR-CLN-003`) |
| **PRE** — Patient Rights & Education | Consent, access to own records | Synthetic consent flag at registration, Patient role restricted strictly to own appointments/bills/released reports (`SR-RBAC-002`) |
| **HIC/IPC** — Infection Control | Isolation/safety flags | Documented P2 roadmap; allergy & critical lab value alerts supported in current P1 encounter/lab view |
| **PSQ** — Patient Safety & Quality | KPIs, incidents, RCA, CAPA | Timestamp-derived KPIs, Defect Checksheet, Incident Register, PDCA Action Tracker (`SR-QI-001..004`) |
| **ROM** — Responsibilities of Management | Governance, dashboards | Hospital Manager command dashboard with live TAT, wait times, no-show rate, and reliability status (`SR-QI-001`) |
| **FMS** — Facilities Management & Safety | Beds/rooms, maintenance | Documented P2 Bed Management roadmap (explicitly marked out of P0/P1 build to avoid fake modules) |
| **HRM** — Human Resource Management | User identity & competency/role | Unique individual user accounts, 9 distinct roles, doctor specialty & active status (`SR-Q01-005`) |
| **IMS** — Information Management System | Accuracy, security, audit, backup, continuity | Answers who needs/sees what & when; hash-chained `AuditLog`, automated backups + SHA-256 checksums, restore drills, downtime SOP (`SR-Q01-001..004`) |

### 2.3 Benchmark Comparison (Existing Systems vs. CareCore HMS)

| Benchmark Criterion | NIC e-Hospital (GoI) | Bahmni (OpenMRS/OpenELIS/Odoo) | NABH Case Study ("Small Hospital, Big Leap") | CareCore HMS (This Project) |
|---|---|---|---|---|
| **Appointment Booking** | Online ORS & counter booking, Scan & Share QR | Counter & scheduling modules | Digital scheduling linked to EMR | Schedule-derived dynamic slot engine (no hardcoding) + atomic lock |
| **New vs. Returning Patients** | Internal UHID + optional ABHA link | OpenMRS Patient ID + attributes | Integrated demographics/UHID | Permanent `UHID` PK + fuzzy duplicate check + optional synthetic `ABHA` |
| **Doctor Scheduling** | Department/clinic roster | Configurable clinic calendars | Doctor schedules integrated w/ EMR | `DoctorSchedule` table drives slot generation & blocks off-hours bookings |
| **Clinical History** | OPD clinic workstation | Longitudinal patient dashboard & Obs forms | Integrated SOAP notes & vitals | Unified `Patient Timeline` linking encounters, vitals, diagnoses, Rx, lab results |
| **Lab Order Tracking** | LIS sample → test → report | OpenELIS synced w/ OpenMRS orders | Linked LIS/radiology orders | Strict 9-state machine: **paid-gate before processing**, **verified-gate before release** |
| **Billing Separation** | Separate cash counter & PM-JAY | Draft bill auto-routed to Odoo | Integrated billing & accounts | Separate Cashier role, catalog pricing, server-side payment settlement & receipts |
| **Bed Allocation** | Full IPD ADT module | Full IPD ward/bed management | In-scope inpatient module | Documented P2 roadmap (not claimed as implemented) |
| **Quality Dashboards** | Administrative MIS summaries | Reports & OpenMRS exports | Quality dashboards & safety alerts | Live timestamp-derived KPIs + automated SQC charts (Pareto/Fishbone/FMEA/PDCA) |
| **Interoperability** | Live ABDM & PM-JAY compliant | OpenMRS FHIR2 & OpenHIE Lab-on-FHIR | Standards-aligned in-house design | ABDM-ready schema + FHIR R4 Bundle export prototype (`abdm_adapter.py`) |
| **Reliability Focus (Q01)** | Enterprise infrastructure | Multi-service deployment complexity | RBAC, audit trails, encrypted backups | Built-in **Auto Backup + SHA-256 + Restore Drill + Hash-Chained Audit + Poka-Yoke + Recovery** |

### 2.4 Evidence-Based Gap Analysis
1. **Small-Clinic Setup Complexity vs. Reliability Controls:** Full multi-tier suites like Bahmni require maintaining OpenMRS, OpenELIS, and Odoo simultaneously, which is heavy for small facilities and academic demos. CareCore HMS consolidates a single clean OPD journey with built-in SQLite WAL reliability.
2. **Unenforced Cross-Department Gates:** Many student/legacy HMS projects allow lab technicians to release results without payment or verification, or allow receptionists to edit diagnoses. CareCore HMS enforces **server-side RBAC + state machines** at the service layer.
3. **Hardcoded / Manual Quality Reporting:** Typical HMS dashboards display static numbers. CareCore HMS computes OPD wait time, registration time, doctor cycle time, lab TAT, billing TAT, and no-show rate directly from **database event timestamps**.
4. **Silent Data Tampering & Unverified Backups:** Creating a `.db` copy without checksum verification gives false reliability. CareCore HMS uses SQLite's **online backup API**, **SHA-256 checksums**, `PRAGMA integrity_check`, pre-restore safety snapshots, and a **SHA-256 hash-chained audit trail**.

### 2.5 Key Assumptions & Exclusions
- Single-facility outpatient hospital prototype using **synthetic records only** (zero real PHI/PII or Aadhaar numbers).
- Billing records simulate counter settlements (`Cash`, `UPI`, `Card`, `Insurance-Pending`); no live payment gateway API is integrated.
- Auto-backup runs in-process via a background scheduler thread when the Flask server runs; CLI utility (`scripts/backup_cli.py`) supports cron/Task Scheduler deployments.
- Production hardening (TLS termination, reverse proxy, external encrypted S3/off-site backup vault, DPDP Act legal compliance audit) is documented in the future commercialization roadmap.

---

## 3. Scope Definition & Prioritisation (P0–P4)

| Priority | Modules | Status in CareCore HMS | Rationale |
|---|---|---|---|
| **P0 — Core** | Identity/UHID, Users & Server-Side RBAC (9 roles), Departments/Doctors/Schedules, Appointments & Slot Engine, Check-in & Queue, Encounter & Vitals, Basic Billing/Payment | **Implemented & Tested** | Mandatory backbone of coherent OPD journey |
| **P1 — Connected Care** | Prescriptions w/ Allergy Check, Payment-Gated Lab Orders & Verified Results, Follow-ups, Patient Timeline, Operational Alerts, Live KPI & Quality/PDCA Dashboard | **Implemented & Tested** | Completes end-to-end clinical + diagnostic + TQM feedback loop |
| **Q01 — Reliability** | Auto Backup + Restore Verification, Hash-Chained Audit Log, Poka-Yoke Input Validation, Error Recovery & Rollback, Server-Side RBAC & Lockout | **Implemented & Tested** | Assigned Quality Goal target (5/5 features) |
| **P2 — Hospital Operations** | IPD Admissions/ADT, Bed Management State Machine, Nursing MAR, Pharmacy Inventory (FEFO), Insurance Claims | **Roadmap (Not Built)** | Architecture allows modular extension without rewriting P0/P1 |
| **P3 — Enterprise** | OT, ICU, Procurement/Inventory, PACS/RIS, Multi-Hospital SaaS, Advanced Predictive Analytics | **Roadmap (Not Built)** | Explicitly deferred per guideline |
| **P4 — Interoperability** | Live ABDM Sandbox (M1/M2/M3), HPR/HFR Sync, HL7/DICOM | **Prototype Adapter Only** | `app/adapters/abdm_adapter.py` exports FHIR R4 JSON bundle |

---

## 4. Stakeholder Register

| # | Stakeholder | Core Need / Pain Point | Key Information Required | System Interaction | Success Measure (KPI) |
|---|---|---|---|---|---|
| 1 | **Patient** | Fast booking, minimal waiting, transparent bills & reports | Doctor, available slots, token, bill, released lab report | Patient view (own records only) / Reception | OPD waiting time; completion rate |
| 2 | **Receptionist** | Rapid, error-free registration without duplicates | UHID, demographics, ABHA (optional), doctor schedules, tokens | Reception & Appointment modules | Registration time; duplicate rate |
| 3 | **Doctor** | Complete longitudinal context & safe ordering | Today's queue, vitals, history, allergies, Rx catalog, lab results | Doctor Workstation & Patient Timeline | Doctor cycle time; missed-info rate |
| 4 | **Nurse** | Clear triage/vitals queue & assigned orders | Waiting patients, vitals, allergy flags, care tasks | Nursing / Vitals module | Vitals completion time; range-alert catch rate |
| 5 | **Cashier / Billing** | Accurate tariff billing & zero reconciliation errors | Service/lab catalog prices, pending bills, payment modes | Billing & Payment module | Billing turnaround time; billing accuracy |
| 6 | **Lab Technician** | Clear authorized queue & verifiable reporting | Paid/authorized orders, specimen status, reference ranges | Lab Information module | Lab TAT; unverified release blocks |
| 7 | **Quality Manager** | Evidence-based visibility into delays & defects | Live KPIs, TAT breaches, defects, incidents, PDCA actions | Quality / SQC / PDCA module | CAPA/PDCA closure rate; KPI breach rate |
| 8 | **Hospital Manager** | Operational & throughput visibility across OPD | Queue volume, wait times, no-shows, revenue, TAT | Command Dashboard | Decision response time; SLA compliance |
| 9 | **System Administrator** | Reliable, secure, auditable, recoverable software | Users, roles, failed logins, audit trail, error logs, backups | Admin & Q01 Reliability Console | System uptime; backup success rate; restore RPO/RTO |

*(Full 22-row Stakeholder Requirements Sheet matching the exact 11-column reference format is in [Stakeholder_Requirements_HMS.xlsx](Stakeholder_Requirements_HMS.xlsx).)*

---

## 5. Software Requirements Specification (SRS)

### 5.1 Functional Requirements

| Req ID | Stakeholder Need | Testable Specification ("System shall...") | Priority |
|---|---|---|---|
| **SR-PAT-001** | Unique permanent patient ID | System shall generate a unique immutable `UHID` (format `UHID-YYYY-NNNNN`) as the internal patient identifier and never use Aadhaar or government ID as primary key. | P0 |
| **SR-PAT-002** | Prevent duplicate registration | System shall search matching records (phone, normalized name + DOB, or ABHA) prior to creating a new patient and block/warn on potential duplicates unless explicitly overridden with reason by Reception/Admin. | P0 |
| **SR-PAT-003** | Patient longitudinal timeline | System shall display a chronological patient timeline combining appointments, encounters, vitals, diagnoses, prescriptions, released lab results, bills, and follow-ups. | P1 |
| **SR-APT-001** | Schedule-derived slot booking | System shall generate bookable appointment slots dynamically from `DoctorSchedule` rules (day of week, start/end time, slot duration) and display only available slots. | P0 |
| **SR-APT-002** | Prevent double booking | System shall enforce a DB `UNIQUE(doctor_id, appointment_date, slot_time)` partial/active constraint and atomic transaction check so concurrent requests cannot book the same slot twice. | P0 |
| **SR-APT-003** | Controlled appointment state machine | System shall enforce valid transitions (`Requested → Held → Confirmed → Checked-in → Waiting → In consultation → Completed / Cancelled / No-show`), recording actor, timestamp, and reason in `AppointmentStatusHistory`. | P0 |
| **SR-OPD-001** | Doctor today's queue | System shall assign sequential daily queue tokens per department/doctor on check-in and display appointments filtered by date, doctor, and status. | P0 |
| **SR-CLN-001** | Structured vitals & range validation | System shall record patient vitals (BP systolic/diastolic, HR, temp, SpO2, weight, height) and reject physiologically impossible values or warn on critical values. | P0 |
| **SR-CLN-002** | Encounter & diagnosis capture | System shall allow only assigned Doctor (or Admin read/audit) to start/complete encounters with chief complaint, clinical notes, and ICD-style diagnosis codes. | P0 |
| **SR-CLN-003** | Safe prescription & allergy guard | System shall capture prescriptions from a structured medicine catalog with dose, frequency, and duration, blocking duplicate drugs or flagging known patient allergies. | P1 |
| **SR-CLN-004** | Follow-up scheduling | System shall record recommended follow-up date and instructions linked to the encounter. | P1 |
| **SR-BIL-001** | Accurate catalog-based billing | System shall derive line-item charges strictly from `ServiceCatalog` / `LabTestCatalog`, prevent client-side price tampering, and calculate totals server-side. | P0 |
| **SR-BIL-002** | Payment settlement & refund control | System shall record payments (`Cash`, `UPI`, `Card`), reject overpayment or duplicate settlement on paid bills, and require Admin/Manager reason for cancellations/refunds. | P0 |
| **SR-LAB-001** | Payment-gated lab execution | System shall automatically create a `Billing pending` state for ordered tests and **block** sample collection/processing until the linked bill is `Paid` (or authorized exemption by Manager/Admin). | P1 |
| **SR-LAB-002** | Verified-gate lab release | System shall enforce lab states (`Ordered → Billing pending → Paid → Sample pending → Collected → Accepted → Processing → Verified → Released`) and **block** releasing unverified results or editing released results without versioned amendment audit. | P1 |
| **SR-Q01-001** | **Auto Backup & Restore Verification** | System shall create automated SQLite online backups at configured intervals with SHA-256 checksums, integrity validation, retention pruning, and safe restore with pre-restore snapshot. | Q01 |
| **SR-Q01-002** | **Immutable Hash-Chained Audit Log** | System shall append immutable `AuditLog` entries for authentication, CRUD, status transitions, permission denials, backups, and restores, chained via SHA-256 `prev_hash`/`entry_hash` with tamper verification. | Q01 |
| **SR-Q01-003** | **Strict Input Validation (Poka-Yoke)** | System shall validate all inputs server-side (regex formats, enums, numeric bounds, dates, CSRF token, parameterized SQL) and return clear, structured user messages without exposing stack traces. | Q01 |
| **SR-Q01-004** | **Error Recovery & Resilience** | System shall execute multi-table writes inside atomic transactions with rollback on failure, catch/log all unexpected exceptions to `SystemErrorLog` with correlation IDs, and render graceful UI error pages. | Q01 |
| **SR-Q01-005** | **Server-Side User Roles (RBAC)** | System shall authenticate unique accounts via salted `bcrypt` hashes, lock accounts after repeated failed logins, expire idle sessions, and enforce least-privilege RBAC on **every** API/route server-side. | Q01 |
| **SR-QI-001** | Timestamp-derived KPIs | System shall compute OPD wait time, registration time, doctor cycle time, Lab TAT, Billing TAT, and no-show rate dynamically from DB timestamps and flag threshold breaches. | P1 |
| **SR-QI-002** | Defect Checksheet & PDCA Tracker | System shall allow Quality Manager/Admin to log defects (category, severity, module, root cause), incidents, and PDCA corrective actions with owner, due date, and closure verification. | P1 |
| **SR-INT-001** | ABDM-ready FHIR Export Prototype | System shall validate optional 14-digit synthetic ABHA format and export a patient summary as an HL7 FHIR R4 JSON Bundle (prototype adapter, clearly flagged synthetic). | P4 |

### 5.2 Non-Functional Requirements (NFR)
- **Reliability (Q01 Primary):** Zero data corruption under concurrent booking (`WAL` + `busy_timeout`), 100% transaction rollback on mid-write exception, verified RPO ≤ 30 min (auto-backup interval) and RTO ≤ 2 min (local restore drill).
- **Security:** `bcrypt` hashing (cost ≥ 10), `HttpOnly` + `SameSite=Lax` cookies, CSRF protection on all state-changing routes, CSP/XSS escaping, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, zero plaintext secrets in repo.
- **Usability & Accessibility:** High-contrast clinical palette, keyboard-navigable forms, clear inline validation errors, printable receipts/reports.
- **Maintainability:** Strict layered separation (`routes → services → repositories → db`), zero raw SQL in route handlers, automated `pytest` suite covering all 10 Doc 2 test types.
- **Performance:** Indexed SQLite queries on `uhid`, `phone`, `appointment_date`, `status`, `created_at` targeting < 150 ms median API response on local workload.

---

## 6. Requirements Traceability Matrix (RTM)

| Req ID | Stakeholder | Process | Database Entities | UI Screen / API | Verification Test |
|---|---|---|---|---|---|
| `SR-PAT-001` | Receptionist / Patient | Patient Registration | `patients`, `patient_identifiers` | `/patients` · `POST /api/patients` | `test_patient_validation.py` |
| `SR-PAT-002` | Receptionist | Pre-add Duplicate Check | `patients`, `audit_logs` | `/patients` · `POST /api/patients/check-duplicate` | `test_patient_validation.py` |
| `SR-PAT-003` | Doctor / Patient | Longitudinal Timeline | `encounters`, `vitals`, `prescriptions`, `lab_results`, `bills` | `/patients/<id>` · `GET /api/patients/<id>/timeline` | `test_opd_workflow_integration.py` |
| `SR-APT-001` | Patient / Receptionist | Dynamic Slot Selection | `doctor_schedules`, `appointments` | `/appointments` · `GET /api/doctors/<id>/slots` | `test_appointment_concurrency.py` |
| `SR-APT-002` | Patient / Receptionist | Atomic Slot Booking | `appointments` (unique index) | `/appointments` · `POST /api/appointments` | `test_appointment_concurrency.py` |
| `SR-APT-003` | Receptionist / Doctor | Appointment Lifecycle | `appointments`, `appointment_status_history` | `/appointments`, `/queue` · `PATCH /api/appointments/<id>/status` | `test_appointment_concurrency.py` |
| `SR-OPD-001` | Doctor / Receptionist | Check-in & Queue Token | `queue_tokens`, `appointments` | `/queue` · `GET /api/queue` | `test_opd_workflow_integration.py` |
| `SR-CLN-001` | Nurse / Doctor | Triage & Vitals | `vitals` | `/consultations` · `POST /api/encounters/<id>/vitals` | `test_opd_workflow_integration.py` |
| `SR-CLN-002` | Doctor | Clinical Consultation | `encounters`, `diagnoses` | `/consultations` · `POST /api/encounters` | `test_opd_workflow_integration.py` |
| `SR-CLN-003` | Doctor | Safe Rx & Allergy Alert | `medicines`, `prescriptions`, `prescription_items` | `/consultations` · `POST /api/encounters/<id>/prescriptions` | `test_opd_workflow_integration.py` |
| `SR-CLN-004` | Doctor / Patient | Follow-Up Planning | `follow_ups` | `/consultations` · `POST /api/encounters/<id>/followups` | `test_opd_workflow_integration.py` |
| `SR-BIL-001` | Cashier / Patient | Catalog Tariff Billing | `service_catalog`, `bills`, `bill_items` | `/billing` · `POST /api/bills` | `test_opd_workflow_integration.py` |
| `SR-BIL-002` | Cashier | Payment / Refund | `payments`, `bills` | `/billing` · `POST /api/bills/<id>/pay` | `test_opd_workflow_integration.py` |
| `SR-LAB-001` | Lab Tech / Cashier | Payment-Gated Lab Order | `lab_orders`, `lab_order_items`, `bills` | `/lab` · `PATCH /api/lab-orders/<id>/status` | `test_opd_workflow_integration.py` |
| `SR-LAB-002` | Lab Tech / Doctor | Verified Result Release | `lab_results`, `lab_orders` | `/lab` · `POST /api/lab-orders/<id>/results` | `test_opd_workflow_integration.py` |
| `SR-Q01-001` | System Admin | Auto Backup & Restore | `backup_logs` | `/reliability` · `/api/reliability/backups*` | `test_backup_recovery.py` |
| `SR-Q01-002` | System Admin / Quality | Hash-Chained Audit Trail | `audit_logs` | `/reliability` · `/api/reliability/audit*` | `test_audit_and_errors.py` |
| `SR-Q01-003` | All Roles | Poka-Yoke Input Guards | All tables (`CHECK`/`UNIQUE`) | All endpoints | `test_patient_validation.py` |
| `SR-Q01-004` | System Admin / All | Transaction Rollback & Error Log | `system_error_logs` | `/reliability` · Error handlers | `test_audit_and_errors.py` |
| `SR-Q01-005` | All 9 Roles | Auth, Lockout & RBAC | `users`, `roles`, `user_roles`, `permissions`, `role_permissions` | `/login`, `/admin/users` · Auth middleware | `test_auth_rbac.py` |
| `SR-QI-001` | Quality / Hospital Mgr | Live Operational KPIs | `kpi_thresholds` + operational timestamps | `/quality`, `/dashboard` · `GET /api/quality/kpis` | `test_kpi_sqc.py` |
| `SR-QI-002` | Quality Manager | Defect Checksheet & PDCA | `defect_logs`, `pdca_actions`, `incident_reports` | `/quality` · `/api/quality/defects`, `/pdca` | `test_kpi_sqc.py` |
| `SR-INT-001` | Admin / Interop | FHIR R4 Bundle Export | `patients`, `encounters`, `lab_results` | `/patients/<id>` · `GET /api/patients/<id>/fhir` | `test_opd_workflow_integration.py` |
