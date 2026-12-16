"""Generate the CareCore HMS Stakeholder Requirements Excel Workbook.

Sheet 1 strictly matches the 11-column reference format provided in the
BBAT104 course guidelines (Retail Management System example):
  A: No.
  B: Stakeholder / Actor
  C: Voice of Customer (VOC) – Requirements
  D: Business Processes / Activities
  E: Final Module Allocation
  F: Submodules / Functionalities
  G: Software User Role
  H: SRS / Functional Requirements
  I: Key Database Entities
  J: Controls / Poka-Yoke
  K: TQM KPI

Companion sheets provide full TQM traceability (Stakeholder Register,
SRS Traceability Matrix, Role-Permission Matrix, FMEA Matrix with live
Excel RPN formulas, SQC Defect Checksheet with cumulative %, and PDCA Log).
"""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "docs" / "Stakeholder_Requirements_HMS.xlsx"
SQC_DIR = ROOT / "sqc"

GREY_FILL = PatternFill(start_color="BFBFBF", end_color="BFBFBF", fill_type="solid")
TEAL_HEADER = PatternFill(start_color="0F4C5C", end_color="0F4C5C", fill_type="solid")
ALT_ROW = PatternFill(start_color="F4F8F9", end_color="F4F8F9", fill_type="solid")
WHITE_FILL = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
GREEN_BADGE = PatternFill(start_color="D1FAE5", end_color="D1FAE5", fill_type="solid")
AMBER_BADGE = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
RED_BADGE = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")

THIN_BORDER = Border(
    left=Side(style="thin", color="8899A6"),
    right=Side(style="thin", color="8899A6"),
    top=Side(style="thin", color="8899A6"),
    bottom=Side(style="thin", color="8899A6"),
)

REF_HEADERS = [
    "No.",
    "Stakeholder / Actor",
    "Voice of Customer (VOC) – Requirements",
    "Business Processes / Activities",
    "Final Module Allocation",
    "Submodules / Functionalities",
    "Software User Role",
    "SRS / Functional Requirements",
    "Key Database Entities",
    "Controls / Poka-Yoke",
    "TQM KPI",
]

