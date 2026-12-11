import os
from functools import wraps
from app.services.appointment_service import get_all_appointments
from app.services.validation_service import validate_bill
from functools import wraps

from app.services.account_service import (
    create_managed_user,
    reset_user_password,
    change_own_password,
    set_user_status,
    get_managed_users,
)
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    abort,
)

from app.services.reliability_dashboard_service import (
    get_backup_details,
    get_reliability_statistics,
    get_filtered_audit_logs,
    get_audit_filter_options,
    get_role_permission_details,
)

from app.services.backup_service import create_backup
from app.services.audit_service import create_audit_log

from app.services.bill_service import (
    get_bill_details,
    get_billing_statistics,
)
from app.services.medical_record_service import (
    get_medical_record_details,
    get_medical_record_by_id,
    update_medical_record,
    get_patient_medical_history,
)
from app.services.medical_record_service import (
    create_medical_record,
)
from decimal import Decimal, InvalidOperation
from app.services.dashboard_service import get_dashboard_statistics
from app.services.appointment_service import change_appointment_status
from datetime import date
from flask import jsonify
from datetime import date, datetime
from app.services.doctor_schedule_service import get_available_slots
from app.services.patient_service import get_all_patients
from app.services.doctor_service import get_all_doctors
from app.services.appointment_service import create_appointment
from app.services.doctor_schedule_service import get_available_slots
from flask_wtf.csrf import CSRFProtect
from app.services.bill_service import (
    get_bill_by_id,
    mark_bill_as_paid,
)
from app.database.db import initialize_database, get_connection
from app.services.user_service import authenticate_user
from app.services.patient_service import (
    get_all_patients , 
    create_patient , 
    get_patient_by_id,
    update_patient,
    delete_patient)
from app.services.doctor_service import (
    get_all_doctors,
    get_doctor_by_id,
    create_doctor,
    update_doctor,
    delete_doctor,
)
from app.services.doctor_schedule_service import (
    get_doctor_schedule,
    save_doctor_schedule,
    get_available_slots,
)
from app.services.bill_service import create_bill
from dotenv import load_dotenv
from app.services.appointment_service import get_appointment_details
load_dotenv()
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ["FLASK_SECRET_KEY"]
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

csrf = CSRFProtect(app)

initialize_database()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))

        return view(*args, **kwargs)

    return wrapped
def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        if session.get("role") != "Admin":
            flash(
                "Administrator access required.",
                "danger",
            )
            return "Access denied.", 403

        return view(*args, **kwargs)

    return wrapped_view


@app.before_request
def load_current_user():

    if "user_id" not in session:
        return

    conn = get_connection()

    try:
        user = conn.execute(
            """
            SELECT id,
                   username,
                   role,
                   is_active,
                   must_change_password,
                   session_version
            FROM users
            WHERE id = ?
            """,
            (session["user_id"],),
        ).fetchone()

    finally:
        conn.close()

    # Reject deleted or inactive accounts
    if user is None or not user["is_active"]:

        session.clear()

        flash(
            "Your account is unavailable. Contact the administrator.",
            "danger",
        )

        return redirect(url_for("login"))

    # Reject expired or invalidated sessions
    if session.get("session_version") != user["session_version"]:

        session.clear()

        flash(
            "Your session has expired. Please log in again.",
            "warning",
        )

        return redirect(url_for("login"))

    # Refresh authenticated user information
    session["username"] = user["username"]
    session["role"] = user["role"]
    session["must_change_password"] = user["must_change_password"]

    # Enforce mandatory password change
    if user["must_change_password"]:

        allowed_endpoints = {
            "change_password",
            "logout",
            "static",
        }

        if request.endpoint not in allowed_endpoints:

            return redirect(
                url_for("change_password")
            )

    if "user_id" not in session:
        return

    conn = get_connection()

    try:
        user = conn.execute(
            """
            SELECT id, username, role, is_active
            FROM users
            WHERE id = ?
            """,
            (session["user_id"],),
        ).fetchone()

        if user is None or not user["is_active"]:
            session.clear()
            return

        session["username"] = user["username"]
        session["role"] = user["role"]

    finally:
        conn.close()



@app.route("/login", methods=["GET", "POST"])
def login():

    if "user_id" in session:

        if session.get("must_change_password"):
            return redirect(url_for("change_password"))

        return redirect(url_for("dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = authenticate_user(username, password)

        if user is None:

            flash(
                "Invalid username or password.",
                "error",
            )

        else:

            session.clear()

            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]

            session["must_change_password"] = (
                user["must_change_password"]
            )

            session["session_version"] = (
                user["session_version"]
            )

            if user["must_change_password"]:

                flash(
                    "Please change your temporary password "
                    "before accessing the application.",
                    "warning",
                )

                return redirect(
                    url_for("change_password")
                )

            return redirect(url_for("dashboard"))

    return render_template("login.html")

    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        user = authenticate_user(username, password)

        if user is None:
            flash("Invalid username or password.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]

            return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))



