"""CRUD for insulin_injections (code_conventions.md §3.3, §3.4, §3.5).

Public functions:
- create_insulin_injection: inserts and returns the id
- list_insulin_injections: paginated list
- list_insulin_injections_between: the ones of a range of instants
- list_insulin_injections_for_event: the ones of one meal
- get_insulin_injection: fetches one injection
- get_injection_shot_time_at_offset: helper for backwards pagination
- update_insulin_injection: update by user_id + injection_id
- delete_insulin_injection: delete by user_id + injection_id

Contracts (code_conventions.md §3.4):
- create_*: returns the id; an infrastructure failure raises an exception
- update_*/delete_*: raise NotFoundError if it does not exist or is not the user's
- They never return False; None means "not found"
"""

from datetime import datetime

from DayBetes_food.database.mappers import insulin_injection_read_from_row
from DayBetes_food.domain.insulin import (
    InsulinInjectionCreate,
    InsulinInjectionRead,
    InsulinInjectionUpdate,
    validate_insulin_dose,
)
from DayBetes_food.errors import NotFoundError, ValidationError

# The pen of an injection must be the user's, open and of the same insulin type
# (measurement §8.4). The INSERT and the UPDATE check it in their own statement.
_PEN_FITS = """
    EXISTS (
        SELECT 1 FROM insulin_pen p JOIN insulin_brand b ON b.id = p.insulin_brand_id
        WHERE p.id = %(insulin_pen_id)s AND p.users_id = %(user_id)s
          AND p.closed_at IS NULL AND b.insulin_type = %(insulin_type)s::varchar
    )
"""


def create_insulin_injection(
    connection,
    payload: InsulinInjectionCreate,
    *,
    commit: bool = True,
) -> int:
    """Create an insulin injection.

    Args:
        connection: DB connection
        payload: InsulinInjectionCreate with every field
        commit: if True, commits the transaction

    Returns:
        id of the created row

    Raises:
        ValidationError: if insulin_type/units are not consistent, or there is no pen
        NotFoundError: the pen is not an open one of the user with this insulin type
    """
    # Validate before reaching the DB
    validate_insulin_dose(payload.insulin_type, payload.units)
    # No new injection without a pen (measurement §8.4).
    if payload.insulin_pen_id is None:
        raise ValidationError("Choose the pen you injected with.", fields={"insulin_pen_id": "required"})

    query = f"""
        INSERT INTO insulin_injections (
            users_id, intake_event_id, shot_time, insulin_type, units, injection_zone,
            notes, needle_leak, skin_pinch, timezone_at_event, insulin_pen_id
        )
        SELECT
            %(user_id)s, %(intake_event_id)s, %(shot_time)s, %(insulin_type)s::varchar, %(units)s, %(injection_zone)s,
            %(notes)s, %(needle_leak)s, %(skin_pinch)s, %(timezone_at_event)s, %(insulin_pen_id)s
        WHERE {_PEN_FITS}
        RETURNING id;
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                query,
                {
                    "user_id": payload.user_id,
                    "intake_event_id": payload.intake_event_id,
                    "shot_time": payload.shot_time,
                    "insulin_type": payload.insulin_type.value,
                    "units": payload.units,
                    "injection_zone": payload.injection_zone.value if payload.injection_zone else None,
                    "notes": payload.notes,
                    "needle_leak": payload.needle_leak,
                    "skin_pinch": payload.skin_pinch,
                    "timezone_at_event": payload.timezone_at_event,
                    "insulin_pen_id": payload.insulin_pen_id,
                },
            )
            row = cursor.fetchone()
        if row is None:
            raise NotFoundError("That pen is not open or is not of this insulin type.")
        injection_id = int(row["id"])
        if commit:
            connection.commit()
        return injection_id
    except Exception:
        if commit:
            connection.rollback()
        raise


def list_insulin_injections(
    connection,
    user_id: int,
    *,
    limit: int = 15,
    offset: int = 0,
) -> list[InsulinInjectionRead]:
    """List the user's injections with pagination.

    Order: shot_time DESC, id DESC (index: idx_insulin_injections_users_id_shot_time).

    Args:
        connection: DB connection
        user_id: id of the owner user
        limit: maximum rows per page
        offset: rows to skip

    Returns:
        list of InsulinInjectionRead (empty if there are no rows)
    """
    query = """
        SELECT
            id, users_id, intake_event_id, shot_time, insulin_type, units, injection_zone,
            notes, needle_leak, skin_pinch, timezone_at_event, created_at, updated_at, insulin_pen_id
        FROM insulin_injections
        WHERE users_id = %(user_id)s
        ORDER BY shot_time DESC, id DESC
        LIMIT %(limit)s OFFSET %(offset)s;
    """
    with connection.cursor() as cursor:
        cursor.execute(
            query,
            {"user_id": user_id, "limit": limit, "offset": offset},
        )
        rows = cursor.fetchall()
    return [insulin_injection_read_from_row(row) for row in rows]


def list_insulin_injections_for_event(connection, user_id: int, intake_event_id: int) -> list[InsulinInjectionRead]:
    """The user's injections linked to one meal, the earliest first."""
    query = """
        SELECT
            ii.id, ii.users_id, ii.intake_event_id, ii.shot_time, ii.insulin_type, ii.units,
            ii.injection_zone, ii.notes, ii.needle_leak, ii.skin_pinch, ii.timezone_at_event,
            ii.created_at, ii.updated_at, ii.insulin_pen_id
        FROM insulin_injections ii
        WHERE ii.users_id = %(user_id)s
          AND ii.intake_event_id = %(intake_event_id)s
        ORDER BY ii.shot_time ASC, ii.id ASC;
    """
    with connection.cursor() as cursor:
        cursor.execute(query, {"user_id": user_id, "intake_event_id": intake_event_id})
        rows = cursor.fetchall()
    return [insulin_injection_read_from_row(row) for row in rows]


