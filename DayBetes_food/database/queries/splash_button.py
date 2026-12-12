"""Queries for `splash_button` (code_conventions.md §11.2.22).

Private: every query carries its owner in the SQL (§5.3), so a button of another
user and one that does not exist give the same `NotFoundError` (§5.4). The
composite writes (add, remove) are caller-owned: services/splash_button.py runs
them in one transaction with the user's row locked (§6.8).
"""

from psycopg import sql
from psycopg.errors import ForeignKeyViolation, UniqueViolation

from DayBetes_food.database.mappers import splash_button_from_row
from DayBetes_food.database.queries.crud import _execute_query, _execute_query_many, _food_visibility_sql
from DayBetes_food.domain.constants import PortionOrigin
from DayBetes_food.domain.splash_button import SplashButtonRead
from DayBetes_food.errors import ConflictError, NotFoundError

_ORIGIN_COLUMNS = {  # technical whitelist (§4.6); each table is named after its origin
    PortionOrigin.CATALOG: "catalog_id",
    PortionOrigin.MANUAL_INTAKE: "manual_intake_id",
}

_GONE = "That splash button no longer exists."

# The button with its food's name and whether the user still sees the food
# (§11.4.1, retained foods included, as everywhere a food is offered).
_SELECT = f"""
    SELECT sb.id, sb.position, sb.catalog_id, sb.manual_intake_id, sb.amount_g,
           COALESCE(c.name, m.name) AS name,
           CASE
               WHEN sb.catalog_id IS NOT NULL
                   THEN COALESCE({_food_visibility_sql(PortionOrigin.CATALOG, "c", include_retained=True)}, FALSE)
               ELSE COALESCE({_food_visibility_sql(PortionOrigin.MANUAL_INTAKE, "m", include_retained=True)}, FALSE)
           END AS available
    FROM splash_button sb
    LEFT JOIN catalog c ON c.id = sb.catalog_id
    LEFT JOIN manual_intake m ON m.id = sb.manual_intake_id
"""


def list_splash_buttons(connection, user_id: int) -> list[SplashButtonRead]:
    """The user's buttons in their order (`uq_splash_button_users_id_position`)."""
    rows = _execute_query_many(
        connection,
        _SELECT + " WHERE sb.users_id = %(user_id)s ORDER BY sb.position, sb.id;",
        {"user_id": user_id, "visibility_user_id": user_id},
        commit=False,
    )
    return [splash_button_from_row(row) for row in rows]


def get_splash_button(connection, user_id: int, splash_button_id: int) -> SplashButtonRead | None:
    """One button of the user, or None (it does not exist or is another user's)."""
    row = _execute_query(
        connection,
        _SELECT + " WHERE sb.id = %(id)s AND sb.users_id = %(user_id)s;",
        {"id": splash_button_id, "user_id": user_id, "visibility_user_id": user_id},
        commit=False,
    )
    return splash_button_from_row(row) if row else None


def get_splash_button_for_food(
    connection, user_id: int, origin: PortionOrigin, origin_id: int
) -> SplashButtonRead | None:
    """The user's button for one food, if there is one (one per food)."""
    column = sql.Identifier("sb", _ORIGIN_COLUMNS[PortionOrigin(origin)])
    query = sql.SQL(_SELECT + " WHERE sb.users_id = %(user_id)s AND {column} = %(origin_id)s;").format(column=column)
    row = _execute_query(
        connection, query, {"user_id": user_id, "origin_id": origin_id, "visibility_user_id": user_id}, commit=False
    )
    return splash_button_from_row(row) if row else None


def create_splash_button(
    connection, user_id: int, origin: PortionOrigin, origin_id: int, amount_g: float, position: int, commit: bool = True
) -> int:
    """Insert a button for a food the user can see, at `position`.

    Raises NotFoundError when the food does not exist or the user cannot see it,
    and ConflictError when the food or the position is already taken (another
    request won; the caller locks the user's row so it should not happen)."""
    origin = PortionOrigin(origin)
    query = sql.SQL(
        """
        INSERT INTO splash_button (users_id, {column}, amount_g, position)
        SELECT %(user_id)s, entity.id, %(amount_g)s, %(position)s
        FROM {table} entity
        WHERE entity.id = %(origin_id)s AND {visible}
        RETURNING id;
        """
    ).format(
        column=sql.Identifier(_ORIGIN_COLUMNS[origin]),
        table=sql.Identifier(origin.value),
        visible=sql.SQL(_food_visibility_sql(origin, "entity", include_retained=True)),
    )
    params = {
        "user_id": user_id,
        "visibility_user_id": user_id,
        "origin_id": origin_id,
        "amount_g": amount_g,
        "position": position,
    }
    try:
        row = _execute_query(connection, query, params, commit=commit)
    except UniqueViolation as exc:
        raise ConflictError("That food is already one of your splash buttons.") from exc
    except ForeignKeyViolation as exc:
        raise NotFoundError("Food not found.") from exc
    if row is None:
        raise NotFoundError("Food not found.")
    return int(row["id"])


def update_splash_button_amount(
    connection, user_id: int, splash_button_id: int, amount_g: float, commit: bool = True
) -> bool:
    """Change the grams of a button. Raises NotFoundError when it is not the user's."""
    row = _execute_query(
        connection,
        "UPDATE splash_button SET amount_g = %(amount_g)s, updated_at = NOW() "
        "WHERE id = %(id)s AND users_id = %(user_id)s RETURNING id;",
        {"amount_g": amount_g, "id": splash_button_id, "user_id": user_id},
        commit=commit,
    )
    if row is None:
        raise NotFoundError(_GONE)
    return True


def delete_splash_button(connection, user_id: int, splash_button_id: int, commit: bool = True) -> bool:
    """Delete a button for good and move the next ones up, so the positions stay
    1..n (non-archivable, §11.2.22). The position constraint is checked at the end
    of the statement, so the shift does not collide with itself. Raises
    NotFoundError when it is not the user's."""
    gone = _execute_query(
        connection,
        "DELETE FROM splash_button WHERE id = %(id)s AND users_id = %(user_id)s RETURNING position;",
        {"id": splash_button_id, "user_id": user_id},
        commit=False,
    )
    if gone is None:
        raise NotFoundError(_GONE)
    _execute_query(
        connection,
        "UPDATE splash_button SET position = position - 1, updated_at = NOW() "
        "WHERE users_id = %(user_id)s AND position > %(position)s RETURNING id;",
        {"user_id": user_id, "position": int(gone["position"])},
        commit=commit,
    )
    return True