@app.route("/")
@login_required
def dashboard():
    conn = get_connection()

    try:
        stats = get_dashboard_statistics()

        tables = {
            "patients": "patients",
            "doctors": "doctors",
            "appointments": "appointments",
            "medical_records": "medical_records",
            "bills": "bills",
        }

        for key, table in tables.items():
            stats[key] = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

        recent_patients = conn.execute(
            """
            SELECT id, patient_code, name, age, gender, created_at
            FROM patients
            ORDER BY id DESC
            LIMIT 5
            """
        ).fetchall()

    finally:
        conn.close()

    return render_template(
        "dashboard.html",
        stats=stats,
        recent_patients=recent_patients,
    )


@app.route("/patients")
@login_required
def patients():
    if session.get("role") not in ("Admin", "Doctor", "Staff"):
        abort(403)

    records = get_all_patients(role=session["role"])

    if isinstance(records, dict):
        abort(403)

    print("PATIENT ROUTE EXECUTED")
    print("PATIENT COUNT:", len(records))
    print("CURRENT ROLE:", session.get("role"))

    return render_template("patients.html", patients=records)


@app.route("/patients/register", methods=["GET", "POST"])
@login_required
def register_patient():

    # Check permission before displaying or processing the form.
    if session.get("role") not in ("Admin", "Staff"):
        abort(403)

    if request.method == "POST":

        data = {
            "name": request.form.get("name", "").strip(),
            "age": request.form.get("age", "").strip(),
            "gender": request.form.get("gender", "").strip(),
            "blood_group": request.form.get("blood_group", "").strip(),
            "phone": request.form.get("phone", "").strip(),
            "address": request.form.get("address", "").strip(),
            "emergency_contact": request.form.get(
                "emergency_contact", ""
            ).strip(),
        }

        result = create_patient(
            data=data,
            role=session["role"],
            user_id=session["user_id"],
        )

        # The service returns an integer on success
        # and an error dictionary on failure.
        if isinstance(result, dict):
            message = result.get(
                "message", "Patient registration failed."
            )

            errors = result.get("errors", [])
            if errors:
                message += " " + " ".join(errors)

            flash(message, "danger")

        else:
            flash(
                f"Patient registered successfully! ID: {result}",
                "success",
            )

            return redirect(url_for("patients"))

    return render_template("register_patient.html")

# ------------------------------------------
# View Patient Details
# ------------------------------------------

@app.route("/patients/<int:patient_id>")
@login_required
def view_patient(patient_id):

    role = session.get("role")

    if role not in ("Admin", "Doctor", "Staff"):
        abort(403)

    patient = get_patient_by_id(
        patient_id,
        role=role,
    )

    if isinstance(patient, dict):
        abort(403)

    if patient is None:
        abort(404)

    return render_template(
        "view_patient.html",
        patient=patient,
    )


# ------------------------------------------
# Edit Patient
# ------------------------------------------

@app.route(
    "/patients/<int:patient_id>/edit",
    methods=["GET", "POST"],
)
@login_required
def edit_patient(patient_id):

    role = session.get("role")

    # The service performs the final permission check.
    if role not in ("Admin", "Staff"):
        abort(403)

    patient = get_patient_by_id(
        patient_id,
        role=role,
    )

    if patient is None:
        abort(404)

    if isinstance(patient, dict):
        abort(403)

    if request.method == "POST":

        data = {
            "name": request.form.get("name", "").strip(),
            "age": request.form.get("age", "").strip(),
            "gender": request.form.get("gender", "").strip(),
            "blood_group": request.form.get("blood_group", "").strip(),
            "phone": request.form.get("phone", "").strip(),
            "address": request.form.get("address", "").strip(),
            "emergency_contact": request.form.get(
                "emergency_contact", ""
            ).strip(),
        }

        result = update_patient(
            patient_id=patient_id,
            data=data,
            role=role,
            user_id=session["user_id"],
        )

        if isinstance(result, dict):
            flash(
                result.get(
                    "message",
                    "Patient update failed.",
                ),
                "danger",
            )

        elif result is False:
            flash("Patient not found.", "warning")

        else:
            flash(
                "Patient updated successfully.",
                "success",
            )
            return redirect(
                url_for("view_patient", patient_id=patient_id)
            )

    return render_template(
        "edit_patient.html",
        patient=patient,
    )


