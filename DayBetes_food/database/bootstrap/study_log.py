"""Bootstrap of the study logs (code_conventions.md §11.2.15, study_conventions.md §6.3)."""

from DayBetes_food.database.bootstrap.helpers import _create_index_once, _create_unique_index_once


def _ensure_study_log_schema(cursor):
    """Indexes of the study logs. Each list reads one user's rows by time; the
    check-in is one per user and morning (uq_daily_log_users_id_log_date), so
    filling it again updates it."""
    _create_index_once(cursor, "ix_study_period_users_id_started_on", "ON study_period (users_id, started_on)")
    _create_index_once(cursor, "ix_context_event_users_id_started_at", "ON context_event (users_id, started_at)")
    _create_unique_index_once(cursor, "uq_daily_log_users_id_log_date", "ON daily_log (users_id, log_date)")
    _create_index_once(cursor, "ix_body_weight_users_id_measured_at", "ON body_weight (users_id, measured_at)")
    _create_index_once(cursor, "ix_medication_intake_users_id_taken_at", "ON medication_intake (users_id, taken_at)")
    _create_index_once(cursor, "ix_sensor_change_users_id_changed_at", "ON sensor_change (users_id, changed_at)")
    _create_index_once(
        cursor, "ix_glucometer_reading_users_id_measured_at", "ON glucometer_reading (users_id, measured_at)"
    )
    _create_index_once(cursor, "ix_study_note_users_id_noted_at", "ON study_note (users_id, noted_at)")
