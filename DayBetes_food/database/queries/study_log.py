"""Queries of the study logs (code_conventions.md §11.2.15, study_conventions.md §6.3).

Eight tables with the same contract, so they share this module: private to
their owner, whose id is in every statement (§5.3), so another user's log and a
missing one give the same "not found" (§5.4); non-archivable, deleted for good.
The table and its columns come from `_SPECS`, constants of this module, never
from the request (§11.9).
"""

from dataclasses import fields as dataclass_fields
from datetime import timedelta

from psycopg import sql
from psycopg.errors import UniqueViolation

from DayBetes_food.database.mappers import study_log_row_from_row
from DayBetes_food.database.queries.sensor_brand import get_sensor_brand
from DayBetes_food.database.queries.crud import _execute_query, _execute_query_many
from DayBetes_food.domain.check_in import CarriedPeriod
from DayBetes_food.domain.constants import IntakeEventState, MealType, PenDoseStatus, StudyLogKind
from DayBetes_food.domain.study_log import (
    ContextEventValues,
    CurrentSensor,
    DailyLogValues,
    GlucometerValues,
    MedicationValues,
    PeriodValues,
    SensorChangeValues,
    StudyLogRow,
    StudyNoteValues,
    WeightValues,
)
from DayBetes_food.errors import ConflictError, NotFoundError

# kind -> (table, dataclass of its values, SQL of the moment it is listed by).
# A period or a check-in has a day, not a moment: it is listed at the start of
# that day in the zone it was logged in.
_SPECS = {
    StudyLogKind.PERIOD: ("study_period", PeriodValues, "(t.started_on::timestamp AT TIME ZONE t.timezone_at_event)"),
    StudyLogKind.CONTEXT: ("context_event", ContextEventValues, "t.started_at"),
    StudyLogKind.DAILY: ("daily_log", DailyLogValues, "(t.log_date::timestamp AT TIME ZONE t.timezone_at_event)"),
    StudyLogKind.WEIGHT: ("body_weight", WeightValues, "t.measured_at"),
    StudyLogKind.MEDICATION: ("medication_intake", MedicationValues, "t.taken_at"),
    StudyLogKind.SENSOR: ("sensor_change", SensorChangeValues, "t.changed_at"),
    StudyLogKind.GLUCOMETER: ("glucometer_reading", GlucometerValues, "t.measured_at"),
    StudyLogKind.NOTE: ("study_note", StudyNoteValues, "t.noted_at"),
}

def study_log_table(kind: StudyLogKind) -> str:
    """The table of a kind of log (the undo saves its row, §11.2.14)."""
    return _SPECS[kind][0]


_DAILY_TAKEN = "There is already a check-in for that morning."


def _columns(kind: StudyLogKind) -> list[str]:
    return [field.name for field in dataclass_fields(_SPECS[kind][1])]


def _params(values) -> dict:
    """Column -> value: enums travel as their code (§4.3), tuples as arrays."""
    params = {}
    for field in dataclass_fields(values):
        value = getattr(values, field.name)
        # A tuple of kinds is an array column (daily_log.moments).
        params[field.name] = list(value) if isinstance(value, tuple) else getattr(value, "value", value)
    return params


def _select(kind: StudyLogKind) -> sql.Composed:
    table, _values, at_sql = _SPECS[kind]
    return sql.SQL(
        "SELECT t.id, t.timezone_at_event, t.created_at, t.updated_at, {at} AS at, {columns} FROM {table} t"
    ).format(
        at=sql.SQL(at_sql),
        columns=sql.SQL(", ").join(sql.SQL("t.{}").format(sql.Identifier(column)) for column in _columns(kind)),
        table=sql.Identifier(table),
    )


def create_study_log(connection, user_id: int, kind: StudyLogKind, values, timezone_name: str, commit: bool = True) -> int:
    """Insert one log; its instants come already in UTC. A check-in for a morning
    that already has one replaces it (one per morning, uq_daily_log_users_id_log_date)."""
    table = _SPECS[kind][0]
    columns = _columns(kind)
    conflict = sql.SQL("")
    if kind is StudyLogKind.DAILY:
        conflict = sql.SQL(
            " ON CONFLICT (users_id, log_date) DO UPDATE SET {sets}, "
            "timezone_at_event = EXCLUDED.timezone_at_event, updated_at = CURRENT_TIMESTAMP"
        ).format(
            sets=sql.SQL(", ").join(
                sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(column)) for column in columns if column != "log_date"
            )
        )
    query = sql.SQL(
        "INSERT INTO {table} (users_id, timezone_at_event, {columns}) "
        "VALUES (%(user_id)s, %(timezone_at_event)s, {placeholders}){conflict} RETURNING id;"
    ).format(
        table=sql.Identifier(table),
        columns=sql.SQL(", ").join(sql.Identifier(column) for column in columns),
        placeholders=sql.SQL(", ").join(sql.Placeholder(column) for column in columns),
        conflict=conflict,
    )
    row = _execute_query(
        connection, query, {"user_id": user_id, "timezone_at_event": timezone_name, **_params(values)}, commit=commit
    )
    return int(row["id"])