# ------------------------------------------
# Delete Patient
# ------------------------------------------

@app.route(
    "/patients/<int:patient_id>/delete",
    methods=["POST"],
)
@login_required
def remove_patient(patient_id):

    # Restrict deletion to Admin.
    if session.get("role") != "Admin":
        abort(403)

    result = delete_patient(
        patient_id=patient_id,
        role=session["role"],
        user_id=session["user_id"],
    )

    if isinstance(result, dict):
        flash(
            result.get(
                "message",
                "Patient deletion failed.",
            ),
            "danger",
        )

    elif result is False:
        flash("Patient not found.", "warning")

    else:
        flash(
            "Patient deleted successfully.",
            "success",
        )

    return redirect(url_for("patients"))


@app.route("/doctors")
@login_required
def doctors():
    role = session.get("role")

    if role not in ("Admin", "Doctor", "Staff"):
        abort(403)

    records = get_all_doctors(role=role)

    if isinstance(records, dict):
        abort(403)

    return render_template(
        "doctors.html",
        doctors=records,
    )


@app.route("/doctors/register", methods=["GET", "POST"])
@login_required
def register_doctor():
    role = session.get("role")

    if role != "Admin":
        abort(403)

    if request.method == "POST":
        from uuid import uuid4

        data = {
            "doctor_code": f"TMP-{uuid4().hex}",
            "name": request.form.get("name", "").strip(),
            "specialization": request.form.get(
                "specialization", ""
            ).strip(),
            "department": request.form.get(
                "department", ""
            ).strip(),
            "phone": request.form.get("phone", "").strip(),
            "email": request.form.get("email", "").strip(),
        }

        result = create_doctor(
            data=data,
            role=role,
            user_id=session["user_id"],
        )

        if isinstance(result, dict):
            message = result.get(
                "message", "Doctor registration failed."
            )

            errors = result.get("errors", [])

            if errors:
                message += " " + " ".join(errors)

            flash(message, "danger")

        else:
            flash(
                f"Doctor registered successfully! ID: {result}",
                "success",
            )

            return redirect(url_for("doctors"))

    return render_template("register_doctor.html")

@app.route("/doctors/<int:doctor_id>")
@login_required
def view_doctor(doctor_id):
    role = session.get("role")

    if role not in ("Admin", "Doctor", "Staff"):
        abort(403)

    doctor = get_doctor_by_id(doctor_id, role=role)

    if isinstance(doctor, dict):
        abort(403)

    if doctor is None:
        abort(404)

    return render_template(
        "view_doctor.html",
        doctor=doctor,
    )


@app.route("/doctors/<int:doctor_id>/edit", methods=["GET", "POST"])
@login_required
def edit_doctor(doctor_id):
    role = session.get("role")

    if role != "Admin":
        abort(403)

    doctor = get_doctor_by_id(doctor_id, role=role)

    if isinstance(doctor, dict):
        abort(403)

    if doctor is None:
        abort(404)

    if request.method == "POST":
        data = {
            "doctor_code": doctor["doctor_code"],
            "name": request.form.get("name", "").strip(),
            "specialization": request.form.get(
                "specialization", ""
            ).strip(),
            "department": request.form.get(
                "department", ""
            ).strip(),
            "phone": request.form.get("phone", "").strip(),
            "email": request.form.get("email", "").strip(),
        }

        result = update_doctor(
            doctor_id=doctor_id,
            data=data,
            role=role,
            user_id=session["user_id"],
        )

        if isinstance(result, dict):
            message = result.get(
                "message", "Doctor update failed."
            )
            errors = result.get("errors", [])

            if errors:
                message += " " + " ".join(errors)

            flash(message, "danger")

        elif result is False:
            flash("Doctor not found.", "warning")

        else:
            flash("Doctor updated successfully.", "success")

            return redirect(
                url_for("view_doctor", doctor_id=doctor_id)
            )

    return render_template(
        "edit_doctor.html",
        doctor=doctor,
    )


@app.route("/doctors/<int:doctor_id>/delete", methods=["POST"])
@login_required
def remove_doctor(doctor_id):
    if session.get("role") != "Admin":
        abort(403)

    result = delete_doctor(
        doctor_id=doctor_id,
        role=session["role"],
        user_id=session["user_id"],
    )

    if isinstance(result, dict):
        flash(
            result.get("error")
            or result.get("message", "Doctor deletion failed."),
            "danger",
        )

    elif result is False:
        flash("Doctor not found.", "warning")

    else:
        flash("Doctor deleted successfully.", "success")

    return redirect(url_for("doctors"))

@app.route(
    "/doctors/<int:doctor_id>/schedule",
    methods=["GET", "POST"],
)
@login_required
def doctor_schedule(doctor_id):
    if session.get("role") != "Admin":
        abort(403)

    doctor = get_doctor_by_id(
        doctor_id,
        role=session["role"],
    )

    if doctor is None:
        abort(404)

    if isinstance(doctor, dict):
        abort(403)

    if request.method == "POST":
        result = save_doctor_schedule(
            doctor_id=doctor_id,
            day_of_week=request.form.get("day_of_week"),
            start_time=request.form.get("start_time", ""),
            end_time=request.form.get("end_time", ""),
            is_active=request.form.get("is_active") == "on",
            role=session["role"],
            user_id=session["user_id"],
        )

        flash(
            result["message"],
            "success" if result["success"] else "danger",
        )

        if result["success"]:
            return redirect(
                url_for("doctor_schedule", doctor_id=doctor_id)
            )

    schedule = get_doctor_schedule(doctor_id)

    return render_template(
        "doctor_schedule.html",
        doctor=doctor,
        schedule=schedule,
    )


@app.route("/appointments")
@login_required
def appointments():
    role = session.get("role")

    if role not in ("Admin", "Doctor", "Staff"):
        abort(403)

    search = request.args.get("search", "").strip()
    status = request.args.get("status", "").strip()

    allowed_statuses = {
        "",
        "Scheduled",
        "In Progress",
        "Completed",
        "Cancelled",
    }

    if status not in allowed_statuses:
        abort(400)

    appointment_records = get_appointment_details(
        role=role,
        search=search,
        status=status,
    )

    if isinstance(appointment_records, dict):
        flash(
            appointment_records.get(
                "message",
                "Unable to load appointments.",
            ),
            "danger",
        )
        appointment_records = []

    return render_template(
        "appointments.html",
        appointments=appointment_records,
        search=search,
        selected_status=status,
    )

@app.route("/appointments/book", methods=["GET", "POST"])
@login_required
def book_appointment():
    role = session.get("role")

    if role not in ("Admin", "Doctor", "Staff"):
        abort(403)

    patients = get_all_patients(role=role)
    doctors = get_all_doctors(role=role)

    if isinstance(patients, dict) or isinstance(doctors, dict):
        flash("Unable to load patients or doctors.", "danger")
        return redirect(url_for("appointments"))

    if request.method == "POST":
        try:
            patient_id = int(request.form.get("patient_id", ""))
            doctor_id = int(request.form.get("doctor_id", ""))
            appointment_date = request.form.get(
                "appointment_date", ""
            )
            appointment_time = request.form.get(
                "appointment_time", ""
            )
            duration = int(
                request.form.get("duration_minutes", "30")
            )
            reason = request.form.get("reason", "").strip()

            if duration not in (30, 60):
                raise ValueError("Invalid appointment duration.")

            
            if date.fromisoformat(appointment_date) < date.today():
                raise ValueError(
                    "Cannot book appointments in the past."
                )

            # Prevent booking appointments at past times
            appointment_start = datetime.strptime(
                f"{appointment_date} {appointment_time}",
                "%Y-%m-%d %H:%M"
            )

            if appointment_start <= datetime.now():
                raise ValueError(
                    "Cannot book an appointment in the past."
                )

            # Check available slots
            available_slots = get_available_slots(
                doctor_id,
                appointment_date,
                duration,
            )

            if appointment_time not in available_slots:
                raise ValueError(
                    "Selected appointment slot is unavailable."
                )

           
            result = create_appointment(
                {
                    "patient_id": patient_id,
                    "doctor_id": doctor_id,
                    "appointment_date": appointment_date,
                    "appointment_time": appointment_time,
                    "duration_minutes": duration,
                    "reason": reason,
                    "status": "Scheduled",
                },
                role=role,
                user_id=session.get("user_id"),
            )

            if isinstance(result, dict):
                if not result.get("success"):
                    raise ValueError(
                        result.get(
                            "error",
                            result.get(
                                "message", "Appointment booking failed."
                            ),
                        )
                    )

            elif not isinstance(result, int):
                raise ValueError("Appointment booking failed.")

            flash(
                "Appointment booked successfully!",
                "success",
            )
            return redirect(url_for("appointments"))

        except (ValueError, TypeError) as error:
            flash(str(error), "danger")

    return render_template(
        "book_appointment.html",
        patients=patients,
        doctors=doctors,
        today=date.today().isoformat(),
    )

@app.route("/api/appointments/available-slots")
@login_required
def available_appointment_slots():
    role = session.get("role")

    if role not in ("Admin", "Doctor", "Staff"):
        abort(403)

    try:
        doctor_id = int(request.args.get("doctor_id", ""))
        appointment_date = request.args.get("date", "")
        duration = int(request.args.get("duration", "30"))

        if duration not in (30, 60):
            raise ValueError("Invalid duration.")

        selected_date = date.fromisoformat(appointment_date)

        if selected_date < date.today():
            raise ValueError("Cannot select a past date.")

        slots = get_available_slots(
            doctor_id=doctor_id,
            appointment_date=appointment_date,
            duration_minutes=duration,
        )

        # Exclude times that have already passed today.
        if selected_date == date.today():
            current_time = datetime.now().strftime("%H:%M")
            slots = [
                slot for slot in slots
                if slot > current_time
            ]

        return jsonify({
            "success": True,
            "slots": slots,
        })

    except (ValueError, TypeError) as error:
        return jsonify({
            "success": False,
            "message": str(error),
            "slots": [],
        }), 400

@app.route(
    "/appointments/<int:appointment_id>/status",
    methods=["POST"]
)
@login_required
def update_appointment_status(appointment_id):
    role = session.get("role")

    if role not in ("Admin", "Doctor", "Staff"):
        abort(403)

    new_status = request.form.get("status", "")

    result = change_appointment_status(
        appointment_id=appointment_id,
        new_status=new_status,
        role=role,
        user_id=session.get("user_id"),
    )

    if result["success"]:
        flash("Appointment status updated.", "success")
    else:
        flash(
            result.get("error")
            or result.get("message", "Status update failed."),
            "danger",
        )

    return redirect(url_for("appointments"))

@app.route("/medical-records")
@login_required
def medical_records():
    role = session.get("role")

    if role not in ("Admin", "Doctor"):
        abort(403)

    search = request.args.get("search", "").strip()

    records = get_medical_record_details(
        role=role,
        search=search,
    )

    if isinstance(records, dict):
        flash(
            records.get("message", "Unable to load medical records."),
            "danger",
        )
        records = []

    return render_template(
        "medical_records.html",
        records=records,
        search=search,
    )

@app.route("/medical-records/add", methods=["GET", "POST"])
@login_required
def add_medical_record():
    role = session.get("role")

    if role not in ("Admin", "Doctor"):
        abort(403)

    patients = get_all_patients(role=role)
    doctors = get_all_doctors(role=role)

    if isinstance(patients, dict) or isinstance(doctors, dict):
        flash(
            "Unable to load patients or doctors.",
            "danger",
        )
        return redirect(url_for("medical_records"))

    if request.method == "POST":

        try:
            patient_id = int(request.form.get("patient_id", ""))
            doctor_id = int(request.form.get("doctor_id", ""))

        except (ValueError, TypeError):
            flash(
                "Please select a valid patient and doctor.",
                "danger",
            )
            return redirect(url_for("add_medical_record"))

        diagnosis = request.form.get("diagnosis", "").strip()
        prescription = request.form.get("prescription", "").strip()
        notes = request.form.get("notes", "").strip()
        record_date = request.form.get("record_date", "").strip()

        if not diagnosis:
            flash("Diagnosis is required.", "danger")
            return redirect(url_for("add_medical_record"))

        try:
            selected_date = date.fromisoformat(record_date)
        except ValueError:
            flash("Invalid record date.", "danger")
            return redirect(url_for("add_medical_record"))

        if selected_date > date.today():
            flash(
                "Medical record date cannot be in the future.",
                "danger",
            )
            return redirect(url_for("add_medical_record"))

        valid_patient_ids = {patient["id"] for patient in patients}
        valid_doctor_ids = {doctor["id"] for doctor in doctors}

        if (
            patient_id not in valid_patient_ids
            or doctor_id not in valid_doctor_ids
        ):
            flash(
                "Selected patient or doctor does not exist.",
                "danger",
            )
            return redirect(url_for("add_medical_record"))

        data = {
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "diagnosis": diagnosis,
            "prescription": prescription,
            "notes": notes,
            "record_date": record_date,
        }

        result = create_medical_record(
            data=data,
            role=role,
            user_id=session.get("user_id"),
        )

        if isinstance(result, dict):
            flash(
                result.get("error")
                or result.get("message")
                or "Unable to create medical record.",
                "danger",
            )
            return redirect(url_for("add_medical_record"))

        if not isinstance(result, int) or isinstance(result, bool):
            flash(
                "Medical record creation returned an unexpected result.",
                "danger",
            )
            return redirect(url_for("add_medical_record"))

        flash(
            "Medical record created successfully.",
            "success",
        )

        return redirect(url_for("medical_records"))

    return render_template(
        "add_medical_record.html",
        patients=patients,
        doctors=doctors,
        today=date.today().isoformat(),
    )

