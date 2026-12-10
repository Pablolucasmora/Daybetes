"""Queries for `meal_guess_answer`, `meal_guess_day` and `meal_rule_version`
(code_conventions.md §11.2.19).

Private: every query carries its owner in the SQL. The writes run in the
caller's transaction.
"""

from dataclasses import dataclass
from datetime import date, datetime

from DayBetes_food.database.queries.crud import _execute_query, _execute_query_many
from DayBetes_food.domain.constants import InsulinType, MealGuessAnswer, MealType
from DayBetes_food.domain.meal_guess import Calibration, MealRule, RapidDose


@dataclass(frozen=True)
class StoredAnswer:
    id: int
    answer: MealGuessAnswer
    dose_at: datetime | None
    event_id: int | None
    meal_time: datetime | None  # of its meal
    has_detail: bool  # the user added something to its meal
    units: float | None
    meal_type: MealType | None = None  # of its meal


@dataclass(frozen=True)
class GuessDay:
    is_odd: bool = False
    is_skipped: bool = False


@dataclass(frozen=True)
class RuleVersion:
    id: int
    rule: MealRule
    created_at: datetime
    reverted_at: datetime | None


_RULE_COLUMNS = "gap_minutes, min_units, max_glucose_mg_dl, separation_minutes"
_RULE_VALUES = "%(gap)s, %(min_units)s, %(max_glucose)s, %(separation)s"


def _rule_params(rule: MealRule) -> dict:
    return {
        "gap": rule.gap_minutes,
        "min_units": rule.min_units,
        "max_glucose": rule.max_glucose,
        "separation": rule.separation_minutes,
    }


# An answer whose meal was deleted says nothing any more: the dose is asked again.
_ANSWER_SELECT = f"""
    SELECT a.id, a.answer, a.dose_at, a.intake_event_id, a.units, e.meal_time, e.meal_type,
           (NOT e.is_rough OR num_nonnulls(e.rough_carbs, e.rough_high_fat, e.rough_high_protein) > 0) AS has_detail
    FROM meal_guess_answer a
    LEFT JOIN intake_event e ON e.id = a.intake_event_id AND e.deleted_at IS NULL
    WHERE a.users_id = %(user_id)s AND (a.answer = '{MealGuessAnswer.NOT_MEAL.value}' OR e.id IS NOT NULL)
"""


def _stored_answer(row) -> StoredAnswer:
    return StoredAnswer(
        id=int(row["id"]),
        answer=MealGuessAnswer(row["answer"]),
        dose_at=row["dose_at"],
        event_id=row["intake_event_id"],
        meal_time=row["meal_time"],
        has_detail=bool(row["has_detail"]),
        units=float(row["units"]) if row["units"] is not None else None,
        meal_type=MealType(row["meal_type"]) if row["meal_type"] else None,
    )


def list_meal_guess_answers(connection, user_id: int, start: datetime, end: datetime) -> list[StoredAnswer]:
    """The answers whose dose, or whose meal without one, is in `[start, end)`."""
    rows = _execute_query_many(
        connection,
        f"""{_ANSWER_SELECT}
          AND COALESCE(a.dose_at, e.meal_time) >= %(start)s AND COALESCE(a.dose_at, e.meal_time) < %(end)s
        ORDER BY COALESCE(a.dose_at, e.meal_time), a.id;""",
        {"user_id": user_id, "start": start, "end": end},
        commit=False,
    )
    return [_stored_answer(row) for row in rows]


def get_meal_guess_answer(connection, user_id: int, answer_id: int) -> StoredAnswer | None:
    row = _execute_query(
        connection, f"{_ANSWER_SELECT} AND a.id = %(id)s;", {"user_id": user_id, "id": answer_id}, commit=False
    )
    return _stored_answer(row) if row else None


def save_meal_guess_answer(
    connection,
    user_id: int,
    answer: MealGuessAnswer,
    dose: RapidDose | None,
    event_id: int | None,
    rule: MealRule,
    zone: str,
) -> None:
    """Store an answer in place of the one its dose had. Caller-owned transaction."""
    if dose is not None:
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM meal_guess_answer WHERE users_id = %(user_id)s AND dose_at = %(dose_at)s;",
                {"user_id": user_id, "dose_at": dose.at},
            )
    _execute_query(
        connection,
        f"""
        INSERT INTO meal_guess_answer
            (users_id, dose_at, answer, intake_event_id, units, glucose_mg_dl, {_RULE_COLUMNS}, timezone_at_event)
        VALUES (%(user_id)s, %(dose_at)s, %(answer)s, %(event_id)s, %(units)s, %(glucose)s, {_RULE_VALUES}, %(zone)s)
        RETURNING id;
        """,
        {
            "user_id": user_id,
            "dose_at": dose.at if dose else None,
            "answer": answer.value,
            "event_id": event_id,
            "units": dose.units or None if dose else None,
            "glucose": dose.glucose if dose else None,
            "zone": zone,
            **_rule_params(rule),
        },
        commit=False,
    )


def delete_meal_guess_answer(connection, user_id: int, answer_id: int) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "DELETE FROM meal_guess_answer WHERE id = %(id)s AND users_id = %(user_id)s;",
            {"id": answer_id, "user_id": user_id},
        )


