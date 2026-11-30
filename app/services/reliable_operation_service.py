
import logging

from app.services.validation_service import (
    validate_patient,
    validate_doctor,
    validate_appointment,
    validate_medical_record,
    validate_bill,
    validate_user,
)

from app.services.role_service import has_permission
from app.services.backup_service import create_backup
from app.services.audit_service import create_audit_log
from app.services.error_recovery_service import (
    run_database_operation,
)


logger = logging.getLogger(__name__)


VALIDATORS = {
    "patient": validate_patient,
    "doctor": validate_doctor,
    "appointment": validate_appointment,
    "medical_record": validate_medical_record,
    "bill": validate_bill,
    "user": validate_user,
}


def validate_data(module, data):

    validator = VALIDATORS.get(module)

    if validator is None:
        return [
            f"No validator found for module: {module}"
        ]

    return validator(data)


def check_permission(role, permission):
    return has_permission(role, permission)


def create_database_backup():

    try:

        backup_path = create_backup()

        if not backup_path:
            return {
                "success": False,
                "message": "Database backup failed.",
            }

        return {
            "success": True,
            "backup_path": str(backup_path),
        }

    except Exception:

        logger.exception(
            "Automatic database backup failed."
        )

        return {
            "success": False,
            "message": "Database backup failed.",
        }


def execute_reliable_operation(
    operation,
    role,
    permission,
    module,
    operation_name,
    data=None,
    record_id=None,
    user_id=None,
    create_backup_before=True,
):

    # Q01.5: Role-based access control

    if not check_permission(role, permission):

        return {
            "success": False,
            "message": (
                "User does not have permission "
                "for this operation."
            ),
        }

    # Q01.3: Input validation

    if data is not None:

        errors = validate_data(module, data)

        if errors:

            return {
                "success": False,
                "message": "Input validation failed.",
                "errors": errors,
            }

    # Q01.1: Automatic backup

    if create_backup_before:

        backup_result = create_database_backup()

        if not backup_result["success"]:

            return {
                "success": False,
                "message": (
                    "Operation stopped because "
                    "database backup failed."
                ),
            }

    # Execute operation and audit log
    # inside the same transaction.

    def transactional_operation(connection):

        result = operation(connection)

        if result is False:

            raise RuntimeError(
                "Operation did not modify a record."
            )

        audit_record_id = record_id

        if (
            audit_record_id is None
            and operation_name.lower() == "create"
            and type(result) is int
        ):
            audit_record_id = result

        # Q01.2: Atomic audit logging

        create_audit_log(
            action=operation_name.upper(),
            module=module,
            record_id=audit_record_id,
            description=(
                f"{operation_name} "
                "completed successfully."
            ),
            user_id=user_id,
            connection=connection,
        )

        return result

    # Q01.4: Error recovery

    result = run_database_operation(
        transactional_operation
    )

    if not result["success"]:

        try:

            create_audit_log(
                action="FAILED",
                module=module,
                record_id=record_id,
                description=(
                    f"{operation_name} failed."
                ),
                user_id=user_id,
            )

        except Exception:

            logger.exception(
                "Unable to record failed operation."
            )

        return {
            "success": False,
            "message": "Database operation failed.",
            "error": result["error"],
        }

    return {
        "success": True,
        "message": (
            f"{operation_name} completed successfully."
        ),
        "result": result["result"],
    }
