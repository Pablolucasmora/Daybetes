"""Undo the user's last change (frontend_conventions.md §9.17, code_conventions.md
§11.2.14).

Before a change, the rows it can touch are read as they are (`snapshot`). If the
change went well and changed something, they are kept as the user's only undo
(`save_undo`). Undoing puts them back in one transaction: the tables others hang
from are rewritten row by row, and the sets that hang from them are replaced.
The scopes come from a closed list, never from the browser."""

import json
from dataclasses import dataclass

from psycopg import errors as pg_errors
from psycopg import sql
from psycopg.types.json import Jsonb

from DayBetes_food.database.queries.crud import _execute_query, _execute_query_many
from DayBetes_food.errors import ConflictError, NotFoundError

UNDO_ACTION_MAX_AGE_HOURS = 24
UNDO_LABEL_MAX_LENGTH = 100
UNDO_GONE_MESSAGE = "This can no longer be undone."

# Rewritten row by row (INSERT ... ON CONFLICT (id) DO UPDATE): other rows hang
# from them, so they are never deleted to be put back. In dependency order.
# The study logs (code_conventions.md §11.2.15) hang from nothing but the user,
# and nothing hangs from them.
STUDY_LOG_TABLES = (
    "study_period",
    "context_event",
    "daily_log",
    "body_weight",
    "medication_intake",
    "sensor_change",
    "glucometer_reading",
    "study_note",
)
_ROOT_TABLES = ("catalog", "manual_intake", "fridge", "intake_event", "insulin_injections", *STUDY_LOG_TABLES)
# Replaced: the rows of the scope now are deleted and the saved ones inserted,
# with their ids. Deleted in this order and inserted in the reverse one.
_SET_TABLES = ("portion_detail", "intake_plate", "user_favorites")
# Only the link to the meal is put back: the rows themselves are never touched.
_LINK_TABLES = ("assistant_conversation", "assistant_turn")

# The closed list of (table, column) a scope can be (UNDO_SCOPES, §11.2.14).
UNDO_SCOPES = frozenset(
    {
        ("intake_event", "id"),
        ("intake_plate", "intake_event_id"),
        ("portion_detail", "intake_event_id"),
        ("portion_detail", "fridge_id"),
        ("fridge", "id"),
        ("insulin_injections", "id"),
        ("insulin_injections", "intake_event_id"),
        ("assistant_conversation", "intake_event_id"),
        ("assistant_turn", "intake_event_id"),
        ("catalog", "id"),
        ("manual_intake", "id"),
        ("user_favorites", "catalog_id"),
        ("user_favorites", "manual_intake_id"),
        *((table, "id") for table in STUDY_LOG_TABLES),
    }
)


@dataclass(frozen=True)
class Scope:
    table: str
    column: str
    values: tuple[int, ...]

    def __post_init__(self):
        if (self.table, self.column) not in UNDO_SCOPES:
            raise ValueError(f"Not an undo scope: {self.table}.{self.column}")


def meal_scopes(connection, user_id: int, event_id: int) -> list[Scope]:
    """Everything a change to a meal can touch: the meal, its plates and portions,
    its injections, the containers its portions came from (with what is in them)
    and the link of its DiaBot conversation. Only the user's own meal."""
    rows = _execute_query_many(
        connection,
        """
        SELECT DISTINCT pd.source_fridge_id AS fridge_id
        FROM portion_detail pd JOIN intake_event e ON e.id = pd.intake_event_id
        WHERE e.id = %(event_id)s AND e.users_id = %(user_id)s AND pd.source_fridge_id IS NOT NULL;
        """,
        {"event_id": event_id, "user_id": user_id},
        commit=False,
    )
    fridges = tuple(int(row["fridge_id"]) for row in rows or [])
    event = (event_id,)
    scopes = [
        Scope("intake_event", "id", event),
        Scope("intake_plate", "intake_event_id", event),
        Scope("portion_detail", "intake_event_id", event),
        Scope("insulin_injections", "intake_event_id", event),
        Scope("assistant_conversation", "intake_event_id", event),
        Scope("assistant_turn", "intake_event_id", event),
    ]
    if fridges:
        scopes += [Scope("fridge", "id", fridges), Scope("portion_detail", "fridge_id", fridges)]
    return scopes


