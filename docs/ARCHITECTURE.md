
# System Architecture — MediCare HMS

## 1. Introduction

MediCare HMS is a Python-based web application developed
as part of the BBAT104 Total Quality Management project.

The system integrates hospital management functionality
with software reliability and quality assurance principles.

- Developer: Amit Suyal
- Roll Number: AU-24-7632
- Quality Attribute: Q01 — Reliability
- Version: 1.0.0

## 2. Architectural Objectives

- Maintain modular application components.
- Separate presentation and business logic.
- Ensure database consistency and integrity.
- Prevent unauthorized operations.
- Support automatic database backups.
- Recover from failed database transactions.
- Maintain traceable audit records.
- Support automated quality verification.

## 3. Technology Stack

| Component | Technology |
|-----------|------------|
| Programming Language | Python |
| Web Framework | Flask |
| Presentation | HTML, CSS, JavaScript |
| UI Framework | Bootstrap |
| Template Engine | Jinja2 |
| Database | SQLite |
| Authentication | Flask Sessions |
| Form Security | Flask-WTF |
| Testing | Pytest |
| Quality Analysis | Pandas |
| Visualization | Matplotlib |
| Version Control | Git and GitHub |

## 4. Layered Architecture

The system follows a layered architecture.

    User / Web Browser
            |
            v
    Presentation Layer
    HTML / Bootstrap / JavaScript
            |
            v
    Flask Application Layer
    Routes / Authentication / Authorization
            |
            v
    Business Logic Layer
    Hospital Management Services
            |
            v
    Reliability Management Layer
    Validation / Backup / Audit / Recovery
            |
            v
    Database Access Layer
            |
            v
    SQLite Database

## 5. Presentation Layer

The presentation layer provides a browser-based
interface using Flask templates and Bootstrap.

It includes:

- Login interface
- Main dashboard
- Patient management
- Doctor management
- Doctor working hours
- Appointment management
- Medical records
- Patient medical history
- Billing management
- Printable invoices
- System reliability dashboard
- Backup management
- Audit log management

Templates are located in app/templates/.

Static resources are located in app/static/.

## 6. Application Layer

The Flask application is implemented in app/web.py.

Responsibilities include:

- HTTP request handling
- Session management
- Authentication
- Route-level authorization
- Form processing
- CSRF protection
- Template rendering
- Error responses

## 7. Business Logic Layer

Business logic is implemented in app/services/.

| Service | Responsibility |
|---------|----------------|
| patient_service.py | Patient management |
| doctor_service.py | Doctor management |
| doctor_schedule_service.py | Doctor working hours |
| appointment_service.py | Appointment scheduling |
| medical_record_service.py | Medical records |
| bill_service.py | Billing operations |
| user_service.py | User management |
| dashboard_service.py | Dashboard statistics |
| reliability_dashboard_service.py | Reliability statistics |
| role_service.py | Role permissions |

The service layer separates application logic from
presentation and database access.

## 8. Reliability Management Layer

The reliability management layer implements the five
assigned Q01 quality goals.

### 8.1 Automatic Backup — Q01.1

Implemented in backup_service.py.

Responsibilities:

- Automatic backups before supported write operations.
- Manual administrator-triggered backups.
- SQLite native backup API.
- Unique backup filenames.
- Backup integrity verification.
- Restricted backup file permissions.

### 8.2 Audit Logging — Q01.2

Implemented in audit_service.py.

Audit records contain:

- Audit ID
- User ID
- Action
- Module
- Record ID
- Description
- Timestamp

Successful supported database operations and their
audit entries participate in the same transaction.

Failed database operations are logged separately
when audit logging remains available.

### 8.3 Input Validation — Q01.3

Implemented in validation_service.py.

Responsibilities:

- Required field validation.
- Patient information validation.
- Appointment information validation.
- Billing amount validation.
- Payment status validation.
- Invalid input rejection.

### 8.4 Error Recovery — Q01.4

