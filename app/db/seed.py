"""Idempotent synthetic seed data for CareCore HMS academic demonstration.

All patient names, contact numbers, ABHA identifiers, diagnoses, and bills
are strictly synthetic. Zero real PHI/PII or Aadhaar numbers are used.
"""

from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.db.connection import transaction
from app.services.audit_service import append_audit_event
from app.services.auth_service import hash_password

SQC_DIR = Path(__file__).resolve().parent.parent.parent / "sqc"

ROLES = [
    ("ADMIN", "System Administrator", "Users, configuration, audit trail, backups and restore drills"),
    ("RECEPTIONIST", "Receptionist", "Patient search/registration, appointments, check-in, queue"),
    ("DOCTOR", "Doctor", "Assigned consultations, vitals, diagnoses, Rx, lab orders, follow-ups"),
    ("NURSE", "Nurse", "Triage queue, vitals recording, allergy visibility"),
    ("LAB_TECH", "Lab Technician", "Authorized paid lab orders, specimen workflow, result verification"),
    ("CASHIER", "Cashier / Billing", "Tariff-based billing, payments, receipts, reconciliation"),
    ("QUALITY_MANAGER", "Quality Manager", "KPIs, defect checksheets, incidents, PDCA actions"),
    ("HOSPITAL_MANAGER", "Hospital Manager", "Operational dashboards, TAT compliance, governance"),
    ("PATIENT", "Patient", "View own appointments, bills, and released laboratory reports"),
]

PERMISSIONS = [
    ("PATIENT_WRITE", "PATIENTS", "Register and update patient demographics"),
    ("PATIENT_READ", "PATIENTS", "Search and read patient demographics"),
    ("PATIENT_OWN", "PATIENTS", "Access own patient portal records"),
    ("APT_WRITE", "APPOINTMENTS", "Book, update, check-in, cancel appointments"),
    ("APT_READ", "APPOINTMENTS", "View schedules and appointments"),
    ("VITALS_WRITE", "CLINICAL", "Record triage vitals"),
    ("CLINICAL_WRITE", "CLINICAL", "Author encounter notes, diagnoses, Rx, lab orders"),
    ("CLINICAL_READ", "CLINICAL", "View clinical encounters and history"),
    ("LAB_WRITE", "LAB", "Collect samples, enter results, verify, release"),
    ("LAB_READ", "LAB", "View lab orders and released results"),
    ("BILLING_WRITE", "BILLING", "Generate bills, record payments, authorized refunds"),
    ("BILLING_READ", "BILLING", "View bills and payment status"),
    ("QUALITY_WRITE", "QUALITY", "Manage defects, incidents, PDCA actions"),
    ("QUALITY_READ", "QUALITY", "View KPI dashboards and SQC charts"),
    ("ADMIN_USERS", "ADMIN", "Manage users, roles, account unlocks"),
    ("ADMIN_RELIABILITY", "ADMIN", "Verify audit chain, run backups and restores"),
]

ROLE_PERM_MAP = {
    "ADMIN": ["PATIENT_READ", "PATIENT_WRITE", "APT_READ", "APT_WRITE", "CLINICAL_READ", "LAB_READ", "BILLING_READ", "QUALITY_READ", "QUALITY_WRITE", "ADMIN_USERS", "ADMIN_RELIABILITY"],
    "RECEPTIONIST": ["PATIENT_READ", "PATIENT_WRITE", "APT_READ", "APT_WRITE", "BILLING_READ"],
    "DOCTOR": ["PATIENT_READ", "APT_READ", "VITALS_WRITE", "CLINICAL_READ", "CLINICAL_WRITE", "LAB_READ"],
    "NURSE": ["PATIENT_READ", "APT_READ", "VITALS_WRITE", "CLINICAL_READ", "LAB_READ"],
    "LAB_TECH": ["PATIENT_READ", "LAB_READ", "LAB_WRITE", "BILLING_READ"],
    "CASHIER": ["PATIENT_READ", "BILLING_READ", "BILLING_WRITE"],
    "QUALITY_MANAGER": ["QUALITY_READ", "QUALITY_WRITE", "ADMIN_RELIABILITY"],
    "HOSPITAL_MANAGER": ["PATIENT_READ", "APT_READ", "BILLING_READ", "LAB_READ", "QUALITY_READ", "ADMIN_RELIABILITY"],
    "PATIENT": ["PATIENT_OWN"],
}

