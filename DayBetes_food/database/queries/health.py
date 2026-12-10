"""Queries for the watch data (code_conventions.md §11.2.18).

Private: every query carries its owner in the SQL. The writes of an import are
caller-owned (`commit=False`): services/health.py runs them in one transaction.
"""

from dataclasses import dataclass, replace
from datetime import date, datetime, timezone

from DayBetes_food.database.queries.crud import _execute_query, _execute_query_many
from DayBetes_food.domain.constants import SleepKind, StopAnswer, WorkoutKind, WorkoutOrigin
from DayBetes_food.domain.health import (
    BodyDay,
    BodyInterval,
    HealthFile,
    ImportedWeight,
    ImportedWorkout,
    SleepSession,
    Workout,
    WorkoutStop,
    WorkoutValues,
    corrected_minutes,
)
from DayBetes_food.domain.zones import ZoneChange


@dataclass(frozen=True)
class HealthCoverage:
    """What the imports cover: a day outside it is not imported, not empty."""

    covered_from: datetime
    covered_until: datetime


def lock_user(connection, user_id: int) -> None:
    """Two imports of one user wait for each other (§6.8). NO KEY, so the rest
    of their writes, which only reference the user, do not wait."""
    _execute_query(connection, "SELECT id FROM users WHERE id = %(user_id)s FOR NO KEY UPDATE;", {"user_id": user_id}, commit=False)


# --- Imports and zones ------------------------------------------------------------


def get_health_coverage(connection, user_id: int) -> HealthCoverage | None:
    row = _execute_query(
        connection,
        "SELECT min(covered_from) AS since, max(covered_until) AS until FROM health_import WHERE users_id = %(user_id)s;",
        {"user_id": user_id},
        commit=False,
    )
    return HealthCoverage(row["since"], row["until"]) if row and row["since"] else None


def create_health_import(connection, user_id: int, file: HealthFile) -> None:
    _execute_query(
        connection,
        """
        INSERT INTO health_import (users_id, exported_at, covered_from, covered_until, rules_version)
        VALUES (%(user_id)s, %(exported_at)s, %(covered_from)s, %(exported_at)s, %(rules)s) RETURNING id;
        """,
        {
            "user_id": user_id,
            "exported_at": file.exported_at,
            "covered_from": file.covered_from,
            "rules": file.rules_version,
        },
        commit=False,
    )


def list_zone_changes(connection, user_id: int) -> list[ZoneChange]:
    rows = _execute_query_many(
        connection,
        "SELECT id, changed_at, timezone, earliest_at, latest_at, is_confirmed FROM timezone_change "
        "WHERE users_id = %(user_id)s ORDER BY changed_at;",
        {"user_id": user_id},
        commit=False,
    )
    return [
        ZoneChange(r["changed_at"], r["timezone"], r["earliest_at"], r["latest_at"], r["is_confirmed"], int(r["id"])) for r in rows
    ]


def replace_zone_changes(connection, user_id: int, since: datetime, changes: list[ZoneChange]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "DELETE FROM timezone_change WHERE users_id = %(user_id)s AND changed_at >= %(since)s;",
            {"user_id": user_id, "since": since},
        )
        cursor.executemany(
            """
            INSERT INTO timezone_change (users_id, changed_at, timezone, earliest_at, latest_at, is_confirmed)
            VALUES (%(user_id)s, %(at)s, %(zone)s, %(earliest)s, %(latest)s, %(confirmed)s);
            """,
            [
                {
                    "user_id": user_id,
                    "at": c.changed_at,
                    "zone": c.timezone,
                    "earliest": c.earliest_at,
                    "latest": c.latest_at,
                    "confirmed": c.is_confirmed,
                }
                for c in changes
            ],
        )


def confirm_zone_change(connection, user_id: int, change_id: int, changed_at: datetime) -> None:
    _execute_query(
        connection,
        "UPDATE timezone_change SET changed_at = %(at)s, is_confirmed = TRUE "
        "WHERE id = %(id)s AND users_id = %(user_id)s RETURNING id;",
        {"at": changed_at, "id": change_id, "user_id": user_id},
        commit=False,
    )