def update_study_log(connection, user_id: int, kind: StudyLogKind, log_id: int, values, commit: bool = True) -> None:
    """Replace every field of one log of the user (§6.10, last write wins). Its
    zone stays the one it was logged in.

    Raises:
        NotFoundError: not a log of the user.
        ConflictError: a check-in moved to a morning that already has one.
    """
    table = _SPECS[kind][0]
    query = sql.SQL(
        "UPDATE {table} t SET {sets}, updated_at = CURRENT_TIMESTAMP "
        "WHERE t.id = %(log_id)s AND t.users_id = %(user_id)s RETURNING t.id;"
    ).format(
        table=sql.Identifier(table),
        sets=sql.SQL(", ").join(
            sql.SQL("{c} = {p}").format(c=sql.Identifier(column), p=sql.Placeholder(column)) for column in _columns(kind)
        ),
    )
    try:
        row = _execute_query(connection, query, {"log_id": log_id, "user_id": user_id, **_params(values)}, commit=commit)
    except UniqueViolation as exc:
        raise ConflictError(_DAILY_TAKEN) from exc
    if row is None:
        raise NotFoundError("That log no longer exists.")


def delete_study_log(connection, user_id: int, kind: StudyLogKind, log_id: int, commit: bool = True) -> bool:
    """Physical delete (§11.2.15): nothing points at a log. False if it is not one of the user."""
    query = sql.SQL("DELETE FROM {table} t WHERE t.id = %(log_id)s AND t.users_id = %(user_id)s RETURNING t.id;").format(
        table=sql.Identifier(_SPECS[kind][0])
    )
    return _execute_query(connection, query, {"log_id": log_id, "user_id": user_id}, commit=commit) is not None


def get_study_log(connection, user_id: int, kind: StudyLogKind, log_id: int) -> StudyLogRow | None:
    query = sql.SQL("{select} WHERE t.id = %(log_id)s AND t.users_id = %(user_id)s;").format(select=_select(kind))
    row = _execute_query(connection, query, {"log_id": log_id, "user_id": user_id}, commit=False)
    return study_log_row_from_row(kind, row) if row else None


def list_study_logs(connection, user_id: int, since, until, kinds=tuple(StudyLogKind)) -> list[StudyLogRow]:
    """The logs of the user of `kinds` (all of them by default) listed between
    two instants (`at`, half-open), the latest first. A period is listed while
    it overlaps them, not only on its first day, so a long one stays in view."""
    result: list[StudyLogRow] = []
    for kind in kinds:
        if kind is StudyLogKind.PERIOD:
            where = (
                "t.users_id = %(user_id)s AND "
                "(t.started_on::timestamp AT TIME ZONE t.timezone_at_event) < %(until)s AND "
                "(t.ended_on IS NULL OR ((t.ended_on + 1)::timestamp AT TIME ZONE t.timezone_at_event) > %(since)s)"
            )
        else:
            where = f"t.users_id = %(user_id)s AND {_SPECS[kind][2]} >= %(since)s AND {_SPECS[kind][2]} < %(until)s"
        query = sql.SQL("{select} WHERE {where};").format(select=_select(kind), where=sql.SQL(where))
        rows = _execute_query_many(connection, query, {"user_id": user_id, "since": since, "until": until}, commit=False)
        result.extend(study_log_row_from_row(kind, row) for row in rows)
    result.sort(key=lambda log: (log.at, log.created_at), reverse=True)
    return result


def list_open_periods(connection, user_id: int, today) -> list[StudyLogRow]:
    """Periods still going on `today` (local date): no end, or an end not passed.
    The page shows them so that none is left open by mistake (study §2.2 K)."""
    query = sql.SQL(
        "{select} WHERE t.users_id = %(user_id)s AND t.started_on <= %(today)s "
        "AND (t.ended_on IS NULL OR t.ended_on >= %(today)s) ORDER BY t.started_on, t.id;"
    ).format(select=_select(StudyLogKind.PERIOD))
    rows = _execute_query_many(connection, query, {"user_id": user_id, "today": today}, commit=False)
    return [study_log_row_from_row(StudyLogKind.PERIOD, row) for row in rows]


