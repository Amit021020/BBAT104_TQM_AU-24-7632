# 03 — TQM Analysis, SIPOC, CTQ Tree, FMEA, SQC Tools & PDCA Report

**System:** CareCore HMS (`BBAT104_TQM_AU-24-7632-v2`)  
**Assigned Quality Goal:** **Q01 — Improve Reliability**  
**Data Source:** Single source of truth shared across `sqc/*.csv`, `docs/Stakeholder_Requirements_HMS.xlsx`, live SQLite tables, and `sqc/generate_sqc_charts.py`.

---

## 1. Core TQM Principles Applied

| TQM Principle | Concrete Implementation in CareCore HMS |
|---|---|
| **Customer Focus** | Mapped all 9 hospital stakeholders' Voice of Customer (VOC) across 22 rows in `Stakeholder_Requirements_HMS.xlsx` to eliminate patient wait times, duplicate records, and billing/lab errors. |
| **Continuous Improvement (Kaizen)** | Executed 4 empirical **PDCA** cycles (`PDCA-1` to `PDCA-4`), each tied directly to defect checksheet metrics and verified via automated regression tests. |
| **Process-Centric Approach** | Modeled the OPD journey via **As-Is/To-Be workflows**, **SIPOC Process Map**, and strict **state machines** for Appointments, Bills, and Lab Orders. |
| **Fact-Based Decision Making** | Every KPI (`OPD_WAIT_TIME`, `REG_TIME`, `DOCTOR_CYCLE_TIME`, `LAB_TAT`, `BILLING_TAT`, `NO_SHOW_RATE`, `BACKUP_SUCCESS`) is computed dynamically from database event timestamps — zero manual KPI typing. |
| **Error Prevention (Poka-Yoke)** | Built prevention into the system itself: fuzzy duplicate detection, partial `UNIQUE` slot index, `BEGIN IMMEDIATE` transaction locks, payment-gated lab state machine, verification-gated report release, allergy cross-check, SQLite `CHECK` constraints, and append-only audit triggers. |

---

## 2. SIPOC Process Map (End-to-End OPD Digital Journey)

![SIPOC Process Map](../sqc/charts/sipoc_process_map.png)

| Suppliers | Inputs | Process | Outputs | Customers |
|---|---|---|---|---|
| Patients / Walk-ins | Demographics & Consent | 1. Search / Reg (UHID) | Permanent UHID Record | Patients |
| Reception Desk | Optional ABHA (14-digit) | 2. Dynamic Slot Booking | Confirmed Slot & Token | Doctors |
| Doctors & Nurses | DoctorSchedule Rules | 3. Check-In & Token | Allergy-Checked e-Rx | Billing / Accounts |
| Lab & Diagnostics | Vitals & SOAP Findings | 4. Triage & Consultation | Verified Lab Report | Lab Technicians |
| Hospital Admin / IT | Service & Lab Tariffs | 5. Billing & Payment Gate | Paid Invoice & Receipt | Quality Manager |
| — | Security & KPI Rules | 6. Lab Verify → Release | Hash-Chained Audit Log | Hospital Management |
| — | — | 7. Audit, Backup & PDCA | Live KPIs & SQC Charts | — |

---

## 3. Critical-to-Quality (CTQ) Tree — Q01 Improve Reliability

![CTQ Tree](../sqc/charts/ctq_tree.png)

Translates the Voice of Customer (*"Reliable, Safe & Traceable HMS"*) into 5 measurable technical drivers mapped directly to Q01's 5 required features:
1. **Zero Data Loss & Continuity** → Auto Backup every 30 min (`RPO ≤ 30 min`), 100% SHA-256 verification, safe restore w/ pre-restore snapshot (`RTO ≤ 2 min`).
2. **Tamper-Evident Accountability** → Append-only `audit_logs` protected by SQLite triggers + SHA-256 hash chain (`INTACT`).
3. **Error Prevention (Poka-Yoke)** → 0 duplicate UHIDs without override reason, 0 double-booked slots, 100% unpaid-lab & allergy blocks.
4. **Resilience & Error Recovery** → 100% atomic `BEGIN IMMEDIATE` rollback, 0 raw stack leaks, correlation ID (`ERR-*`) logged for unexpected faults.
5. **Controlled Access (Server RBAC)** → 9 distinct roles enforced server-side, salted `bcrypt`, 5-failure lockout, CSRF tokens, 30-min idle session timeout.