def injection_scopes(injection_id: int) -> list[Scope]:
    return [Scope("insulin_injections", "id", (injection_id,))]


def created_injection(injection_id: int) -> dict:
    """The part of an undo for an injection the change itself created (deleting a
    cart meal but keeping its injection): it did not exist before, so undoing
    deletes it. Otherwise its dose would count twice."""
    return {"table": "insulin_injections", "column": "id", "values": [injection_id], "rows": []}


def study_log_scopes(table: str, log_id: int) -> list[Scope]:
    """One study log, corrected or deleted."""
    return [Scope(table, "id", (log_id,))]


def food_scopes(entry_table: str, entry_id: int) -> list[Scope]:
    """A food or dish being archived, with its favorites."""
    column = "catalog_id" if entry_table == "catalog" else "manual_intake_id"
    return [Scope(entry_table, "id", (entry_id,)), Scope("user_favorites", column, (entry_id,))]


def snapshot(connection, user_id: int, scopes: list[Scope]) -> list[dict]:
    """The rows of each scope as they are now. A meal is read only if it is the
    user's (`meal_scopes` already checked it); every other scope is reached
    from one of the user's rows by the route that builds it."""
    payload = []
    for scope in scopes:
        rows = _execute_query_many(
            connection,
            sql.SQL("SELECT to_jsonb(t) AS row FROM {} t WHERE {} = ANY(%(values)s) ORDER BY t.id;").format(
                sql.Identifier(scope.table), sql.Identifier(scope.column)
            ),
            {"values": list(scope.values)},
            commit=False,
        )
        payload.append(
            {
                "table": scope.table,
                "column": scope.column,
                "values": list(scope.values),
                "rows": [row["row"] for row in rows or []],
            }
        )
    return payload


def same_state(before: list[dict], after: list[dict]) -> bool:
    """Nothing changed between two snapshots of the same scopes (a form error,
    a value written as it already was): nothing to undo."""
    ignore = {"updated_at"}

    def clean(payload):
        return [
            (part["table"], part["column"], [{k: v for k, v in row.items() if k not in ignore} for row in part["rows"]])
            for part in payload
        ]

    return json.dumps(clean(before), sort_keys=True, default=str) == json.dumps(clean(after), sort_keys=True, default=str)


def save_undo(connection, user_id: int, label: str, payload: list[dict]) -> int:
    """Keep this change as the user's only undo (§11.2.14), dropping theirs and
    everyone's older than a day. Returns its id."""
    _execute_query(
        connection,
        "DELETE FROM undo_action WHERE users_id = %(user_id)s "
        "OR created_at < NOW() - make_interval(hours => %(hours)s) RETURNING id;",
        {"user_id": user_id, "hours": UNDO_ACTION_MAX_AGE_HOURS},
        commit=False,
    )
    row = _execute_query(
        connection,
        "INSERT INTO undo_action (users_id, label, payload) VALUES (%(user_id)s, %(label)s, %(payload)s) RETURNING id;",
        {"user_id": user_id, "label": label[:UNDO_LABEL_MAX_LENGTH], "payload": Jsonb(payload)},
        commit=False,
    )
    return int(row["id"])


def _columns(connection, table: str) -> list[str]:
    rows = _execute_query_many(
        connection,
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %(table)s AND is_generated = 'NEVER' "
        "ORDER BY ordinal_position;",
        {"table": table},
        commit=False,
    )
    return [row["column_name"] for row in rows]


def _parts(payload: list[dict], tables) -> list[dict]:
    return [part for table in tables for part in payload if part["table"] == table]


