"""Queries for `cgm_reading`, `pen_record` and `pen_injection` (code_conventions.md §11.2.17).

Private: every query carries its owner in the SQL. Readings and pen records are
originals, only ever added (`ON CONFLICT DO NOTHING`) and re-placed in time when
the zone of those days is known (measurement §14.6); the pen injections are
derived and replaced whole on each import, in the caller's transaction.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from DayBetes_food.database.queries.crud import _execute_query, _execute_query_many
from DayBetes_food.domain.constants import CgmReadingKind, PenDoseStatus
from DayBetes_food.domain.glucose import CgmReading, PenInjection, PenRecord


def insert_cgm_readings(connection, user_id: int, readings: list[CgmReading]) -> int:
    """Add the readings the user does not have yet; returns how many were new.
    Caller-owned transaction."""
    if not readings:
        return 0
    with connection.cursor() as cursor:
        cursor.execute("CREATE TEMP TABLE IF NOT EXISTS tmp_cgm (measured_at TIMESTAMPTZ, kind TEXT, glucose_mg_dl SMALLINT, zone TEXT) ON COMMIT DROP;")
        cursor.execute("TRUNCATE tmp_cgm;")
        with cursor.copy("COPY tmp_cgm (measured_at, kind, glucose_mg_dl, zone) FROM STDIN") as copy:
            for reading in readings:
                copy.write_row((reading.measured_at, reading.kind.value, reading.glucose_mg_dl, reading.zone))
        cursor.execute(
            """
            INSERT INTO cgm_reading (users_id, measured_at, kind, glucose_mg_dl, timezone_at_event)
            SELECT %(user_id)s, measured_at, kind, glucose_mg_dl, zone FROM tmp_cgm
            ON CONFLICT ON CONSTRAINT uq_cgm_reading_users_id_kind_measured_at DO NOTHING;
            """,
            {"user_id": user_id},
        )
        return cursor.rowcount


def insert_pen_records(connection, user_id: int, records: list[PenRecord]) -> int:
    """Add the pen rows the user does not have yet; returns how many were new.
    Caller-owned transaction."""
    if not records:
        return 0
    before = count_pen_records(connection, user_id)
    with connection.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO pen_record (users_id, recorded_at, seq, units, timezone_at_event)
            VALUES (%(user_id)s, %(recorded_at)s, %(seq)s, %(units)s, %(zone)s)
            ON CONFLICT ON CONSTRAINT uq_pen_record_users_id_recorded_at_seq DO NOTHING;
            """,
            [
                {"user_id": user_id, "recorded_at": r.recorded_at, "seq": r.seq, "units": r.units, "zone": r.zone}
                for r in records
            ],
        )
    return count_pen_records(connection, user_id) - before


def list_pen_records(connection, user_id: int) -> list[PenRecord]:
    rows = _execute_query_many(
        connection,
        "SELECT recorded_at, seq, units, timezone_at_event FROM pen_record WHERE users_id = %(user_id)s ORDER BY recorded_at, seq;",
        {"user_id": user_id},
        commit=False,
    )
    return [PenRecord(row["recorded_at"], int(row["seq"]), Decimal(row["units"]), row["timezone_at_event"]) for row in rows]


def count_pen_records(connection, user_id: int) -> int:
    row = _execute_query(
        connection, "SELECT count(*) AS n FROM pen_record WHERE users_id = %(user_id)s;", {"user_id": user_id}, commit=False
    )
    return int(row["n"])


def _pen_injection(row) -> PenInjection:
    return PenInjection(
        injected_at=row["injected_at"],
        units=Decimal(row["units"]),
        purge_units=Decimal(row["purge_units"]),
        status=PenDoseStatus(row["status"]),
        insulin_injection_id=row["insulin_injection_id"],
        confirmed=row["confirmed"],
        id=int(row["id"]),
        zone=row["timezone_at_event"],
    )


_PEN_INJECTION_COLUMNS = "id, injected_at, units, purge_units, status, confirmed, insulin_injection_id, timezone_at_event"