---

## 4. Failure Mode and Effects Analysis (FMEA)

`RPN = Severity (1–10) × Occurrence (1–10) × Detection (1–10)`  
Action threshold: `RPN ≥ 200` (prioritized immediately for Q01 Poka-Yoke engineering).

![FMEA RPN Comparison](../sqc/charts/fmea_rpn_comparison.png)

| ID | Process Step | Failure Mode | S | O | D | RPN Before | Implemented Mitigation Control | S' | O' | D' | RPN After | Status |
|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| **FM-01** | Patient Registration | Duplicate UHID created | 9 | 7 | 6 | **378** | Pre-add fuzzy match + warning + override reason | 9 | 2 | 2 | **36** | Verified |
| **FM-02** | Appointment Booking | Double-booked slot | 8 | 6 | 7 | **336** | Dynamic `DoctorSchedule` + partial `UNIQUE` index + TX lock | 8 | 1 | 2 | **16** | Verified |
| **FM-05** | Database & Continuity | Data loss / corruption | 10 | 4 | 8 | **320** | Q01 Online auto-backup + SHA-256 + restore drill | 10 | 1 | 2 | **20** | Verified |
| **FM-08** | Audit & Accountability | Silent edit / deletion | 8 | 5 | 8 | **320** | Q01 Hash-chained `audit_logs` + DB immutability triggers | 8 | 1 | 1 | **8** | Verified |
| **FM-06** | Access Control | Unauthorized clinical edit | 9 | 5 | 7 | **315** | Q01 `bcrypt` + lockout + server `@require_roles` RBAC | 9 | 1 | 2 | **18** | Verified |
| **FM-07** | Consultation | Drug allergy conflict | 10 | 4 | 7 | **280** | Structured Medicine catalog + allergy cross-check | 10 | 1 | 2 | **20** | Verified |
| **FM-09** | Data Entry Forms | Invalid vitals/phone/amt | 7 | 7 | 5 | **245** | Q01 `validators.py` + SQLite `CHECK` constraints | 7 | 2 | 2 | **28** | Verified |
| **FM-03** | Lab Processing | Unpaid test processed | 8 | 5 | 6 | **240** | Hard payment gate linked to `bill_id` status | 8 | 1 | 1 | **8** | Verified |
| **FM-04** | Lab Reporting | Unverified result released | 10 | 4 | 6 | **240** | Enforced `PROCESSING → VERIFIED → RELEASED` gate | 10 | 1 | 1 | **10** | Verified |
| **FM-10** | Error Handling | Partial write on crash | 8 | 5 | 6 | **240** | Q01 `BEGIN IMMEDIATE` rollback + `SystemErrorLog` | 8 | 1 | 2 | **16** | Verified |
| **FM-11** | Billing & Payments | Overpay / duplicate pay | 7 | 5 | 5 | **175** | Catalog pricing + remaining-balance cap | 7 | 1 | 1 | **7** | Verified |
| **FM-12** | Scheduling | Off-hours booking | 6 | 5 | 5 | **150** | Server validation against `DoctorSchedule` windows | 6 | 1 | 1 | **6** | Verified |

**Aggregate Risk Reduction:** Total RPN fell from **3,239** to **193** (**−94.0% reduction** across 12 failure modes; all post-mitigation RPNs are well below 40).

---

## 5. Statistical Quality Control (SQC) Tools

### 5.1 Defect Checksheet (`sqc/defect_checksheet.csv`)

