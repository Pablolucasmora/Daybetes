"""Bootstrap of the sensor and pen data imported from LibreView (code_conventions.md §11.2.17)."""

from DayBetes_food.database.bootstrap.helpers import _create_index_once


def _ensure_glucose_schema(cursor):
    """Indexes of the imported data. The readings and pen records are read by
    user and time through their unique constraints; the resolved injections
    need their own index, and the matched app injection one for its FK."""
    _create_index_once(cursor, "ix_pen_injection_users_id_injected_at", "ON pen_injection (users_id, injected_at)")
    _create_index_once(
        cursor,
        "idx_pen_injection_insulin_injection_id",
        "ON pen_injection (insulin_injection_id) WHERE insulin_injection_id IS NOT NULL",
    )