def undo(connection, user_id: int, undo_id: int) -> None:
    """Put back what the user's undo saved, in one transaction, and drop it.

    Raises:
        NotFoundError: no such undo of the user (done, replaced or expired).
        ConflictError: something since then is in the way (UNDO_GONE_MESSAGE).
    """
    with connection.transaction():
        row = _execute_query(
            connection,
            "DELETE FROM undo_action WHERE id = %(id)s AND users_id = %(user_id)s "
            "AND created_at >= NOW() - make_interval(hours => %(hours)s) RETURNING payload;",
            {"id": undo_id, "user_id": user_id, "hours": UNDO_ACTION_MAX_AGE_HOURS},
            commit=False,
        )
        if row is None:
            raise NotFoundError(UNDO_GONE_MESSAGE)
        payload = row["payload"]
        for part in payload:
            if (part["table"], part["column"]) not in UNDO_SCOPES:
                raise ConflictError(UNDO_GONE_MESSAGE)
        try:
            with connection.transaction():
                _restore(connection, payload)
        except (pg_errors.IntegrityError, pg_errors.DataError) as error:
            raise ConflictError(UNDO_GONE_MESSAGE) from error


def _restore(connection, payload: list[dict]) -> None:
    # 1. The sets as they are now go first: their rows point at the roots.
    for part in _parts(payload, _SET_TABLES):
        _execute_query(
            connection,
            sql.SQL("DELETE FROM {} WHERE {} = ANY(%(values)s) RETURNING id;").format(
                sql.Identifier(part["table"]), sql.Identifier(part["column"])
            ),
            {"values": part["values"]},
            commit=False,
        )
    for part in payload:
        # An injection the change created (`created_injection`).
        if (part["table"], part["column"]) == ("insulin_injections", "id") and not part["rows"]:
            _execute_query(
                connection,
                "DELETE FROM insulin_injections WHERE id = ANY(%(values)s) RETURNING id;",
                {"values": part["values"]},
                commit=False,
            )
    # 2. The roots, row by row: inserted if they were deleted, rewritten if not.
    for part in _parts(payload, _ROOT_TABLES):
        if not part["rows"]:
            continue
        columns = _columns(connection, part["table"])
        names = sql.SQL(", ").join(sql.Identifier(c) for c in columns)
        updates = sql.SQL(", ").join(sql.Identifier(c) for c in columns if c != "id")
        excluded = sql.SQL(", ").join(sql.SQL("EXCLUDED.{}").format(sql.Identifier(c)) for c in columns if c != "id")
        _execute_query(
            connection,
            sql.SQL(
                "INSERT INTO {table} ({names}) SELECT {names} FROM jsonb_populate_recordset(NULL::{table}, %(rows)s) "
                "ON CONFLICT (id) DO UPDATE SET ({updates}) = ROW({excluded}) RETURNING id;"
            ).format(table=sql.Identifier(part["table"]), names=names, updates=updates, excluded=excluded),
            {"rows": Jsonb(part["rows"])},
            commit=False,
        )
    # 3. The sets as they were, with their ids; plates before their portions.
    for part in _parts(payload, reversed(_SET_TABLES)):
        if not part["rows"]:
            continue
        columns = _columns(connection, part["table"])
        names = sql.SQL(", ").join(sql.Identifier(c) for c in columns)
        _execute_query(
            connection,
            sql.SQL("INSERT INTO {table} ({names}) SELECT {names} FROM jsonb_populate_recordset(NULL::{table}, %(rows)s) RETURNING 1;").format(
                table=sql.Identifier(part["table"]), names=names
            ),
            {"rows": Jsonb(part["rows"])},
            commit=False,
        )
    # 4. The meal a conversation was linked to (deleting a planned meal unlinks it).
    for part in _parts(payload, _LINK_TABLES):
        ids = [row["id"] for row in part["rows"]]
        if ids:
            _execute_query(
                connection,
                sql.SQL("UPDATE {} SET {} = %(value)s WHERE id = ANY(%(ids)s) RETURNING id;").format(
                    sql.Identifier(part["table"]), sql.Identifier(part["column"])
                ),
                {"value": part["values"][0], "ids": ids},
                commit=False,
            )
