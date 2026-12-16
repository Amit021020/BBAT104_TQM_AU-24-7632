# 02 — Process Workflows, State Machines, Role-Permission Matrix, Architecture & ERD

**System:** CareCore HMS (`BBAT104_TQM_AU-24-7632-v2`)  
**Quality Goal:** Q01 — Improve Reliability  

---

## 1. As-Is vs. To-Be OPD Process Workflows

### 1.1 As-Is Manual / Fragmented OPD Process (Pain Points)
```mermaid
flowchart LR
    A["Patient Arrives"] --> B["Paper Register Lookup<br/>(Slow, Manual)"]
    B -->|"Record Missed"| C["New Duplicate Card Created"]
    B --> D["Hardcoded Slot Sheet"]
    D -->|"Overlapping Call/Walk-in"| E["Double-Booked Doctor"]
    E --> F["Paper Token & Waiting<br/>(No Timestamps)"]
    F --> G["Handwritten Rx & Lab Slip<br/>(Illegible / No Allergy Check)"]
    G --> H["Lab Processes Slip<br/>(Unpaid/Unverified Risk)"]
    H --> I["Manual Bill & Receipt<br/>(Calc Errors)"]
    I --> J["No Audit / No Backup<br/>(Silent Data Loss)"]
```

**Identified Waste & Failure Modes (As-Is):**
- Duplicate patient IDs causing fragmented medical history.
- Double-booking and off-schedule appointments.
- No wait-time or Lab TAT timestamps → blind capacity planning.
- Unpaid tests processed / unverified lab results handed out.
- Shared login / handwritten logs → zero accountability.
- No verified backup or exception recovery.

### 1.2 To-Be Reliability-Controlled OPD Digital Journey (CareCore HMS)
```mermaid
flowchart LR
    A["Patient Request<br/>(Walk-in / Phone / Online)"] --> B{"Search Existing<br/>Patient?"}
    B -->|"Match Found"| C["Select Existing UHID"]
    B -->|"No Match"| D["Validate & Register<br/>New UHID + Consent"]
    C --> E["Select Dept & Doctor<br/>(DoctorSchedule Engine)"]
    D --> E
    E --> F["Book Available Slot<br/>(Atomic UNIQUE Lock)"]
    F --> G["Check-In & Issue<br/>Daily Queue Token"]
    G --> H["Nurse Triage:<br/>Validated Vitals"]
    H --> I["Doctor Encounter:<br/>SOAP + Diagnosis"]
    I --> J["Allergy-Checked Rx<br/>+ Lab Order + Follow-Up"]
    J --> K["Auto Draft Bill<br/>(Catalog Tariff Pricing)"]
    K --> L["Cashier Settlement<br/>(Paid Receipt)"]
    L -->|"Payment Gate Passed"| M["Lab Sample → Test<br/>→ Verify → Release"]
    M --> N["Patient Timeline &<br/>Timestamp KPIs"]
    N --> O["Hash-Chained Audit<br/>+ Auto Backup (SHA-256)"]
```

---

## 2. Controlled State Machines (Enforced Server-Side)

Every transition validates the current state, caller role, and mandatory reason (for cancellations, refunds, no-shows, or overrides), appending an immutable timestamped row to history/audit tables.

### 2.1 Appointment State Machine
```mermaid
stateDiagram-v2
    [*] --> REQUESTED
    REQUESTED --> HELD
    REQUESTED --> CONFIRMED
    REQUESTED --> CANCELLED
    HELD --> CONFIRMED
    HELD --> CANCELLED
    CONFIRMED --> CHECKED_IN
    CONFIRMED --> NO_SHOW
    CONFIRMED --> CANCELLED
    CHECKED_IN --> WAITING
    CHECKED_IN --> CANCELLED
    WAITING --> IN_CONSULTATION
    WAITING --> NO_SHOW
    WAITING --> CANCELLED
    IN_CONSULTATION --> COMPLETED
    COMPLETED --> [*]
    CANCELLED --> [*]
    NO_SHOW --> [*]
```

### 2.2 Lab Order State Machine (Payment-Gated & Verification-Gated)
```mermaid
stateDiagram-v2
    [*] --> ORDERED
    ORDERED --> BILLING_PENDING: Auto Draft Bill Created
    BILLING_PENDING --> PAID: Bill Settled or Authorized Waiver
    PAID --> SAMPLE_PENDING: Queue for Phlebotomy
    SAMPLE_PENDING --> COLLECTED: Specimen Logged
    COLLECTED --> ACCEPTED: Lab QC Check Passed
    ACCEPTED --> PROCESSING: Analyzer / Bench Run
    PROCESSING --> VERIFIED: Result Entered & Reviewed
    VERIFIED --> RELEASED: Visible to Doctor & Patient
    BILLING_PENDING --> CANCELLED: Authorised Cancel
    RELEASED --> [*]
    CANCELLED --> [*]
```

