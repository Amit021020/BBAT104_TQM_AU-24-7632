
from app.database.db import get_connection


def get_dashboard_statistics():
    """
    Retrieve hospital statistics from the database.
    """

    connection = get_connection()

    try:
        total_patients = connection.execute(
            "SELECT COUNT(*) FROM patients"
        ).fetchone()[0]

        total_doctors = connection.execute(
            "SELECT COUNT(*) FROM doctors"
        ).fetchone()[0]

        total_appointments = connection.execute(
            "SELECT COUNT(*) FROM appointments"
        ).fetchone()[0]

        scheduled = connection.execute(
            """
            SELECT COUNT(*)
            FROM appointments
            WHERE status = 'Scheduled'
            """
        ).fetchone()[0]

        in_progress = connection.execute(
            """
            SELECT COUNT(*)
            FROM appointments
            WHERE status = 'In Progress'
            """
        ).fetchone()[0]

        completed = connection.execute(
            """
            SELECT COUNT(*)
            FROM appointments
            WHERE status = 'Completed'
            """
        ).fetchone()[0]

        cancelled = connection.execute(
            """
            SELECT COUNT(*)
            FROM appointments
            WHERE status = 'Cancelled'
            """
        ).fetchone()[0]

        today_appointments = connection.execute(
            """
            SELECT COUNT(*)
            FROM appointments
            WHERE appointment_date = DATE('now', 'localtime')
              AND status != 'Cancelled'
            """
        ).fetchone()[0]

        cancellation_rate = (
            round(cancelled / total_appointments * 100, 2)
            if total_appointments > 0 else 0
        )

        completion_rate = (
            round(completed / total_appointments * 100, 2)
            if total_appointments > 0 else 0
        )

        return {
            "total_patients": total_patients,
            "total_doctors": total_doctors,
            "total_appointments": total_appointments,
            "scheduled": scheduled,
            "in_progress": in_progress,
            "completed": completed,
            "cancelled": cancelled,
            "today_appointments": today_appointments,
            "cancellation_rate": cancellation_rate,
            "completion_rate": completion_rate,
        }

    finally:
        connection.close()