def list_insulin_injections_between(
    connection, user_id: int, start: datetime, end: datetime
) -> list[InsulinInjectionRead]:
    """The user's injections with `start <= shot_time < end` (aware instants),
    the earliest first (index: idx_insulin_injections_users_id_shot_time)."""
    query = """
        SELECT
            ii.id, ii.users_id, ii.intake_event_id, ii.shot_time, ii.insulin_type, ii.units,
            ii.injection_zone, ii.notes, ii.needle_leak, ii.skin_pinch, ii.timezone_at_event,
            ii.created_at, ii.updated_at, ii.insulin_pen_id
        FROM insulin_injections ii
        WHERE ii.users_id = %(user_id)s
          AND ii.shot_time >= %(start)s
          AND ii.shot_time < %(end)s
        ORDER BY ii.shot_time ASC, ii.id ASC;
    """
    with connection.cursor() as cursor:
        cursor.execute(query, {"user_id": user_id, "start": start, "end": end})
        rows = cursor.fetchall()
    return [insulin_injection_read_from_row(row) for row in rows]


def get_insulin_injection(
    connection,
    user_id: int,
    injection_id: int,
) -> InsulinInjectionRead | None:
    """Fetch an injection by id, checking its owner.

    Args:
        connection: DB connection
        user_id: id of the user (ownership filter)
        injection_id: id of the injection

    Returns:
        InsulinInjectionRead if it exists and belongs to the user, None otherwise
    """
    query = """
        SELECT
            id, users_id, intake_event_id, shot_time, insulin_type, units, injection_zone,
            notes, needle_leak, skin_pinch, timezone_at_event, created_at, updated_at, insulin_pen_id
        FROM insulin_injections
        WHERE id = %(injection_id)s AND users_id = %(user_id)s;
    """
    with connection.cursor() as cursor:
        cursor.execute(
            query,
            {"injection_id": injection_id, "user_id": user_id},
        )
        row = cursor.fetchone()
    return insulin_injection_read_from_row(row) if row else None