> **Critical Poka-Yoke Guards:**  
> - `BILLING_PENDING → SAMPLE_PENDING / COLLECTED / PROCESSING` is **blocked** with HTTP 409 (`StateTransitionError`) unless the linked bill status is `PAID` (or waived by Manager/Admin with documented reason).  
> - `PROCESSING → RELEASED` is **blocked** — every result must first pass `VERIFIED` state with verifier user ID and timestamp.

### 2.3 Bill Status Lifecycle
`DRAFT → PENDING → PARTIALLY_PAID → PAID → REFUNDED` (or `DRAFT/PENDING → CANCELLED` with mandatory reason by authorized role).

---

## 3. Role-Based Access Control (RBAC) — Permission Matrix

Authorisation is enforced **server-side** on every API route and page controller via `@require_roles(...)` / `@require_permission(...)` — never by hiding UI buttons alone.

| Capability / Resource | Patient | Receptionist | Doctor | Nurse | Lab Tech | Cashier | Quality Mgr | Hospital Mgr | Sys Admin |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Own Appointments / Bills / Released Reports | Read | — | — | — | — | — | — | — | Read |
| Patient Search & Registration (UHID) | — | C/R/U | Read | Read | Read (min) | Read (min) | — | Read | R/U |
| Doctor Schedules & Dynamic Slots | Read | C/R/U | Read | Read | — | — | — | Read | C/R/U |
| Appointment Booking & Check-In / Queue | Own Book | C/R/U | R/U (Call) | Read | — | — | — | Read | C/R/U |
| Vitals Recording | — | — | C/R/U | C/R/U | — | — | — | Read | Read |
| Encounter / Diagnosis / Prescription / Follow-Up | Own Read | — | C/R/U (Assigned) | Read | — | — | — | — | Read (No edit) |
| Create Lab Order | — | — | Create | — | — | — | — | — | — |
| Lab Sample / Process / Enter & Verify Result | Own Released | — | Read | Read | R/U (Gated) | — | — | Read | Read |
| Generate Bill / Record Payment / Refund | Own Read | Read | — | — | Read (Status) | C/R/U | — | Read | R/U |
| Live KPI Dashboard & Operational Reports | — | — | — | — | — | — | Read | Read | Read |
| Defect Checksheet / Incidents / PDCA | — | Report | Report | Report | Report | Report | C/R/U | Read | C/R/U |
| Users, Roles, Account Unlock | — | — | — | — | — | — | — | — | C/R/U |
| Audit Trail, Error Logs, Integrity Check | — | — | — | — | — | — | Read | Read | Read/Verify |
| Backups & Database Restore Drill | — | — | — | — | — | — | Read | Read | C/R/Restore |

*Note: System Administrator intentionally cannot author/edit clinical diagnoses or prescriptions (`separation of duties`), and Receptionist/Cashier cannot view or edit restricted clinical notes.*

---

## 4. Layered System Architecture

```mermaid
flowchart TB
    subgraph Client["Presentation Tier (Browser)"]
        UI["Jinja2 Templates + High-Contrast Clinical CSS + Modular Vanilla JS"]
    end
    subgraph Web["Controller / API Tier (Flask Blueprints)"]
        SEC["Security Headers + CSRF Verification + Session Loader"]
        RBAC["Server-Side RBAC Decorators + Error Recovery Handler"]
        BP["auth · patients · appointments · clinical · lab · billing · quality · pages"]
    end
    subgraph Domain["Service / Business Rules Tier"]
        VAL["Poka-Yoke Input Validators"]
        SVC["Patient · Appointment · Consultation · Lab · Billing · Quality Services"]
        Q01["Q01 Reliability Core: Auth/bcrypt · Hash-Chained Audit · Auto-Backup/Restore"]
        ADP["P4 Adapter: ABDM/FHIR R4 Bundle Exporter"]
    end
    subgraph Data["Repository & Persistence Tier"]
        REPO["Parameterized SQL Repositories (Zero Raw SQL in Routes)"]
        CONN["Connection Manager (WAL · foreign_keys=ON · busy_timeout · Atomic TX)"]
        DB[("SQLite3 Database<br/>data/carecore_hms.db")]
        BKP[("Verified Backups<br/>data/backups/*.db + .sha256")]
    end
    UI --> SEC --> RBAC --> BP
    BP --> VAL --> SVC
    SVC --> Q01
    SVC --> ADP
    SVC --> REPO --> CONN --> DB
    Q01 --> BKP
```

### Modular Folder Structure
```text
BBAT104_TQM_AU-24-7632/
├── app/
│   ├── __init__.py          # App factory, security headers, CSRF, error handlers, scheduler
│   ├── config.py            # Environment-driven config & KPI thresholds
│   ├── db/                  # connection.py, schema.sql, migrate.py, seed.py
│   ├── repositories/        # Pure parameterized SQL data access modules
│   ├── services/            # Business rules, Poka-Yoke, state machines, Q01 core
│   ├── adapters/            # abdm_adapter.py (FHIR R4 prototype export)
│   ├── routes/              # Thin Flask blueprints (auth, patient, apt, clinical, lab, bill, quality, pages)
│   ├── templates/           # Jinja2 server-rendered views
│   └── static/              # css/style.css & js/app.js
├── sqc/                     # CSV inputs + generate_sqc_charts.py + generated PNG charts
├── scripts/                 # generate_excel.py, init_db.py, backup_cli.py
├── tests/                   # 7 pytest modules covering all 10 Doc 2 test categories
├── docs/                    # SRS, Architecture, TQM/SQC, Security/Testing, User Manual, Excel Workbook
├── run.py                   # Application entry point
└── requirements.txt
```

