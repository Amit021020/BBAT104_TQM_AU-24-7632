import re
from decimal import Decimal, InvalidOperation
from datetime import date

def validate_required(data, fields):
    errors = []

    for field in fields:
        value = data.get(field)

        if value is None or str(value).strip() == "":
            errors.append(f"{field} is required.")

    return errors



def validate_patient(data):
    """Validate patient information before registration or update."""
    errors = []

    # Patient ID and patient_code are generated automatically.
    errors.extend(
        validate_required(
            data,
            ["name", "age", "gender"],
        )
    )

    if "age" in data:
        try:
            age = int(data["age"])

            if age < 0 or age > 120:
                errors.append("Age must be between 0 and 120.")

        except (TypeError, ValueError):
            errors.append("Age must be a valid number.")

    if data.get("phone"):
        if not re.fullmatch(r"\d{10}", str(data["phone"])):
            errors.append("Phone number must contain 10 digits.")

    if data.get("emergency_contact"):
        if not re.fullmatch(
            r"\d{10}",
            str(data["emergency_contact"]),
        ):
            errors.append(
                "Emergency contact must contain 10 digits."
            )

    return errors


def validate_doctor(data):
    errors = []

    errors.extend(
        validate_required(
            data,
            ["doctor_code", "name", "specialization", "department"],
        )
    )

    if data.get("phone"):
        if not re.fullmatch(r"\d{10}", str(data["phone"])):
            errors.append("Phone number must contain 10 digits.")

    if data.get("email"):
        if not re.fullmatch(
            r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
            str(data["email"]),
        ):
            errors.append("Invalid email address.")

    return errors


def validate_appointment(data):
    errors = []

    errors.extend(
        validate_required(
            data,
            [
                "patient_id",
                "doctor_id",
                "appointment_date",
                "appointment_time",
            ],
        )
    )

    return errors


def validate_medical_record(data):
    errors = []

    errors.extend(
        validate_required(
            data,
            [
                "patient_id",
                "doctor_id",
                "diagnosis",
                "record_date",
            ],
        )
    )

    return errors



def validate_bill(data):
    """Validate patient billing information."""

    errors = []

    errors.extend(
        validate_required(
            data,
            ["patient_id", "amount", "bill_date"],
        )
    )

    # Validate patient ID
    if "patient_id" in data:
        try:
            patient_id = int(str(data["patient_id"]))

            if patient_id <= 0:
                errors.append("Invalid patient ID.")

        except (TypeError, ValueError):
            errors.append("Patient ID must be a valid integer.")

    # Validate amount
    if "amount" in data:
        try:
            amount = Decimal(str(data["amount"]))

            if not amount.is_finite():
                errors.append("Bill amount must be a finite number.")

            elif amount < 0:
                errors.append("Bill amount cannot be negative.")

            elif amount > Decimal("999999999.99"):
                errors.append("Bill amount exceeds the allowed limit.")

            elif amount != amount.quantize(Decimal("0.01")):
                errors.append(
                    "Bill amount cannot have more than two decimal places."
                )

        except (InvalidOperation, TypeError, ValueError):
            errors.append("Bill amount must be a valid number.")

    # Validate payment status
    allowed_statuses = {"Pending", "Paid"}

    payment_status = data.get("payment_status", "Pending")

    if payment_status not in allowed_statuses:
        errors.append("Invalid payment status.")

    # Validate bill date
    if data.get("bill_date"):
        try:
            bill_date = date.fromisoformat(
                str(data["bill_date"])
            )

            if bill_date > date.today():
                errors.append(
                    "Bill date cannot be in the future."
                )

        except (TypeError, ValueError):
            errors.append(
                "Bill date must be a valid date."
            )

    return errors


def validate_user(data):
    errors = []

    errors.extend(
        validate_required(
            data,
            ["username", "password", "role"],
        )
    )

    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")
    role = data.get("role")

    if username:
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,50}", username):
            errors.append(
                "Username must contain 3-50 valid characters."
            )

    if password:
        if len(password) < 8:
            errors.append(
                "Password must contain at least 8 characters."
            )

        if len(password) > 128:
            errors.append("Password is too long.")

    if role not in {"Admin", "Doctor", "Staff"}:
        errors.append("Invalid user role.")

    return errors
    errors = []

    errors.extend(
        validate_required(
            data,
            ["username", "password", "role"],
        )
    )

    if data.get("username"):
        if len(str(data["username"])) < 3:
            errors.append(
                "Username must contain at least 3 characters."
            )

    if data.get("password"):
        if len(str(data["password"])) < 6:
            errors.append(
                "Password must contain at least 6 characters."
            )

    return errors