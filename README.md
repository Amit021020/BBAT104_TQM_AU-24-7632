
# MediCare HMS — Hospital Management System

![Python](https://img.shields.io/badge/Python-3-blue)
![Flask](https://img.shields.io/badge/Framework-Flask-green)
![SQLite](https://img.shields.io/badge/Database-SQLite-blue)
![Tests](https://img.shields.io/badge/Tests-45%20Passed-brightgreen)
![Version](https://img.shields.io/badge/Version-1.0.0-orange)

## Project Overview

MediCare HMS is a web-based Hospital Management System
developed as part of the BBAT104 Total Quality Management
(TQM) academic project.

The system manages hospital operations while integrating
software reliability, data integrity, quality assurance,
and statistical quality control principles.

## Developer Information

- Name: Amit Suyal
- Roll Number: AU-24-7632
- University: Amrapali University
- Course: B.Tech
- Subject: BBAT104 — Total Quality Management
- Assigned Quality Attribute: Q01 — Reliability

## Key Features

### Patient Management

- Patient registration
- Patient information management
- Patient search
- Duplicate patient prevention
- Patient medical history

### Doctor Management

- Doctor registration and management
- Specialization management
- Doctor working hours
- Doctor availability management

### Appointment Management

- Appointment booking
- Dynamic appointment slot selection
- Appointment conflict prevention
- Appointment duration management
- Appointment status tracking

### Medical Records

- Patient diagnosis records
- Prescription management
- Consultation notes
- Medical record editing
- Patient consultation history

### Billing Management

- Patient bill generation
- Payment status management
- Billing statistics
- Printable patient invoices
- Browser-based PDF export

### System Administration

- Authentication
- Role-based access control
- System reliability dashboard
- Automatic and manual database backups
- Searchable audit logs
- Role permission visualization

## Technology Stack

| Component | Technology |
|-----------|------------|
| Programming Language | Python |
| Backend | Flask |
| Frontend | HTML, CSS, JavaScript |
| UI Framework | Bootstrap |
| Template Engine | Jinja2 |
| Database | SQLite |
| Testing | Pytest |
| Data Analysis | Pandas |
| Visualization | Matplotlib |
| Version Control | Git and GitHub |

## System Architecture

The application follows a layered architecture:

1. Presentation Layer
2. Flask Application Layer
3. Business Logic and Service Layer
4. Reliability Management Layer
5. Database Layer

The reliability management layer integrates permission
checks, input validation, automatic backups, transaction
recovery and audit logging.

## Q01 — Reliability Quality Goals

| ID | Quality Goal | Verification |
|----|--------------|--------------|
| Q01.1 | Automatic Backup | 4/4 tests passed |
| Q01.2 | Audit Logging | 2/2 tests passed |
| Q01.3 | Input Validation | 7/7 tests passed |
| Q01.4 | Error Recovery | 2/2 tests passed |
| Q01.5 | Role-Based Access | 4/4 tests passed |

### Automatic Backup

- SQLite native backup mechanism
- Automatic snapshots before supported write operations
- Manual backup creation
- Unique backup filenames
- Backup integrity verification

### Audit Logging

- Records successful database operations
- Records database operation failures when possible
- Tracks user IDs, record IDs and timestamps
- Atomic successful-operation audit logging

### Input Validation

- Required field validation
- Patient and billing data validation
- Appointment scheduling validation
- Invalid input rejection
- 
### Secure User Account Management

MediCare HMS provides administrator-controlled
account management for Doctor and Staff users.

- Administrator-controlled account creation
- Temporary password assignment
- Mandatory first-login password change
- Secure password hashing using Werkzeug
- Administrator-controlled password reset
- Account activation and deactivation
- Session invalidation after password changes
- Server-side role-based access control
- CSRF protection for account management forms
- Account activity audit logging
- Transaction rollback on operation failure
  
### Error Recovery

- Database transaction rollback
- Recovery from failed database operations
- Safe database error responses
- Prevention of misleading success records

### Role-Based Access Control

The system supports three user roles:

- Admin
- Doctor
- Staff

Permissions restrict access to authorized system
operations and administrative features.

## Project Structure

    BBAT104_TQM_AU-24-7632/
    ├── app/
    │   ├── database/
    │   ├── models/
    │   ├── routes/
    │   ├── services/
    │   ├── static/
    │   ├── templates/
    │   └── web.py
    ├── backups/
    ├── database/
    ├── docs/
    ├── logs/
    ├── scripts/
    ├── sqc/
    │   ├── quality_analysis.py
    │   ├── test_results.xml
    │   └── results/
    ├── tests/
    ├── create_admin.py
    ├── requirements.txt
    └── README.md

Runtime databases, backups and local environment files
are excluded from version control.

## Installation

Clone the repository:

    git clone https://github.com/Amit021020/BBAT104_TQM_AU-24-7632.git

Navigate to the project directory:

    cd BBAT104_TQM_AU-24-7632

Create and activate a virtual environment:

    python3 -m venv .venv
    source .venv/bin/activate

Install dependencies:

    python3 -m pip install -r requirements.txt

Create a local .env file containing a securely generated
FLASK_SECRET_KEY.

Initialize the database and create an administrator
account using the project initialization procedure.

See docs/USER_MANUAL.md for setup details.

Start the application:

    python3 -m app.web

Open the application:

    http://127.0.0.1:5000

## Automated Testing

Run the automated test suite:

    python3 -m pytest -v

### Final Recorded Test Results

| Metric | Result |
|--------|--------|
| Total Tests | 45 |
| Passed | 45 |
| Failed | 0 |
| Errors | 0 |
| Skipped | 0 |
| Test Pass Rate | 100% |
| Unsuccessful Test Rate | 0% |
| Summed Test Duration | 6.09 seconds |

These results represent the recorded test execution
and do not guarantee the absence of undiscovered defects.

## Statistical Quality Control

Generate the automated test report:

    python3 -m pytest -v --junitxml=sqc/test_results.xml

Run the quality analysis:

    python3 sqc/quality_analysis.py

The SQC program generates:

- Test result distribution
- Test pass rate analysis
- Module-wise test performance
- Reliability goal verification
- CSV quality metrics
- Pareto analysis when unsuccessful tests exist

### Automated Test Distribution

![Test Distribution](sqc/results/test_distribution.png)

### Module-wise Performance

![Module Performance](sqc/results/module_performance.png)

### Reliability Goal Verification

![Reliability Goals](sqc/results/reliability_goals.png)

## TQM Documentation

The docs directory contains:

- Software Requirements Specification
- System Architecture
- Database Design
- System Flowchart
- SIPOC Analysis
- Critical to Quality Tree
- Failure Mode and Effects Analysis
- Fishbone Analysis
- Pareto Analysis
- PDCA Cycle
- SQC Checksheet
- Defect Log
- User Manual
- Testing Report
- SQC Report

## Security and Limitations

- Password hashing
- Session-based authentication
- CSRF protection
- Role-based authorization
- Parameterized database queries
- Restricted backup file permissions

The application is intended for academic demonstration.

Production deployment would require additional security
assessment, privacy compliance, backup retention policies,
disaster recovery planning and scalability improvements.

Billing records represent manually recorded payment
statuses and do not process online transactions.

## Conclusion

MediCare HMS demonstrates the practical integration of
hospital management functionality with Total Quality
Management and software reliability principles.

All five assigned reliability quality goals have passed
their defined automated verification criteria.

## Author

Amit Suyal

B.Tech — Amrapali University
Roll No - 2410301002
GitHub: https://github.com/Amit021020