# Synthetic academic demo accounts (bcrypt hashed at seed time)
DEMO_USERS = [
    ("admin", "Amit Suyal (Admin)", "admin@carecore.local", "Admin@123", "ADMIN"),
    ("reception", "Priya Sharma", "reception@carecore.local", "Recep@123", "RECEPTIONIST"),
    ("dr.mehta", "Dr. Rajesh Mehta", "rajesh.mehta@carecore.local", "Doctor@123", "DOCTOR"),
    ("dr.verma", "Dr. Ananya Verma", "ananya.verma@carecore.local", "Doctor@123", "DOCTOR"),
    ("dr.nair", "Dr. Vikram Nair", "vikram.nair@carecore.local", "Doctor@123", "DOCTOR"),
    ("dr.joshi", "Dr. Kavita Joshi", "kavita.joshi@carecore.local", "Doctor@123", "DOCTOR"),
    ("nurse", "Sunita Rawat", "nurse@carecore.local", "Nurse@123", "NURSE"),
    ("labtech", "Deepak Bisht", "lab@carecore.local", "LabTech@123", "LAB_TECH"),
    ("cashier", "Rohan Negi", "cashier@carecore.local", "Cashier@123", "CASHIER"),
    ("quality", "Dr. Neha Pant", "quality@carecore.local", "Quality@123", "QUALITY_MANAGER"),
    ("manager", "Suresh Kulkarni", "manager@carecore.local", "Manager@123", "HOSPITAL_MANAGER"),
    ("patient.aarav", "Aarav Deshmukh", "aarav.patient@carecore.local", "Patient@123", "PATIENT"),
]

DEPARTMENTS = [
    ("GEN", "General Medicine", "Primary adult outpatient consultations and chronic care"),
    ("CAR", "Cardiology", "Cardiac evaluation, hypertension, and ECG review"),
    ("PED", "Pediatrics", "Infant, child, and adolescent outpatient care"),
    ("ORT", "Orthopedics", "Bone, joint, sports injury, and mobility clinics"),
    ("DER", "Dermatology", "Skin, hair, allergy, and dermatological diagnostics"),
]

DOCTORS = [
    ("dr.mehta", "GEN", "MCI-UK-41021", "Dr. Rajesh Mehta", "Internal Medicine", 500.0),
    ("dr.verma", "CAR", "MCI-UK-42087", "Dr. Ananya Verma", "Interventional Cardiology", 800.0),
    ("dr.nair", "PED", "MCI-UK-43115", "Dr. Vikram Nair", "Pediatrics & Child Health", 600.0),
    ("dr.joshi", "ORT", "MCI-UK-44209", "Dr. Kavita Joshi", "Orthopedic Surgery", 700.0),
]

MEDICINES = [
    ("MED-001", "Paracetamol", "Dolo 650", "650 mg", "Tablet", ""),
    ("MED-002", "Amoxicillin", "Mox 500", "500 mg", "Capsule", "Penicillin"),
    ("MED-003", "Azithromycin", "Azee 500", "500 mg", "Tablet", "Macrolide"),
    ("MED-004", "Ibuprofen", "Brufen 400", "400 mg", "Tablet", "NSAID"),
    ("MED-005", "Aspirin", "Ecosprin 75", "75 mg", "Tablet", "NSAID"),
    ("MED-006", "Amlodipine", "Amlong 5", "5 mg", "Tablet", ""),
    ("MED-007", "Metformin", "Glycomet 500", "500 mg", "Tablet", ""),
    ("MED-008", "Cetirizine", "Zyrtec 10", "10 mg", "Tablet", ""),
    ("MED-009", "Pantoprazole", "Pan 40", "40 mg", "Tablet", ""),
    ("MED-010", "Atorvastatin", "Atorva 10", "10 mg", "Tablet", "Statin"),
]

SERVICES = [
    ("SRV-CON-GEN", "OPD Consultation — General Medicine", "CONSULTATION", 500.0),
    ("SRV-CON-CAR", "OPD Consultation — Cardiology", "CONSULTATION", 800.0),
    ("SRV-CON-PED", "OPD Consultation — Pediatrics", "CONSULTATION", 600.0),
    ("SRV-CON-ORT", "OPD Consultation — Orthopedics", "CONSULTATION", 700.0),
    ("SRV-CON-DER", "OPD Consultation — Dermatology", "CONSULTATION", 550.0),
    ("SRV-PRO-ECG", "12-Lead Resting ECG", "PROCEDURE", 350.0),
    ("SRV-PRO-DRESS", "Minor Wound Dressing", "PROCEDURE", 250.0),
    ("SRV-PRO-NEB", "Nebulization Therapy", "PROCEDURE", 200.0),
    ("SRV-NUR-INJ", "IM/IV Injection Administration", "NURSING", 150.0),
]