def list_pen_injections(connection, user_id: int, start: datetime | None = None, end: datetime | None = None) -> list[PenInjection]:
    """The user's pen injections, all or with `start <= injected_at < end`."""
    where = "users_id = %(user_id)s"
    if start is not None:
        where += " AND injected_at >= %(start)s AND injected_at < %(end)s"
    rows = _execute_query_many(
        connection,
        f"SELECT {_PEN_INJECTION_COLUMNS} FROM pen_injection WHERE {where} ORDER BY injected_at, id;",
        {"user_id": user_id, "start": start, "end": end},
        commit=False,
    )
    return [_pen_injection(row) for row in rows]


def replace_pen_injections(connection, user_id: int, injections: list[PenInjection]) -> None:
    """Replace the user's pen injections with `injections` (§11.2.17).
    Caller-owned transaction."""
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM pen_injection WHERE users_id = %(user_id)s;", {"user_id": user_id})
        if injections:
            cursor.executemany(
                """
                INSERT INTO pen_injection
                    (users_id, injected_at, units, purge_units, status, confirmed, insulin_injection_id, timezone_at_event)
                VALUES (%(user_id)s, %(injected_at)s, %(units)s, %(purge)s, %(status)s, %(confirmed)s, %(app_id)s, %(zone)s);
                """,
                [
                    {
                        "user_id": user_id,
                        "injected_at": i.injected_at,
                        "units": i.units,
                        "purge": i.purge_units,
                        "status": i.status.value,
                        "confirmed": i.confirmed,
                        "app_id": i.insulin_injection_id,
                        "zone": i.zone,
                    }
                    for i in injections
                ],
            )


def answer_pen_injection(connection, user_id: int, injection_id: int, real: bool) -> bool:
    """Store the answer to "Real dose?"; False if it is not a possible check of the user."""
    row = _execute_query(
        connection,
        "UPDATE pen_injection SET confirmed = %(real)s "
        "WHERE id = %(id)s AND users_id = %(user_id)s AND status = %(status)s RETURNING id;",
        {"real": real, "id": injection_id, "user_id": user_id, "status": PenDoseStatus.POSSIBLE_CHECK.value},
    )
    return row is not None


def list_cgm_readings(connection, user_id: int, start: datetime, end: datetime) -> list[tuple[CgmReading, str]]:
    """Readings with `start <= measured_at < end` and their zone, the earliest first."""
    rows = _execute_query_many(
        connection,
        "SELECT measured_at, kind, glucose_mg_dl, timezone_at_event FROM cgm_reading "
        "WHERE users_id = %(user_id)s AND measured_at >= %(start)s AND measured_at < %(end)s "
        "ORDER BY measured_at, kind;",
        {"user_id": user_id, "start": start, "end": end},
        commit=False,
    )
    return [
        (CgmReading(row["measured_at"], CgmReadingKind(row["kind"]), int(row["glucose_mg_dl"])), row["timezone_at_event"])
        for row in rows
    ]


def list_ended_meals(connection, user_id: int, limit: int) -> list[tuple[int, float]]:
    """(event id, minutes) of the user's last consumed meals with an end
    (measurement §14.4), the latest first; their energy comes from their portions."""
    rows = _execute_query_many(
        connection,
        """
        SELECT id, EXTRACT(EPOCH FROM (ended_at - meal_time)) / 60 AS minutes
        FROM intake_event
        WHERE users_id = %(user_id)s AND state = 'consumed' AND deleted_at IS NULL
          AND ended_at IS NOT NULL AND NOT is_rough
        ORDER BY meal_time DESC
        LIMIT %(limit)s;
        """,
        {"user_id": user_id, "limit": limit},
        commit=False,
    )
    return [(int(row["id"]), float(row["minutes"])) for row in rows]


def has_cgm_readings(connection, user_id: int) -> bool:
    row = _execute_query(
        connection,
        "SELECT EXISTS (SELECT 1 FROM cgm_reading WHERE users_id = %(user_id)s) AS found;",
        {"user_id": user_id},
        commit=False,
    )
    return bool(row["found"])