STAKEHOLDER_ROWS = [
    (
        1,
        "Patient",
        "Book an OPD appointment easily with a doctor who is actually available, without calling multiple times",
        "Department selection, doctor schedule lookup, slot booking, booking confirmation",
        "M02 – Appointment & Queue Management",
        "Department filter, doctor calendar lookup, schedule-derived dynamic slot grid, booking confirmation, cancellation with reason",
        "Patient / Receptionist",
        "SR-APT-001: System shall display only available appointment slots derived from DoctorSchedule for the selected doctor and date.",
        "Department, Doctor, DoctorSchedule, Appointment, AppointmentStatusHistory",
        "Block bookings outside doctor working hours; prevent double booking via partial UNIQUE index and atomic transaction lock",
        "Booking completion rate; slot conflict rate (target 0%)",
    ),
    (
        2,
        "Patient",
        "Wait less at the OPD counter and clearly know my queue token and consultation status",
        "Arrival check-in, token generation, live waiting queue tracking",
        "M02 – Appointment & Queue Management",
        "Check-in screen, sequential daily token generator, live queue status board, wait-time age indicator",
        "Patient / Receptionist / Doctor",
        "SR-OPD-001: System shall assign a unique daily queue token on check-in and display real-time status (Waiting / In Consultation / Completed).",
        "Appointment, QueueToken, Department, Doctor",
        "Prevent check-in of cancelled/no-show appointments; unique (department_id, queue_date, token_number) constraint",
        "OPD waiting time (check-in to consultation start); no-show rate",
    ),
    (
        3,
        "Patient",
        "Access only my own appointments, bills, and released laboratory reports safely",
        "Self-service record viewing, consent confirmation, privacy protection",
        "M08 – User, Staff & Access Management",
        "Patient portal view, own-record filter, released-only report access, registration consent capture",
        "Patient",
        "SR-Q01-005 / SR-PAT-003: System shall restrict Patient users strictly to their own appointments, bills, and verified/released lab reports.",
        "User, Role, Patient, Appointment, Bill, LabResult",
        "Server-side ownership verification on every API request; hide unverified/draft lab results from patient view",
        "Unauthorized access incidents (target 0); patient record access rate",
    ),
    (
        4,
        "Receptionist",
        "Register new patients quickly and avoid accidentally creating duplicate records",
        "Patient search, duplicate check, demographic registration, UHID generation, consent recording",
        "M01 – Patient & Identity Management",
        "Quick patient search (UHID/name/phone/ABHA), fuzzy duplicate matcher, registration form, optional synthetic ABHA attribute, consent flag",
        "Receptionist / System Admin",
        "SR-PAT-001: Generate unique permanent UHID (UHID-YYYY-NNNNN). SR-PAT-002: Search potential duplicates before creating a new patient record.",
        "Patient, PatientIdentifier, AuditLog",
        "Pre-add fuzzy match (phone, name+DOB, ABHA); unique UHID & phone rules; never use Aadhaar as PK; override requires mandatory reason",
        "Average registration time; duplicate patient rate (target 0%)",
    ),
    (
        5,
        "Receptionist",
        "Manage appointment confirmations, cancellations, rescheduling, and no-shows with accountability",
        "Status progression, cancellation handling, no-show marking, daily roster lookup",
        "M02 – Appointment & Queue Management",
        "Controlled status transitions, mandatory cancellation/no-show reason, immutable appointment status history, daily filter by doctor/date/status",
        "Receptionist / System Admin",
        "SR-APT-003: System shall enforce valid appointment state transitions and log actor, timestamp, and reason for every change.",
        "Appointment, AppointmentStatusHistory, AuditLog",
        "Service-layer state machine rejects illegal jumps (e.g., Cancelled -> Completed); mandatory reason on cancel/no-show",
        "No-show rate; appointment status completeness (100%)",
    ),
    (
        6,
        "Nurse",
        "Record patient triage vitals accurately before the doctor starts consultation",
        "Triage queue pickup, vital signs entry, allergy verification, abnormal reading flagging",
        "M03 – Triage & Vitals Management",
        "Waiting queue triage panel, BP/HR/Temperature/SpO2/Weight/Height form, automatic BMI calculation, critical value alert banner",
        "Nurse / Doctor",
        "SR-CLN-001: System shall record structured vitals linked to an encounter and reject physiologically impossible measurements.",
        "Encounter, Vitals, Patient",
        "Server-side + SQLite CHECK bounds (e.g., SpO2 50–100%, Temp 30–45°C, systolic > diastolic); warning alert for critical readings",
        "Triage completion time; invalid vitals rejection rate",
    ),
    (
        7,
        "Doctor",
        "See today's assigned queue clearly sorted by token and status without hunting through papers",
        "Queue monitoring, calling next patient, encounter initiation",
        "M04 – Clinical Consultation & EMR",
        "Doctor workstation dashboard, today's filtered queue, Call Next action, encounter start/complete timestamps",
        "Doctor",
        "SR-OPD-001 / SR-CLN-002: System shall display the doctor's appointments by date and status and record consultation start/end timestamps.",
        "Appointment, QueueToken, Encounter, Doctor",
        "Server-side check ensuring only assigned Doctor initiates/edits clinical encounter; prevent skipping check-in state",
        "Doctor cycle time (start to end); OPD waiting time",
    ),
    (
        8,
        "Doctor",
        "View a patient's complete past history, vitals, diagnoses, prescriptions, and lab results in one place",
        "Clinical history review, longitudinal timeline inspection, continuity of care",
        "M04 – Clinical Consultation & EMR",
        "Unified Patient Timeline view, chronological encounters, previous diagnoses, active allergies banner, released lab results panel",
        "Doctor / Nurse",
        "SR-PAT-003: System shall display prior encounters, vitals, diagnoses, prescriptions, and released lab reports chronologically per UHID.",
        "Patient, Encounter, Vitals, Diagnosis, Prescription, LabResult",
        "Multiple encounters link cleanly to one immutable UHID without overwriting history; role-restricted access logged to AuditLog",
        "History retrieval time; missed-information incidents",
    ),
    (
        9,
        "Doctor",
        "Record structured diagnoses, safe prescriptions, and follow-up plans without medication errors",
        "SOAP documentation, ICD-style diagnosis capture, prescribing, allergy checking, follow-up planning",
        "M04 – Clinical Consultation & EMR",
        "Structured SOAP notes, diagnosis entry, medicine catalog selector, dose/frequency/duration fields, allergy conflict guard, follow-up scheduler",
        "Doctor",
        "SR-CLN-003: Capture prescriptions from Medicine catalog with allergy cross-check and duplicate-drug detection. SR-CLN-004: Record follow-up date.",
        "Encounter, Diagnosis, Medicine, Prescription, PrescriptionItem, FollowUp",
        "Block/warn on known patient drug allergy match; disallow duplicate drug line items in same Rx; reject past follow-up dates",
        "Prescription safety alert catch rate; follow-up scheduling rate",
    ),
    (
        10,
        "Doctor",
        "Order diagnostic lab tests seamlessly during consultation and get notified once verified",
        "Diagnostic test ordering, auto billing trigger, tracking order status, viewing verified reports",
        "M06 – Laboratory & Diagnostics Management",
        "Lab test catalog multi-select, priority flag (Routine/Urgent), clinical indication note, automatic draft bill generation, live status tracking",
        "Doctor",
        "SR-LAB-001: Creating a lab order shall automatically generate a linked bill item in BILLING_PENDING state.",
        "LabTestCatalog, LabOrder, LabOrderItem, Bill, BillItem",
        "Tests selected strictly from active LabTestCatalog; prices derived server-side; atomic transaction wraps order + bill creation",
        "Order-to-bill linkage accuracy (100%); Lab TAT",
    ),
    (
        11,
        "Cashier / Billing",
        "Generate accurate bills automatically from hospital tariffs and prevent manual pricing errors",
        "Draft bill retrieval, tariff lookup, discount/tax calculation, invoice numbering",
        "M05 – Billing & Financial Management",
        "Service & lab tariff catalog, auto-populated bills, server-side subtotal/tax/net calculation, printable receipt",
        "Cashier / System Admin",
        "SR-BIL-001: System shall derive all bill line-item prices strictly from ServiceCatalog/LabTestCatalog and compute totals server-side.",
        "ServiceCatalog, Bill, BillItem",
        "Ignore client-supplied prices; unique bill_number; reject negative quantities or unauthorized discounts (>0 requires reason/role)",
        "Billing accuracy (target 100%); invoice error rate",
    ),
    (
        12,
        "Cashier / Billing",
        "Record payments safely via Cash, UPI, or Card without duplicate payments or reconciliation mismatch",
        "Payment settlement, receipt generation, refund approval, daily cash reconciliation",
        "M05 – Billing & Financial Management",
        "Multi-mode payment entry (Cash/UPI/Card), partial/full balance tracking, payment reference capture, authorized refund/cancel, daily summary",
        "Cashier / Hospital Manager",
        "SR-BIL-002: Record payments against bills, unlock paid lab orders automatically, and prevent overpayment or duplicate settlement.",
        "Bill, Payment, LabOrder, AuditLog",
        "Cap payment <= remaining balance; block payment on PAID/CANCELLED bills; require reason & elevated role for refund/cancel; atomic tx",
        "Billing turnaround time; reconciliation variance (target 0)",
    ),
    (
        13,
        "Lab Technician",
        "Process only authorized/paid laboratory tests so unpaid orders are never mistakenly run",
        "Lab queue triage, payment verification check, sample collection, specimen acceptance, bench processing",
        "M06 – Laboratory & Diagnostics Management",
        "Authorized lab queue, payment-status lock badge, sample collection timestamp, specimen rejection/re-collect option, processing tracker",
        "Lab Technician",
        "SR-LAB-001: Order state machine shall block transition to SAMPLE_PENDING / COLLECTED / PROCESSING until linked bill is PAID (or authorized waiver).",
        "LabOrder, LabOrderItem, Bill, AuditLog",
        "Hard server-side payment gate (HTTP 409 on unpaid attempt); waiver restricted to Hospital Manager / Admin with mandatory reason",
        "Unpaid test processing incidents (target 0); sample-to-result TAT",
    ),
    (
        14,
        "Lab Technician",
        "Enter test results with reference ranges and prevent unverified results from reaching patients",
        "Result entry, abnormal flag calculation, peer/supervisor verification, formal release",
        "M06 – Laboratory & Diagnostics Management",
        "Structured result value + unit + reference range display, automatic High/Low/Critical flagging, mandatory VERIFIED gate before RELEASED",
        "Lab Technician",
        "SR-LAB-002: System shall enforce PROCESSING -> VERIFIED -> RELEASED transitions and preserve verifier ID, timestamps, and amendment audit.",
        "LabOrder, LabOrderItem, LabResult, AuditLog",
        "Block direct PROCESSING -> RELEASED jump; require non-empty numeric/text value; lock released result against silent overwrite",
        "Lab TAT (order/sample to verified); unverified release count (target 0)",
    ),
    (
        15,
        "Quality Manager",
        "Monitor real-time operational KPIs calculated from actual timestamps instead of manual spreadsheets",
        "KPI calculation, threshold comparison, breach flagging, trend reporting",
        "M09 – Quality, SQC & PDCA Management",
        "Live KPI cards (OPD Wait, Reg Time, Doctor Cycle, Lab TAT, Billing TAT, No-Show %), configurable KPI thresholds, breach badges, SQC charts",
        "Quality Manager / Hospital Manager",
        "SR-QI-001: System shall calculate KPIs dynamically from database event timestamps and flag values breaching configured KpiThreshold limits.",
        "KpiThreshold, Appointment, Encounter, LabOrder, Bill",
        "Read-only computed metrics (no manual KPI typing); divide-by-zero safe aggregation; audit log on threshold changes",
        "KPI SLA compliance %; average OPD waiting time; Lab TAT",
    ),
    (
        16,
        "Quality Manager",
        "Log software/process defects, analyze root causes (Pareto/Fishbone), and track PDCA corrective actions",
        "Defect checksheet entry, incident reporting, Pareto & Fishbone generation, PDCA cycle closure verification",
        "M09 – Quality, SQC & PDCA Management",
        "Defect Checksheet CRUD, Incident Register, PDCA Action Tracker (owner/due date/before-after metrics), automated Matplotlib/Seaborn SQC charts",
        "Quality Manager / System Admin",
        "SR-QI-002: System shall maintain defect logs, incidents, and PDCA actions with owner, severity, root-cause branch, and closure verification.",
        "DefectLog, IncidentReport, PdcaAction, AuditLog",
        "Mandatory severity, category, Fishbone branch, and owner fields; prevent closing PDCA without Check/Act verification notes",
        "Defect closure rate; CAPA/PDCA overdue rate; repeat-defect rate",
    ),
    (
        17,
        "Hospital Manager",
        "Get a clear executive overview of daily queues, throughput, TAT breaches, revenue, and system health",
        "Executive monitoring, department load review, capacity decisions, reliability status check",
        "M09 – Quality, SQC & PDCA Management",
        "Command dashboard, department volume summary, revenue/payment mode breakdown, pending lab/bill queues, Q01 reliability health strip",
        "Hospital Manager",
        "SR-QI-001: Provide authorized operational dashboards aggregating live queue, financial, TAT, and reliability indicators.",
        "Appointment, Encounter, Bill, Payment, BackupLog, DefectLog",
        "Read-only executive scope (cannot alter clinical diagnoses or raw security credentials); server-side RBAC enforcement",
        "Decision response time; daily OPD completion rate; revenue reconciliation %",
    ),
    (
        18,
        "System Administrator",
        "Prevent unauthorized access and enforce strict role separation across all 9 hospital roles",
        "User provisioning, role assignment, password policy enforcement, account lockout/unlock, session expiry",
        "M08 – User, Staff & Access Management",
        "User admin console, role-permission matrix view, bcrypt password hashing, failed-login lockout, idle session timeout, separation of duties",
        "System Administrator",
        "SR-Q01-005: Authenticate unique accounts via salted bcrypt hashes, lock after 5 failed attempts, expire idle sessions, and enforce server-side RBAC.",
        "User, Role, UserRole, Permission, RolePermission, AuditLog",
        "No shared logins; prevent admin self-lockout or removing last admin; Admin excluded from clinical diagnosis authoring; CSRF tokens on POST/PATCH/DELETE",
        "Unauthorized access incidents (0); account lockout response time",
    ),
    (
        19,
        "System Administrator",
        "Maintain a tamper-evident audit trail showing who viewed, created, updated, or failed to access records",
        "Audit event capture, hash-chain signing, integrity verification, filterable forensic review",
        "M10 – Q01 Reliability & Continuity Center",
        "Immutable append-only AuditLog viewer, actor/action/entity/date filters, SHA-256 chain verifier, tamper alert badge, CSV export",
        "System Administrator / Quality Manager",
        "SR-Q01-002: Append immutable AuditLog records chained via SHA-256 prev_hash/entry_hash with on-demand chain integrity verification.",
        "AuditLog, User",
        "SQLite BEFORE UPDATE & BEFORE DELETE triggers physically block mutation/deletion of audit_logs; log RBAC denials and backups too",
        "Audit coverage % (100% critical events); hash-chain integrity (INTACT)",
    ),
    (
        20,
        "System Administrator",
        "Protect hospital data with automated verified backups and safe, tested recovery procedures",
        "Scheduled auto-backup, manual snapshot, SHA-256 checksum verification, retention pruning, safe restore drill",
        "M10 – Q01 Reliability & Continuity Center",
        "Background auto-backup daemon (30 min), SQLite online backup API, SHA-256 sidecar checksum, PRAGMA integrity_check, one-click restore w/ pre-restore snapshot, CLI tool",
        "System Administrator",
        "SR-Q01-001: Execute automated and manual SQLite backups with SHA-256 checksums, integrity verification, retention, and safe pre-restore rollback.",
        "BackupLog, AuditLog",
        "Reject restore if checksum fails or archive is corrupt; automatically snapshot current DB before overwriting; keep 14 retained backups",
        "Backup success rate (100%); RPO <= 30 min; RTO <= 2 min",
    ),
    (
        21,
        "All Users (Staff & Patient)",
        "Receive clear, friendly error messages and never lose saved work when invalid input or unexpected crashes occur",
        "Form submission, input validation, atomic multi-table persistence, exception recovery, error tracking",
        "M10 – Q01 Reliability & Continuity Center",
        "Centralized Poka-Yoke validator suite, atomic transaction rollback wrapper, typed domain exceptions, SystemErrorLog with correlation ID, safe error UI",
        "All Roles / System Administrator (logs)",
        "SR-Q01-003 / SR-Q01-004: Validate all inputs server-side, roll back failed transactions cleanly, log unexpected errors with correlation ID, never leak stack traces.",
        "SystemErrorLog, All Transactional Tables",
        "Parameterized SQL queries only (SQLi-proof); Jinja2 auto-escaping (XSS-proof); correlation ID ties user alert to logged diagnostic entry",
        "Unhandled crash count (0); transaction rollback accuracy (100%)",
    ),
    (
        22,
        "Hospital Management / Interop",
        "Ensure the architecture can exchange records with India's ABDM ecosystem and expand to IPD/Beds in future phases",
        "ABHA format validation, FHIR R4 bundle export prototype, future roadmap governance (P2/P3/P4)",
        "M11 – Interoperability Adapter (P4 Prototype)",
        "ABHA 14-digit synthetic validator, HL7 FHIR R4 Patient/Encounter/DiagnosticReport JSON bundle exporter; P2 IPD/Bed/Pharmacy documented roadmap",
        "System Administrator / Hospital Manager",
        "SR-INT-001: Validate optional synthetic ABHA attribute and export patient clinical summary as a structured FHIR R4 JSON Bundle (marked synthetic prototype).",
        "Patient, PatientIdentifier, Encounter, LabResult",
        "Clear separation of internal UHID vs ABHA; explicitly flag synthetic prototype (no fake live ABDM claim); P2/P3 deferred cleanly",
        "FHIR schema validation pass rate (100%); roadmap readiness score",
    ),
]