def refresh_body_zones(connection, user_id: int, since: datetime, until: datetime) -> None:
    """The zone of what the watch recorded in a window, after its change moved."""
    for table in ("workout", "sleep_session", "body_interval"):
        condition = f" AND t.origin = '{WorkoutOrigin.IMPORTED.value}'" if table == "workout" else ""
        _execute_query(
            connection,
            f"""
            UPDATE {table} t SET timezone_at_event = c.timezone
            FROM timezone_change c
            WHERE t.users_id = %(user_id)s AND c.users_id = %(user_id)s
              AND t.started_at >= %(since)s AND t.started_at <= %(until)s{condition}
              AND c.changed_at = (SELECT max(changed_at) FROM timezone_change
                                  WHERE users_id = %(user_id)s AND changed_at <= t.started_at)
            RETURNING 1 AS ok;
            """,
            {"user_id": user_id, "since": since, "until": until},
            commit=False,
        )


# --- Body: sleep, intervals and days ------------------------------------------------


def replace_body_data(connection, user_id: int, file: HealthFile, first_day: date, zone_of) -> None:
    """Sleep, intervals and days of the period the file covers, written again
    whole. `zone_of(instant)` names the zone of a moment."""
    owner = {"user_id": user_id, "since": file.covered_from, "day": first_day}
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM sleep_session WHERE users_id = %(user_id)s AND ended_at >= %(since)s;", owner)
        cursor.execute("DELETE FROM body_interval WHERE users_id = %(user_id)s AND started_at >= %(since)s;", owner)
        cursor.execute("DELETE FROM body_day WHERE users_id = %(user_id)s AND day >= %(day)s;", owner)
        with cursor.copy(
            "COPY sleep_session (users_id, kind, started_at, ended_at, asleep_minutes, wake_date, timezone_at_event) FROM STDIN"
        ) as copy:
            for s in file.sleep:
                copy.write_row(
                    (user_id, s.kind.value, s.started_at, s.ended_at, s.asleep_minutes, s.wake_date, zone_of(s.started_at))
                )
        with cursor.copy(
            "COPY body_interval (users_id, started_at, bpm, mets, steps, minutes_with_data, timezone_at_event) FROM STDIN"
        ) as copy:
            for i in file.intervals:
                copy.write_row((user_id, i.started_at, i.bpm, i.mets, i.steps, i.minutes_with_data, zone_of(i.started_at)))
        with cursor.copy(
            "COPY body_day (users_id, day, resting_bpm, sleep_bpm, night_sdnn_ms, night_rmssd_ms, vo2_max) FROM STDIN"
        ) as copy:
            for d in file.days:
                if d.day >= first_day:
                    copy.write_row(
                        (user_id, d.day, d.resting_bpm, d.sleep_bpm, d.night_sdnn_ms, d.night_rmssd_ms, d.vo2_max)
                    )


def list_sleep_between(connection, user_id: int, start: datetime, end: datetime) -> list[SleepSession]:
    """Nights and naps that touch `start`..`end`."""
    return _sleep_rows(
        connection, "started_at < %(end)s AND ended_at > %(start)s", {"user_id": user_id, "start": start, "end": end}
    )


def list_sleep_of_days(connection, user_id: int, first_day: date, last_day: date) -> list[SleepSession]:
    """Nights and naps by the day the user got up, both included."""
    return _sleep_rows(
        connection, "wake_date >= %(first)s AND wake_date <= %(last)s", {"user_id": user_id, "first": first_day, "last": last_day}
    )


def _sleep_rows(connection, where: str, params: dict) -> list[SleepSession]:
    rows = _execute_query_many(
        connection,
        "SELECT kind, started_at, ended_at, asleep_minutes, wake_date FROM sleep_session "
        f"WHERE users_id = %(user_id)s AND {where} ORDER BY started_at;",
        params,
        commit=False,
    )
    return [SleepSession(SleepKind(r["kind"]), r["started_at"], r["ended_at"], int(r["asleep_minutes"]), r["wake_date"]) for r in rows]