def get_injection_shot_time_at_offset(
    connection,
    user_id: int,
    offset: int,
) -> datetime | None:
    """Fetch the shot_time of the injection at a pagination position.

    Used to show the boundary date in the pagination (e.g. "Previous: 2026-09-06").

    Args:
        connection: DB connection
        user_id: id of the user
        offset: position in the ordered list

    Returns:
        datetime (aware UTC) if it exists, None otherwise
    """
    query = """
        SELECT shot_time
        FROM insulin_injections
        WHERE users_id = %(user_id)s
        ORDER BY shot_time DESC, id DESC
        LIMIT 1 OFFSET %(offset)s;
    """
    with connection.cursor() as cursor:
        cursor.execute(
            query,
            {"user_id": user_id, "offset": offset},
        )
        row = cursor.fetchone()
    return row["shot_time"] if row else None


def update_insulin_injection(
    connection,
    user_id: int,
    injection_id: int,
    payload: InsulinInjectionUpdate,
    *,
    commit: bool = True,
) -> None:
    """Update an existing injection.

    Updatable fields: the ones of the payload. The caller checks the meal is
    an eaten one of the user.
    updated_at is set automatically by DEFAULT CURRENT_TIMESTAMP in the DB.

    Args:
        connection: DB connection
        user_id: id of the user (ownership filter)
        injection_id: id of the injection
        payload: InsulinInjectionUpdate with the new values
        commit: if True, commits the transaction

    Returns:
        None. Raises NotFoundError if the row does not exist or is not the user's.

    Raises:
        ValidationError: if insulin_type/units are not consistent
        NotFoundError: if the row does not exist or is not the user's
    """
    # Validate before reaching the DB
    validate_insulin_dose(payload.insulin_type, payload.units)

    # The pen stays the same, or is another open one of the user and the same
    # type; an injection without a pen can only stay without one (§8.4).
    query = f"""
        UPDATE insulin_injections i
        SET
            insulin_type = %(insulin_type)s::varchar,
            shot_time = %(shot_time)s,
            injection_zone = %(injection_zone)s,
            units = %(units)s,
            insulin_pen_id = %(insulin_pen_id)s::integer,
            intake_event_id = %(intake_event_id)s::integer,
            updated_at = CURRENT_TIMESTAMP
        WHERE i.id = %(injection_id)s AND i.users_id = %(user_id)s
          AND (
            (%(insulin_pen_id)s::integer IS NULL AND i.insulin_pen_id IS NULL)
            OR (i.insulin_pen_id = %(insulin_pen_id)s::integer AND i.insulin_type = %(insulin_type)s::varchar)
            OR {_PEN_FITS}
          )
        RETURNING i.id;
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                query,
                {
                    "injection_id": injection_id,
                    "user_id": user_id,
                    "insulin_type": payload.insulin_type.value,
                    "shot_time": payload.shot_time,
                    "injection_zone": payload.injection_zone.value if payload.injection_zone else None,
                    "units": payload.units,
                    "insulin_pen_id": payload.insulin_pen_id,
                    "intake_event_id": payload.intake_event_id,
                },
            )
            row = cursor.fetchone()
        if row is None:
            raise NotFoundError(f"Insulin injection {injection_id} not found, not the user's, or its pen does not fit")
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise


def delete_insulin_injection(
    connection,
    user_id: int,
    injection_id: int,
    *,
    commit: bool = True,
) -> None:
    """Delete an existing injection.

    Args:
        connection: DB connection
        user_id: id of the user (ownership filter)
        injection_id: id of the injection
        commit: if True, commits the transaction

    Returns:
        None. Raises NotFoundError if the row does not exist or is not the user's.

    Raises:
        NotFoundError: if the row does not exist or is not the user's
    """
    query = """
        DELETE FROM insulin_injections
        WHERE id = %(injection_id)s AND users_id = %(user_id)s
        RETURNING id;
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                query,
                {"injection_id": injection_id, "user_id": user_id},
            )
            row = cursor.fetchone()
        if row is None:
            raise NotFoundError(f"Insulin injection {injection_id} not found or not owned by user {user_id}")
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise
