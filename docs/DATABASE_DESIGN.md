
# Database Design — MediCare HMS

## 1. Project Information

- Project Name: MediCare HMS
- Developer: Amit Suyal
- Roll Number: AU-24-7632
- Subject: BBAT104 — Total Quality Management
- Quality Attribute: Q01 — Reliability
- Database Management System: SQLite
- Application Framework: Flask
- Target Version: 1.0.0

## 2. Introduction

MediCare HMS uses SQLite as its relational database
management system to store and manage hospital data.

SQLite provides persistent relational storage without
requiring a separate database server.

The database design focuses on data integrity,
reliability, maintainability, transaction consistency
and controlled access to hospital information.

## 3. Database Objectives

- Store hospital information systematically.
- Maintain relationships between entities.
- Prevent duplicate patient and doctor codes.
- Support doctor availability management.
- Support appointment scheduling.
- Maintain patient medical history.
- Manage billing information.
- Maintain operation traceability.
- Support automatic backup and error recovery.
- Maintain database consistency.

## 4. Database Configuration

| Parameter | Description |
|-----------|-------------|
| Database Engine | SQLite |
| Database File | hospital.db |
| Database Location | database/hospital.db |
| Connectivity | Python sqlite3 |
| Database Access | app/database/db.py |
| Total Application Tables | 8 |
| Primary Key Strategy | Auto-incrementing integers |
| Backup Mechanism | SQLite Backup API |

## 5. Database Tables

| No. | Table Name | Purpose |
|-----|------------|---------|
| 1 | users | Authentication and user roles |
| 2 | patients | Patient information |
| 3 | doctors | Doctor information |
| 4 | doctor_working_hours | Doctor weekly availability |
| 5 | appointments | Appointment scheduling |
| 6 | medical_records | Patient medical history |
| 7 | bills | Billing and payment records |
| 8 | audit_logs | System operation traceability |

## 6. Detailed Table Design

### 6.1 Users Table

Table Name: users

Purpose: Stores user authentication information,
account status and assigned roles.

| Column | Data Type | Constraints |
|--------|-----------|-------------|
| id | INTEGER | Primary Key, Auto Increment |
| username | TEXT | NOT NULL, UNIQUE |
| password_hash | TEXT | NOT NULL |
| role | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |
| is_active | INTEGER | NOT NULL, DEFAULT 1 |

Supported application roles:

- Admin
- Doctor
- Staff

Passwords are stored as password hashes rather than
plain-text passwords.

Role validation is managed by the application layer.

### 6.2 Patients Table

Table Name: patients

Purpose: Stores patient registration and personal
information.

| Column | Data Type | Constraints |
|--------|-----------|-------------|
| id | INTEGER | Primary Key, Auto Increment |
| patient_code | TEXT | NOT NULL, UNIQUE |
| name | TEXT | NOT NULL |
| age | INTEGER | NOT NULL |
| gender | TEXT | NOT NULL |
| blood_group | TEXT | Nullable |
| phone | TEXT | Nullable |
| address | TEXT | Nullable |
| emergency_contact | TEXT | Nullable |
| created_at | TEXT | NOT NULL |

The unique patient code provides a distinct identifier
for each registered patient.

Additional patient information validation is performed
by the application service layer.

### 6.3 Doctors Table

Table Name: doctors

Purpose: Stores doctor information, specialization
and department details.

| Column | Data Type | Constraints |
|--------|-----------|-------------|
| id | INTEGER | Primary Key, Auto Increment |
| doctor_code | TEXT | NOT NULL, UNIQUE |
| name | TEXT | NOT NULL |
| specialization | TEXT | NOT NULL |
| department | TEXT | NOT NULL |
| phone | TEXT | Nullable |
| email | TEXT | Nullable |
| created_at | TEXT | NOT NULL |

Each doctor is identified using a unique doctor code.

### 6.4 Doctor Working Hours Table

Table Name: doctor_working_hours

Purpose: Stores the weekly availability schedule
of registered doctors.

| Column | Data Type | Constraints |
|--------|-----------|-------------|
| id | INTEGER | Primary Key, Auto Increment |
| doctor_id | INTEGER | NOT NULL, Foreign Key |
| day_of_week | INTEGER | NOT NULL, CHECK 0 to 6 |
| start_time | TEXT | NOT NULL |
| end_time | TEXT | NOT NULL |
| is_active | INTEGER | NOT NULL, DEFAULT 1, CHECK 0 or 1 |

Foreign Key:

- doctor_id references doctors(id).

Additional Constraints:

- UNIQUE (doctor_id, day_of_week)
- CHECK (start_time < end_time)
- ON DELETE RESTRICT