def list_body_intervals(connection, user_id: int, start: datetime, end: datetime) -> list[BodyInterval]:
    rows = _execute_query_many(
        connection,
        "SELECT started_at, bpm, mets, steps, minutes_with_data FROM body_interval "
        "WHERE users_id = %(user_id)s AND started_at >= %(start)s AND started_at < %(end)s ORDER BY started_at;",
        {"user_id": user_id, "start": start, "end": end},
        commit=False,
    )
    return [
        BodyInterval(
            r["started_at"], r["bpm"], float(r["mets"]) if r["mets"] is not None else None, r["steps"], int(r["minutes_with_data"])
        )
        for r in rows
    ]


def list_body_days(connection, user_id: int, first_day: date, last_day: date) -> list[BodyDay]:
    rows = _execute_query_many(
        connection,
        "SELECT day, resting_bpm, sleep_bpm, night_sdnn_ms, night_rmssd_ms, vo2_max FROM body_day "
        "WHERE users_id = %(user_id)s AND day >= %(first)s AND day <= %(last)s ORDER BY day;",
        {"user_id": user_id, "first": first_day, "last": last_day},
        commit=False,
    )
    return [
        BodyDay(
            r["day"],
            r["resting_bpm"],
            r["sleep_bpm"],
            r["night_sdnn_ms"],
            r["night_rmssd_ms"],
            float(r["vo2_max"]) if r["vo2_max"] is not None else None,
        )
        for r in rows
    ]


# --- Weight -----------------------------------------------------------------------


@dataclass(frozen=True)
class KnownWeight:
    """A weight some import already read, and its log if it still has one."""

    weight_kg: float  # as Apple Health had it
    weight_id: int | None
    logged_kg: float | None


def list_known_weights(connection, user_id: int) -> dict[datetime, KnownWeight]:
    """By its moment in Apple Health, the ones the user deleted too."""
    rows = _execute_query_many(
        connection,
        "SELECT i.measured_at, i.weight_kg, b.id AS weight_id, b.weight_kg AS logged_kg FROM imported_weight i "
        "LEFT JOIN body_weight b ON b.id = i.weight_id AND b.users_id = i.users_id WHERE i.users_id = %(user_id)s;",
        {"user_id": user_id},
        commit=False,
    )
    return {
        r["measured_at"]: KnownWeight(
            float(r["weight_kg"]), r["weight_id"], float(r["logged_kg"]) if r["logged_kg"] is not None else None
        )
        for r in rows
    }


def list_imported_weight_ids(connection, user_id: int) -> set[int]:
    rows = _execute_query_many(
        connection,
        "SELECT weight_id FROM imported_weight WHERE users_id = %(user_id)s AND weight_id IS NOT NULL;",
        {"user_id": user_id},
        commit=False,
    )
    return {int(r["weight_id"]) for r in rows}


def list_own_weight_days(connection, user_id: int) -> set[date]:
    """The local days with a weight the user wrote in the app."""
    rows = _execute_query_many(
        connection,
        "SELECT DISTINCT (b.measured_at AT TIME ZONE b.timezone_at_event)::date AS day FROM body_weight b "
        "WHERE b.users_id = %(user_id)s AND NOT EXISTS (SELECT 1 FROM imported_weight i WHERE i.weight_id = b.id);",
        {"user_id": user_id},
        commit=False,
    )
    return {r["day"] for r in rows}


def save_known_weight(connection, user_id: int, weight: ImportedWeight, weight_id: int | None) -> None:
    _execute_query(
        connection,
        """
        INSERT INTO imported_weight (users_id, measured_at, weight_kg, weight_id)
        VALUES (%(user_id)s, %(at)s, %(kg)s, %(weight_id)s)
        ON CONFLICT (users_id, measured_at) DO UPDATE SET weight_kg = EXCLUDED.weight_kg
        RETURNING 1 AS ok;
        """,
        {"user_id": user_id, "at": weight.measured_at, "kg": weight.weight_kg, "weight_id": weight_id},
        commit=False,
    )