Implemented in error_recovery_service.py.

Responsibilities:

- Database transaction management.
- Exception handling.
- Transaction rollback.
- Safe error responses.
- Database connection cleanup.

### 8.5 Role-Based Access — Q01.5

Implemented in role_service.py.

The system supports three roles:

- Admin
- Doctor
- Staff

Each role has a defined set of permissions.

Administrative reliability functions are restricted
to authorized administrators.

## 9. Reliable Operation Workflow

The reliable_operation_service.py module integrates
the reliability mechanisms.

    Operation Request
           |
           v
    Permission Verification
           |
           v
    Input Validation
           |
           v
    Automatic Database Backup
           |
           v
    Begin Database Operation
           |
           v
    Execute Business Logic
           |
           v
    Create Audit Record
           |
           v
    Commit Transaction
           |
           v
    Return Success Response

If permission verification, validation or backup
creation fails, the requested write is rejected.

If the database operation or its transactional audit
logging fails, the transaction is rolled back.

## 10. Database Layer

Database connectivity is managed through:

    app/database/db.py

SQLite stores persistent application records.

The primary database is:

    database/hospital.db

Main database entities include:

- Users
- Patients
- Doctors
- Doctor Working Hours
- Appointments
- Medical Records
- Bills
- Audit Logs

Foreign key relationships maintain referential
integrity between related entities.

## 11. Appointment Scheduling Architecture

The appointment scheduling mechanism uses doctor
working hours and existing appointment records.

Responsibilities include:

- Doctor availability verification.
- Appointment slot generation.
- Appointment duration management.
- Prevention of overlapping appointments.
- Appointment status management.

## 12. Billing Architecture

The billing module supports:

- Patient bill generation.
- Pending and Paid payment statuses.
- Billing statistics.
- Printable invoices.
- Browser-based PDF export.

The application records payment information manually
and does not integrate an online payment gateway.

## 13. Security Architecture

The application implements:

- Password hashing.
- Session-based authentication.
- Role-based authorization.
- CSRF protection.
- Parameterized SQL queries.
- Input validation.
- Restricted database backup permissions.
- Environment-based secret key configuration.

The system is designed for academic demonstration
and is not certified for production healthcare use.

## 14. Testing Architecture

Automated tests are located in tests/.

The testing strategy includes:

- CRUD testing.
- Appointment scheduling testing.
- Doctor working hours testing.
- Duplicate patient testing.
- Reliability testing.
- Simulated failure testing.
- Transaction rollback verification.
- Permission verification.

Dedicated reliability tests use temporary databases
for isolated failure testing.

## 15. Final Quality Verification

| Quality Goal | Tests Passed |
|--------------|--------------|
| Automatic Backup | 4/4 |
| Audit Logging | 2/2 |
| Input Validation | 7/7 |
| Error Recovery | 2/2 |
| Role-Based Access | 4/4 |

Final recorded automated testing results:

- Total tests: 45
- Passed tests: 45
- Failed tests: 0
- Test pass rate: 100%
- Summed test duration: 6.09 seconds

These results represent the recorded testing scope,
not a guarantee of defect-free software.

## 16. Statistical Quality Control

The SQC analysis program is located at:

    sqc/quality_analysis.py

It processes Pytest XML reports and generates:

- Quality metrics.
- Test distribution graphs.
- Module-wise performance graphs.
- Reliability verification graphs.
- Pareto analysis when unsuccessful tests exist.

## 17. Architectural Limitations

- SQLite is intended for the current academic scope.
- Backup retention is not automated.
- Off-site disaster recovery is not implemented.
- Online payment processing is not implemented.
- Production-grade healthcare security and privacy
  compliance require additional assessment.

## 18. Conclusion

MediCare HMS uses a modular web-based architecture
that integrates hospital management operations with
software reliability mechanisms.

The architecture supports maintainability, data
integrity, controlled access, error recovery and
measurable quality verification.