The composite unique constraint prevents multiple
working-hour records for the same doctor and weekday.

The start time must be earlier than the end time.

The active status determines whether the schedule
is available for appointment scheduling.

### 6.5 Appointments Table

Table Name: appointments

Purpose: Stores appointment bookings between
patients and doctors.

| Column | Data Type | Constraints |
|--------|-----------|-------------|
| id | INTEGER | Primary Key, Auto Increment |
| patient_id | INTEGER | NOT NULL, Foreign Key |
| doctor_id | INTEGER | NOT NULL, Foreign Key |
| appointment_date | TEXT | NOT NULL |
| appointment_time | TEXT | NOT NULL |
| reason | TEXT | Nullable |
| status | TEXT | NOT NULL, DEFAULT Scheduled |
| created_at | TEXT | NOT NULL |
| duration_minutes | INTEGER | NOT NULL, DEFAULT 30, CHECK 30 or 60 |

Foreign Keys:

- patient_id references patients(id).
- doctor_id references doctors(id).

Supported application appointment statuses:

- Scheduled
- In Progress
- Completed
- Cancelled

Supported appointment durations:

- 30 minutes
- 60 minutes

The appointment service validates doctor availability
and checks for overlapping appointments.

Appointment status restrictions and overlap prevention
are managed by the application layer.

### 6.6 Medical Records Table

Table Name: medical_records

Purpose: Stores patient diagnosis, prescription
and consultation history.

| Column | Data Type | Constraints |
|--------|-----------|-------------|
| id | INTEGER | Primary Key, Auto Increment |
| patient_id | INTEGER | NOT NULL, Foreign Key |
| doctor_id | INTEGER | NOT NULL, Foreign Key |
| diagnosis | TEXT | NOT NULL |
| prescription | TEXT | Nullable |
| notes | TEXT | Nullable |
| record_date | TEXT | NOT NULL |

Foreign Keys:

- patient_id references patients(id).
- doctor_id references doctors(id).

A patient may have multiple medical records.

A doctor may create multiple medical records.

Medical records are associated directly with patients
and doctors rather than individual appointment IDs.

### 6.7 Bills Table

Table Name: bills

Purpose: Stores patient billing information and
payment status.

| Column | Data Type | Constraints |
|--------|-----------|-------------|
| id | INTEGER | Primary Key, Auto Increment |
| patient_id | INTEGER | NOT NULL, Foreign Key |
| amount | REAL | NOT NULL |
| payment_status | TEXT | NOT NULL, DEFAULT Pending |
| bill_date | TEXT | NOT NULL |

Foreign Key:

- patient_id references patients(id).

Supported application payment statuses:

- Pending
- Paid

The application validation layer rejects invalid,
negative and unsupported billing amounts.

Payment status validation is performed by the
application service layer.

Printable invoices are generated using existing
billing and patient records.

The system does not process online payments.

### 6.8 Audit Logs Table

Table Name: audit_logs

Purpose: Maintains traceability of system operations.

| Column | Data Type | Constraints |
|--------|-----------|-------------|
| id | INTEGER | Primary Key, Auto Increment |
| user_id | INTEGER | Nullable, Foreign Key |
| action | TEXT | NOT NULL |
| module | TEXT | NOT NULL |
| record_id | INTEGER | Nullable |
| description | TEXT | Nullable |
| timestamp | TEXT | NOT NULL |

Foreign Key:

- user_id references users(id).

Examples of recorded actions:

- CREATE
- UPDATE
- DELETE
- FAILED
- BACKUP

The module identifies the application component
associated with the recorded operation.

The record_id identifies the affected record.

Because record_id can refer to different tables,
it does not have a direct database foreign key.

Successful supported database operations and their
audit records are committed within the same transaction.

## 7. Entity Relationships

| Parent Table | Child Table | Relationship |
|--------------|-------------|--------------|
| users | audit_logs | One-to-Many |
| patients | appointments | One-to-Many |
| doctors | appointments | One-to-Many |
| doctors | doctor_working_hours | One-to-Many |
| patients | medical_records | One-to-Many |
| doctors | medical_records | One-to-Many |
| patients | bills | One-to-Many |

The users-to-audit_logs relationship is optional
on the audit record side because user_id is nullable.

Patients and doctors participate in a many-to-many
relationship through appointment records.

## 8. Entity Relationship Diagram

    USERS
      |
      +------< AUDIT_LOGS

    PATIENTS
      |
      +------< APPOINTMENTS >------ DOCTORS
      |                               |
      +------< MEDICAL_RECORDS >------+
      |                               |
      +------< BILLS                  |
                                      |
                       DOCTOR_WORKING_HOURS
                                      ^
                                      |
                                   DOCTORS

Each application table has an independent primary key.

