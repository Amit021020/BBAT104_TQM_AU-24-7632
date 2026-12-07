
# Software Testing Report

## 1. Project Information

- Project: MediCare HMS
- Subject: BBAT104 — Total Quality Management
- Student: Amit Suyal
- Roll Number: AU-24-7632
- Quality Attribute: Q01 — Reliability
- Testing Framework: Pytest

## 2. Testing Objective

The objective of testing is to evaluate functional
correctness, reliability, data integrity, error recovery
and access control within the Hospital Management System.

## 3. Testing Methodology

The project uses automated service-level testing,
database operation testing, input validation testing,
permission testing and simulated failure testing.

Dedicated reliability tests use isolated temporary
SQLite databases to prevent intentional failure scenarios
from affecting the main application database.

## 4. Test Modules

- test_appointment_scheduling.py
- test_crud.py
- test_doctors_working_hours.py
- test_duplicate_patient.py
- test_q01_reliability.py
- test_reliability_hardening.py

## 5. Final Automated Test Results

| Metric | Observed Result |
|--------|-----------------|
| Total Test Cases | 45 |
| Executed Test Cases | 45 |
| Passed Tests | 45 |
| Failed Tests | 0 |
| Test Errors | 0 |
| Skipped Tests | 0 |
| Test Pass Rate | 100% |
| Unsuccessful Test Rate | 0% |
| Summed Test Duration | 6.09 seconds |

## 6. Reliability Verification

| Quality Goal | Expected | Passed | Result |
|--------------|----------|--------|--------|
| Automatic Backup | 4 | 4 | Verified |
| Audit Logging | 2 | 2 | Verified |
| Input Validation | 7 | 7 | Verified |
| Error Recovery | 2 | 2 | Verified |
| Role-Based Access | 4 | 4 | Verified |
| Total | 19 | 19 | Verified |

## 7. Failure Scenario Verification

The dedicated reliability test suite verifies:

- Backup creation failure prevents database writes.
- Backup filenames remain unique.
- Generated backups pass SQLite integrity checks.
- Audit logging failure rolls back the main operation.
- Invalid billing amounts are rejected.
- Invalid payment statuses are rejected.
- Failed transactions are rolled back.
- Operations returning False are not marked successful.
- Unauthorized operations are rejected.

## 8. Manual Integration Testing

The following workflows require final manual verification:

- Authentication and logout
- Patient registration and editing
- Doctor registration and scheduling
- Appointment booking and status management
- Medical records and patient history
- Billing and invoice printing
- Manual database backup creation
- Audit log filtering
- Administrator access restrictions

Manual test outcomes should be recorded after execution.

## 9. Test Evidence

![Test Distribution](../sqc/results/test_distribution.png)

![Module Performance](../sqc/results/module_performance.png)

![Reliability Verification](../sqc/results/reliability_goals.png)

Raw test evidence is available in:

- sqc/test_results.xml
- sqc/test_report.txt
- sqc/results/test_results.csv

## 10. Limitations

Passing automated tests does not guarantee complete
software reliability.

The results do not establish production readiness,
complete security coverage or long-term availability.

Some older tests may use the main application database.

## 11. Conclusion

All 45 automated test cases passed in the recorded
execution. All 19 dedicated reliability tests passed,
verifying the five assigned Q01 quality goals within
the defined testing scope.