def correct_imported_weight(connection, user_id: int, weight_id: int, weight_kg: float) -> None:
    _execute_query(
        connection,
        "UPDATE body_weight SET weight_kg = %(kg)s, updated_at = CURRENT_TIMESTAMP "
        "WHERE id = %(id)s AND users_id = %(user_id)s RETURNING id;",
        {"kg": weight_kg, "id": weight_id, "user_id": user_id},
        commit=False,
    )


# --- Workouts ---------------------------------------------------------------------


_WORKOUT_COLUMNS = (
    "id, origin, kind, name, started_at, ended_at, corrected_end_at, active_minutes, distance_m, effort_user, effort_watch, "
    "note, timezone_at_event, "
    "(SELECT json_agg(json_build_array(s.id, EXTRACT(EPOCH FROM s.started_at), EXTRACT(EPOCH FROM s.ended_at), s.answer) "
    "ORDER BY s.started_at) FROM workout_stop s WHERE s.workout_id = workout.id AND s.users_id = workout.users_id) AS stops"
)


def _workout(row) -> Workout:
    """With the corrections of the user on: every reader sees the real end."""
    origin, recorded, corrected = WorkoutOrigin(row["origin"]), row["ended_at"], row["corrected_end_at"]
    if corrected is not None and origin is WorkoutOrigin.IMPORTED and corrected >= recorded:
        corrected = None  # the file now ends it even earlier
    moment = lambda seconds: datetime.fromtimestamp(float(seconds), timezone.utc)  # noqa: E731
    stops = [
        WorkoutStop(int(i), moment(a), moment(b), StopAnswer(answer) if answer else None, moment(b) >= recorded)
        for i, a, b, answer in row["stops"] or []
    ]
    workout = Workout(
        id=int(row["id"]),
        origin=WorkoutOrigin(row["origin"]),
        kind=WorkoutKind(row["kind"]),
        name=row["name"],
        started_at=row["started_at"],
        ended_at=corrected or recorded,
        active_minutes=float(row["active_minutes"]),
        distance_m=row["distance_m"],
        effort_user=row["effort_user"],
        effort_watch=row["effort_watch"],
        note=row["note"],
        timezone_at_event=row["timezone_at_event"],
        recorded_end_at=recorded,
        is_end_corrected=corrected is not None,
        stops=stops,
    )
    if corrected is None and not workout.pauses:
        return workout
    active = workout.active_minutes
    if corrected is not None and corrected > recorded:  # one the user wrote, now longer
        active += (corrected - recorded).total_seconds() / 60
    return replace(workout, active_minutes=corrected_minutes(active, workout.started_at, workout.ended_at, workout.pauses))


def list_imported_spans(connection, user_id: int, since: datetime) -> list[tuple[int, datetime, datetime]]:
    """(id, start, end) of the imported workouts from `since`, hidden ones too."""
    rows = _execute_query_many(
        connection,
        "SELECT id, started_at, ended_at FROM workout WHERE users_id = %(user_id)s AND origin = %(origin)s "
        "AND started_at >= %(since)s ORDER BY started_at;",
        {"user_id": user_id, "origin": WorkoutOrigin.IMPORTED.value, "since": since},
        commit=False,
    )
    return [(int(r["id"]), r["started_at"], r["ended_at"]) for r in rows]


def move_imported_workout(connection, user_id: int, workout_id: int, start: datetime, end: datetime) -> None:
    """A workout the file now brings from its other copy: it keeps its note."""
    _execute_query(
        connection,
        "UPDATE workout SET started_at = %(start)s, ended_at = %(end)s, "
        "corrected_end_at = CASE WHEN corrected_end_at > %(start)s THEN corrected_end_at END WHERE id = %(id)s AND users_id = %(user_id)s RETURNING id;",
        {"start": start, "end": end, "id": workout_id, "user_id": user_id},
        commit=False,
    )


