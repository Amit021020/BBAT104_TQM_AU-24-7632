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
SRS Traceability Matrix, 6-Role Permission Matrix matching the live app,
FMEA Risk Matrix with live Excel RPN formulas, SQC Defect Checksheet with
live cumulative %, and PDCA Cycle Log).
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
        "Block bookings outside doctor working hours; prevent double booking via partial UNIQUE index and atomic BEGIN IMMEDIATE transaction lock",
        "Booking completion rate; slot conflict rate (target 0%)",
    ),
    (
        2,
        "Patient",
        "Wait less at the OPD counter and clearly know my queue token and consultation status",
        "Arrival check-in, token generation, live waiting queue tracking",
        "M02 – Appointment & Queue Management",
        "Check-in screen, sequential daily token generator, live queue status board, wait-time SLA age indicator",
        "Patient / Receptionist / Doctor",
        "SR-OPD-001: System shall assign a unique daily queue token on check-in and display real-time status (Waiting / In Consultation / Completed).",
        "Appointment, QueueToken, Department, Doctor",
        "Prevent check-in of cancelled/no-show appointments; unique (department_id, queue_date, token_number) constraint",
        "OPD waiting time (check-in to consultation start); no-show rate",
    ),
    (
        3,
        "Patient",
        "See only my own dashboard, appointments, bills, follow-ups, and released lab reports safely",
        "Self-service dashboard viewing, medical history access, consent confirmation, privacy protection",
        "M07 – User Access & Role Security",
        "Private Patient dashboard (My Care), own-record timeline, released-only lab reports, registration consent flag",
        "Patient",
        "SR-Q01-005 / SR-PAT-003: System shall scope Patient dashboard and APIs strictly to own appointments, bills, released lab reports, and timeline.",
        "User, Role, Patient, Appointment, Bill, LabOrder, LabResult, FollowUp",
        "Server-side ownership verification on every request; hide unverified lab results, total hospital revenue, and other patients' records",
        "Unauthorized access incidents (target 0); patient data isolation (100%)",
    ),
    (
        4,
        "Receptionist",
        "Register new patients quickly and avoid accidentally creating duplicate records",
        "Patient search, fuzzy duplicate check, demographic registration, UHID generation, consent recording",
        "M01 – Patient & Identity Management",
        "Quick patient search (UHID/name/phone/ABHA), fuzzy duplicate matcher, registration form, optional 14-digit ABHA attribute, consent flag",
        "Receptionist / Admin",
        "SR-PAT-001: Generate unique permanent UHID (UHID-YYYY-NNNNN). SR-PAT-002: Search potential duplicates before creating a new patient record.",
        "Patient, PatientIdentifier, AuditLog",
        "Pre-add fuzzy match (phone, name+DOB, ABHA); unique UHID & ABHA constraints; never use Aadhaar as PK; override requires mandatory reason",
        "Average registration time; duplicate patient rate (target 0%)",
    ),
    (
        5,
        "Receptionist",
        "Manage today's roster, confirmations, cancellations, and no-shows with clear accountability",
        "Daily roster monitoring, status progression, cancellation handling, no-show marking",
        "M02 – Appointment & Queue Management",
        "Reception dashboard with today's roster, controlled status transitions, mandatory cancel/no-show reason, status history log",
        "Receptionist / Admin",
        "SR-APT-003: System shall enforce valid appointment state transitions and record actor, timestamp, and reason for every change.",
        "Appointment, AppointmentStatusHistory, AuditLog",
        "Service-layer state machine blocks illegal jumps (e.g., Confirmed -> Completed); mandatory reason on cancel/no-show",
        "No-show rate; appointment status completeness (100%)",
    ),
    (
        6,
        "Doctor",
        "See only my own waiting queue today sorted by token and start consultations smoothly",
        "Queue monitoring, calling next patient, encounter initiation",
        "M03 – Clinical Consultation & EMR",
        "Doctor dashboard (personal queue & counts), Call/Open Encounter action, automatic consultation start/end timestamps",
        "Doctor",
        "SR-OPD-001 / SR-CLN-002: System shall display the signed-in doctor's queue and record encounter start/end timestamps.",
        "Appointment, QueueToken, Encounter, Doctor",
        "Filter dashboard strictly by logged-in doctor_id; prevent starting encounter without check-in state",
        "Doctor cycle time (start to end); OPD waiting time",
    ),
    (
        7,
        "Doctor",
        "Record patient vital signs accurately during consultation and catch critical readings early",
        "Vital signs capture, physiological range checking, critical value flagging",
        "M03 – Clinical Consultation & EMR",
        "Vitals entry tab (BP systolic/diastolic, HR, Temp, SpO2, Respiratory Rate, Weight, Height), automatic critical alert banner",
        "Doctor",
        "SR-CLN-001: System shall record structured vitals linked to an encounter and reject physiologically impossible measurements.",
        "Encounter, Vitals",
        "Server-side + SQLite CHECK bounds (e.g., SpO2 50–100%, Temp 30–45°C, systolic > diastolic); automatic critical alert flag",
        "Invalid vitals rejection rate (100%); critical alert capture rate",
    ),
    (
        8,
        "Doctor",
        "View a patient's complete past history, vitals, diagnoses, prescriptions, and lab results in one place",
        "Clinical history review, longitudinal timeline inspection, continuity of care",
        "M03 – Clinical Consultation & EMR",
        "Unified Patient Timeline view, chronological encounters, active allergies banner, previous Rx, released lab reports",
        "Doctor",
        "SR-PAT-003: System shall display prior encounters, vitals, diagnoses, prescriptions, and released lab reports chronologically per UHID.",
        "Patient, Encounter, Vitals, Diagnosis, Prescription, LabResult",
        "Multiple encounters link to one immutable UHID without overwriting prior history; role-restricted access",
        "History retrieval time; missed clinical context incidents",
    ),
    (
        9,
        "Doctor",
        "Record structured diagnoses, safe prescriptions, and follow-up plans without medication errors",
        "Clinical notes & ICD-10 diagnosis, prescribing, allergy cross-checking, follow-up scheduling",
        "M03 – Clinical Consultation & EMR",
        "SOAP notes tab, ICD-10 diagnosis entry, medicine catalog selector, dose/frequency/duration, allergy conflict alert, follow-up planner",
        "Doctor",
        "SR-CLN-003: Capture prescriptions from Medicine catalog with allergy cross-check and duplicate-drug block. SR-CLN-004: Schedule follow-ups.",
        "Encounter, Diagnosis, Medicine, Prescription, PrescriptionItem, FollowUp",
        "Block/warn on known patient drug allergy conflict unless overridden with documented reason; disallow duplicate drug in same Rx; reject past follow-up dates",
        "Prescription safety alert catch rate (100%); follow-up scheduling rate",
    ),
    (
        10,
        "Doctor",
        "Order diagnostic lab tests during consultation and review verified reports once released",
        "Diagnostic test ordering, automatic draft billing trigger, status tracking, released report review",
        "M05 – Laboratory & Diagnostics",
        "Lab test catalog checklist, priority flag (Routine/Urgent), clinical indication, auto-linked pending bill, recent released lab widget",
        "Doctor",
        "SR-LAB-001: Creating a lab order shall atomically generate a linked bill in BILLING_PENDING state.",
        "LabTestCatalog, LabOrder, LabOrderItem, Bill, BillItem",
        "Tests selected strictly from active LabTestCatalog; prices derived server-side; atomic transaction wraps order + bill creation",
        "Order-to-bill linkage accuracy (100%); Lab TAT",
    ),
    (
        11,
        "Cashier",
        "Generate accurate bills automatically from hospital tariffs and avoid pricing mistakes",
        "Draft bill retrieval, tariff lookup, discount justification, invoice numbering",
        "M04 – Billing & Payments",
        "Service catalog billing form, auto-generated consultation/lab bills, server-side subtotal/total calculation, printable ledger",
        "Cashier / Admin",
        "SR-BIL-001: System shall derive all bill line-item prices strictly from ServiceCatalog/LabTestCatalog and compute totals server-side.",
        "ServiceCatalog, Bill, BillItem",
        "Ignore client-supplied prices; unique bill_number; reject negative quantities; require reason for discounts > 0",
        "Billing accuracy (target 100%); invoice error rate",
    ),
    (
        12,
        "Cashier",
        "Collect payments via Cash, UPI, or Card cleanly and track daily collections without variances",
        "Payment settlement, lab payment-gate unlock, refund/cancel handling, payment mode summary",
        "M04 – Billing & Payments",
        "Cashier dashboard (pending/paid/collected/gross billed), mode breakdown, partial/full settlement, authorized cancel/refund",
        "Cashier / Admin",
        "SR-BIL-002: Record payments against bills, auto-unlock linked lab orders to PAID, and prevent overpayment or duplicate settlement.",
        "Bill, Payment, LabOrder, AuditLog",
        "Cap payment <= remaining balance; block payment on PAID/CANCELLED bills; mandatory reason for refund/cancel; atomic transaction",
        "Billing turnaround time; reconciliation variance (target 0)",
    ),
    (
        13,
        "Lab Technician",
        "Process only paid/authorized laboratory orders so unpaid tests are never mistakenly run",
        "Lab queue triage, payment verification gate, sample collection, specimen acceptance, processing",
        "M05 – Laboratory & Diagnostics",
        "Lab dashboard (Ready/Processing/Awaiting Payment/Released), payment status badge, sample collection & specimen workflow",
        "Lab Technician",
        "SR-LAB-001: Order state machine shall block transition to SAMPLE_PENDING / COLLECTED / PROCESSING until linked bill is PAID (or Admin waived).",
        "LabOrder, LabOrderItem, Bill, AuditLog",
        "Hard server-side payment gate (HTTP 409 on unpaid attempt); emergency waiver restricted to Admin with mandatory reason",
        "Unpaid test processing incidents (target 0); sample-to-result TAT",
    ),
    (
        14,
        "Lab Technician",
        "Enter test results with reference ranges and prevent unverified reports from reaching patients",
        "Result entry, automatic abnormal/critical flag calculation, verification step, formal release",
        "M05 – Laboratory & Diagnostics",
        "Structured result value + reference range display, automatic LOW/HIGH/CRITICAL flagging, mandatory VERIFIED gate before RELEASED, amendment audit",
        "Lab Technician",
        "SR-LAB-002: System shall enforce PROCESSING -> VERIFIED -> RELEASED transitions and preserve verifier ID, timestamps, and amendment reason.",
        "LabOrder, LabOrderItem, LabResult, AuditLog",
        "Block direct PROCESSING -> RELEASED jump; require all test results before verification; require amendment reason when editing entered results",
        "Lab TAT (order/sample to verified); unverified release count (target 0)",
    ),
    (
        15,
        "Administrator",
        "Monitor hospital-wide operations and service turnaround metrics calculated from real timestamps",
        "Hospital overview monitoring, department volume tracking, KPI threshold compliance review",
        "M06 – Quality, Analytics & Improvement",
        "Admin dashboard (live counts + dept volume bars + service metrics), KPI breach badges, automated SQC charts (Pareto, Fishbone, FMEA, SIPOC, CTQ)",
        "Admin",
        "SR-QI-001: System shall calculate KPIs dynamically from database event timestamps and flag values breaching configured KpiThreshold limits.",
        "KpiThreshold, Appointment, Encounter, LabOrder, Bill",
        "Read-only computed metrics (zero manual KPI typing); divide-by-zero safe queries; Admin-only analytics access",
        "KPI SLA compliance %; avg OPD waiting time; Lab TAT; Billing TAT",
    ),
    (
        16,
        "Administrator",
        "Track operational defects, safety incidents, and corrective PDCA improvement cycles systematically",
        "Defect checksheet entry, incident reporting, root-cause categorization, PDCA closure verification",
        "M06 – Quality, Analytics & Improvement",
        "Issue/Defect Log CRUD, Incident Register, Action/PDCA Tracker (owner, due date, before/after metrics), resolution verification notes",
        "Admin (review/close) / All Staff (report)",
        "SR-QI-002: System shall record defects, incidents, and PDCA actions with severity, cause branch, owner, and closure verification notes.",
        "DefectLog, IncidentReport, PdcaAction, AuditLog",
        "Mandatory severity, category, cause branch, and owner; block resolving defects or completing PDCA without verification notes",
        "Defect closure rate; PDCA completion rate; repeat-defect rate",
    ),
    (
        17,
        "Administrator",
        "Manage staff accounts safely and enforce strict separation of duties across all 6 roles",
        "User provisioning, role assignment, password hashing, failed-login lockout/unlock, session timeout",
        "M07 – User Access & Role Security",
        "User Management console, 6-role RBAC enforcement (ADMIN, RECEPTIONIST, DOCTOR, CASHIER, LAB_TECH, PATIENT), unlock/deactivate controls",
        "Admin",
        "SR-Q01-005: Authenticate unique accounts via salted bcrypt hashes, lock after 5 failed attempts, expire idle sessions, and enforce server-side RBAC.",
        "User, Role, UserRole, Permission, RolePermission, AuditLog",
        "No shared logins; prevent Admin self-deactivation or removing own ADMIN role; Admin blocked from clinical diagnosis edits; CSRF tokens on mutations",
        "Unauthorized access incidents (0); account lockout response time",
    ),
    (
        18,
        "Administrator",
        "Maintain a tamper-evident activity audit log covering logins, CRUD, transitions, and denied access",
        "Audit capture, SHA-256 hash chaining, integrity verification, filtering, CSV export",
        "M08 – System Logs, Backups & Recovery",
        "System Logs & Backups console, Audit Log viewer with action/outcome filters, Verify Integrity action, CSV export",
        "Admin",
        "SR-Q01-002: Append immutable AuditLog records chained via SHA-256 prev_hash/entry_hash with on-demand integrity verification.",
        "AuditLog, User",
        "SQLite BEFORE UPDATE & BEFORE DELETE triggers physically prevent modifying/deleting audit_logs; RBAC denials & backups also audited",
        "Audit coverage % (100% critical events); audit integrity (INTACT)",
    ),
    (
        19,
        "Administrator",
        "Protect hospital records with automated verified backups and safe, tested restore capability",
        "Scheduled auto-backup, manual backup, SHA-256 checksum verification, retention pruning, safe restore",
        "M08 – System Logs, Backups & Recovery",
        "Background auto-backup daemon (30 min), SQLite online backup API, SHA-256 sidecar checksum, PRAGMA integrity_check, restore w/ PRE_RESTORE snapshot, CLI tool",
        "Admin",
        "SR-Q01-001: Execute automated and manual SQLite backups with SHA-256 checksums, integrity verification, retention (14 auto), and safe restore.",
        "BackupLog, AuditLog",
        "Block restore if checksum fails or archive is corrupt (HTTP 422); auto-create PRE_RESTORE snapshot before overwrite; rollback on post-restore failure",
        "Backup success rate (100%); RPO <= 30 min; RTO <= 2 min",
    ),
    (
        20,
        "All Users (Staff & Patient)",
        "Receive clear error messages and never lose saved records when invalid inputs or errors occur",
        "Form submission, input validation, atomic multi-table persistence, exception recovery, error tracking",
        "M08 – System Logs, Backups & Recovery",
        "Centralized Poka-Yoke validator suite, atomic transaction rollback wrapper, typed domain exceptions, Application Error Logs w/ correlation IDs",
        "All Roles / Admin (error logs)",
        "SR-Q01-003 / SR-Q01-004: Validate all inputs server-side, roll back failed transactions cleanly, log unexpected errors with ERR-* ID, never expose stack traces.",
        "SystemErrorLog, All Transactional Tables",
        "100% parameterized SQL queries (SQLi-proof); Jinja2 auto-escaping (XSS-proof); security headers (CSP/X-Frame-Options/nosniff)",
        "Unhandled crash count (0); transaction rollback accuracy (100%)",
    ),
    (
        21,
        "Administration / Interoperability",
        "Export patient summaries cleanly in a standard format and keep architecture ready for future expansion",
        "Optional ABHA validation, FHIR R4 JSON summary export, documented P2/P3 expansion roadmap",
        "M09 – Interoperability Adapter (Prototype)",
        "ABHA 14-digit validator, HL7 FHIR R4 Collection Bundle export (Patient, Encounter, Condition, DiagnosticReport); P2 IPD/Pharmacy/Beds roadmap",
        "Admin / Doctor / Patient (own)",
        "SR-INT-001: Validate optional synthetic ABHA attribute and export patient clinical summary as structured FHIR R4 JSON Bundle (prototype).",
        "Patient, PatientIdentifier, Encounter, Diagnosis, LabResult",
        "Separate internal UHID PK from optional ABHA attribute; clearly flag prototype export (no fake live ABDM claim); P2/P3 deferred cleanly",
        "FHIR schema validation pass rate (100%); roadmap readiness",
    ),
]