| Defect ID | Category | Module | Severity | Fishbone Branch | Freq | % Share | Cum % | Status | PDCA |
|---|---|---|---|---|---:|---:|---:|---|---|
| DEF-002 | Input Validation Failures | M01/M04 Core Forms | High | Software Code | 24 | 28.9% | 28.9% | Resolved | PDCA-1 |
| DEF-001 | Duplicate Patient Entry | M01 Patient & Identity | High | Process | 18 | 21.7% | 50.6% | Resolved | PDCA-1 |
| DEF-003 | Appointment Slot Conflict | M02 Appointment & Queue | Critical | Software Code | 11 | 13.3% | 63.9% | Resolved | PDCA-2 |
| DEF-004 | Unpaid Lab Execution | M06 Lab & Diagnostics | Critical | Process | 8 | 9.6% | 73.5% | Resolved | PDCA-2 |
| DEF-005 | RBAC Unauthorized Attempt | M08 Auth & RBAC | Critical | People | 6 | 7.2% | 80.7% | Resolved | PDCA-2 |
| DEF-006 | Missing Audit Metadata | M09 Audit & Quality | Medium | Process | 5 | 6.0% | 86.7% | Resolved | PDCA-3 |
| DEF-007 | Backup Integrity Gap | M10 Q01 Reliability | High | Infrastructure | 4 | 4.8% | 91.6% | Resolved | PDCA-3 |
| DEF-008 | Unhandled Exception Leak | M10 Q01 Reliability | Medium | Software Code | 3 | 3.6% | 95.2% | Resolved | PDCA-3 |
| DEF-009 | Late No-Show Marking | M02 Appointment & Queue | Low | People | 2 | 2.4% | 97.6% | Monitoring | PDCA-4 |
| DEF-010 | Allergy Alert Bypass | M04 Clinical Consultation | High | People | 2 | 2.4% | 100.0% | Resolved | PDCA-4 |
| **TOTAL** | — | — | — | — | **83** | **100%** | — | **9/10 Resolved** | — |

*(Note: Academic baseline checksheet numbers model iterative defect discovery during phased development & review testing; live records can also be added directly inside `/quality`.)*

### 5.2 Pareto Analysis (80/20 Rule)

![Pareto Analysis](../sqc/charts/pareto_defects.png)

**Finding:** The **vital few 5 categories** (`DEF-002`, `DEF-001`, `DEF-003`, `DEF-004`, `DEF-005`) drove **67 out of 83 total defects (80.7%)**. Prioritizing Poka-Yoke input validation, duplicate detection, slot locking, lab payment gating, and server-side RBAC in `PDCA-1` and `PDCA-2` eliminated over four-fifths of all defect volume.

### 5.3 Ishikawa (Fishbone) Root-Cause Analysis

![Fishbone Diagram](../sqc/charts/fishbone_ishikawa.png)

Grouped across the four BBAT104-prescribed dimensions: **Software Code (38)**, **Process (31)**, **People (10)**, and **Infrastructure (4)**.

---

## 6. Continuous Improvement — PDCA Cycle Log

| Cycle | Focus Area | Plan | Do | Check (Before → After) | Act | Status |
|---|---|---|---|---|---|---|
| **PDCA-1** | Duplicates & Validation | Target `DEF-001` & `DEF-002` (50.6%) | Built `validators.py`, SQLite `CHECK`, fuzzy match endpoint | 42 baseline occurrences → **0 invalid inserts; 100% dupe catch** | Standardized in service layer | Completed |
| **PDCA-2** | Slot Races, Unpaid Lab, RBAC | Fix `FM-02`/`FM-03`/`FM-06` (RPN 336/240/315) | Added partial `UNIQUE` index, 9-state payment gate, `@require_roles` | 25 critical defects → **1/6 booked in race test; 100% unpaid lab blocked** | Locked into pytest regression suite | Completed |
| **PDCA-3** | Q01 Continuity & Audit | Achieve `RPO ≤ 30m`, tamper detection, safe recovery | Online SQLite auto-backup + SHA-256 + hash-chained triggers + `SystemErrorLog` | 0% verified backups → **100% verified; restore < 2s; chain INTACT** | Scheduled 30-min daemon + CLI SOP | Completed |
| **PDCA-4** | Allergy Safety & Queue Hygiene | Close `DEF-010`, monitor `DEF-009` | Structured Medicine catalog allergy check + live wait-age SLA badges | 2 allergy misses → **100% blocked w/o override; live SLA alerts** | Keep monitoring `DEF-009` next cycle | Monitoring |

---

## 7. Q01 Reliability Feature Verification Scorecard

![Reliability Scorecard](../sqc/charts/reliability_scorecard.png)

All five assigned **Q01 — Improve Reliability** features are implemented, wired into live routes/UI, and automatically verified by `pytest`.
