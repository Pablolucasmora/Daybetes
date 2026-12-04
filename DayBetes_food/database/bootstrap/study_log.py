"""Bootstrap of the study logs (code_conventions.md §11.2.15, study_conventions.md §6.3)."""

from psycopg import sql

from DayBetes_food.database.bootstrap.helpers import (
    _constraint_exists,
    _create_index_once,
    _create_unique_index_once,
    _has_column,
)
from DayBetes_food.database.schema import sensor_brand_check_constraints, study_log_check_constraints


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
    # The kind of a period or a context event is free text since 2026-12-03:
    # the closed list gives way to a not-blank check (§12.2, idempotent).
    for table in ("study_period", "context_event"):
        cursor.execute(
            sql.SQL("ALTER TABLE {} DROP CONSTRAINT IF EXISTS {};").format(
                sql.Identifier(table), sql.Identifier(f"ck_{table}_kind")
            )
        )
        name = f"ck_{table}_kind_text"
        if not _constraint_exists(cursor, table, name):
            cursor.execute(
                sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} CHECK ({});").format(
                    sql.Identifier(table), sql.Identifier(name), sql.SQL(study_log_check_constraints()[table][name])
                )
            )


def _ensure_sensor_brand_schema(cursor):
    """`sensor_brand` and the brand of `sensor_change` (code §11.2.16).
    Idempotent (§12.2). Sensor changes logged before keep no brand (§12.7)."""
    for name, expression in sensor_brand_check_constraints().items():
        if not _constraint_exists(cursor, "sensor_brand", name):
            cursor.execute(
                sql.SQL("ALTER TABLE sensor_brand ADD CONSTRAINT {} CHECK ({});").format(
                    sql.Identifier(name), sql.SQL(expression)
                )
            )
    _create_unique_index_once(
        cursor, "uq_sensor_brand_users_id_name", "ON sensor_brand (users_id, lower(name)) WHERE deleted_at IS NULL"
    )
    if not _has_column(cursor, "sensor_change", "sensor_brand_id"):
        cursor.execute("ALTER TABLE sensor_change ADD COLUMN sensor_brand_id INTEGER;")
    if not _constraint_exists(cursor, "sensor_change", "fk_sensor_change_sensor_brand_id_sensor_brand"):
        # On (brand, owner): a change can only use a brand of its own user.
        # Deferred NO ACTION, like insulin_pen's brand (§11.2.7): deleting a
        # user does not depend on the order of its cascades.
        cursor.execute(
            "ALTER TABLE sensor_change ADD CONSTRAINT fk_sensor_change_sensor_brand_id_sensor_brand "
            "FOREIGN KEY (sensor_brand_id, users_id) REFERENCES sensor_brand(id, users_id) "
            "ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;"
        )
    _create_index_once(
        cursor, "idx_sensor_change_sensor_brand_id", "ON sensor_change (sensor_brand_id) WHERE sensor_brand_id IS NOT NULL"
    )