REGISTER_ROWS = [
    ("Patient", "Book appointments, track own visits, view bills & released lab reports privately", "Own slots, token, bills, follow-ups, released reports", "Patient Portal (My Care Dashboard)", "OPD wait time; completion rate; data isolation (100%)"),
    ("Receptionist", "Fast, accurate registration without duplicates and clear daily roster", "UHID, demographics, optional ABHA, schedules, queue tokens", "Reception Dashboard, Patients, Appointments, Queue", "Registration time; duplicate patient rate (0%)"),
    ("Doctor", "View own waiting queue, record vitals, full history, safe prescribing & lab ordering", "Own queue, vitals, allergies, timeline, diagnoses, Rx, lab reports", "Doctor Dashboard, Queue, Consultations, Timeline", "Doctor cycle time; prescription safety catch rate"),
    ("Cashier", "Accurate tariff billing, clean payment collection, zero variance", "Service/lab tariffs, pending bills, payment modes, receipts", "Billing Dashboard & Billing Module", "Billing turnaround time; reconciliation variance (0)"),
    ("Lab Technician", "Authorized paid queue, structured result entry, verified-only release", "Paid orders, specimen state, reference ranges, flags", "Lab Dashboard & Lab Queue", "Lab TAT; unpaid runs (0); unverified releases (0)"),
    ("Administrator", "Secure accounts, reliable backups, audit integrity, hospital analytics & issue tracking", "Users, roles, KPIs, SQC charts, issues, audit/error logs, backups", "Admin Dashboard, Quality & Analytics, Logs & Backups, Users", "Backup success (100%); audit integrity; KPI SLA %"),
]