# --- Re-placing what is stored when a zone is known (measurement §14.6) ---------


@dataclass(frozen=True)
class StoredMoment:
    """A stored row by its time: enough to place it again."""

    id: int
    at: datetime
    zone: str


@dataclass(frozen=True)
class Move:
    """A stored row in its new place, or out when the new time is ambiguous."""

    id: int
    at: datetime | None
    zone: str | None


# Table -> its time column; constants, never from a request (code §11.9).
_MOVABLE = {"cgm_reading": "measured_at", "pen_record": "recorded_at"}


def list_stored_moments(connection, user_id: int, table: str) -> list[StoredMoment]:
    column = _MOVABLE[table]
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT id, {column} AS at, timezone_at_event AS zone FROM {table} WHERE users_id = %(user_id)s;",
            {"user_id": user_id},
        )
        return [StoredMoment(row["id"], row["at"], row["zone"]) for row in cursor.fetchall()]


def move_stored_rows(connection, user_id: int, table: str, moves: list[Move]) -> None:
    """Take the rows out and put them back in their new time: one at a time they
    would collide with each other. Caller-owned transaction."""
    if not moves:
        return
    column = _MOVABLE[table]
    values = "kind, glucose_mg_dl" if table == "cgm_reading" else "seq, units"
    with connection.cursor() as cursor:
        cursor.execute("CREATE TEMP TABLE IF NOT EXISTS tmp_move (id BIGINT, at TIMESTAMPTZ, zone TEXT) ON COMMIT DROP;")
        cursor.execute("TRUNCATE tmp_move;")
        with cursor.copy("COPY tmp_move (id, at, zone) FROM STDIN") as copy:
            for move in moves:
                copy.write_row((move.id, move.at, move.zone))
        cursor.execute(f"CREATE TEMP TABLE tmp_moved ON COMMIT DROP AS SELECT t.* FROM {table} t WITH NO DATA;")
        cursor.execute(
            f"""
            WITH gone AS (
                DELETE FROM {table} t USING tmp_move m
                WHERE t.id = m.id AND t.users_id = %(user_id)s
                RETURNING t.*
            )
            INSERT INTO tmp_moved SELECT * FROM gone;
            """,
            {"user_id": user_id},
        )
        cursor.execute(
            f"""
            INSERT INTO {table} (id, users_id, {column}, {values}, timezone_at_event, created_at)
            SELECT t.id, t.users_id, m.at, {", ".join("t." + v.strip() for v in values.split(","))}, m.zone, t.created_at
            FROM tmp_moved t JOIN tmp_move m ON m.id = t.id
            WHERE m.at IS NOT NULL
            ON CONFLICT DO NOTHING;
            """
        )
        cursor.execute("DROP TABLE tmp_moved;")


def list_reading_zones(connection, user_id: int, since: datetime | None) -> tuple[list[tuple[datetime, str]], datetime | None]:
    """The zones of the stored readings after `since`, as (from when, zone), and
    the time of the last one: what is already stored keeps its zone when a later
    export brings it again from somewhere else."""
    rows = _execute_query_many(
        connection,
        """
        SELECT measured_at, zone FROM (
            SELECT measured_at, timezone_at_event AS zone,
                   lag(timezone_at_event) OVER (ORDER BY measured_at) AS previous
            FROM cgm_reading
            WHERE users_id = %(user_id)s AND (%(since)s::timestamptz IS NULL OR measured_at > %(since)s)
        ) r WHERE zone IS DISTINCT FROM previous ORDER BY measured_at;
        """,
        {"user_id": user_id, "since": since},
        commit=False,
    )
    if not rows:
        return [], None
    last = _execute_query(
        connection, "SELECT max(measured_at) AS at FROM cgm_reading WHERE users_id = %(user_id)s;", {"user_id": user_id}, commit=False
    )
    return [(row["measured_at"], row["zone"]) for row in rows], last["at"]