@app.route("/medical-records/<int:record_id>")
@login_required
def view_medical_record(record_id):
    role = session.get("role")

    if role not in ("Admin", "Doctor"):
        abort(403)

    record = get_medical_record_by_id(
        record_id,
        role=role,
    )

    if isinstance(record, dict):
        abort(403)

    if record is None:
        abort(404)

    return render_template(
        "view_medical_record.html",
        record=record,
    )

@app.route(
    "/medical-records/<int:record_id>/edit",
    methods=["GET", "POST"],
)
@login_required
def edit_medical_record(record_id):
    role = session.get("role")

    if role not in ("Admin", "Doctor"):
        abort(403)

    record = get_medical_record_by_id(
        record_id,
        role=role,
    )

    if isinstance(record, dict):
        abort(403)

    if record is None:
        abort(404)

    if request.method == "POST":

        diagnosis = request.form.get("diagnosis", "").strip()
        prescription = request.form.get("prescription", "").strip()
        notes = request.form.get("notes", "").strip()

        if not diagnosis:
            flash("Diagnosis is required.", "danger")
            return redirect(
                url_for(
                    "edit_medical_record",
                    record_id=record_id,
                )
            )

        if (
            len(diagnosis) > 2000
            or len(prescription) > 5000
            or len(notes) > 5000
        ):
            flash("One or more fields are too long.", "danger")
            return redirect(
                url_for(
                    "edit_medical_record",
                    record_id=record_id,
                )
            )

        data = {
            "patient_id": record["patient_id"],
            "doctor_id": record["doctor_id"],
            "record_date": record["record_date"],
            "diagnosis": diagnosis,
            "prescription": prescription,
            "notes": notes,
        }

        result = update_medical_record(
            record_id=record_id,
            data=data,
            role=role,
            user_id=session.get("user_id"),
        )

        if isinstance(result, dict):
            flash(
                result.get("error")
                or result.get("message")
                or "Unable to update medical record.",
                "danger",
            )

        elif result is True:
            flash(
                "Medical record updated successfully.",
                "success",
            )

            return redirect(
                url_for(
                    "view_medical_record",
                    record_id=record_id,
                )
            )

        else:
            flash(
                "Medical record was not updated.",
                "warning",
            )

        return redirect(
            url_for(
                "edit_medical_record",
                record_id=record_id,
            )
        )

    return render_template(
        "edit_medical_record.html",
        record=record,
    )

@app.route("/patients/<int:patient_id>/medical-history")
@login_required
def patient_medical_history(patient_id):
    role = session.get("role")

    if role not in ("Admin", "Doctor"):
        abort(403)

    connection = get_connection()

    try:
        patient = connection.execute(
            """
            SELECT id, name
            FROM patients
            WHERE id = ?
            """,
            (patient_id,),
        ).fetchone()
    finally:
        connection.close()

    if patient is None:
        abort(404)

    history = get_patient_medical_history(
        patient_id=patient_id,
        role=role,
    )

    if isinstance(history, dict):
        abort(403)

    return render_template(
        "patient_medical_history.html",
        patient=patient,
        history=history,
    )

@app.route("/bills")
@login_required
def bills():
    role = session.get("role")

    if role not in ("Admin", "Staff"):
        abort(403)

    search = request.args.get("search", "").strip()
    status = request.args.get("status", "").strip()

    allowed_statuses = {"", "Pending", "Paid"}

    if status not in allowed_statuses:
        abort(400)

    bill_records = get_bill_details(
        role=role,
        search=search,
        status=status,
    )

    stats = get_billing_statistics(role=role)

    if isinstance(bill_records, dict):
        abort(403)

    if stats.get("success") is False:
        abort(403)

    return render_template(
        "bills.html",
        bills=bill_records,
        stats=stats,
        search=search,
        selected_status=status,
    )