def upsert_imported_workout(connection, user_id: int, workout: ImportedWorkout, zone: str) -> bool:
    """Write an imported workout with its heart rate; whether it was new. The
    note, the hidden mark, the corrected end and the answered stops are the
    user's and are never touched."""
    row = _execute_query(
        connection,
        f"""
        INSERT INTO workout (users_id, origin, kind, name, started_at, ended_at, active_minutes, distance_m,
                             effort_user, effort_watch, source, timezone_at_event)
        VALUES (%(user_id)s, '{WorkoutOrigin.IMPORTED.value}', %(kind)s, %(name)s, %(start)s, %(end)s, %(minutes)s,
                %(distance)s, %(effort_user)s, %(effort_watch)s, %(source)s, %(zone)s)
        ON CONFLICT (users_id, started_at) WHERE origin = '{WorkoutOrigin.IMPORTED.value}' DO UPDATE SET
            kind = EXCLUDED.kind, name = EXCLUDED.name, ended_at = EXCLUDED.ended_at,
            active_minutes = EXCLUDED.active_minutes, distance_m = EXCLUDED.distance_m,
            effort_user = EXCLUDED.effort_user, effort_watch = EXCLUDED.effort_watch,
            source = EXCLUDED.source, timezone_at_event = EXCLUDED.timezone_at_event, updated_at = CURRENT_TIMESTAMP
        RETURNING id, (xmax = 0) AS is_new;
        """,
        {
            "user_id": user_id,
            "kind": workout.kind.value,
            "name": workout.name,
            "start": workout.started_at,
            "end": workout.ended_at,
            "minutes": workout.active_minutes,
            "distance": workout.distance_m,
            "effort_user": workout.effort_user,
            "effort_watch": workout.effort_watch,
            "source": workout.source.value,
            "zone": zone,
        },
        commit=False,
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "DELETE FROM workout_minute WHERE workout_id = %(id)s AND users_id = %(user_id)s;", {"id": row["id"], "user_id": user_id}
        )
        with cursor.copy("COPY workout_minute (workout_id, users_id, minute, bpm) FROM STDIN") as copy:
            for minute, bpm in workout.heart:
                copy.write_row((row["id"], user_id, minute, bpm))
        cursor.execute(
            "DELETE FROM workout_stop WHERE workout_id = %(id)s AND users_id = %(user_id)s AND answer IS NULL;",
            {"id": row["id"], "user_id": user_id},
        )
        for start, end in workout.stops:
            cursor.execute(
                "INSERT INTO workout_stop (workout_id, users_id, started_at, ended_at) "
                "SELECT %(id)s, %(user_id)s, %(start)s, %(end)s WHERE NOT EXISTS (SELECT 1 FROM workout_stop "
                "WHERE workout_id = %(id)s AND started_at < %(end)s AND ended_at > %(start)s);",
                {"id": row["id"], "user_id": user_id, "start": start, "end": end},
            )
    return bool(row["is_new"])


def create_own_workout(connection, user_id: int, values: WorkoutValues, start: datetime, end: datetime, zone: str) -> int:
    """A workout the user writes; `start` and `end` are aware."""
    row = _execute_query(
        connection,
        """
        INSERT INTO workout (users_id, origin, kind, name, started_at, ended_at, active_minutes, effort_user, timezone_at_event)
        VALUES (%(user_id)s, %(origin)s, %(kind)s, %(name)s, %(start)s, %(end)s, %(minutes)s, %(effort)s, %(zone)s)
        RETURNING id;
        """,
        {
            "user_id": user_id,
            "origin": values.origin.value,
            "kind": values.kind.value,
            "name": values.name,
            "start": start,
            "end": end,
            "minutes": values.minutes,
            "effort": values.effort_user,
            "zone": zone,
        },
    )
    return int(row["id"])