REGISTER_ROWS = [
    ("Patient", "Fast booking, less waiting, transparent bills & reports", "Doctor, slot, token, bill, released report", "Patient Portal / Reception", "OPD wait time; completion rate"),
    ("Receptionist", "Fast, accurate registration without duplicates", "UHID, demographics, ABHA (opt), schedules, tokens", "Reception & Appointment modules", "Registration time; duplicate rate"),
    ("Nurse", "Clear triage queue & safe vitals entry", "Waiting patients, vitals bounds, allergy flags", "Triage / Vitals module", "Triage completion time; range-error catch"),
    ("Doctor", "Complete patient context & safe ordering", "Today's queue, history, vitals, allergies, Rx, labs", "Doctor Workstation & Timeline", "Doctor cycle time; missed-info rate"),
    ("Cashier / Billing", "Accurate tariff charges & zero variance", "Service/lab rates, pending bills, payment mode", "Billing & Payment module", "Billing TAT; invoice accuracy"),
    ("Lab Technician", "Authorized paid queue & verified reporting", "Paid orders, sample state, reference ranges", "Lab Information module", "Lab TAT; unverified release blocks"),
    ("Quality Manager", "Evidence for improvement & RCA/CAPA", "Live KPIs, breaches, defects, incidents, PDCA", "Quality & SQC module", "PDCA closure rate; KPI SLA %"),
    ("Hospital Manager", "Operational throughput & financial visibility", "Queues, wait times, no-shows, revenue, TAT", "Command Dashboard", "Decision time; daily completion %"),
    ("System Administrator", "Secure, reliable, auditable, recoverable system", "Users, roles, audit logs, error logs, backups", "Admin & Q01 Reliability Console", "Uptime; backup success %; RPO/RTO"),
]

