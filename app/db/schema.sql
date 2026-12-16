-- CareCore HMS — Normalized 3NF Relational Schema (SQLite3)
-- Enforces foreign keys, CHECK bounds, UNIQUE locks, partial indexes,
-- and SQLite triggers guaranteeing append-only audit log immutability.

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- 1. Schema Migration Tracking
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TEXT NOT NULL,
    description TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- 2. Identity, Users & Server-Side RBAC (SR-Q01-005)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS roles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS permissions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    module      TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_id       INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission_id INTEGER NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL UNIQUE,
    full_name       TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    failed_attempts INTEGER NOT NULL DEFAULT 0 CHECK (failed_attempts >= 0),
    locked_until    TEXT,
    last_login_at   TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_roles (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role_id     INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    assigned_at TEXT NOT NULL,
    PRIMARY KEY (user_id, role_id)
);

-- ---------------------------------------------------------------------------
-- 3. Hospital Master: Departments, Doctors & Schedules
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS departments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL UNIQUE,
    description TEXT,
    is_active   INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS doctors (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
    department_id    INTEGER NOT NULL REFERENCES departments(id),
    license_no       TEXT NOT NULL UNIQUE,
    full_name        TEXT NOT NULL,
    specialization   TEXT NOT NULL,
    consultation_fee REAL NOT NULL DEFAULT 500.0 CHECK (consultation_fee >= 0),
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS doctor_schedules (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id         INTEGER NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
    day_of_week       INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6), -- 0=Mon .. 6=Sun
    start_time        TEXT NOT NULL, -- HH:MM
    end_time          TEXT NOT NULL, -- HH:MM
    slot_duration_min INTEGER NOT NULL DEFAULT 15 CHECK (slot_duration_min BETWEEN 5 AND 120),
    is_active         INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    CHECK (end_time > start_time),
    UNIQUE (doctor_id, day_of_week, start_time)
);