---

## 5. Relational Database Design (3NF ERD)

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : assigned
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : included

    DEPARTMENTS ||--o{ DOCTORS : employs
    USERS ||--o| DOCTORS : profile
    DOCTORS ||--o{ DOCTOR_SCHEDULES : defines

    PATIENTS ||--o{ PATIENT_IDENTIFIERS : has
    USERS ||--o| PATIENTS : portal_login
    PATIENTS ||--o{ APPOINTMENTS : books
    DOCTORS ||--o{ APPOINTMENTS : attends
    APPOINTMENTS ||--o{ APPOINTMENT_STATUS_HISTORY : tracks
    APPOINTMENTS ||--o| QUEUE_TOKENS : issues
    APPOINTMENTS ||--o| ENCOUNTERS : initiates

    ENCOUNTERS ||--o{ VITALS : records
    ENCOUNTERS ||--o{ DIAGNOSES : contains
    ENCOUNTERS ||--o{ PRESCRIPTIONS : issues
    PRESCRIPTIONS ||--o{ PRESCRIPTION_ITEMS : lists
    MEDICINES ||--o{ PRESCRIPTION_ITEMS : references
    ENCOUNTERS ||--o{ FOLLOW_UPS : schedules
    ENCOUNTERS ||--o{ LAB_ORDERS : requests

    LAB_ORDERS ||--o{ LAB_ORDER_ITEMS : includes
    LAB_TEST_CATALOG ||--o{ LAB_ORDER_ITEMS : references
    LAB_ORDER_ITEMS ||--o| LAB_RESULTS : produces

    PATIENTS ||--o{ BILLS : billed_to
    BILLS ||--o{ BILL_ITEMS : contains
    SERVICE_CATALOG ||--o{ BILL_ITEMS : prices
    BILLS ||--o{ PAYMENTS : settled_by
    BILLS ||--o{ LAB_ORDERS : gates

    USERS ||--o{ AUDIT_LOGS : triggers
    USERS ||--o{ SYSTEM_ERROR_LOGS : context
    USERS ||--o{ BACKUP_LOGS : executes
    USERS ||--o{ DEFECT_LOGS : reports
    DEFECT_LOGS ||--o{ PDCA_ACTIONS : drives
```

### Key Table Data Dictionary Summary

| Domain | Tables | Critical Constraints & Indexes |
|---|---|---|
| **Identity & RBAC** | `users`, `roles`, `user_roles`, `permissions`, `role_permissions` | `UNIQUE(username)`, `UNIQUE(email)`, `failed_attempts`, `locked_until`, `password_hash` (bcrypt only) |
| **Hospital Master** | `departments`, `doctors`, `doctor_schedules` | `UNIQUE(department.code)`, `UNIQUE(doctor.license_no)`, `CHECK(slot_duration_min BETWEEN 5 AND 120)` |
| **Patients** | `patients`, `patient_identifiers` | `uhid` `UNIQUE NOT NULL` (internal permanent PK alias), `abha_id` optional synthetic attribute, composite index `(full_name, dob)` & `phone` |
| **Appointments & Queue** | `appointments`, `appointment_status_history`, `queue_tokens` | Partial `UNIQUE(doctor_id, appointment_date, slot_time)` where status NOT IN (`CANCELLED`, `NO_SHOW`); `UNIQUE(department_id, queue_date, token_number)` |
| **Clinical Care** | `encounters`, `vitals`, `diagnoses`, `medicines`, `prescriptions`, `prescription_items`, `follow_ups` | `CHECK` bounds on BP/HR/temp/SpO2/weight/height; allergy tags on `patients` & `medicines`; `UNIQUE(appointment_id)` on `encounters` |
| **Diagnostics (Lab)** | `lab_test_catalog`, `lab_orders`, `lab_order_items`, `lab_results` | Linked `bill_id` FK for payment gating; `verified_by`, `verified_at`, `released_at` timestamps for TAT & release gate |
| **Billing** | `service_catalog`, `bills`, `bill_items`, `payments` | `UNIQUE(bill_number)`, `CHECK(amount > 0)`, `CHECK(unit_price >= 0)`, `bill_status` enum |
| **Q01 Reliability & TQM** | `audit_logs`, `system_error_logs`, `backup_logs`, `kpi_thresholds`, `defect_logs`, `pdca_actions`, `incident_reports`, `schema_migrations` | `audit_logs` has `prev_hash` + `entry_hash` + SQLite `BEFORE UPDATE/DELETE` triggers enforcing append-only immutability! |

> **Immutability Guarantee:** SQLite triggers `trg_audit_no_update` and `trg_audit_no_delete` physically prevent modifying or deleting rows in `audit_logs`, protecting audit integrity even against accidental bugs.