Foreign keys establish relationships between
dependent records and their parent entities.

## 9. Database Normalization

The database follows relational normalization
principles to reduce unnecessary data duplication.

### First Normal Form (1NF)

- Tables have primary keys.
- Columns store individual field values.
- Repeating appointment and medical records are
  stored in separate tables.

### Second Normal Form (2NF)

- Each table uses a single-column primary key.
- Non-key attributes describe the associated entity.
- Patient and doctor information is stored separately
  from appointments and medical records.

### Third Normal Form (3NF)

The design aims to minimize transitive dependencies
by separating users, patients, doctors, appointments,
medical records, bills and schedules.

Formal normalization verification would require
a complete functional dependency analysis.

## 10. Database Integrity

### Entity Integrity

Every application table contains an integer primary
key that uniquely identifies its records.

### Referential Integrity

Foreign keys maintain relationships between
patients, doctors, users and dependent records.

SQLite foreign key enforcement must be enabled
on application database connections.

### Domain Integrity

Database-level constraints include:

- NOT NULL constraints.
- UNIQUE constraints.
- DEFAULT values.
- CHECK constraints.
- Primary keys.
- Foreign keys.

### Application-Level Integrity

Additional validation includes:

- Patient information validation.
- Duplicate patient detection.
- Appointment overlap prevention.
- Appointment status validation.
- Billing amount validation.
- Payment status validation.
- User role validation.

## 11. Database Indexing

No explicitly created SQL indexes were present in
the inspected database schema.

SQLite automatically maintains internal indexes
for applicable UNIQUE constraints, including:

- users.username
- patients.patient_code
- doctors.doctor_code
- doctor_working_hours (doctor_id, day_of_week)

INTEGER PRIMARY KEY columns use SQLite row identifiers.

Additional indexes may be introduced in future
versions if query performance requires optimization.

## 12. Transaction Management

The system uses SQLite transactions to maintain
database consistency.

The reliable operation workflow performs:

1. Permission verification.
2. Input validation.
3. Automatic database backup.
4. Database operation.
5. Transactional audit logging.
6. Transaction commit.

If the database operation or transactional audit
logging fails, the transaction is rolled back.

Failed operations are logged separately when possible.

## 13. Database Backup and Recovery

Automatic backups are created before supported
database write operations.

The backup mechanism uses the SQLite Backup API
rather than directly copying an active database file.

Backup features include:

- Unique backup filenames.
- Automatic backup creation.
- Manual administrator-triggered backups.
- Backup integrity verification.
- Restricted backup file permissions.
- Maintenance-level database restoration.

Backup restoration must be performed under
controlled maintenance conditions.

## 14. Database Security

Database security mechanisms include:

- Password hashing.
- Role-based access control.
- Parameterized SQL queries.
- Input validation.
- Restricted backup file permissions.
- Transaction rollback.
- Audit logging.

Runtime database files and backups should not be
committed to the public source code repository.

Only fictional patient data should be used during
academic demonstration.

## 15. Reliability Quality Goal Verification

| Quality Goal | Database Mechanism | Tests Passed |
|--------------|--------------------|--------------|
| Q01.1 Automatic Backup | SQLite Backup API | 4/4 |
| Q01.2 Audit Logging | Transactional audit records | 2/2 |
| Q01.3 Input Validation | Application validation and constraints | 7/7 |
| Q01.4 Error Recovery | Transaction rollback | 2/2 |
| Q01.5 Role-Based Access | Application permission verification | 4/4 |

Final recorded automated test results:

- Total tests: 45
- Passed tests: 45
- Failed tests: 0
- Test errors: 0
- Skipped tests: 0
- Test pass rate: 100%

## 16. Database Limitations

- SQLite is used for the current academic scope.
- Billing amounts use REAL rather than integer
  minor currency units.
- Some business rules are enforced by application
  validation rather than database constraints.
- No additional explicit performance indexes
  were present in the inspected schema.
- Backup retention is not automated.
- Off-site disaster recovery is not implemented.
- Production healthcare deployment requires
  additional security and privacy assessment.

## 17. Future Improvements

- Migration to PostgreSQL for larger deployments.
- Additional query performance indexes.
- Automated backup retention.
- Encrypted backup storage.
- Off-site disaster recovery.
- Stronger database-level business constraints.
- Improved financial data representation.
- Expanded database monitoring.

## 18. Conclusion

The MediCare HMS database provides structured
relational storage for hospital management operations.

The database consists of eight application tables
connected through primary and foreign keys.

Database constraints, application validation,
transaction management, automatic backups and audit
logging support the assigned Q01 reliability goals.

All five reliability goals passed their defined
automated verification criteria in the final
recorded test execution.
