"""Q01 Poka-Yoke input validators preventing invalid data at the entry boundary."""

from __future__ import annotations

import re
from datetime import date, datetime

from app.services.exceptions import ValidationError

PHONE_RE = re.compile(r"^[6-9]\d{9}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,32}$")
ABHA_RE = re.compile(r"^\d{2}-\d{4}-\d{4}-\d{4}$|^\d{14}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
ICD_RE = re.compile(r"^[A-Z]\d{2}(\.\d{1,2})?$")
UHID_RE = re.compile(r"^UHID-\d{4}-\d{5}$")

VALID_GENDERS = {"Male", "Female", "Other"}
VALID_BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}
VALID_VISIT_TYPES = {"OPD", "FOLLOW_UP", "WALK_IN"}
VALID_PAYMENT_MODES = {"CASH", "UPI", "CARD"}
VALID_SEVERITIES = {"Low", "Medium", "High", "Critical"}
VALID_FISHBONE_BRANCHES = {"People", "Process", "Software Code", "Infrastructure"}


def normalize_spaces(value: str | None) -> str:
    return " ".join((value or "").strip().split())


def require_text(value: str | None, field: str, *, min_len: int = 1, max_len: int = 200) -> str:
    cleaned = normalize_spaces(value)
    if len(cleaned) < min_len:
        raise ValidationError(f"{field} is required (minimum {min_len} characters).", field_errors={field: "Required"})
    if len(cleaned) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters.", field_errors={field: "Too long"})
    return cleaned


def validate_phone(raw: str | None, field: str = "phone") -> str:
    digits = re.sub(r"[\s\-()]+", "", raw or "")
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    if not PHONE_RE.match(digits):
        raise ValidationError(
            "Enter a valid 10-digit Indian mobile number starting with 6–9.",
            field_errors={field: "Invalid 10-digit mobile number"},
        )
    return digits


def validate_email(raw: str | None, *, required: bool = False) -> str | None:
    cleaned = (raw or "").strip().lower()
    if not cleaned:
        if required:
            raise ValidationError("Email address is required.", field_errors={"email": "Required"})
        return None
    if not EMAIL_RE.match(cleaned) or len(cleaned) > 120:
        raise ValidationError("Enter a valid email address.", field_errors={"email": "Invalid format"})
    return cleaned


def validate_username(raw: str | None) -> str:
    cleaned = (raw or "").strip().lower()
    if not USERNAME_RE.match(cleaned):
        raise ValidationError(
            "Username must be 3–32 characters using letters, digits, dot, hyphen, or underscore.",
            field_errors={"username": "Invalid username"},
        )
    return cleaned


def validate_password(raw: str | None) -> str:
    pwd = raw or ""
    if len(pwd) < 8:
        raise ValidationError("Password must be at least 8 characters long.", field_errors={"password": "Too short"})
    if not (re.search(r"[A-Za-z]", pwd) and re.search(r"\d", pwd)):
        raise ValidationError(
            "Password must include both letters and digits.",
            field_errors={"password": "Weak password"},
        )
    return pwd


def validate_abha(raw: str | None) -> str | None:
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    if not ABHA_RE.match(cleaned):
        raise ValidationError(
            "Optional ABHA ID must be 14 digits (XXXXXXXXXXXXXX or XX-XXXX-XXXX-XXXX).",
            field_errors={"abha_id": "Invalid 14-digit ABHA format"},
        )
    digits = cleaned.replace("-", "")
    return f"{digits[:2]}-{digits[2:6]}-{digits[6:10]}-{digits[10:14]}"


def validate_dob(raw: str | None) -> str:
    cleaned = (raw or "").strip()
    try:
        parsed = date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValidationError("Date of birth must use YYYY-MM-DD format.", field_errors={"dob": "Invalid date"}) from exc
    today = date.today()
    if parsed > today:
        raise ValidationError("Date of birth cannot be in the future.", field_errors={"dob": "Future date rejected"})
    if (today.year - parsed.year) > 125:
        raise ValidationError("Date of birth exceeds plausible age range (125 years).", field_errors={"dob": "Out of range"})
    return parsed.isoformat()


def validate_iso_date(raw: str | None, field: str = "date", *, allow_past: bool = True) -> str:
    cleaned = (raw or "").strip()
    try:
        parsed = date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValidationError(f"{field} must use YYYY-MM-DD format.", field_errors={field: "Invalid date"}) from exc
    if not allow_past and parsed < date.today():
        raise ValidationError(f"{field} cannot be in the past.", field_errors={field: "Past date rejected"})
    return parsed.isoformat()


def validate_time(raw: str | None, field: str = "slot_time") -> str:
    cleaned = (raw or "").strip()
    if not TIME_RE.match(cleaned):
        raise ValidationError(f"{field} must use 24-hour HH:MM format.", field_errors={field: "Invalid time"})
    return cleaned