def get_daily_log(connection, user_id: int, log_date) -> StudyLogRow | None:
    """The check-in of that morning, if it was filled."""
    query = sql.SQL("{select} WHERE t.users_id = %(user_id)s AND t.log_date = %(log_date)s;").format(
        select=_select(StudyLogKind.DAILY)
    )
    row = _execute_query(connection, query, {"user_id": user_id, "log_date": log_date}, commit=False)
    return study_log_row_from_row(StudyLogKind.DAILY, row) if row else None


def get_current_sensor(connection, user_id: int) -> CurrentSensor | None:
    """The sensor put on last: the one the user wears now, with its brand
    (frontend §9.18, code §11.2.16)."""
    query = sql.SQL("{select} WHERE t.users_id = %(user_id)s ORDER BY t.changed_at DESC, t.id DESC LIMIT 1;").format(
        select=_select(StudyLogKind.SENSOR)
    )
    row = _execute_query(connection, query, {"user_id": user_id}, commit=False)
    if row is None:
        return None
    current = study_log_row_from_row(StudyLogKind.SENSOR, row)
    brand_id = current.values.sensor_brand_id
    return CurrentSensor(row=current, brand=get_sensor_brand(connection, user_id, brand_id) if brand_id else None)


def list_medication_names(connection, user_id: int, limit: int = 30) -> list[str]:
    """The user's own list of medications and supplements (study §2.2 Q): the
    names they already wrote, the most recently taken first."""
    rows = _execute_query_many(
        connection,
        """
        SELECT t.name
        FROM medication_intake t
        WHERE t.users_id = %(user_id)s
        GROUP BY t.name
        ORDER BY max(t.taken_at) DESC
        LIMIT %(limit)s;
        """,
        {"user_id": user_id, "limit": limit},
        commit=False,
    )
    return [row["name"] for row in rows]


def list_log_kinds(connection, user_id: int, kind: StudyLogKind, limit: int = 30) -> list[str]:
    """The kinds the user already gave their periods or context events (built-in
    values and their own words, 2026-12-03), the most recent first."""
    table, moment = {
        StudyLogKind.PERIOD: ("study_period", "started_on"),
        StudyLogKind.CONTEXT: ("context_event", "started_at"),
    }[kind]
    rows = _execute_query_many(
        connection,
        sql.SQL(
            """
            SELECT t.kind
            FROM {} t
            WHERE t.users_id = %(user_id)s
            GROUP BY t.kind
            ORDER BY max(t.{}) DESC
            LIMIT %(limit)s;
            """
        ).format(sql.Identifier(table), sql.Identifier(moment)),
        {"user_id": user_id, "limit": limit},
        commit=False,
    )
    return [row["kind"] for row in rows]


def list_log_suggestions(connection, user_id: int) -> dict:
    """What the pop-ups that take free words suggest: medication names and the
    kinds of periods and context events used before."""
    return {
        StudyLogKind.MEDICATION: list_medication_names(connection, user_id),
        StudyLogKind.PERIOD: list_log_kinds(connection, user_id, StudyLogKind.PERIOD),
        StudyLogKind.CONTEXT: list_log_kinds(connection, user_id, StudyLogKind.CONTEXT),
    }



# --- The morning check-in's day question (study §2.2 O, 2026-12-13) ----------------


def list_carried_periods(connection, user_id: int, log_date) -> list[CarriedPeriod]:
    """The periods that were going on the day before `log_date`."""
    rows = _execute_query_many(
        connection,
        """
        SELECT t.id, t.kind, t.started_on, t.ended_on
        FROM study_period t
        WHERE t.users_id = %(user_id)s AND t.started_on <= %(yesterday)s
          AND (t.ended_on IS NULL OR t.ended_on >= %(yesterday)s)
        ORDER BY t.started_on, t.id;
        """,
        {"user_id": user_id, "yesterday": log_date - timedelta(days=1)},
        commit=False,
    )
    return [CarriedPeriod(int(r["id"]), r["kind"], r["started_on"], r["ended_on"]) for r in rows]