def list_workouts_between(connection, user_id: int, start: datetime, end: datetime) -> list[Workout]:
    """The visible workouts that touch `start`..`end`, the earliest first."""
    rows = _execute_query_many(
        connection,
        f"SELECT {_WORKOUT_COLUMNS} FROM workout WHERE users_id = %(user_id)s AND NOT is_hidden "
        "AND started_at < %(end)s AND COALESCE(corrected_end_at, ended_at) > %(start)s ORDER BY started_at, id;",
        {"user_id": user_id, "start": start, "end": end},
        commit=False,
    )
    return [_workout(row) for row in rows]


def get_workout(connection, user_id: int, workout_id: int) -> Workout | None:
    row = _execute_query(
        connection,
        f"SELECT {_WORKOUT_COLUMNS} FROM workout WHERE id = %(id)s AND users_id = %(user_id)s AND NOT is_hidden;",
        {"id": workout_id, "user_id": user_id},
        commit=False,
    )
    return _workout(row) if row else None


def list_similar_workouts(connection, user_id: int, workout: Workout, limit: int) -> list[Workout]:
    """The last `limit` visible workouts of its kind up to it, itself included, the earliest first."""
    rows = _execute_query_many(
        connection,
        f"SELECT {_WORKOUT_COLUMNS} FROM workout WHERE users_id = %(user_id)s AND NOT is_hidden AND kind = %(kind)s "
        "AND started_at <= %(start)s ORDER BY started_at DESC, id DESC LIMIT %(limit)s;",
        {"user_id": user_id, "kind": workout.kind.value, "start": workout.started_at, "limit": limit},
        commit=False,
    )
    return [_workout(row) for row in reversed(rows)]


def list_workout_minutes(connection, user_id: int, workout_id: int) -> list[tuple[int, int]]:
    rows = _execute_query_many(
        connection,
        "SELECT minute, bpm FROM workout_minute WHERE workout_id = %(id)s AND users_id = %(user_id)s ORDER BY minute;",
        {"id": workout_id, "user_id": user_id},
        commit=False,
    )
    return [(int(row["minute"]), int(row["bpm"])) for row in rows]


def set_workout_end(connection, user_id: int, workout_id: int, end: datetime | None) -> None:
    """The real end, or None to go back to the recorded one. Caller-owned transaction."""
    _execute_query(
        connection,
        "UPDATE workout SET corrected_end_at = %(end)s, updated_at = CURRENT_TIMESTAMP "
        "WHERE id = %(id)s AND users_id = %(user_id)s RETURNING id;",
        {"end": end, "id": workout_id, "user_id": user_id},
        commit=False,
    )


def set_stop_answer(connection, user_id: int, stop_id: int, answer: StopAnswer | None) -> None:
    _execute_query(
        connection,
        "UPDATE workout_stop SET answer = %(answer)s WHERE id = %(id)s AND users_id = %(user_id)s RETURNING id;",
        {"answer": answer.value if answer else None, "id": stop_id, "user_id": user_id},
        commit=False,
    )


def set_workout_note(connection, user_id: int, workout_id: int, note: str | None) -> bool:
    row = _execute_query(
        connection,
        "UPDATE workout SET note = %(note)s, updated_at = CURRENT_TIMESTAMP "
        "WHERE id = %(id)s AND users_id = %(user_id)s AND NOT is_hidden RETURNING id;",
        {"note": note, "id": workout_id, "user_id": user_id},
    )
    return row is not None


def remove_workout(connection, user_id: int, workout: Workout) -> bool:
    """Hide an imported workout, which would come back with the next import;
    delete one the user wrote."""
    if workout.origin is WorkoutOrigin.IMPORTED:
        query = (
            "UPDATE workout SET is_hidden = TRUE, updated_at = CURRENT_TIMESTAMP "
            "WHERE id = %(id)s AND users_id = %(user_id)s RETURNING id;"
        )
    else:
        query = "DELETE FROM workout WHERE id = %(id)s AND users_id = %(user_id)s RETURNING id;"
    return _execute_query(connection, query, {"id": workout.id, "user_id": user_id}) is not None