def validate_enum(value: str | None, allowed: set[str], field: str) -> str:
    cleaned = (value or "").strip()
    if cleaned not in allowed:
        raise ValidationError(
            f"Invalid {field} '{cleaned}'. Allowed: {', '.join(sorted(allowed))}.",
            field_errors={field: "Unsupported value"},
        )
    return cleaned


def validate_positive_int(raw, field: str, *, min_val: int = 1, max_val: int = 10000) -> int:
    try:
        val = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a whole number.", field_errors={field: "Not an integer"}) from exc
    if val < min_val or val > max_val:
        raise ValidationError(f"{field} must be between {min_val} and {max_val}.", field_errors={field: "Out of range"})
    return val


def validate_amount(raw, field: str = "amount", *, allow_zero: bool = False) -> float:
    try:
        val = round(float(raw), 2)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a valid number.", field_errors={field: "Invalid number"}) from exc
    if (allow_zero and val < 0) or (not allow_zero and val <= 0):
        raise ValidationError(
            f"{field} must be {'non-negative' if allow_zero else 'greater than zero'}.",
            field_errors={field: "Invalid amount"},
        )
    if val > 1_000_000:
        raise ValidationError(f"{field} exceeds single-transaction safety limit.", field_errors={field: "Limit exceeded"})
    return val


def validate_vitals(payload: dict) -> tuple[dict, bool, str]:
    """Validate physiological vitals bounds and compute clinical warning flags."""
    def _opt_int(key: str, low: int, high: int) -> int | None:
        raw = payload.get(key)
        if raw in (None, ""):
            return None
        try:
            v = int(raw)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"{key} must be a whole number.", field_errors={key: "Invalid integer"}) from exc
        if v < low or v > high:
            raise ValidationError(
                f"{key} must be between {low} and {high}.",
                field_errors={key: f"Range {low}-{high}"},
            )
        return v

    def _opt_float(key: str, low: float, high: float) -> float | None:
        raw = payload.get(key)
        if raw in (None, ""):
            return None
        try:
            v = round(float(raw), 1)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"{key} must be a number.", field_errors={key: "Invalid number"}) from exc
        if v < low or v > high:
            raise ValidationError(
                f"{key} must be between {low} and {high}.",
                field_errors={key: f"Range {low}-{high}"},
            )
        return v

    cleaned = {
        "systolic_bp": _opt_int("systolic_bp", 50, 260),
        "diastolic_bp": _opt_int("diastolic_bp", 30, 180),
        "heart_rate": _opt_int("heart_rate", 25, 240),
        "temperature_c": _opt_float("temperature_c", 30.0, 45.0),
        "spo2_pct": _opt_int("spo2_pct", 50, 100),
        "respiratory_rate": _opt_int("respiratory_rate", 5, 60),
        "weight_kg": _opt_float("weight_kg", 0.5, 350.0),
        "height_cm": _opt_float("height_cm", 25.0, 260.0),
    }

    if all(v is None for v in cleaned.values()):
        raise ValidationError("Enter at least one vital sign measurement.")

    if cleaned["systolic_bp"] is not None and cleaned["diastolic_bp"] is not None:
        if cleaned["systolic_bp"] <= cleaned["diastolic_bp"]:
            raise ValidationError(
                "Systolic BP must be greater than Diastolic BP.",
                field_errors={"systolic_bp": "Must exceed diastolic BP"},
            )

    alerts: list[str] = []
    if cleaned["spo2_pct"] is not None and cleaned["spo2_pct"] < 92:
        alerts.append(f"Low SpO2 ({cleaned['spo2_pct']}%)")
    if cleaned["systolic_bp"] is not None and (cleaned["systolic_bp"] >= 180 or cleaned["systolic_bp"] < 90):
        alerts.append(f"Abnormal Systolic BP ({cleaned['systolic_bp']} mmHg)")
    if cleaned["diastolic_bp"] is not None and cleaned["diastolic_bp"] >= 110:
        alerts.append(f"High Diastolic BP ({cleaned['diastolic_bp']} mmHg)")
    if cleaned["temperature_c"] is not None and (cleaned["temperature_c"] >= 39.5 or cleaned["temperature_c"] < 35.0):
        alerts.append(f"Critical Temp ({cleaned['temperature_c']}°C)")
    if cleaned["heart_rate"] is not None and (cleaned["heart_rate"] >= 130 or cleaned["heart_rate"] < 45):
        alerts.append(f"Abnormal HR ({cleaned['heart_rate']} bpm)")

    return cleaned, bool(alerts), "; ".join(alerts)


def validate_icd_code(raw: str | None) -> str:
    cleaned = (raw or "").strip().upper()
    if not ICD_RE.match(cleaned):
        raise ValidationError(
            "ICD code must match format like J06.9, I10, or E11.9.",
            field_errors={"icd_code": "Invalid ICD-10 format"},
        )
    return cleaned


def parse_iso_datetime(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