-- ---------------------------------------------------------------------------
-- 4. Patients & Permanent UHID Identity (SR-PAT-001, SR-PAT-002)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS patients (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    uhid                 TEXT NOT NULL UNIQUE,
    portal_user_id       INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
    full_name            TEXT NOT NULL,
    dob                  TEXT NOT NULL, -- YYYY-MM-DD
    gender               TEXT NOT NULL CHECK (gender IN ('Male', 'Female', 'Other')),
    phone                TEXT NOT NULL,
    email                TEXT,
    address              TEXT,
    blood_group          TEXT CHECK (blood_group IS NULL OR blood_group IN ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    emergency_contact    TEXT,
    known_allergies      TEXT NOT NULL DEFAULT '',
    abha_id              TEXT UNIQUE, -- Optional synthetic 14-digit ABHA (NOT primary key)
    consent_given        INTEGER NOT NULL DEFAULT 1 CHECK (consent_given IN (0, 1)),
    consent_recorded_at  TEXT NOT NULL,
    registration_started TEXT,
    duplicate_override_reason TEXT,
    created_by           INTEGER REFERENCES users(id),
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_patients_phone ON patients(phone);
CREATE INDEX IF NOT EXISTS idx_patients_name_dob ON patients(full_name, dob);

CREATE TABLE IF NOT EXISTS patient_identifiers (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id       INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    id_type          TEXT NOT NULL CHECK (id_type IN ('UHID', 'ABHA_SYNTHETIC', 'ALT_PHONE', 'MRN_LEGACY')),
    id_value         TEXT NOT NULL,
    is_verified      INTEGER NOT NULL DEFAULT 0 CHECK (is_verified IN (0, 1)),
    created_at       TEXT NOT NULL,
    UNIQUE (id_type, id_value)
);

-- ---------------------------------------------------------------------------
-- 5. Appointments, State History & Queue Tokens (SR-APT-001..003, SR-OPD-001)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS appointments (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id       INTEGER NOT NULL REFERENCES patients(id),
    doctor_id        INTEGER NOT NULL REFERENCES doctors(id),
    department_id    INTEGER NOT NULL REFERENCES departments(id),
    appointment_date TEXT NOT NULL, -- YYYY-MM-DD
    slot_time        TEXT NOT NULL, -- HH:MM
    visit_type       TEXT NOT NULL DEFAULT 'OPD' CHECK (visit_type IN ('OPD', 'FOLLOW_UP', 'WALK_IN')),
    chief_complaint  TEXT,
    status           TEXT NOT NULL CHECK (status IN (
                         'REQUESTED', 'HELD', 'CONFIRMED', 'CHECKED_IN',
                         'WAITING', 'IN_CONSULTATION', 'COMPLETED',
                         'CANCELLED', 'NO_SHOW'
                     )),
    checked_in_at    TEXT,
    consult_start_at TEXT,
    consult_end_at   TEXT,
    cancel_reason    TEXT,
    created_by       INTEGER REFERENCES users(id),
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);

-- Prevent double-booking of active slots (allows re-booking cancelled/no-show slots)
CREATE UNIQUE INDEX IF NOT EXISTS ux_active_doctor_slot
    ON appointments(doctor_id, appointment_date, slot_time)
    WHERE status NOT IN ('CANCELLED', 'NO_SHOW');

CREATE INDEX IF NOT EXISTS idx_appointments_date_status ON appointments(appointment_date, status);
CREATE INDEX IF NOT EXISTS idx_appointments_doctor_date ON appointments(doctor_id, appointment_date);
CREATE INDEX IF NOT EXISTS idx_appointments_patient ON appointments(patient_id);

CREATE TABLE IF NOT EXISTS appointment_status_history (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER NOT NULL REFERENCES appointments(id) ON DELETE CASCADE,
    from_status    TEXT,
    to_status      TEXT NOT NULL,
    reason         TEXT,
    changed_by     INTEGER REFERENCES users(id),
    changed_at     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_apt_hist_apt ON appointment_status_history(appointment_id);

CREATE TABLE IF NOT EXISTS queue_tokens (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(id) ON DELETE CASCADE,
    department_id  INTEGER NOT NULL REFERENCES departments(id),
    doctor_id      INTEGER NOT NULL REFERENCES doctors(id),
    queue_date     TEXT NOT NULL,
    token_number   INTEGER NOT NULL CHECK (token_number > 0),
    token_label    TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('WAITING', 'CALLED', 'IN_CONSULTATION', 'COMPLETED', 'SKIPPED', 'CANCELLED')),
    issued_at      TEXT NOT NULL,
    called_at      TEXT,
    completed_at   TEXT,
    UNIQUE (department_id, queue_date, token_number)
);

-- ---------------------------------------------------------------------------
-- 6. Encounters, Vitals, Diagnoses, Prescriptions & Follow-Ups
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS encounters (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id    INTEGER UNIQUE REFERENCES appointments(id),
    patient_id        INTEGER NOT NULL REFERENCES patients(id),
    doctor_id         INTEGER NOT NULL REFERENCES doctors(id),
    department_id     INTEGER NOT NULL REFERENCES departments(id),
    status            TEXT NOT NULL CHECK (status IN ('IN_PROGRESS', 'COMPLETED')),
    chief_complaint   TEXT NOT NULL,
    subjective_notes  TEXT DEFAULT '',
    objective_notes   TEXT DEFAULT '',
    assessment_notes  TEXT DEFAULT '',
    plan_notes        TEXT DEFAULT '',
    started_at        TEXT NOT NULL,
    completed_at      TEXT,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_encounters_patient ON encounters(patient_id);

CREATE TABLE IF NOT EXISTS vitals (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id       INTEGER NOT NULL REFERENCES encounters(id) ON DELETE CASCADE,
    systolic_bp        INTEGER CHECK (systolic_bp IS NULL OR (systolic_bp BETWEEN 50 AND 260)),
    diastolic_bp       INTEGER CHECK (diastolic_bp IS NULL OR (diastolic_bp BETWEEN 30 AND 180)),
    heart_rate         INTEGER CHECK (heart_rate IS NULL OR (heart_rate BETWEEN 25 AND 240)),
    temperature_c      REAL CHECK (temperature_c IS NULL OR (temperature_c BETWEEN 30.0 AND 45.0)),
    spo2_pct           INTEGER CHECK (spo2_pct IS NULL OR (spo2_pct BETWEEN 50 AND 100)),
    respiratory_rate   INTEGER CHECK (respiratory_rate IS NULL OR (respiratory_rate BETWEEN 5 AND 60)),
    weight_kg          REAL CHECK (weight_kg IS NULL OR (weight_kg > 0 AND weight_kg <= 350)),
    height_cm          REAL CHECK (height_cm IS NULL OR (height_cm > 20 AND height_cm <= 260)),
    has_critical_alert INTEGER NOT NULL DEFAULT 0 CHECK (has_critical_alert IN (0, 1)),
    alert_summary      TEXT DEFAULT '',
    recorded_by        INTEGER REFERENCES users(id),
    recorded_at        TEXT NOT NULL,
    CHECK (systolic_bp IS NULL OR diastolic_bp IS NULL OR systolic_bp > diastolic_bp)
);

CREATE TABLE IF NOT EXISTS diagnoses (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id   INTEGER NOT NULL REFERENCES encounters(id) ON DELETE CASCADE,
    icd_code       TEXT NOT NULL,
    diagnosis_name TEXT NOT NULL,
    diagnosis_type TEXT NOT NULL DEFAULT 'PRIMARY' CHECK (diagnosis_type IN ('PRIMARY', 'SECONDARY', 'PROVISIONAL')),
    notes          TEXT DEFAULT '',
    recorded_by    INTEGER REFERENCES users(id),
    recorded_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medicines (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    code          TEXT NOT NULL UNIQUE,
    generic_name  TEXT NOT NULL,
    brand_name    TEXT NOT NULL,
    strength      TEXT NOT NULL,
    form          TEXT NOT NULL,
    allergy_group TEXT NOT NULL DEFAULT '',
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS prescriptions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id INTEGER NOT NULL REFERENCES encounters(id) ON DELETE CASCADE,
    patient_id   INTEGER NOT NULL REFERENCES patients(id),
    doctor_id    INTEGER NOT NULL REFERENCES doctors(id),
    notes        TEXT DEFAULT '',
    issued_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prescription_items (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    prescription_id      INTEGER NOT NULL REFERENCES prescriptions(id) ON DELETE CASCADE,
    medicine_id          INTEGER NOT NULL REFERENCES medicines(id),
    dose                 TEXT NOT NULL,
    frequency            TEXT NOT NULL,
    duration_days        INTEGER NOT NULL CHECK (duration_days BETWEEN 1 AND 365),
    instructions         TEXT DEFAULT '',
    allergy_override     INTEGER NOT NULL DEFAULT 0 CHECK (allergy_override IN (0, 1)),
    override_reason      TEXT DEFAULT '',
    UNIQUE (prescription_id, medicine_id)
);

CREATE TABLE IF NOT EXISTS follow_ups (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id   INTEGER NOT NULL REFERENCES encounters(id) ON DELETE CASCADE,
    patient_id     INTEGER NOT NULL REFERENCES patients(id),
    doctor_id      INTEGER NOT NULL REFERENCES doctors(id),
    follow_up_date TEXT NOT NULL, -- YYYY-MM-DD
    instructions   TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'SCHEDULED' CHECK (status IN ('SCHEDULED', 'COMPLETED', 'MISSED', 'CANCELLED')),
    created_at     TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- 7. Billing & Payments (SR-BIL-001, SR-BIL-002)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS service_catalog (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL CHECK (category IN ('CONSULTATION', 'PROCEDURE', 'LAB', 'NURSING', 'OTHER')),
    unit_price  REAL NOT NULL CHECK (unit_price >= 0),
    is_active   INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS bills (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_number     TEXT NOT NULL UNIQUE,
    patient_id      INTEGER NOT NULL REFERENCES patients(id),
    encounter_id    INTEGER REFERENCES encounters(id),
    subtotal        REAL NOT NULL DEFAULT 0 CHECK (subtotal >= 0),
    discount_amount REAL NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    tax_amount      REAL NOT NULL DEFAULT 0 CHECK (tax_amount >= 0),
    total_amount    REAL NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
    paid_amount     REAL NOT NULL DEFAULT 0 CHECK (paid_amount >= 0),
    status          TEXT NOT NULL CHECK (status IN ('DRAFT', 'PENDING', 'PARTIALLY_PAID', 'PAID', 'WAIVED', 'CANCELLED', 'REFUNDED')),
    reason          TEXT DEFAULT '',
    initiated_at    TEXT NOT NULL,
    settled_at      TEXT,
    created_by      INTEGER REFERENCES users(id),
    updated_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bills_patient ON bills(patient_id);
CREATE INDEX IF NOT EXISTS idx_bills_status ON bills(status);

CREATE TABLE IF NOT EXISTS bill_items (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id            INTEGER NOT NULL REFERENCES bills(id) ON DELETE CASCADE,
    service_catalog_id INTEGER REFERENCES service_catalog(id),
    item_code          TEXT NOT NULL,
    description        TEXT NOT NULL,
    quantity           INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    unit_price         REAL NOT NULL CHECK (unit_price >= 0),
    line_total         REAL NOT NULL CHECK (line_total >= 0)
);

CREATE TABLE IF NOT EXISTS payments (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id           INTEGER NOT NULL REFERENCES bills(id),
    amount            REAL NOT NULL CHECK (amount > 0),
    payment_mode      TEXT NOT NULL CHECK (payment_mode IN ('CASH', 'UPI', 'CARD')),
    reference_no      TEXT DEFAULT '',
    payment_type      TEXT NOT NULL DEFAULT 'PAYMENT' CHECK (payment_type IN ('PAYMENT', 'REFUND')),
    notes             TEXT DEFAULT '',
    received_by       INTEGER REFERENCES users(id),
    paid_at           TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- 8. Laboratory Orders & Verified Results (SR-LAB-001, SR-LAB-002)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS lab_test_catalog (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    code             TEXT NOT NULL UNIQUE,
    name             TEXT NOT NULL,
    category         TEXT NOT NULL,
    sample_type      TEXT NOT NULL,
    unit             TEXT NOT NULL DEFAULT '',
    ref_min          REAL,
    ref_max          REAL,
    price            REAL NOT NULL CHECK (price >= 0),
    target_tat_min   INTEGER NOT NULL DEFAULT 60 CHECK (target_tat_min > 0),
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS lab_orders (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number       TEXT NOT NULL UNIQUE,
    encounter_id       INTEGER NOT NULL REFERENCES encounters(id),
    patient_id         INTEGER NOT NULL REFERENCES patients(id),
    doctor_id          INTEGER NOT NULL REFERENCES doctors(id),
    bill_id            INTEGER REFERENCES bills(id),
    priority           TEXT NOT NULL DEFAULT 'ROUTINE' CHECK (priority IN ('ROUTINE', 'URGENT')),
    clinical_notes     TEXT DEFAULT '',
    status             TEXT NOT NULL CHECK (status IN (
                           'ORDERED', 'BILLING_PENDING', 'PAID', 'SAMPLE_PENDING',
                           'COLLECTED', 'ACCEPTED', 'PROCESSING', 'VERIFIED',
                           'RELEASED', 'CANCELLED'
                       )),
    waiver_reason      TEXT DEFAULT '',
    waived_by          INTEGER REFERENCES users(id),
    ordered_at         TEXT NOT NULL,
    authorized_at      TEXT,
    collected_at       TEXT,
    accepted_at        TEXT,
    processing_at      TEXT,
    verified_at        TEXT,
    verified_by        INTEGER REFERENCES users(id),
    released_at        TEXT,
    updated_at         TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_lab_orders_status ON lab_orders(status);
CREATE INDEX IF NOT EXISTS idx_lab_orders_patient ON lab_orders(patient_id);

CREATE TABLE IF NOT EXISTS lab_order_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    lab_order_id    INTEGER NOT NULL REFERENCES lab_orders(id) ON DELETE CASCADE,
    lab_test_id     INTEGER NOT NULL REFERENCES lab_test_catalog(id),
    test_code       TEXT NOT NULL,
    test_name       TEXT NOT NULL,
    price           REAL NOT NULL CHECK (price >= 0),
    UNIQUE (lab_order_id, lab_test_id)
);

CREATE TABLE IF NOT EXISTS lab_results (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    lab_order_item_id  INTEGER NOT NULL UNIQUE REFERENCES lab_order_items(id) ON DELETE CASCADE,
    lab_order_id       INTEGER NOT NULL REFERENCES lab_orders(id) ON DELETE CASCADE,
    result_value       TEXT NOT NULL,
    numeric_value      REAL,
    unit               TEXT DEFAULT '',
    ref_range          TEXT DEFAULT '',
    flag               TEXT NOT NULL DEFAULT 'NORMAL' CHECK (flag IN ('NORMAL', 'LOW', 'HIGH', 'CRITICAL', 'ABNORMAL')),
    remarks            TEXT DEFAULT '',
    entered_by         INTEGER REFERENCES users(id),
    entered_at         TEXT NOT NULL,
    verified_by        INTEGER REFERENCES users(id),
    verified_at        TEXT,
    amendment_count    INTEGER NOT NULL DEFAULT 0 CHECK (amendment_count >= 0),
    last_amend_reason  TEXT DEFAULT ''
);

-- ---------------------------------------------------------------------------
-- 9. Q01 Reliability Core: Immutable Audit Log, Error Logs & Backups
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_time  TEXT NOT NULL,
    user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    username    TEXT NOT NULL,
    user_role   TEXT NOT NULL,
    action      TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id   TEXT,
    outcome     TEXT NOT NULL CHECK (outcome IN ('SUCCESS', 'DENIED', 'FAILED')),
    ip_address  TEXT DEFAULT '',
    details     TEXT DEFAULT '',
    prev_hash   TEXT NOT NULL,
    entry_hash  TEXT NOT NULL UNIQUE
);

CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(event_time);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs(action);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_logs(entity_type, entity_id);

-- Enforce physical append-only immutability on audit_logs
CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
BEFORE UPDATE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'AuditLog is immutable and cannot be updated');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
BEFORE DELETE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'AuditLog is immutable and cannot be deleted');
END;

CREATE TABLE IF NOT EXISTS system_error_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    correlation_id  TEXT NOT NULL UNIQUE,
    occurred_at     TEXT NOT NULL,
    severity        TEXT NOT NULL CHECK (severity IN ('WARNING', 'ERROR', 'CRITICAL')),
    module          TEXT NOT NULL,
    error_type      TEXT NOT NULL,
    message         TEXT NOT NULL,
    stack_summary   TEXT DEFAULT '',
    request_path    TEXT DEFAULT '',
    user_id         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    resolved        INTEGER NOT NULL DEFAULT 0 CHECK (resolved IN (0, 1)),
    resolved_at     TEXT,
    resolved_by     INTEGER REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS backup_logs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    backup_filename  TEXT NOT NULL UNIQUE,
    backup_path      TEXT NOT NULL,
    backup_type      TEXT NOT NULL CHECK (backup_type IN ('AUTO', 'MANUAL', 'PRE_RESTORE', 'RESTORE')),
    size_bytes       INTEGER NOT NULL CHECK (size_bytes >= 0),
    sha256_checksum  TEXT NOT NULL,
    integrity_status TEXT NOT NULL CHECK (integrity_status IN ('VERIFIED', 'FAILED', 'RESTORED')),
    notes            TEXT DEFAULT '',
    created_by       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at       TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- 10. Quality, SQC Checksheet, Incidents & PDCA (SR-QI-001, SR-QI-002)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS kpi_thresholds (
    kpi_code        TEXT PRIMARY KEY,
    kpi_name        TEXT NOT NULL,
    unit            TEXT NOT NULL,
    threshold_value REAL NOT NULL,
    direction       TEXT NOT NULL CHECK (direction IN ('MAX', 'MIN')), -- MAX = lower is better
    updated_by      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS defect_logs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    defect_code      TEXT NOT NULL UNIQUE,
    logged_date      TEXT NOT NULL,
    category         TEXT NOT NULL,
    sub_cause        TEXT NOT NULL,
    module           TEXT NOT NULL,
    severity         TEXT NOT NULL CHECK (severity IN ('Low', 'Medium', 'High', 'Critical')),
    fishbone_branch  TEXT NOT NULL CHECK (fishbone_branch IN ('People', 'Process', 'Software Code', 'Infrastructure')),
    occurrence_count INTEGER NOT NULL DEFAULT 1 CHECK (occurrence_count >= 1),
    status           TEXT NOT NULL CHECK (status IN ('Open', 'In Progress', 'Monitoring', 'Resolved')),
    pdca_cycle       TEXT DEFAULT '',
    resolution_note  TEXT DEFAULT '',
    reported_by      INTEGER REFERENCES users(id),
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pdca_actions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_id            TEXT NOT NULL UNIQUE,
    phase_focus         TEXT NOT NULL,
    plan_text           TEXT NOT NULL,
    do_action           TEXT NOT NULL,
    check_metric_before TEXT NOT NULL,
    check_metric_after  TEXT DEFAULT '',
    act_decision        TEXT DEFAULT '',
    owner               TEXT NOT NULL,
    due_date            TEXT NOT NULL,
    status              TEXT NOT NULL CHECK (status IN ('Planned', 'Active', 'Monitoring', 'Completed')),
    created_by          INTEGER REFERENCES users(id),
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incident_reports (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_code   TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL,
    category        TEXT NOT NULL,
    severity        TEXT NOT NULL CHECK (severity IN ('Low', 'Medium', 'High', 'Critical')),
    description     TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('Open', 'Investigating', 'Resolved', 'Closed')),
    corrective_note TEXT DEFAULT '',
    reported_by     INTEGER REFERENCES users(id),
    reported_at     TEXT NOT NULL,
    closed_at       TEXT
);