RTM_ROWS = [
    ("SR-PAT-001", "Receptionist", "Unique UHID generation", "Patient Registration", "patients, patient_identifiers", "/patients · POST /api/patients", "test_patient_validation.py", "Implemented"),
    ("SR-PAT-002", "Receptionist", "Duplicate detection before add", "Pre-add Check", "patients, audit_logs", "/patients · POST /api/patients/check-duplicate", "test_patient_validation.py", "Implemented"),
    ("SR-PAT-003", "Doctor / Patient", "Chronological patient timeline", "Continuity Review", "encounters, vitals, prescriptions, lab_results, bills", "/patients/<id> · GET /api/patients/<id>/timeline", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-APT-001", "Patient / Reception", "Schedule-derived dynamic slots", "Slot Engine", "doctor_schedules, appointments", "/appointments · GET /api/doctors/<id>/slots", "test_appointment_concurrency.py", "Implemented"),
    ("SR-APT-002", "Patient / Reception", "Atomic double-booking prevention", "Slot Booking", "appointments (partial UNIQUE index)", "/appointments · POST /api/appointments", "test_appointment_concurrency.py", "Implemented"),
    ("SR-APT-003", "Reception / Doctor", "Appointment state machine", "Lifecycle Control", "appointments, appointment_status_history", "/appointments · PATCH /api/appointments/<id>/status", "test_appointment_concurrency.py", "Implemented"),
    ("SR-OPD-001", "Reception / Doctor", "Daily token & filtered queue", "Check-In & Queue", "queue_tokens, appointments", "/queue · GET /api/queue", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-CLN-001", "Nurse / Doctor", "Vitals bounds & critical alerts", "Triage", "vitals", "/consultations · POST /api/encounters/<id>/vitals", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-CLN-002", "Doctor", "SOAP encounter & diagnosis", "Consultation", "encounters, diagnoses", "/consultations · POST /api/encounters", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-CLN-003", "Doctor", "Safe Rx & allergy cross-check", "Prescribing", "medicines, prescriptions, prescription_items", "/consultations · POST /api/encounters/<id>/prescriptions", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-CLN-004", "Doctor / Patient", "Follow-up scheduling", "Care Continuity", "follow_ups", "/consultations · POST /api/encounters/<id>/followups", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-BIL-001", "Cashier", "Catalog-derived tariff billing", "Billing", "service_catalog, bills, bill_items", "/billing · POST /api/bills", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-BIL-002", "Cashier", "Payment settlement & refunds", "Settlement", "payments, bills", "/billing · POST /api/bills/<id>/pay", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-LAB-001", "Lab Tech / Cashier", "Payment-gated lab order", "Order-to-Lab Gate", "lab_orders, lab_order_items, bills", "/lab · PATCH /api/lab-orders/<id>/status", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-LAB-002", "Lab Tech / Doctor", "Verified-only result release", "Result Verification", "lab_results, lab_orders", "/lab · POST /api/lab-orders/<id>/results", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-Q01-001", "System Admin", "Auto backup, checksum, restore", "Q01 Continuity", "backup_logs", "/reliability · /api/reliability/backups*", "test_backup_recovery.py", "Implemented"),
    ("SR-Q01-002", "Sys Admin / Quality", "Append-only hash-chained audit", "Q01 Auditability", "audit_logs (triggers)", "/reliability · /api/reliability/audit*", "test_audit_and_errors.py", "Implemented"),
    ("SR-Q01-003", "All Users", "Poka-Yoke input validation", "Q01 Error Prevention", "All tables (CHECK/UNIQUE)", "All forms & API endpoints", "test_patient_validation.py", "Implemented"),
    ("SR-Q01-004", "All Users / Admin", "Rollback & typed error logging", "Q01 Error Recovery", "system_error_logs", "/reliability · Centralized error handlers", "test_audit_and_errors.py", "Implemented"),
    ("SR-Q01-005", "All 9 Roles", "bcrypt, lockout, server RBAC", "Q01 Access Control", "users, roles, user_roles, permissions, role_permissions", "/login, /admin/users · @require_roles", "test_auth_rbac.py", "Implemented"),
    ("SR-QI-001", "Quality / Hosp Mgr", "Live timestamp KPIs & thresholds", "TQM Measurement", "kpi_thresholds + op timestamps", "/quality, /dashboard · GET /api/quality/kpis", "test_kpi_sqc.py", "Implemented"),
    ("SR-QI-002", "Quality Manager", "Defect checksheet & PDCA tracker", "Continuous Improvement", "defect_logs, pdca_actions, incident_reports", "/quality · /api/quality/defects & /pdca", "test_kpi_sqc.py", "Implemented"),
    ("SR-INT-001", "Admin / Interop", "ABHA check & FHIR R4 export", "P4 Prototype", "patients, patient_identifiers, encounters, lab_results", "/patients/<id> · GET /api/patients/<id>/fhir", "test_opd_workflow_integration.py", "Prototype"),
]

RBAC_HEADERS = [
    "Capability / Resource",
    "Patient",
    "Receptionist",
    "Doctor",
    "Nurse",
    "Lab Tech",
    "Cashier",
    "Quality Mgr",
    "Hospital Mgr",
    "Sys Admin",
]

RBAC_ROWS = [
    ("Own Appointments / Bills / Released Reports", "Read", "-", "-", "-", "-", "-", "-", "-", "Read"),
    ("Patient Search & Registration (UHID)", "-", "C/R/U", "Read", "Read", "Read (min)", "Read (min)", "-", "Read", "R/U"),
    ("Doctor Schedules & Dynamic Slots", "Read", "C/R/U", "Read", "Read", "-", "-", "-", "Read", "C/R/U"),
    ("Appointment Booking / Check-in / Queue", "Own Book", "C/R/U", "R/U (Call)", "Read", "-", "-", "-", "Read", "C/R/U"),
    ("Triage / Vitals Recording", "-", "-", "C/R/U", "C/R/U", "-", "-", "-", "Read", "Read"),
    ("Encounter / Diagnosis / Rx / Follow-Up", "Own Read", "-", "C/R/U", "Read", "-", "-", "-", "-", "Read only"),
    ("Create Lab Orders", "-", "-", "Create", "-", "-", "-", "-", "-", "-"),
    ("Lab Sample / Test / Verify / Release", "Own Released", "-", "Read", "Read", "R/U (Gated)", "-", "-", "Read", "Read"),
    ("Bills / Payments / Refunds", "Own Read", "Read", "-", "-", "Read (Status)", "C/R/U", "-", "Read", "R/U"),
    ("Live KPI Dashboard & Operational Reports", "-", "-", "-", "-", "-", "-", "Read", "Read", "Read"),
    ("Defect Checksheet / Incidents / PDCA", "-", "Report", "Report", "Report", "Report", "Report", "C/R/U", "Read", "C/R/U"),
    ("User / Role Admin & Account Unlock", "-", "-", "-", "-", "-", "-", "-", "-", "C/R/U"),
    ("Audit Trail / Error Logs / Integrity Check", "-", "-", "-", "-", "-", "-", "Read", "Read", "Read/Verify"),
    ("Auto Backups & Restore Drill", "-", "-", "-", "-", "-", "-", "Read", "Read", "C/R/Restore"),
]


def _style_header(ws, row_idx: int, col_count: int, fill: PatternFill, font_color: str = "000000"):
    for c in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = fill
        cell.font = Font(name="Calibri", size=10, bold=True, color=font_color)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[row_idx].height = 34


def _autofit_row_heights(ws, col_widths: list[int], start_row: int = 2):
    for r in range(start_row, ws.max_row + 1):
        max_lines = 1
        for c_idx, width in enumerate(col_widths, start=1):
            val = ws.cell(row=r, column=c_idx).value
            if val is None:
                continue
            text = str(val)
            if text.startswith("="):
                continue
            effective_w = max(width - 2, 8)
            lines = 0
            for part in text.split("\n"):
                lines += max(1, (len(part) + effective_w - 1) // effective_w)
            max_lines = max(max_lines, lines)
        ws.row_dimensions[r].height = max(24, min(max_lines * 14 + 8, 180))


def _set_widths(ws, widths: list[int]):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def build_reference_sheet(wb: Workbook):
    ws = wb.active
    ws.title = "HMS - Stakeholder Req"
    ws.append(REF_HEADERS)
    _style_header(ws, 1, len(REF_HEADERS), GREY_FILL, "000000")

    for row_data in STAKEHOLDER_ROWS:
        ws.append(list(row_data))
        r = ws.max_row
        for c in range(1, len(REF_HEADERS) + 1):
            cell = ws.cell(row=r, column=c)
            cell.font = Font(name="Calibri", size=10, bold=(c == 1))
            cell.alignment = Alignment(
                horizontal="center" if c == 1 else "left",
                vertical="top",
                wrap_text=True,
            )
            cell.fill = GREY_FILL if c == 1 else (ALT_ROW if r % 2 == 1 else WHITE_FILL)
            cell.border = THIN_BORDER

    widths = [6, 20, 34, 28, 28, 36, 20, 42, 28, 40, 26]
    _set_widths(ws, widths)
    _autofit_row_heights(ws, widths)
    # Match exact frozen panes of reference workbook: frozen row 1 & cols A-E
    ws.freeze_panes = "F2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(REF_HEADERS))}{ws.max_row}"
    ws.views.sheetView[0].showGridLines = True


def build_generic_sheet(wb: Workbook, title: str, headers: list[str], rows: list[tuple], widths: list[int], freeze: str = "A2"):
    ws = wb.create_sheet(title=title)
    ws.append(headers)
    _style_header(ws, 1, len(headers), TEAL_HEADER, "FFFFFF")
    for r_data in rows:
        ws.append(list(r_data))
        r = ws.max_row
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=c)
            cell.font = Font(name="Calibri", size=10, bold=(c == 1))
            cell.alignment = Alignment(vertical="top", wrap_text=True, horizontal="left")
            cell.fill = ALT_ROW if r % 2 == 1 else WHITE_FILL
            cell.border = THIN_BORDER
            if str(cell.value) in ("Implemented", "Verified", "Completed", "Resolved"):
                cell.fill = GREEN_BADGE
            elif str(cell.value) in ("Prototype", "Monitoring"):
                cell.fill = AMBER_BADGE
    _set_widths(ws, widths)
    _autofit_row_heights(ws, widths)
    ws.freeze_panes = freeze
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"


def build_fmea_sheet(wb: Workbook):
    ws = wb.create_sheet(title="FMEA Risk Matrix")
    headers = [
        "ID", "Process Step", "Failure Mode", "Potential Effect", "Potential Cause",
        "Current Control", "S", "O", "D", "RPN Before",
        "Recommended Action", "Owner", "S'", "O'", "D'", "RPN After", "Reduction %", "Status"
    ]
    ws.append(headers)
    _style_header(ws, 1, len(headers), TEAL_HEADER, "FFFFFF")

    with open(SQC_DIR / "fmea_data.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            r = ws.max_row + 1
            ws.append([
                row["id"],
                row["process_step"],
                row["failure_mode"],
                row["potential_effect"],
                row["potential_cause"],
                row["current_control"],
                int(row["severity"]),
                int(row["occurrence"]),
                int(row["detection"]),
                f"=G{r}*H{r}*I{r}",
                row["recommended_action"],
                row["owner"],
                int(row["post_severity"]),
                int(row["post_occurrence"]),
                int(row["post_detection"]),
                f"=M{r}*N{r}*O{r}",
                f"=ROUND((J{r}-P{r})/J{r}*100,1)",
                row["status"],
            ])
            for c in range(1, len(headers) + 1):
                cell = ws.cell(row=r, column=c)
                cell.font = Font(name="Calibri", size=10, bold=(c in (1, 10, 16)))
                cell.alignment = Alignment(
                    horizontal="center" if c in (1, 7, 8, 9, 10, 13, 14, 15, 16, 17, 18) else "left",
                    vertical="top",
                    wrap_text=True,
                )
                cell.border = THIN_BORDER
                if c == 10:
                    cell.fill = RED_BADGE
                elif c == 16:
                    cell.fill = GREEN_BADGE
                elif c == 18:
                    cell.fill = GREEN_BADGE
                else:
                    cell.fill = ALT_ROW if r % 2 == 1 else WHITE_FILL

    last_data = ws.max_row
    tot_r = last_data + 1
    ws.cell(row=tot_r, column=1, value="TOTAL / AVG").font = Font(bold=True)
    ws.cell(row=tot_r, column=10, value=f"=SUM(J2:J{last_data})").font = Font(bold=True)
    ws.cell(row=tot_r, column=16, value=f"=SUM(P2:P{last_data})").font = Font(bold=True)
    ws.cell(row=tot_r, column=17, value=f"=ROUND((J{tot_r}-P{tot_r})/J{tot_r}*100,1)").font = Font(bold=True)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=tot_r, column=c)
        cell.fill = GREY_FILL
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="center" if c in (10, 16, 17) else "left", vertical="center")

    widths = [8, 20, 28, 28, 28, 24, 5, 5, 5, 11, 38, 16, 5, 5, 5, 10, 12, 11]
    _set_widths(ws, widths)
    _autofit_row_heights(ws, widths)
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{last_data}"


def build_checksheet_sheet(wb: Workbook):
    ws = wb.create_sheet(title="SQC Defect Checksheet")
    headers = [
        "Defect ID", "Date", "Category", "Sub-Cause", "Module",
        "Severity", "Fishbone Branch", "Frequency", "% Share", "Cumulative %",
        "Status", "PDCA Cycle", "Resolution Note"
    ]
    ws.append(headers)
    _style_header(ws, 1, len(headers), TEAL_HEADER, "FFFFFF")

    with open(SQC_DIR / "defect_checksheet.csv", newline="", encoding="utf-8") as f:
        rows = sorted(csv.DictReader(f), key=lambda x: int(x["count"]), reverse=True)

    total_row = len(rows) + 2
    for idx, row in enumerate(rows, start=2):
        ws.append([
            row["defect_id"],
            row["date_logged"],
            row["category"],
            row["sub_cause"],
            row["module"],
            row["severity"],
            row["fishbone_branch"],
            int(row["count"]),
            f"=ROUND(H{idx}/$H${total_row}*100,1)",
            f"=ROUND(SUM($H$2:H{idx})/$H${total_row}*100,1)",
            row["status"],
            row["pdca_cycle"],
            row["resolution_note"],
        ])
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=idx, column=c)
            cell.font = Font(name="Calibri", size=10, bold=(c == 1))
            cell.alignment = Alignment(
                horizontal="center" if c in (1, 2, 6, 7, 8, 9, 10, 11, 12) else "left",
                vertical="top",
                wrap_text=True,
            )
            cell.border = THIN_BORDER
            if c == 11:
                cell.fill = GREEN_BADGE if row["status"] == "Resolved" else AMBER_BADGE
            elif c == 6 and row["severity"] == "Critical":
                cell.fill = RED_BADGE
            else:
                cell.fill = ALT_ROW if idx % 2 == 1 else WHITE_FILL

    ws.cell(row=total_row, column=1, value="TOTAL").font = Font(bold=True)
    ws.cell(row=total_row, column=8, value=f"=SUM(H2:H{total_row - 1})").font = Font(bold=True)
    ws.cell(row=total_row, column=9, value=f"=SUM(I2:I{total_row - 1})").font = Font(bold=True)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=total_row, column=c)
        cell.fill = GREY_FILL
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="center" if c in (8, 9) else "left", vertical="center")

    widths = [11, 12, 24, 34, 24, 11, 16, 11, 10, 13, 12, 11, 40]
    _set_widths(ws, widths)
    _autofit_row_heights(ws, widths)
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{total_row - 1}"


