"""Environment-driven application configuration for CareCore HMS."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _as_bool(val: str | None, default: bool) -> bool:
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(val: str | None, default: int) -> int:
    try:
        return int(val) if val is not None else default
    except ValueError:
        return default


def _resolve_path(raw: str | None, default_rel: str) -> Path:
    p = Path(raw) if raw else Path(default_rel)
    if not p.is_absolute():
        p = BASE_DIR / p
    return p


class BaseConfig:
    """Default configuration shared across environments."""

    SECRET_KEY: str = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    DATABASE_PATH: Path = _resolve_path(os.getenv("DATABASE_PATH"), "data/carecore_hms.db")
    BACKUP_DIR: Path = _resolve_path(os.getenv("BACKUP_DIR"), "data/backups")
    CHARTS_DIR: Path = BASE_DIR / "sqc" / "charts"
    SQC_DIR: Path = BASE_DIR / "sqc"

    # Security / Session
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = _as_bool(os.getenv("SESSION_COOKIE_SECURE"), False)
    SESSION_TIMEOUT_MINUTES: int = _as_int(os.getenv("SESSION_TIMEOUT_MINUTES"), 30)
    MAX_FAILED_LOGINS: int = _as_int(os.getenv("MAX_FAILED_LOGINS"), 5)
    LOCKOUT_MINUTES: int = _as_int(os.getenv("LOCKOUT_MINUTES"), 10)
    MAX_CONTENT_LENGTH: int = 4 * 1024 * 1024  # 4 MB request cap

    # Q01 Auto Backup Settings
    AUTO_BACKUP_ENABLED: bool = _as_bool(os.getenv("AUTO_BACKUP_ENABLED"), True)
    AUTO_BACKUP_INTERVAL_MINUTES: int = _as_int(os.getenv("AUTO_BACKUP_INTERVAL_MINUTES"), 30)
    BACKUP_RETENTION_COUNT: int = _as_int(os.getenv("BACKUP_RETENTION_COUNT"), 14)

    # KPI Defaults
    KPI_WAIT_TIME_THRESHOLD_MIN: int = _as_int(os.getenv("KPI_WAIT_TIME_THRESHOLD_MIN"), 20)
    KPI_REG_TIME_THRESHOLD_MIN: int = _as_int(os.getenv("KPI_REG_TIME_THRESHOLD_MIN"), 5)
    KPI_LAB_TAT_THRESHOLD_MIN: int = _as_int(os.getenv("KPI_LAB_TAT_THRESHOLD_MIN"), 60)
    KPI_BILLING_TAT_THRESHOLD_MIN: int = _as_int(os.getenv("KPI_BILLING_TAT_THRESHOLD_MIN"), 10)
    KPI_NO_SHOW_THRESHOLD_PCT: int = _as_int(os.getenv("KPI_NO_SHOW_THRESHOLD_PCT"), 15)

    TESTING: bool = False
    DEBUG: bool = False
    APP_NAME: str = "CareCore HMS"
    APP_VERSION: str = "1.0.0"


class TestConfig(BaseConfig):
    """Isolated test configuration (overridden per pytest fixture)."""

    TESTING: bool = True
    AUTO_BACKUP_ENABLED: bool = False
    SECRET_KEY: str = "test-secret-key-do-not-use-in-prod"