LAB_TESTS = [
    ("LAB-CBC", "Complete Blood Count (CBC)", "Hematology", "Whole Blood (EDTA)", "10^3/uL", 4.0, 11.0, 350.0, 45),
    ("LAB-FBS", "Fasting Blood Sugar", "Biochemistry", "Fluoride Plasma", "mg/dL", 70.0, 100.0, 180.0, 40),
    ("LAB-HBA1C", "HbA1c (Glycated Hemoglobin)", "Biochemistry", "Whole Blood (EDTA)", "%", 4.0, 5.6, 550.0, 90),
    ("LAB-LIPID", "Lipid Profile (Total Cholesterol)", "Biochemistry", "Serum", "mg/dL", 125.0, 200.0, 650.0, 60),
    ("LAB-LFT", "Liver Function Test (SGPT/ALT)", "Biochemistry", "Serum", "U/L", 7.0, 56.0, 600.0, 60),
    ("LAB-KFT", "Kidney Function Test (Creatinine)", "Biochemistry", "Serum", "mg/dL", 0.6, 1.3, 550.0, 60),
    ("LAB-TSH", "Thyroid Stimulating Hormone (TSH)", "Endocrinology", "Serum", "mIU/L", 0.4, 4.0, 420.0, 90),
    ("LAB-URINE", "Urine Routine & Microscopy", "Clinical Pathology", "Urine", "WBC/HPF", 0.0, 5.0, 200.0, 35),
]