def move_meal_guess_answers(connection, user_id: int, moves: list[tuple[datetime, datetime, str]]) -> None:
    """The answers follow their dose to its new time, (old, new, zone), with the
    meal and the injection they created if those still have the old one
    (measurement §14.6). Caller-owned transaction."""
    moves = [move for move in moves if move[0] != move[1]]
    if not moves:
        return
    params = {
        "user_id": user_id,
        "old": [old for old, _, _ in moves],
        "new": [new for _, new, _ in moves],
        "zone": [zone for _, _, zone in moves],
    }
    moved = "unnest(%(old)s::timestamptz[], %(new)s::timestamptz[], %(zone)s::text[]) AS m(old_at, new_at, zone)"
    with connection.cursor() as cursor:
        # The answers go last: the other two find their rows through them.
        for table, column, link in (
            ("insulin_injections", "shot_time", "intake_event_id"),
            ("intake_event", "meal_time", "id"),
        ):
            cursor.execute(
                f"""
                UPDATE {table} t SET {column} = m.new_at, timezone_at_event = m.zone, updated_at = NOW()
                FROM {moved}, meal_guess_answer a
                WHERE a.users_id = %(user_id)s AND a.dose_at = m.old_at
                  AND t.{link} = a.intake_event_id AND t.users_id = a.users_id AND t.{column} = m.old_at;
                """,
                params,
            )
        cursor.execute(
            f"""
            UPDATE meal_guess_answer a SET dose_at = m.new_at, timezone_at_event = m.zone
            FROM {moved} WHERE a.users_id = %(user_id)s AND a.dose_at = m.old_at;
            """,
            params,
        )


def get_free_rapid_injection(connection, user_id: int, injection_id: int) -> bool:
    """Whether the rapid injection belongs to no meal, or to a deleted one."""
    row = _execute_query(
        connection,
        """
        SELECT i.id FROM insulin_injections i
        LEFT JOIN intake_event e ON e.id = i.intake_event_id AND e.deleted_at IS NULL
        WHERE i.id = %(id)s AND i.users_id = %(user_id)s AND i.insulin_type = %(rapid)s AND e.id IS NULL;
        """,
        {"id": injection_id, "user_id": user_id, "rapid": InsulinType.RAPID.value},
        commit=False,
    )
    return row is not None


def link_injection_to_meal(connection, user_id: int, injection_id: int, event_id: int) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE insulin_injections SET intake_event_id = %(event_id)s, updated_at = NOW() "
            "WHERE id = %(id)s AND users_id = %(user_id)s;",
            {"event_id": event_id, "id": injection_id, "user_id": user_id},
        )


# --- The day --------------------------------------------------------------------


def list_meal_guess_days(connection, user_id: int, first: date, last: date) -> dict[date, GuessDay]:
    rows = _execute_query_many(
        connection,
        "SELECT day, is_odd, is_skipped FROM meal_guess_day "
        "WHERE users_id = %(user_id)s AND day >= %(first)s AND day <= %(last)s;",
        {"user_id": user_id, "first": first, "last": last},
        commit=False,
    )
    return {row["day"]: GuessDay(row["is_odd"], row["is_skipped"]) for row in rows}


def set_meal_guess_day(connection, user_id: int, day: date, guess_day: GuessDay) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO meal_guess_day (users_id, day, is_odd, is_skipped)
            VALUES (%(user_id)s, %(day)s, %(odd)s, %(skipped)s)
            ON CONFLICT ON CONSTRAINT pk_meal_guess_day
            DO UPDATE SET is_odd = EXCLUDED.is_odd, is_skipped = EXCLUDED.is_skipped, updated_at = NOW();
            """,
            {"user_id": user_id, "day": day, "odd": guess_day.is_odd, "skipped": guess_day.is_skipped},
        )


# --- The rule -------------------------------------------------------------------


def list_meal_rule_versions(connection, user_id: int) -> list[RuleVersion]:
    """Every rule learned for the user, the latest first."""
    rows = _execute_query_many(
        connection,
        f"SELECT id, {_RULE_COLUMNS}, created_at, reverted_at FROM meal_rule_version "
        "WHERE users_id = %(user_id)s ORDER BY created_at DESC, id DESC;",
        {"user_id": user_id},
        commit=False,
    )
    return [
        RuleVersion(
            id=int(row["id"]),
            rule=MealRule(row["gap_minutes"], float(row["min_units"]), row["max_glucose_mg_dl"], row["separation_minutes"]),
            created_at=row["created_at"],
            reverted_at=row["reverted_at"],
        )
        for row in rows
    ]


def create_meal_rule_version(connection, user_id: int, calibration: Calibration) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            INSERT INTO meal_rule_version (users_id, {_RULE_COLUMNS}, score_before, score_after, days_used)
            VALUES (%(user_id)s, {_RULE_VALUES}, %(before)s, %(after)s, %(days)s);
            """,
            {
                "user_id": user_id,
                "before": calibration.score_before,
                "after": calibration.score_after,
                "days": calibration.days,
                **_rule_params(calibration.rule),
            },
        )


def revert_meal_rule_version(connection, user_id: int, version_id: int) -> bool:
    row = _execute_query(
        connection,
        "UPDATE meal_rule_version SET reverted_at = NOW() "
        "WHERE id = %(id)s AND users_id = %(user_id)s AND reverted_at IS NULL RETURNING id;",
        {"id": version_id, "user_id": user_id},
        commit=False,
    )
    return row is not None
