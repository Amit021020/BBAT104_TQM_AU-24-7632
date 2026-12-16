"""Typed domain exceptions for standardized Q01 Error Recovery."""

from __future__ import annotations


class CareCoreError(Exception):
    """Base application exception mapped safely to HTTP responses."""

    status_code: int = 400
    error_code: str = "APPLICATION_ERROR"

    def __init__(self, message: str, *, field_errors: dict[str, str] | None = None, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.field_errors = field_errors or {}
        self.details = details or {}


class ValidationError(CareCoreError):
    status_code = 400
    error_code = "VALIDATION_ERROR"


class AuthenticationError(CareCoreError):
    status_code = 401
    error_code = "AUTHENTICATION_ERROR"


class ForbiddenError(CareCoreError):
    status_code = 403
    error_code = "FORBIDDEN"


class NotFoundError(CareCoreError):
    status_code = 404
    error_code = "NOT_FOUND"


class ConflictError(CareCoreError):
    status_code = 409
    error_code = "CONFLICT"


class StateTransitionError(CareCoreError):
    status_code = 409
    error_code = "INVALID_STATE_TRANSITION"


class IntegrityRecoveryError(CareCoreError):
    status_code = 422
    error_code = "INTEGRITY_CHECK_FAILED"