RTM_ROWS = [
    ("SR-PAT-001", "Receptionist", "Unique permanent UHID generation", "Patient Registration", "patients, patient_identifiers", "/patients · POST /api/patients", "test_patient_validation.py", "Implemented"),
    ("SR-PAT-002", "Receptionist", "Fuzzy duplicate check before registration", "Pre-add Check", "patients, audit_logs", "/patients · POST /api/patients/check-duplicate", "test_patient_validation.py", "Implemented"),
    ("SR-PAT-003", "Doctor / Patient", "Chronological patient timeline (role-filtered)", "Continuity Review", "encounters, vitals, prescriptions, lab_results, bills", "/patients/<id> · GET /api/patients/<id>/timeline", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-APT-001", "Patient / Receptionist", "Schedule-derived dynamic slot generation", "Slot Engine", "doctor_schedules, appointments", "/appointments · GET /api/doctors/<id>/slots", "test_appointment_concurrency.py", "Implemented"),
    ("SR-APT-002", "Patient / Receptionist", "Atomic double-booking prevention", "Slot Booking", "appointments (partial UNIQUE index)", "/appointments · POST /api/appointments", "test_appointment_concurrency.py", "Implemented"),
    ("SR-APT-003", "Receptionist / Doctor", "Controlled appointment state machine", "Lifecycle Control", "appointments, appointment_status_history", "/appointments · PATCH /api/appointments/<id>/status", "test_appointment_concurrency.py", "Implemented"),
    ("SR-OPD-001", "Receptionist / Doctor", "Daily token & wait-age queue board", "Check-In & Queue", "queue_tokens, appointments", "/queue · GET /api/queue", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-CLN-001", "Doctor", "Vitals bounds & critical alerts", "Consultation Vitals", "vitals", "/consultations · POST /api/encounters/<id>/vitals", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-CLN-002", "Doctor", "Encounter notes & ICD-10 diagnosis", "Consultation", "encounters, diagnoses", "/consultations · POST /api/encounters", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-CLN-003", "Doctor", "Safe Rx & drug allergy cross-check", "Prescribing", "medicines, prescriptions, prescription_items", "/consultations · POST /api/encounters/<id>/prescriptions", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-CLN-004", "Doctor / Patient", "Follow-up scheduling & reminders", "Care Continuity", "follow_ups", "/consultations · POST /api/encounters/<id>/followups", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-BIL-001", "Cashier", "Catalog-derived server-side tariff billing", "Billing", "service_catalog, bills, bill_items", "/billing · POST /api/bills", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-BIL-002", "Cashier", "Payment settlement, auto lab-unlock & refunds", "Settlement", "payments, bills, lab_orders", "/billing · POST /api/bills/<id>/pay", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-LAB-001", "Lab Tech / Cashier", "Payment-gated lab order execution", "Order-to-Lab Gate", "lab_orders, lab_order_items, bills", "/lab · PATCH /api/lab-orders/<id>/status", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-LAB-002", "Lab Tech / Doctor", "Verified-only lab report release", "Result Verification", "lab_results, lab_orders", "/lab · POST /api/lab-orders/<id>/results", "test_opd_workflow_integration.py", "Implemented"),
    ("SR-Q01-001", "Admin", "Auto backup, SHA-256 checksum & safe restore", "Backup & Continuity", "backup_logs", "/reliability · /api/reliability/backups*", "test_backup_recovery.py", "Implemented"),
    ("SR-Q01-002", "Admin", "Append-only hash-chained audit trail", "Auditability", "audit_logs (DB triggers)", "/reliability · /api/reliability/audit*", "test_audit_and_errors.py", "Implemented"),
    ("SR-Q01-003", "All Roles", "Server-side Poka-Yoke input validation", "Error Prevention", "All tables (CHECK/UNIQUE)", "All forms & API endpoints", "test_patient_validation.py", "Implemented"),
    ("SR-Q01-004", "All Roles / Admin", "Atomic rollback & ERR-* error logging", "Error Recovery", "system_error_logs", "/reliability · Centralized error handlers", "test_audit_and_errors.py", "Implemented"),
    ("SR-Q01-005", "All 6 Roles", "bcrypt auth, lockout, CSRF, 6-role server RBAC & scoped dashboards", "Access & Privacy", "users, roles, user_roles, permissions, role_permissions", "/login, /dashboard, /admin/users · @require_roles", "test_auth_rbac.py", "Implemented"),
    ("SR-QI-001", "Admin", "Live timestamp KPIs & threshold alerts", "Analytics & KPIs", "kpi_thresholds + op timestamps", "/quality, /dashboard · GET /api/quality/kpis", "test_kpi_sqc.py", "Implemented"),
    ("SR-QI-002", "Admin / All Staff", "Issue/defect log, incidents & PDCA tracker", "Continuous Improvement", "defect_logs, pdca_actions, incident_reports", "/quality · /api/quality/defects & /pdca", "test_kpi_sqc.py", "Implemented"),
    ("SR-INT-001", "Admin / Doctor / Patient", "Optional ABHA check & FHIR R4 export", "Interoperability Prototype", "patients, patient_identifiers, encounters, lab_results", "/patients/<id> · GET /api/patients/<id>/fhir", "test_opd_workflow_integration.py", "Prototype"),
]

RBAC_HEADERS = [
    "Capability / Resource",
    "ADMIN",
    "RECEPTIONIST",
    "DOCTOR",
    "CASHIER",
    "LAB_TECH",
    "PATIENT",
]

RBAC_ROWS = [
    ("Role-Scoped Dashboard Summary", "Full Hospital", "Reception Roster", "Own Queue/Labs", "Billing & Modes", "Lab Queue Counts", "Own Care Only"),
    ("Patient Search & Registration (UHID)", "R/U/C", "C/R/U", "Read", "Read (min)", "Read (min)", "Own Timeline"),
    ("Doctor Schedules & Dynamic Slots", "C/R/U", "C/R/U", "Read", "-", "-", "Read"),
    ("Appointment Booking / Check-In / Queue", "C/R/U", "C/R/U", "R/U (Own)", "-", "-", "Own Book/Cancel"),
    ("Vitals Recording", "Read", "-", "C/R/U", "-", "-", "-"),
    ("Clinical Notes / Diagnosis / Rx / Follow-Up", "Read only", "-", "C/R/U", "-", "-", "Own Read"),
    ("Create Lab Orders", "-", "-", "Create", "-", "-", "-"),
    ("Lab Sample / Test / Verify / Release", "Read / Waive", "-", "Read", "-", "R/U (Gated)", "Own Released"),
    ("Bills / Payments / Refunds", "C/R/U", "Read", "-", "C/R/U", "Read (Status)", "Own Read"),
    ("Quality Metrics, SQC Charts & Issue Log", "C/R/U", "Report Issue", "Report Issue", "Report Issue", "Report Issue", "-"),
    ("User Management & Account Unlock", "C/R/U", "-", "-", "-", "-", "-"),
    ("Activity Audit Log & Error Logs", "Read / Verify", "-", "-", "-", "-", "-"),
    ("Database Backups & Safe Restore", "C/R/Restore", "-", "-", "-", "-", "-"),
    ("FHIR R4 Patient Summary Export", "Read", "-", "Read", "-", "-", "Own Read"),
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

    widths = [6, 22, 36, 28, 30, 38, 22, 44, 28, 42, 28]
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
                elif c in (16, 18):
                    cell.fill = GREEN_BADGE
                else:
                    cell.fill = ALT_ROW if r % 2 == 1 else WHITE_FILL

    last_data = ws.max_row
    tot_r = last_data + 1
    ws.cell(row=tot_r, column=1, value="TOTAL").font = Font(bold=True)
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
        [20, 36, 34, 30, 30],
    )
    build_generic_sheet(
        wb,
        "SRS Traceability Matrix",
        ["Req ID", "Stakeholder", "Summary", "Process", "DB Entities", "UI / API", "Test Suite", "Status"],
        RTM_ROWS,
        [13, 18, 28, 22, 32, 36, 28, 13],
    )
    build_generic_sheet(
        wb,
        "Role-Permission Matrix",
        RBAC_HEADERS,
        RBAC_ROWS,
        [38, 15, 16, 15, 15, 15, 15],
        freeze="B2",
    )
    build_fmea_sheet(wb)
    build_checksheet_sheet(wb)
    build_pdca_sheet(wb)
    wb.save(OUT_PATH)
    print(f"Generated: {OUT_PATH} ({len(wb.sheetnames)} sheets, {len(STAKEHOLDER_ROWS)} stakeholder rows)")


if __name__ == "__main__":
    main()