def build_pdca_sheet(wb: Workbook):
    with open(SQC_DIR / "pdca_log.csv", newline="", encoding="utf-8") as f:
        rows = [
            (
                r["cycle_id"], r["phase_focus"], r["start_date"], r["end_date"],
                r["plan"], r["do_action"], r["check_metric_before"],
                r["check_metric_after"], r["act_decision"], r["status"]
            )
            for r in csv.DictReader(f)
        ]
    headers = [
        "Cycle ID", "Focus Area", "Start Date", "End Date",
        "PLAN (Objective & Target)", "DO (Implemented Change)",
        "CHECK (Before)", "CHECK (After)", "ACT (Standardize / Next)", "Status"
    ]
    widths = [10, 26, 12, 12, 34, 36, 26, 30, 30, 13]
    build_generic_sheet(wb, "PDCA Cycle Log", headers, rows, widths, freeze="C2")


def main():
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    build_reference_sheet(wb)
    build_generic_sheet(
        wb,
        "Stakeholder Register",
        ["Stakeholder", "Need / Problem", "Information Required", "System Interaction", "Success Measure"],
        REGISTER_ROWS,
        [22, 34, 34, 28, 28],
    )
    build_generic_sheet(
        wb,
        "SRS Traceability Matrix",
        ["Req ID", "Stakeholder", "Summary", "Process", "DB Entities", "UI / API", "Test Suite", "Status"],
        RTM_ROWS,
        [13, 18, 26, 20, 30, 34, 28, 13],
    )
    build_generic_sheet(
        wb,
        "Role-Permission Matrix",
        RBAC_HEADERS,
        RBAC_ROWS,
        [36, 12, 13, 12, 10, 13, 13, 12, 13, 13],
        freeze="B2",
    )
    build_fmea_sheet(wb)
    build_checksheet_sheet(wb)
    build_pdca_sheet(wb)
    wb.save(OUT_PATH)
    print(f"Generated: {OUT_PATH} ({len(wb.sheetnames)} sheets, {len(STAKEHOLDER_ROWS)} stakeholder rows)")


if __name__ == "__main__":
    main()