@app.route("/bills/create", methods=["GET", "POST"])
@login_required
def generate_bill():

    role = session.get("role")

    if role not in ("Admin", "Staff"):
        abort(403)

    patients = get_all_patients(role=role)

    if isinstance(patients, dict):
        abort(403)

    form_data = {
        "patient_id": "",
        "amount": "",
        "payment_status": "Pending",
        "bill_date": date.today().isoformat(),
    }

    if request.method == "POST":

        form_data = {
            "patient_id": request.form.get(
                "patient_id", ""
            ).strip(),

            "amount": request.form.get(
                "amount", ""
            ).strip(),

            "payment_status": request.form.get(
                "payment_status", ""
            ).strip(),

            "bill_date": request.form.get(
                "bill_date", ""
            ).strip(),
        }

        errors = validate_bill(form_data)

        if not errors:

            patient_id = int(form_data["patient_id"])

            valid_patient_ids = {
                patient["id"]
                for patient in patients
            }

            if patient_id not in valid_patient_ids:
                errors.append(
                    "Selected patient does not exist."
                )

        if errors:

            for error in errors:
                flash(error, "danger")

        else:

            data = {
                "patient_id": patient_id,

                "amount": float(
                    Decimal(form_data["amount"])
                ),

                "payment_status": form_data[
                    "payment_status"
                ],

                "bill_date": form_data["bill_date"],
            }

            result = create_bill(
                data=data,
                role=role,
                user_id=session.get("user_id"),
            )

            if isinstance(result, dict):

                flash(
                    result.get("message")
                    or "Unable to generate bill.",
                    "danger",
                )

            elif type(result) is int and result > 0:

                flash(
                    f"Bill #{result} generated successfully.",
                    "success",
                )

                return redirect(url_for("bills"))

            else:

                flash(
                    "Bill generation failed.",
                    "danger",
                )

    return render_template(
        "generate_bill.html",
        patients=patients,
        form_data=form_data,
        today=date.today().isoformat(),
    )

@app.route("/bills/<int:bill_id>")
@login_required
def view_bill(bill_id):

    role = session.get("role")

    if role not in ("Admin", "Staff"):
        abort(403)

    bill = get_bill_by_id(
        bill_id=bill_id,
        role=role,
    )

    if isinstance(bill, dict):
        abort(403)

    if bill is None:
        abort(404)

    return render_template(
        "view_bill.html",
        bill=bill,
    )


@app.route("/bills/<int:bill_id>/pay", methods=["POST"])
@login_required
def pay_bill(bill_id):

    role = session.get("role")

    if role not in ("Admin", "Staff"):
        abort(403)

    bill = get_bill_by_id(
        bill_id=bill_id,
        role=role,
    )

    if isinstance(bill, dict):
        abort(403)

    if bill is None:
        abort(404)

    if bill["payment_status"] == "Paid":

        flash(
            "This bill has already been marked as paid.",
            "warning",
        )

        return redirect(
            url_for("view_bill", bill_id=bill_id)
        )

    if bill["payment_status"] != "Pending":

        flash(
            "Invalid payment status transition.",
            "danger",
        )

        return redirect(
            url_for("view_bill", bill_id=bill_id)
        )

    result = mark_bill_as_paid(
        bill_id=bill_id,
        role=role,
        user_id=session.get("user_id"),
    )

    if isinstance(result, dict):

        flash(
            result.get("message")
            or "Unable to update payment status.",
            "danger",
        )

    elif result is True:

        flash(
            f"Bill #{bill_id} marked as paid successfully.",
            "success",
        )

    else:

        flash(
            "Payment status was not updated. "
            "The bill may have already been paid.",
            "warning",
        )

    return redirect(
        url_for("view_bill", bill_id=bill_id)
    )

@app.route("/bills/<int:bill_id>/invoice")
@login_required
def print_invoice(bill_id):

    role = session.get("role")

    if role not in ("Admin", "Staff"):
        abort(403)

    bill = get_bill_by_id(
        bill_id=bill_id,
        role=role,
    )

    if isinstance(bill, dict):
        abort(403)

    if bill is None:
        abort(404)

    return render_template(
        "invoice.html",
        bill=bill,
    )

@app.route("/admin/reliability")
@login_required
def reliability_dashboard():

    role = session.get("role")

    if role != "Admin":
        abort(403)

    stats = get_reliability_statistics(role)

    backups = get_backup_details(role)

    logs = get_filtered_audit_logs(
        role=role,
        limit=10,
    )

    roles = get_role_permission_details(role)

    return render_template(
        "reliability_dashboard.html",
        stats=stats,
        backups=backups[:10],
        logs=logs,
        roles=roles,
    )


@app.route("/admin/backups")
@login_required
def manage_backups():

    role = session.get("role")

    if role != "Admin":
        abort(403)

    backups = get_backup_details(role)

    return render_template(
        "manage_backups.html",
        backups=backups,
    )


