"""Queries for `sensor_brand` (code_conventions.md §11.2.16), like insulin_brand.

A brand is private: every query carries its owner in the SQL (§5.3), so a brand
of another user and one that does not exist give the same `NotFoundError` (§5.4).
Lists and choices read only active brands (`deleted_at IS NULL`); a sensor
change still reads its archived brand by id.
"""

from psycopg.errors import UniqueViolation

from DayBetes_food.database.queries.crud import _execute_query, _execute_query_many
from DayBetes_food.domain.study_log import SensorBrand
from DayBetes_food.errors import ConflictError, NotFoundError

_DUPLICATE_NAME = "You already have a sensor with that name."


def _brand(row) -> SensorBrand:
    return SensorBrand(id=int(row["id"]), name=row["name"], life_days=int(row["life_days"]))


def create_sensor_brand(connection, user_id: int, name: str, life_days: int, commit: bool = True) -> int:
    """Raises ConflictError when the user already has an active brand with that name (§6.2)."""
    try:
        row = _execute_query(
            connection,
            """
            INSERT INTO sensor_brand (users_id, name, life_days)
            VALUES (%(user_id)s, %(name)s, %(life_days)s)
            RETURNING id;
            """,
            {"user_id": user_id, "name": name, "life_days": life_days},
            commit=commit,
        )
    except UniqueViolation as exc:
        raise ConflictError(_DUPLICATE_NAME) from exc
    return int(row["id"])


def list_sensor_brands(connection, user_id: int) -> list[SensorBrand]:
    """Active brands of the user, by name (uq_sensor_brand_users_id_name)."""
    rows = _execute_query_many(
        connection,
        "SELECT id, name, life_days FROM sensor_brand "
        "WHERE users_id = %(user_id)s AND deleted_at IS NULL ORDER BY lower(name), id;",
        {"user_id": user_id},
        commit=False,
    )
    return [_brand(row) for row in rows]


def get_sensor_brand(connection, user_id: int, brand_id: int) -> SensorBrand | None:
    """A brand of the user, archived or not (a past sensor change shows it)."""
    row = _execute_query(
        connection,
        "SELECT id, name, life_days FROM sensor_brand WHERE id = %(id)s AND users_id = %(user_id)s;",
        {"id": brand_id, "user_id": user_id},
        commit=False,
    )
    return _brand(row) if row else None


def delete_sensor_brand(connection, user_id: int, brand_id: int) -> None:
    """Deleted for good if no sensor change uses it; archived if one does
    (§11.2.16). One transaction, the brand locked first (§6.8)."""
    try:
        row = _execute_query(
            connection,
            "SELECT id FROM sensor_brand WHERE id = %(id)s AND users_id = %(user_id)s AND deleted_at IS NULL FOR UPDATE;",
            {"id": brand_id, "user_id": user_id},
            commit=False,
        )
        if row is None:
            raise NotFoundError("That sensor brand no longer exists.")
        _execute_query(
            connection,
            """
            WITH used AS (
                SELECT EXISTS (SELECT 1 FROM sensor_change WHERE sensor_brand_id = %(id)s) AS yes
            ), archived AS (
                UPDATE sensor_brand SET deleted_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                WHERE id = %(id)s AND users_id = %(user_id)s AND (SELECT yes FROM used)
                RETURNING id
            )
            DELETE FROM sensor_brand
            WHERE id = %(id)s AND users_id = %(user_id)s AND NOT (SELECT yes FROM used)
            RETURNING id;
            """,
            {"id": brand_id, "user_id": user_id},
            commit=False,
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
