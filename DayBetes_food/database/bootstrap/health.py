"""Bootstrap of the watch data (code_conventions.md §11.2.18)."""

from DayBetes_food.database.bootstrap.helpers import (
    _check_lacks_values,
    _create_index_once,
    _create_unique_index_once,
    _has_column,
)
from DayBetes_food.domain.constants import WorkoutKind, WorkoutOrigin, sql_in_list
from DayBetes_food.domain.health import BPM_RANGE, HRV_MS_RANGE


def _ensure_health_schema(cursor):
    """Indexes of the imported data. Sleep, intervals, days and changes of zone
    are read by user and time through their unique constraints."""
    # An imported workout is recognised by its start on the next import.
    _create_unique_index_once(
        cursor,
        "uq_workout_users_id_started_at_imported",
        f"ON workout (users_id, started_at) WHERE origin = '{WorkoutOrigin.IMPORTED.value}'",
    )
    _create_index_once(cursor, "ix_workout_users_id_started_at", "ON workout (users_id, started_at)")
    _create_index_once(cursor, "ix_health_import_users_id_exported_at", "ON health_import (users_id, exported_at)")
    _create_index_once(cursor, "idx_imported_weight_weight_id", "ON imported_weight (weight_id) WHERE weight_id IS NOT NULL")
    _ensure_night_vitals(cursor)
    if not _has_column(cursor, "workout", "corrected_end_at"):
        cursor.execute(
            "ALTER TABLE workout ADD COLUMN corrected_end_at TIMESTAMPTZ "
            "CONSTRAINT ck_workout_corrected_end_at CHECK (corrected_end_at > started_at);"
        )
    # Sports added on 2026-12-10 (tennis, football...).
    if _check_lacks_values(cursor, "workout", "ck_workout_kind", [kind.value for kind in WorkoutKind]):
        cursor.execute("ALTER TABLE workout DROP CONSTRAINT ck_workout_kind;")
        cursor.execute(f"ALTER TABLE workout ADD CONSTRAINT ck_workout_kind CHECK (kind IN ({sql_in_list(WorkoutKind)}));")


def _ensure_night_vitals(cursor):
    """Heart rate and variability while asleep (measurement §14.5, rules v2). The
    old column was the SDNN from 0:00 to 7:00; the next import writes it again."""
    if _has_column(cursor, "body_day", "night_hrv_ms"):
        cursor.execute("ALTER TABLE body_day RENAME COLUMN night_hrv_ms TO night_sdnn_ms;")
        cursor.execute("ALTER TABLE body_day RENAME CONSTRAINT ck_body_day_night_hrv_ms TO ck_body_day_night_sdnn_ms;")
    for column, limits in (("sleep_bpm", BPM_RANGE), ("night_rmssd_ms", HRV_MS_RANGE)):
        if not _has_column(cursor, "body_day", column):
            cursor.execute(
                f"ALTER TABLE body_day ADD COLUMN {column} SMALLINT CONSTRAINT ck_body_day_{column} "
                f"CHECK ({column} >= {limits.minimum:g} AND {column} <= {limits.maximum:g});"
            )