@app.route("/admin/backups/create", methods=["POST"])
@login_required
def create_manual_backup():

    if session.get("role") != "Admin":
        abort(403)

    try:

        backup_path = create_backup()

    except Exception:

        app.logger.exception(
            "Manual database backup failed."
        )

        flash(
            "Database backup failed.",
            "danger",
        )

        return redirect(
            url_for("manage_backups")
        )

    try:

        create_audit_log(
            action="BACKUP",
            module="system",
            description=(
                f"Manual backup created: "
                f"{backup_path.name}"
            ),
            user_id=session.get("user_id"),
        )

    except Exception:

        app.logger.exception(
            "Backup created but audit logging failed."
        )

        flash(
            "Backup created, but audit logging failed.",
            "warning",
        )

    else:

        flash(
            "Database backup created successfully.",
            "success",
        )

    return redirect(
        url_for("manage_backups")
    )


@app.route("/admin/audit-logs")
@login_required
def audit_logs():

    role = session.get("role")

    if role != "Admin":
        abort(403)

    module = request.args.get(
        "module", ""
    ).strip()

    action = request.args.get(
        "action", ""
    ).strip()

    search = request.args.get(
        "search", ""
    ).strip()

    options = get_audit_filter_options(role)

    logs = get_filtered_audit_logs(
        role=role,
        module=module,
        action=action,
        search=search,
        limit=100,
    )

    return render_template(
        "audit_logs.html",
        logs=logs,
        options=options,
        selected_module=module,
        selected_action=action,
        search=search,
    )
@app.route("/users", methods=["GET"])
@login_required
@admin_required
def manage_users():

    try:
        users = get_managed_users(
            session["user_id"]
        )

        return render_template(
            "users.html",
            users=users,
        )

    except PermissionError:
        return "Access denied.", 403
@app.route("/users/create", methods=["POST"])
@login_required
@admin_required
def create_user_account():

    data = {
        "username": request.form.get(
            "username", ""
        ).strip(),

        "password": request.form.get(
            "password", ""
        ),

        "role": request.form.get(
            "role", ""
        ),
    }

    try:
        create_managed_user(
            session["user_id"],
            data,
        )

        flash(
            "User account created successfully. "
            "Password change is required on first login.",
            "success",
        )

    except ValueError as error:
        flash(str(error), "danger")

    except PermissionError:
        return "Access denied.", 403

    except Exception:
        app.logger.exception(
            "Account creation failed"
        )
        flash(
            "Unable to create user account.",
            "danger",
        )

    return redirect(url_for("manage_users"))
@app.route(
    "/users/<int:user_id>/reset-password",
    methods=["POST"],
)
@login_required
@admin_required
def reset_account_password(user_id):

    temporary_password = request.form.get(
        "temporary_password", ""
    )

    try:
        reset_user_password(
            session["user_id"],
            user_id,
            temporary_password,
        )

        flash(
            "Password reset successfully. "
            "The user must change it on next login.",
            "success",
        )

    except ValueError as error:
        flash(str(error), "danger")

    except PermissionError:
        return "Access denied.", 403

    except Exception:
        app.logger.exception(
            "Password reset failed"
        )
        flash(
            "Unable to reset password.",
            "danger",
        )

    return redirect(url_for("manage_users"))
@app.route(
    "/users/<int:user_id>/status",
    methods=["POST"],
)
@login_required
@admin_required
def update_account_status(user_id):

    try:
        is_active = int(
            request.form.get("is_active", "")
        )

        set_user_status(
            session["user_id"],
            user_id,
            is_active,
        )

        message = (
            "Account activated successfully."
            if is_active
            else "Account deactivated successfully."
        )

        flash(message, "success")

    except ValueError as error:
        flash(str(error), "danger")

    except PermissionError:
        return "Access denied.", 403

    except Exception:
        app.logger.exception(
            "Account status update failed"
        )
        flash(
            "Unable to update account status.",
            "danger",
        )

    return redirect(url_for("manage_users"))
@app.route(
    "/change-password",
    methods=["GET", "POST"],
)
@login_required
def change_password():

    if request.method == "POST":

        current_password = request.form.get(
            "current_password", ""
        )

        new_password = request.form.get(
            "new_password", ""
        )

        confirm_password = request.form.get(
            "confirm_password", ""
        )

        try:
            change_own_password(
                session["user_id"],
                current_password,
                new_password,
                confirm_password,
            )

            session.clear()

            flash(
                "Password changed successfully. "
                "Please log in with your new password.",
                "success",
            )

            return redirect(url_for("login"))

        except ValueError as error:
            flash(str(error), "danger")

        except PermissionError:
            session.clear()

            return redirect(url_for("login"))

        except Exception:
            app.logger.exception(
                "Password change failed"
            )

            flash(
                "Unable to change password.",
                "danger",
            )

    return render_template(
        "change_password.html"
    )
if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1")