SYNTHETIC_PATIENTS = [
    ("Aarav Deshmukh", "1992-05-14", "Male", "9811001001", "aarav.d@example.test", "B+", "Penicillin", "91-2345-6789-0101", "patient.aarav"),
    ("Meera Iyer", "1986-11-22", "Female", "9811001002", "meera.i@example.test", "O+", "", "91-2345-6789-0102", None),
    ("Rohan Kulkarni", "1978-03-09", "Male", "9811001003", "rohan.k@example.test", "A+", "NSAID", "91-2345-6789-0103", None),
    ("Sneha Kapoor", "1998-08-30", "Female", "9811001004", "sneha.k@example.test", "AB+", "", "", None),
    ("Vikramaditya Joshi", "1965-01-19", "Male", "9811001005", "vikram.j@example.test", "O-", "Statin", "91-2345-6789-0105", None),
    ("Anjali Bhatt", "1995-07-11", "Female", "9811001006", "anjali.b@example.test", "B-", "", "", None),
    ("Karan Malhotra", "1989-12-03", "Male", "9811001007", "karan.m@example.test", "A-", "Macrolide", "91-2345-6789-0107", None),
    ("Diya Nair", "2018-04-25", "Female", "9811001008", "parent.diya@example.test", "O+", "", "", None),
    ("Harshvardhan Rawat", "1971-09-16", "Male", "9811001009", "harsh.r@example.test", "B+", "", "91-2345-6789-0109", None),
    ("Pooja Bisht", "1990-02-28", "Female", "9811001010", "pooja.b@example.test", "A+", "", "", None),
    ("Nikhil Tiwari", "1983-06-07", "Male", "9811001011", "nikhil.t@example.test", "AB-", "Penicillin", "91-2345-6789-0111", None),
    ("Ishita Verma", "2001-10-14", "Female", "9811001012", "ishita.v@example.test", "O+", "", "", None),
]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_database(db_path: str | Path) -> bool:
    """Populate database with synthetic demo data if empty. Returns True if seeded."""
    rng = random.Random(202612)
    today = date.today()
    now_dt = datetime.now(timezone.utc)
    now_iso = _iso(now_dt)

    with transaction(db_path) as conn:
        existing_users = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
        if existing_users > 0:
            return False

        # 1. Roles & Permissions
        role_ids: dict[str, int] = {}
        for code, name, desc in ROLES:
            cur = conn.execute(
                "INSERT INTO roles (code, name, description) VALUES (?, ?, ?)",
                (code, name, desc),
            )
            role_ids[code] = cur.lastrowid

        perm_ids: dict[str, int] = {}
        for code, module, desc in PERMISSIONS:
            cur = conn.execute(
                "INSERT INTO permissions (code, module, description) VALUES (?, ?, ?)",
                (code, module, desc),
            )
            perm_ids[code] = cur.lastrowid

        for role_code, perms in ROLE_PERM_MAP.items():
            for perm_code in perms:
                conn.execute(
                    "INSERT INTO role_permissions (role_id, permission_id) VALUES (?, ?)",
                    (role_ids[role_code], perm_ids[perm_code]),
                )

        # 2. Users
        user_ids: dict[str, int] = {}
        for username, full_name, email, pwd, role_code in DEMO_USERS:
            cur = conn.execute(
                """
                INSERT INTO users (username, full_name, email, password_hash, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
                """,
                (username, full_name, email, hash_password(pwd), now_iso, now_iso),
            )
            uid = cur.lastrowid
            user_ids[username] = uid
            conn.execute(
                "INSERT INTO user_roles (user_id, role_id, assigned_at) VALUES (?, ?, ?)",
                (uid, role_ids[role_code], now_iso),
            )

        # 3. Departments & Doctors & Schedules (Mon-Sat 09:00-13:00, 14:00-17:00)
        dept_ids: dict[str, int] = {}
        for code, name, desc in DEPARTMENTS:
            cur = conn.execute(
                "INSERT INTO departments (code, name, description) VALUES (?, ?, ?)",
                (code, name, desc),
            )
            dept_ids[code] = cur.lastrowid

        doctor_ids: list[tuple[int, int, str, float]] = []  # (doc_id, dept_id, dept_code, fee)
        for uname, dcode, lic, fname, spec, fee in DOCTORS:
            cur = conn.execute(
                """
                INSERT INTO doctors (user_id, department_id, license_no, full_name, specialization, consultation_fee)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_ids[uname], dept_ids[dcode], lic, fname, spec, fee),
            )
            doc_id = cur.lastrowid
            doctor_ids.append((doc_id, dept_ids[dcode], dcode, fee))
            for dow in range(0, 7):  # Mon-Sun for smooth demo booking any day of week
                conn.execute(
                    """
                    INSERT INTO doctor_schedules (doctor_id, day_of_week, start_time, end_time, slot_duration_min)
                    VALUES (?, ?, '09:00', '13:00', 20)
                    """,
                    (doc_id, dow),
                )
                conn.execute(
                    """
                    INSERT INTO doctor_schedules (doctor_id, day_of_week, start_time, end_time, slot_duration_min)
                    VALUES (?, ?, '14:00', '17:00', 20)
                    """,
                    (doc_id, dow),
                )

        # 4. Medicines, Service Catalog & Lab Tests
        med_ids: list[int] = []
        for code, gen, brand, strength, form, allergy in MEDICINES:
            cur = conn.execute(
                """
                INSERT INTO medicines (code, generic_name, brand_name, strength, form, allergy_group)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (code, gen, brand, strength, form, allergy),
            )
            med_ids.append(cur.lastrowid)

        svc_map: dict[str, tuple[int, str, float]] = {}
        for code, name, cat, price in SERVICES:
            cur = conn.execute(
                "INSERT INTO service_catalog (code, name, category, unit_price) VALUES (?, ?, ?, ?)",
                (code, name, cat, price),
            )
            svc_map[code] = (cur.lastrowid, name, price)

        lab_tests_db: list[dict] = []
        for code, name, cat, sample, unit, rmin, rmax, price, tat in LAB_TESTS:
            cur = conn.execute(
                """
                INSERT INTO lab_test_catalog
                (code, name, category, sample_type, unit, ref_min, ref_max, price, target_tat_min)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (code, name, cat, sample, unit, rmin, rmax, price, tat),
            )
            lab_tests_db.append({
                "id": cur.lastrowid, "code": code, "name": name,
                "unit": unit, "ref_min": rmin, "ref_max": rmax, "price": price,
            })

        # 5. Synthetic Patients (with UHID & optional ABHA)
        patient_ids: list[int] = []
        year = today.year
        for idx, (fname, dob, gender, phone, email, bg, allergies, abha, portal_u) in enumerate(SYNTHETIC_PATIENTS, start=1):
            uhid = f"UHID-{year}-{idx:05d}"
            reg_start = now_dt - timedelta(days=20 - min(idx, 12), minutes=rng.randint(2, 4))
            reg_end = reg_start + timedelta(minutes=rng.randint(2, 5))
            cur = conn.execute(
                """
                INSERT INTO patients (
                    uhid, portal_user_id, full_name, dob, gender, phone, email, address,
                    blood_group, emergency_contact, known_allergies, abha_id,
                    consent_given, consent_recorded_at, registration_started, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
                """,
                (
                    uhid, user_ids[portal_u] if portal_u else None, fname, dob, gender, phone, email,
                    f"Sector {idx}, Dehradun Road, Uttarakhand (Synthetic)",
                    bg, f"982200{idx:04d}", allergies, abha or None,
                    _iso(reg_end), _iso(reg_start), user_ids["reception"], _iso(reg_end), _iso(reg_end),
                ),
            )
            pid = cur.lastrowid
            patient_ids.append(pid)
            conn.execute(
                "INSERT INTO patient_identifiers (patient_id, id_type, id_value, is_verified, created_at) VALUES (?, 'UHID', ?, 1, ?)",
                (pid, uhid, _iso(reg_end)),
            )
            if abha:
                conn.execute(
                    "INSERT INTO patient_identifiers (patient_id, id_type, id_value, is_verified, created_at) VALUES (?, 'ABHA_SYNTHETIC', ?, 1, ?)",
                    (pid, abha, _iso(reg_end)),
                )

        # 6. Historical Completed OPD Visits (last 10 days) for real timestamp KPIs
        diagnoses_pool = [
            ("J06.9", "Acute upper respiratory infection"),
            ("I10", "Essential (primary) hypertension"),
            ("E11.9", "Type 2 diabetes mellitus without complications"),
            ("M54.5", "Low back pain"),
            ("K29.7", "Gastritis, unspecified"),
            ("R50.9", "Fever, unspecified"),
        ]
        bill_seq = 1
        lab_seq = 1
        used_slots: set[tuple[int, str, str]] = set()
        slots_morning = ["09:00", "09:20", "09:40", "10:00", "10:20", "10:40", "11:00", "11:20", "11:40", "12:00"]

        for day_offset in range(10, 0, -1):
            visit_date = today - timedelta(days=day_offset)
            date_str = visit_date.isoformat()
            visits_that_day = 2
            token_counters: dict[int, int] = {}

            for v_idx in range(visits_that_day):
                pid = patient_ids[(day_offset * 3 + v_idx) % len(patient_ids)]
                doc_id, dept_id, dcode, fee = doctor_ids[(day_offset + v_idx) % len(doctor_ids)]
                slot = slots_morning[(v_idx * 2 + (day_offset % 4)) % len(slots_morning)]
                if (doc_id, date_str, slot) in used_slots:
                    continue
                used_slots.add((doc_id, date_str, slot))

                # Mark occasional NO_SHOW for realistic no-show rate (~9%)
                base_dt = datetime(visit_date.year, visit_date.month, visit_date.day, 9, 0, tzinfo=timezone.utc) + timedelta(minutes=v_idx * 45)
                if day_offset in (8, 3) and v_idx == 1:
                    apt_cur = conn.execute(
                        """
                        INSERT INTO appointments (
                            patient_id, doctor_id, department_id, appointment_date, slot_time,
                            visit_type, chief_complaint, status, cancel_reason, created_by, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, 'OPD', 'Routine follow-up', 'NO_SHOW', 'Patient did not arrive', ?, ?, ?)
                        """,
                        (pid, doc_id, dept_id, date_str, slot, user_ids["reception"], _iso(base_dt - timedelta(days=1)), _iso(base_dt + timedelta(minutes=45))),
                    )
                    conn.execute(
                        "INSERT INTO appointment_status_history (appointment_id, from_status, to_status, reason, changed_by, changed_at) VALUES (?, 'CONFIRMED', 'NO_SHOW', 'Patient did not arrive', ?, ?)",
                        (apt_cur.lastrowid, user_ids["reception"], _iso(base_dt + timedelta(minutes=45))),
                    )
                    continue

                wait_min = rng.randint(10, 24)
                consult_min = rng.randint(9, 18)
                checkin_dt = base_dt
                cstart_dt = checkin_dt + timedelta(minutes=wait_min)
                cend_dt = cstart_dt + timedelta(minutes=consult_min)

                apt_cur = conn.execute(
                    """
                    INSERT INTO appointments (
                        patient_id, doctor_id, department_id, appointment_date, slot_time,
                        visit_type, chief_complaint, status, checked_in_at, consult_start_at,
                        consult_end_at, created_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 'OPD', ?, 'COMPLETED', ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid, doc_id, dept_id, date_str, slot,
                        rng.choice(["Fever and cough", "BP review", "Routine checkup", "Knee pain", "Fatigue"]),
                        _iso(checkin_dt), _iso(cstart_dt), _iso(cend_dt),
                        user_ids["reception"], _iso(checkin_dt - timedelta(hours=3)), _iso(cend_dt),
                    ),
                )
                apt_id = apt_cur.lastrowid
                for f_st, t_st, ts in [
                    (None, "CONFIRMED", checkin_dt - timedelta(hours=3)),
                    ("CONFIRMED", "CHECKED_IN", checkin_dt),
                    ("CHECKED_IN", "WAITING", checkin_dt + timedelta(seconds=20)),
                    ("WAITING", "IN_CONSULTATION", cstart_dt),
                    ("IN_CONSULTATION", "COMPLETED", cend_dt),
                ]:
                    conn.execute(
                        "INSERT INTO appointment_status_history (appointment_id, from_status, to_status, reason, changed_by, changed_at) VALUES (?, ?, ?, 'OPD flow', ?, ?)",
                        (apt_id, f_st, t_st, user_ids["reception"], _iso(ts)),
                    )

                tnum = token_counters.get(dept_id, 0) + 1
                token_counters[dept_id] = tnum
                conn.execute(
                    """
                    INSERT INTO queue_tokens (
                        appointment_id, department_id, doctor_id, queue_date, token_number,
                        token_label, status, issued_at, called_at, completed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'COMPLETED', ?, ?, ?)
                    """,
                    (apt_id, dept_id, doc_id, date_str, tnum, f"{dcode}-{tnum:03d}", _iso(checkin_dt), _iso(cstart_dt), _iso(cend_dt)),
                )

                enc_cur = conn.execute(
                    """
                    INSERT INTO encounters (
                        appointment_id, patient_id, doctor_id, department_id, status,
                        chief_complaint, subjective_notes, objective_notes, assessment_notes, plan_notes,
                        started_at, completed_at, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 'COMPLETED', ?, 'Synthetic history reviewed', 'Examined and stable', 'Responding well', 'Continue medication and review', ?, ?, ?, ?)
                    """,
                    (apt_id, pid, doc_id, dept_id, "Routine OPD presentation", _iso(cstart_dt), _iso(cend_dt), _iso(cstart_dt), _iso(cend_dt)),
                )
                enc_id = enc_cur.lastrowid

                conn.execute(
                    """
                    INSERT INTO vitals (
                        encounter_id, systolic_bp, diastolic_bp, heart_rate, temperature_c,
                        spo2_pct, respiratory_rate, weight_kg, height_cm, recorded_by, recorded_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 16, ?, 168.0, ?, ?)
                    """,
                    (
                        enc_id, rng.randint(112, 138), rng.randint(72, 88),
                        rng.randint(68, 92), round(rng.uniform(36.5, 37.8), 1),
                        rng.randint(96, 99), round(rng.uniform(55.0, 84.0), 1),
                        user_ids["nurse"], _iso(checkin_dt + timedelta(minutes=5)),
                    ),
                )

                icd, dname = rng.choice(diagnoses_pool)
                conn.execute(
                    "INSERT INTO diagnoses (encounter_id, icd_code, diagnosis_name, diagnosis_type, recorded_by, recorded_at) VALUES (?, ?, ?, 'PRIMARY', ?, ?)",
                    (enc_id, icd, dname, user_ids["dr.mehta"], _iso(cend_dt)),
                )

                rx_cur = conn.execute(
                    "INSERT INTO prescriptions (encounter_id, patient_id, doctor_id, notes, issued_at) VALUES (?, ?, ?, 'Take after meals', ?)",
                    (enc_id, pid, doc_id, _iso(cend_dt)),
                )
                conn.execute(
                    "INSERT INTO prescription_items (prescription_id, medicine_id, dose, frequency, duration_days, instructions) VALUES (?, ?, '1 tab', 'BD', 5, 'After food')",
                    (rx_cur.lastrowid, med_ids[0]),
                )

                # Create consultation bill + payment (plus occasional lab order)
                svc_key = f"SRV-CON-{dcode}"
                sid, sname, sprice = svc_map[svc_key]
                bill_no = f"BILL-{year}-{bill_seq:05d}"
                bill_seq += 1
                include_lab = (v_idx == 0)
                test = lab_tests_db[day_offset % len(lab_tests_db)]
                total = sprice + (test["price"] if include_lab else 0.0)
                bill_init = cend_dt + timedelta(minutes=2)
                bill_paid = bill_init + timedelta(minutes=rng.randint(3, 9))

                b_cur = conn.execute(
                    """
                    INSERT INTO bills (
                        bill_number, patient_id, encounter_id, subtotal, discount_amount,
                        tax_amount, total_amount, paid_amount, status, initiated_at, settled_at,
                        created_by, updated_at
                    ) VALUES (?, ?, ?, ?, 0, 0, ?, ?, 'PAID', ?, ?, ?, ?)
                    """,
                    (bill_no, pid, enc_id, total, total, total, _iso(bill_init), _iso(bill_paid), user_ids["cashier"], _iso(bill_paid)),
                )
                bill_id = b_cur.lastrowid
                conn.execute(
                    "INSERT INTO bill_items (bill_id, service_catalog_id, item_code, description, quantity, unit_price, line_total) VALUES (?, ?, ?, ?, 1, ?, ?)",
                    (bill_id, sid, svc_key, sname, sprice, sprice),
                )
                conn.execute(
                    "INSERT INTO payments (bill_id, amount, payment_mode, reference_no, payment_type, received_by, paid_at) VALUES (?, ?, ?, ?, 'PAYMENT', ?, ?)",
                    (bill_id, total, rng.choice(["CASH", "UPI", "CARD"]), f"REF-{bill_seq:05d}", user_ids["cashier"], _iso(bill_paid)),
                )

                if include_lab:
                    conn.execute(
                        "INSERT INTO bill_items (bill_id, item_code, description, quantity, unit_price, line_total) VALUES (?, ?, ?, 1, ?, ?)",
                        (bill_id, test["code"], f"Lab: {test['name']}", test["price"], test["price"]),
                    )
                    lab_no = f"LAB-{year}-{lab_seq:05d}"
                    lab_seq += 1
                    col_dt = bill_paid + timedelta(minutes=8)
                    ver_dt = col_dt + timedelta(minutes=rng.randint(25, 48))
                    rel_dt = ver_dt + timedelta(minutes=4)
                    lo_cur = conn.execute(
                        """
                        INSERT INTO lab_orders (
                            order_number, encounter_id, patient_id, doctor_id, bill_id,
                            priority, clinical_notes, status, ordered_at, authorized_at,
                            collected_at, accepted_at, processing_at, verified_at, verified_by,
                            released_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, 'ROUTINE', 'Baseline investigation', 'RELEASED', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            lab_no, enc_id, pid, doc_id, bill_id,
                            _iso(cend_dt), _iso(bill_paid), _iso(col_dt),
                            _iso(col_dt + timedelta(minutes=5)),
                            _iso(col_dt + timedelta(minutes=12)),
                            _iso(ver_dt), user_ids["labtech"], _iso(rel_dt), _iso(rel_dt),
                        ),
                    )
                    loi_cur = conn.execute(
                        "INSERT INTO lab_order_items (lab_order_id, lab_test_id, test_code, test_name, price) VALUES (?, ?, ?, ?, ?)",
                        (lo_cur.lastrowid, test["id"], test["code"], test["name"], test["price"]),
                    )
                    sample_val = round((test["ref_min"] + test["ref_max"]) / 2.0, 1)
                    conn.execute(
                        """
                        INSERT INTO lab_results (
                            lab_order_item_id, lab_order_id, result_value, numeric_value,
                            unit, ref_range, flag, remarks, entered_by, entered_at, verified_by, verified_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 'NORMAL', 'Within reference limits', ?, ?, ?, ?)
                        """,
                        (
                            loi_cur.lastrowid, lo_cur.lastrowid, str(sample_val), sample_val,
                            test["unit"], f"{test['ref_min']} - {test['ref_max']}",
                            user_ids["labtech"], _iso(ver_dt - timedelta(minutes=6)), user_ids["labtech"], _iso(ver_dt),
                        ),
                    )

        # 7. Today's LIVE Queue (so dashboard, queue, lab, billing look alive immediately)
        today_str = today.isoformat()
        live_apts = [
            (patient_ids[0], doctor_ids[0], "10:00", "WAITING", "Persistent cough & mild fever", 1),
            (patient_ids[1], doctor_ids[1], "10:20", "WAITING", "Blood pressure follow-up", 2),
            (patient_ids[2], doctor_ids[0], "10:40", "CONFIRMED", "Lower back stiffness", None),
            (patient_ids[3], doctor_ids[2], "11:00", "CONFIRMED", "Child vaccination query", None),
            (patient_ids[4], doctor_ids[3], "11:20", "REQUESTED", "Right knee discomfort", None),
        ]
        for pid, (doc_id, dept_id, dcode, _fee), slot, status, cc, tnum in live_apts:
            checked_in = _iso(now_dt - timedelta(minutes=12 if tnum == 1 else 6)) if tnum else None
            a_cur = conn.execute(
                """
                INSERT INTO appointments (
                    patient_id, doctor_id, department_id, appointment_date, slot_time,
                    visit_type, chief_complaint, status, checked_in_at, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'OPD', ?, ?, ?, ?, ?, ?)
                """,
                (pid, doc_id, dept_id, today_str, slot, cc, status, checked_in, user_ids["reception"], now_iso, now_iso),
            )
            conn.execute(
                "INSERT INTO appointment_status_history (appointment_id, from_status, to_status, reason, changed_by, changed_at) VALUES (?, NULL, ?, 'Today OPD schedule', ?, ?)",
                (a_cur.lastrowid, status, user_ids["reception"], now_iso),
            )
            if tnum:
                conn.execute(
                    """
                    INSERT INTO queue_tokens (
                        appointment_id, department_id, doctor_id, queue_date,
                        token_number, token_label, status, issued_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'WAITING', ?)
                    """,
                    (a_cur.lastrowid, dept_id, doc_id, today_str, tnum, f"{dcode}-{tnum:03d}", checked_in),
                )

        # Create one LIVE unpaid LabOrder + pending Bill so evaluators can test the payment gate immediately!
        live_enc = conn.execute(
            """
            INSERT INTO encounters (
                patient_id, doctor_id, department_id, status, chief_complaint,
                subjective_notes, started_at, created_at, updated_at
            ) VALUES (?, ?, ?, 'IN_PROGRESS', 'Screening tests requested', 'Awaiting lab authorization', ?, ?, ?)
            """,
            (patient_ids[0], doctor_ids[0][0], doctor_ids[0][1], now_iso, now_iso, now_iso),
        ).lastrowid
        cbc = lab_tests_db[0]
        pending_bill_id = conn.execute(
            """
            INSERT INTO bills (
                bill_number, patient_id, encounter_id, subtotal, discount_amount,
                tax_amount, total_amount, paid_amount, status, initiated_at, created_by, updated_at
            ) VALUES (?, ?, ?, ?, 0, 0, ?, 0, 'PENDING', ?, ?, ?)
            """,
            (f"BILL-{year}-{bill_seq:05d}", patient_ids[0], live_enc, cbc["price"], cbc["price"], now_iso, user_ids["dr.mehta"], now_iso),
        ).lastrowid
        conn.execute(
            "INSERT INTO bill_items (bill_id, item_code, description, quantity, unit_price, line_total) VALUES (?, ?, ?, 1, ?, ?)",
            (pending_bill_id, cbc["code"], f"Lab: {cbc['name']}", cbc["price"], cbc["price"]),
        )
        live_lo_id = conn.execute(
            """
            INSERT INTO lab_orders (
                order_number, encounter_id, patient_id, doctor_id, bill_id,
                priority, clinical_notes, status, ordered_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'URGENT', 'Demo unpaid order: test payment gate!', 'BILLING_PENDING', ?, ?)
            """,
            (f"LAB-{year}-{lab_seq:05d}", live_enc, patient_ids[0], doctor_ids[0][0], pending_bill_id, now_iso, now_iso),
        ).lastrowid
        conn.execute(
            "INSERT INTO lab_order_items (lab_order_id, lab_test_id, test_code, test_name, price) VALUES (?, ?, ?, ?, ?)",
            (live_lo_id, cbc["id"], cbc["code"], cbc["name"], cbc["price"]),
        )

        # 8. KPI Thresholds
        kpi_defs = [
            ("OPD_WAIT_TIME", "Avg OPD Waiting Time", "min", 20.0, "MAX"),
            ("REG_TIME", "Avg Registration Time", "min", 5.0, "MAX"),
            ("DOCTOR_CYCLE_TIME", "Avg Doctor Cycle Time", "min", 20.0, "MAX"),
            ("LAB_TAT", "Avg Lab Turnaround Time", "min", 60.0, "MAX"),
            ("BILLING_TAT", "Avg Billing Turnaround", "min", 10.0, "MAX"),
            ("NO_SHOW_RATE", "Appointment No-Show Rate", "%", 15.0, "MAX"),
            ("BACKUP_SUCCESS", "Verified Backup Rate", "%", 100.0, "MIN"),
        ]
        for kcode, kname, unit, thresh, direction in kpi_defs:
            conn.execute(
                "INSERT INTO kpi_thresholds (kpi_code, kpi_name, unit, threshold_value, direction, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (kcode, kname, unit, thresh, direction, now_iso),
            )

        # 9. Sync SQC Defect Checksheet & PDCA Log from CSVs (100% single source of truth!)
        defects_csv = SQC_DIR / "defect_checksheet.csv"
        if defects_csv.exists():
            with defects_csv.open(newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    conn.execute(
                        """
                        INSERT INTO defect_logs (
                            defect_code, logged_date, category, sub_cause, module,
                            severity, fishbone_branch, occurrence_count, status,
                            pdca_cycle, resolution_note, reported_by, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            row["defect_id"], row["date_logged"], row["category"], row["sub_cause"],
                            row["module"], row["severity"], row["fishbone_branch"], int(row["count"]),
                            row["status"], row["pdca_cycle"], row["resolution_note"],
                            user_ids["quality"], now_iso, now_iso,
                        ),
                    )

        pdca_csv = SQC_DIR / "pdca_log.csv"
        if pdca_csv.exists():
            with pdca_csv.open(newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    conn.execute(
                        """
                        INSERT INTO pdca_actions (
                            cycle_id, phase_focus, plan_text, do_action,
                            check_metric_before, check_metric_after, act_decision,
                            owner, due_date, status, created_by, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            row["cycle_id"], row["phase_focus"], row["plan"], row["do_action"],
                            row["check_metric_before"], row["check_metric_after"], row["act_decision"],
                            "Amit Suyal / Quality Manager", row["end_date"], row["status"],
                            user_ids["quality"], now_iso, now_iso,
                        ),
                    )

        # 10. Sample Incident Reports
        conn.execute(
            """
            INSERT INTO incident_reports (incident_code, title, category, severity, description, status, corrective_note, reported_by, reported_at, closed_at)
            VALUES ('INC-001', 'Duplicate registration attempt flagged', 'Patient Safety', 'Medium',
                    'Front-desk entered returning patient phone; duplicate matcher intercepted and merged to existing UHID.',
                    'Resolved', 'Staff retrained to search before clicking Register.', ?, ?, ?)
            """,
            (user_ids["reception"], _iso(now_dt - timedelta(days=3)), _iso(now_dt - timedelta(days=2))),
        )
        conn.execute(
            """
            INSERT INTO incident_reports (incident_code, title, category, severity, description, status, corrective_note, reported_by, reported_at)
            VALUES ('INC-002', 'Scheduled backup latency spike check', 'Reliability', 'Low',
                    'Routine monitoring ticket confirming backup completes within 2 seconds during WAL checkpoint.',
                    'Investigating', 'Tracking weekly backup timing in Q01 console.', ?, ?)
            """,
            (user_ids["admin"], _iso(now_dt - timedelta(days=1))),
        )

        # 11. Genesis Audit Log Event
        append_audit_event(
            conn,
            action="SYSTEM_SEED",
            entity_type="DATABASE",
            entity_id="carecore_hms",
            user_id=user_ids["admin"],
            username="system",
            user_role="SYSTEM",
            details="Initialized synthetic CareCore HMS academic dataset (zero real PHI)",
        )
    return True
