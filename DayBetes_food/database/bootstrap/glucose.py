"""Bootstrap of the sensor and pen data imported from LibreView (code_conventions.md §11.2.17)."""

from DayBetes_food.database.bootstrap.helpers import _create_index_once


def _ensure_glucose_schema(cursor):
    """Indexes of the imported data. The pen records are read by user and time
    through their unique constraint. The one of the readings has `kind` before the
    time, so a range of time needs its own index (`list_cgm_readings`), and so do
    the resolved injections; the matched app injection has one for its FK."""
    _create_index_once(cursor, "idx_cgm_reading_users_id_measured_at", "ON cgm_reading (users_id, measured_at)")
    _create_index_once(cursor, "ix_pen_injection_users_id_injected_at", "ON pen_injection (users_id, injected_at)")
    _create_index_once(
        cursor,
        "idx_pen_injection_insulin_injection_id",
        "ON pen_injection (insulin_injection_id) WHERE insulin_injection_id IS NOT NULL",
    )