def list_unusual_days(connection, user_id: int, first_day, last_day) -> set:
    """The days in [first_day, last_day] the morning check-in after them called
    not usual (study §2.2 O): the check-in of a morning answers for the day before."""
    rows = _execute_query_many(
        connection,
        "SELECT log_date - 1 AS day FROM daily_log WHERE users_id = %(user_id)s AND usual_day IS FALSE "
        "AND log_date BETWEEN %(first)s AND %(last)s;",
        {"user_id": user_id, "first": first_day + timedelta(days=1), "last": last_day + timedelta(days=1)},
        commit=False,
    )
    return {row["day"] for row in rows}


def set_period_end(connection, user_id: int, period_id: int, ended_on, commit: bool = True) -> None:
    """Move the end of one period of the user (never before its start)."""
    _execute_query(
        connection,
        "UPDATE study_period SET ended_on = GREATEST(%(ended_on)s, started_on), updated_at = CURRENT_TIMESTAMP "
        "WHERE id = %(period_id)s AND users_id = %(user_id)s;",
        {"ended_on": ended_on, "period_id": period_id, "user_id": user_id},
        commit=commit,
    )


def count_day_kinds(connection, user_id: int, since) -> dict[str, int]:
    """Periods started since `since`, by kind."""
    rows = _execute_query_many(
        connection,
        "SELECT kind, COUNT(*) AS n FROM study_period WHERE users_id = %(user_id)s AND started_on >= %(since)s GROUP BY kind;",
        {"user_id": user_id, "since": since},
        commit=False,
    )
    return {r["kind"]: int(r["n"]) for r in rows}


def count_hour_kinds(connection, user_id: int, since_day, since_at) -> dict[str, int]:
    """Hour contexts since then, by kind: those logged with hours and those
    marked in a check-in."""
    rows = _execute_query_many(
        connection,
        """
        SELECT kind, COUNT(*) AS n FROM (
            SELECT kind FROM context_event WHERE users_id = %(user_id)s AND started_at >= %(since_at)s
            UNION ALL
            SELECT unnest(moments) FROM daily_log WHERE users_id = %(user_id)s AND log_date >= %(since_day)s
        ) used GROUP BY kind;
        """,
        {"user_id": user_id, "since_day": since_day, "since_at": since_at},
        commit=False,
    )
    return {r["kind"]: int(r["n"]) for r in rows}


def list_context_kinds_between(connection, user_id: int, since, until) -> list[str]:
    """The kinds of the context events that started between two instants."""
    rows = _execute_query_many(
        connection,
        "SELECT DISTINCT kind FROM context_event WHERE users_id = %(user_id)s "
        "AND started_at >= %(since)s AND started_at < %(until)s;",
        {"user_id": user_id, "since": since, "until": until},
        commit=False,
    )
    return [r["kind"] for r in rows]


def first_night_activity(connection, user_id: int, since, until):
    """The first dose or eaten meal between two instants: (at, units, rescue),
    units None for a meal; None if there was neither. A dose counts from the
    app or from the pen alone (a possible check only once confirmed), so the
    nights without the app open count too."""
    row = _execute_query(
        connection,
        """
        SELECT at, units, rescue FROM (
            SELECT shot_time AS at, units, FALSE AS rescue FROM insulin_injections
            WHERE users_id = %(user_id)s AND shot_time >= %(since)s AND shot_time < %(until)s
            UNION ALL
            SELECT injected_at, units::real, FALSE FROM pen_injection
            WHERE users_id = %(user_id)s AND injected_at >= %(since)s AND injected_at < %(until)s
              AND (status <> %(possible_check)s OR confirmed)
            UNION ALL
            SELECT meal_time, NULL::real, meal_type IS NOT DISTINCT FROM %(rescue)s FROM intake_event
            WHERE users_id = %(user_id)s AND state = %(consumed)s
              AND meal_time >= %(since)s AND meal_time < %(until)s
        ) night ORDER BY at LIMIT 1;
        """,
        {
            "user_id": user_id,
            "since": since,
            "until": until,
            "consumed": IntakeEventState.CONSUMED.value,
            "possible_check": PenDoseStatus.POSSIBLE_CHECK.value,
            "rescue": MealType.RESCUE.value,
        },
        commit=False,
    )
    if row is None:
        return None
    return row["at"], (float(row["units"]) if row["units"] is not None else None), bool(row["rescue"])


def has_glucometer_reading(connection, user_id: int, since, until, reason) -> bool:
    row = _execute_query(
        connection,
        "SELECT 1 AS ok FROM glucometer_reading WHERE users_id = %(user_id)s AND reason = %(reason)s "
        "AND measured_at >= %(since)s AND measured_at < %(until)s LIMIT 1;",
        {"user_id": user_id, "since": since, "until": until, "reason": reason.value},
        commit=False,
    )
    return row is not None
