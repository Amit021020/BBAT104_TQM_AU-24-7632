# 05 — User Manual & Viva Defense Guide

**Project:** CareCore HMS — Reliability-Focused Hospital Management System  
**Course:** BBAT104 — Fundamentals of TQM (`AU-24-7632` | Roll No `2410301002`)

---

## 1. Quickstart Setup

```bash
# 1. Create & activate Python virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Initialize SQLite schema, synthetic dataset & baseline verified backup
python scripts/init_db.py

# 4. (Optional) Regenerate Stakeholder Excel Workbook & SQC Charts
python scripts/generate_excel.py
python sqc/generate_sqc_charts.py

# 5. Launch CareCore HMS
python run.py
# Open http://127.0.0.1:5000 in your browser
```

---

## 2. Synthetic Demo Accounts (All 9 Roles)

> **Security Note:** These credentials exist purely for local academic evaluation on synthetic data. They are stored as salted `bcrypt` hashes inside SQLite.

| Role | Username | Password | Primary Workspace |
|---|---|---|---|
| System Administrator | `admin` | `Admin@123` | Users & RBAC, Q01 Reliability Center, Backups, Audit |
| Receptionist | `reception` | `Recep@123` | Patient Registration (UHID), Slot Booking, Check-In |
| Doctor | `dr.mehta` | `Doctor@123` | Queue, Consultations, SOAP, Allergy-Checked Rx, Lab Order |
| Nurse | `nurse` | `Nurse@123` | Live Queue, Triage & Validated Vitals |
| Cashier / Billing | `cashier` | `Cashier@123` | Catalog Billing, Settlement, Refunds, Reconciliation |
| Lab Technician | `labtech` | `LabTech@123` | Payment-Gated Lab Queue, Results, Verification & Release |
| Quality Manager | `quality` | `Quality@123` | Live KPIs, SQC Charts, Defect Checksheet, PDCA, Incidents |
| Hospital Manager | `manager` | `Manager@123` | Command Dashboard, TAT Compliance, Emergency Waiver |
| Patient | `patient.aarav` | `Patient@123` | Own Appointments, Own Bills, Released Lab Reports Only |

*(Additional doctors seeded: `dr.verma`, `dr.nair`, `dr.joshi` — all password `Doctor@123`.)*

---

## 3. Live 5-Minute Viva Demonstration Script

1. **Poka-Yoke Registration & Duplicate Prevention (`reception`)** — Go to *Patients & UHID*, try entering `9811001001` (Aarav Deshmukh) → system blocks with **HTTP 409 duplicate warning** and requires either reusing existing UHID or documenting an explicit override reason.
2. **Schedule-Derived Slots (`reception`)** — Go to *Appointments & Slots*, select `Dr. Rajesh Mehta` and today/tomorrow → show dynamic grid derived from `doctor_schedules`, book a slot, watch it turn disabled/booked. Check in → shows daily token (`GEN-003`).
3. **Clinical Safety & Allergy Guard (`nurse` → `dr.mehta`)** — Start encounter from *Live Queue*, enter inverted BP (`70/110`) → rejected! Enter valid vitals. Switch to `dr.mehta`, try prescribing **Amoxicillin** to Aarav (Penicillin allergy) → **blocked with HTTP 409 Allergy Alert**! Prescribe **Paracetamol**, order **CBC**, complete encounter.
4. **Payment-Gated Lab Negative Test (`labtech` → `cashier` → `labtech`)** — Open *Lab & Diagnostics* as `labtech`, click **Attempt Collect (Test Gate)** on the `BILLING_PENDING` order → **HTTP 409 Payment Gate Blocked**! Switch to `cashier`, settle the bill → linked lab order automatically unlocks to `PAID`. Advance `PAID → COLLECTED → ACCEPTED → PROCESSING`, enter result, click **Test Skip Release** → blocked! Verify first, then Release.
5. **Q01 Reliability Command Center (`admin`)** — Open *Q01 Reliability Center*, click **Verify Hash Chain** (shows `INTACT`), run **Manual Backup Now**, verify SHA-256 checksum, inspect `RBAC_DENIED` entries in Audit Log.
6. **TQM Intelligence (`quality`)** — Open *Quality, KPIs & PDCA* to showcase live timestamp-derived KPIs, Pareto (80/20), Fishbone, FMEA RPN (−94%), SIPOC, CTQ Tree, Defect Checksheet, and PDCA tracker.

---

## 4. Expected Viva Questions & Crisp Answers

- **Q1: Why did you choose a focused OPD journey instead of building 20 hospital modules?**  
  *Because the BBAT104 HMS guideline explicitly favors depth, traceability, error prevention, and measurable KPIs over superficial CRUD screens. P0 + P1 + Q01 are fully built and tested; P2 (IPD/Beds/Pharmacy) and P3 (OT/ICU/PACS) are cleanly documented as future modular phases.*
- **Q2: Why is `UHID` the primary patient identifier instead of Aadhaar or ABHA?**  
  *Per NABH/ABDM guidance, Aadhaar is a sensitive KYC identifier and must not be used as the hospital PK. `UHID` is the hospital's immutable internal key, while `ABHA` (14-digit) is an optional interoperable national attribute validated separately.*
- **Q3: How do you prove the 5 Q01 Reliability features actually work rather than just existing in docs?**  
  *1) Auto Backup: background daemon + SQLite online backup API + SHA-256 + restore drill test (`test_backup_recovery.py`). 2) Audit Log: DB triggers block `UPDATE`/`DELETE` + SHA-256 hash chain catches tampering (`test_audit_and_errors.py`). 3) Input Validation: `validators.py` + `CHECK` constraints + fuzzy dupe + allergy/payment gates (`test_patient_validation.py`). 4) Error Recovery: `BEGIN IMMEDIATE` rollback + correlation ID logging (`test_audit_and_errors.py`). 5) User Roles: `bcrypt` + lockout + CSRF + `@require_roles` negative tests across roles (`test_auth_rbac.py`).*
- **Q4: How did you choose which defects to fix first?**  
  *Using the **Pareto 80/20 Chart** (`DEF-002`, `DEF-001`, `DEF-003`, `DEF-004`, `DEF-005` = 80.7% of total defects) and **FMEA RPN ranking** (`FM-01` RPN 378, `FM-02` 336, `FM-05`/`FM-08` 320, `FM-06` 315).*
- **Q5: How are your KPIs different from static dashboard numbers?**  
  *Every KPI is aggregated via SQL/Python directly from operational event timestamps (`checked_in_at → consult_start_at`, `collected_at → verified_at`, `initiated_at → settled_at`, `registration_started → created_at`).*
- **Q6: What makes your Audit Log tamper-evident?**  
  *Two layers: SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers stop accidental/app mutations, and every row embeds `entry_hash = SHA-256(prev_hash | payload)` so even if a privileged DBA drops the trigger and edits a row, `verify_audit_chain()` pinpoints the exact broken ID.*
