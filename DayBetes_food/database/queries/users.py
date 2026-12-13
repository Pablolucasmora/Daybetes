"""Queries for the `users` table."""

from psycopg import sql

from DayBetes_food.domain.constants import HistoryChart, InsulinMethod, LabelMode, LoggingField, LoggingMode, LoggingPreset
from DayBetes_food.domain.logging_fields import LoggingPrefs
from DayBetes_food.domain.onboarding import Onboarding, WelcomeAnswers
from DayBetes_food.errors import NotFoundError


def update_password_hash(connection, user_id: int, new_hash: str, commit: bool = True) -> None:
    try:
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE users SET password_hash = %s, updated_at = NOW() WHERE id = %s",
                (new_hash, user_id),
            )
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise


def get_history_chart(connection, user_id: int) -> HistoryChart:
    """The chart of the history's day the user chose (frontend_conventions.md §9.14)."""
    with connection.cursor() as cur:
        cur.execute("SELECT u.history_chart FROM users u WHERE u.id = %(user_id)s;", {"user_id": user_id})
        row = cur.fetchone()
    if row is None:
        raise NotFoundError("user_not_found")
    return HistoryChart(row["history_chart"])


def set_history_chart(connection, user_id: int, chart: HistoryChart, commit: bool = True) -> None:
    """Keep the chart the user chose until they change it (§9.14)."""
    try:
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE users SET history_chart = %(chart)s, updated_at = NOW() WHERE users.id = %(user_id)s;",
                {"chart": chart.value, "user_id": user_id},
            )
            if cur.rowcount == 0:
                raise NotFoundError("user_not_found")
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise


def get_label_mode(connection, user_id: int) -> LabelMode:
    """How the user fills the nutrition label by default (frontend_conventions.md §9.1)."""
    with connection.cursor() as cur:
        cur.execute("SELECT u.label_mode FROM users u WHERE u.id = %(user_id)s;", {"user_id": user_id})
        row = cur.fetchone()
    if row is None:
        raise NotFoundError("user_not_found")
    return LabelMode(row["label_mode"])


def set_label_mode(connection, user_id: int, mode: LabelMode, commit: bool = True) -> None:
    """Keep the way the user last filled the label as their default (§9.1)."""
    try:
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE users SET label_mode = %(mode)s, updated_at = NOW() WHERE users.id = %(user_id)s;",
                {"mode": mode.value, "user_id": user_id},
            )
            if cur.rowcount == 0:
                raise NotFoundError("user_not_found")
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise


def get_auto_insulin_min_carbs(connection, user_id: int) -> int:
    """Carbs (g) from which a planned meal gets insulin by default (measurement_conventions.md §8.2)."""
    with connection.cursor() as cur:
        cur.execute("SELECT u.auto_insulin_min_carbs FROM users u WHERE u.id = %(user_id)s;", {"user_id": user_id})
        row = cur.fetchone()
    if row is None:
        raise NotFoundError("user_not_found")
    return int(row["auto_insulin_min_carbs"])


def get_morning_check_in(connection, user_id: int) -> bool:
    """Whether the home page offers the morning check-in (frontend_conventions.md §9.18)."""
    with connection.cursor() as cur:
        cur.execute("SELECT u.morning_check_in FROM users u WHERE u.id = %(user_id)s;", {"user_id": user_id})
        row = cur.fetchone()
    if row is None:
        raise NotFoundError("user_not_found")
    return bool(row["morning_check_in"])


def set_morning_check_in(connection, user_id: int, enabled: bool, commit: bool = True) -> None:
    """Turn the morning check-in on or off: from Settings or from the alarm
    clock's `Don't ask me again` (frontend_conventions.md §9.18)."""
    try:
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE users SET morning_check_in = %(enabled)s, updated_at = NOW() WHERE users.id = %(user_id)s;",
                {"enabled": bool(enabled), "user_id": user_id},
            )
            if cur.rowcount == 0:
                raise NotFoundError("user_not_found")
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise


def get_onboarding(connection, user_id: int) -> Onboarding:
    """What the welcome left in the account (code_conventions.md §11.2.23)."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT u.welcomed_at, u.insulin_method, u.food_review FROM users u WHERE u.id = %(user_id)s;",
            {"user_id": user_id},
        )
        row = cur.fetchone()
    if row is None:
        raise NotFoundError("user_not_found")
    method = row["insulin_method"]
    return Onboarding(
        welcomed=row["welcomed_at"] is not None,
        insulin_method=InsulinMethod(method) if method is not None else None,
        food_review=row["food_review"],
    )


def save_welcome(connection, user_id: int, answers: WelcomeAnswers, commit: bool = True) -> None:
    """Close the welcome: the level's mode and list, the insulin and the review,
    an empty answer stored as not said (frontend_conventions.md §9.28). Skipping
    is every answer empty. One statement."""
    prefs = answers.prefs
    try:
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE users SET welcomed_at = NOW(), logging_mode = %(mode)s, logging_preset = %(preset)s, "
                "logging_fields = NULL, insulin_method = %(method)s, food_review = %(review)s, updated_at = NOW() "
                "WHERE users.id = %(user_id)s;",
                {
                    "mode": prefs.mode.value,
                    "preset": prefs.preset.value,
                    "method": answers.insulin_method.value if answers.insulin_method else None,
                    "review": answers.food_review,
                    "user_id": user_id,
                },
            )
            if cur.rowcount == 0:
                raise NotFoundError("user_not_found")
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise


def _set_user_value(connection, user_id: int, column: str, value, commit: bool) -> None:
    """One preference column; `column` is a constant of this module, never input."""
    try:
        with connection.cursor() as cur:
            cur.execute(
                sql.SQL("UPDATE users SET {} = %(value)s, updated_at = NOW() WHERE users.id = %(user_id)s;").format(
                    sql.Identifier(column)
                ),
                {"value": value, "user_id": user_id},
            )
            if cur.rowcount == 0:
                raise NotFoundError("user_not_found")
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise


def set_insulin_method(connection, user_id: int, method: InsulinMethod, commit: bool = True) -> None:
    """Settings > Meals (frontend_conventions.md §9.28)."""
    _set_user_value(connection, user_id, "insulin_method", method.value, commit)


def set_food_review(connection, user_id: int, review: bool, commit: bool = True) -> None:
    """Settings > Meals: from then on what the user said, not the level's default."""
    _set_user_value(connection, user_id, "food_review", bool(review), commit)


def set_auto_insulin_min_carbs(connection, user_id: int, grams: int, commit: bool = True) -> None:
    """Keep the threshold the user chose in Settings > Meals (frontend_conventions.md §9.21).
    The range is checked by the caller and by `ck_users_auto_insulin_min_carbs`."""
    try:
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE users SET auto_insulin_min_carbs = %(grams)s, updated_at = NOW() WHERE users.id = %(user_id)s;",
                {"grams": grams, "user_id": user_id},
            )
            if cur.rowcount == 0:
                raise NotFoundError("user_not_found")
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise


def get_logging_prefs(connection, user_id: int) -> LoggingPrefs:
    """How much the user logs (frontend_conventions.md §9.27, code_conventions.md §11.2.21)."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT u.logging_mode, u.logging_preset, u.logging_fields FROM users u WHERE u.id = %(user_id)s;",
            {"user_id": user_id},
        )
        row = cur.fetchone()
    if row is None:
        raise NotFoundError("user_not_found")
    fields = row["logging_fields"]
    return LoggingPrefs(
        mode=LoggingMode(row["logging_mode"]),
        preset=LoggingPreset(row["logging_preset"]),
        fields=frozenset(LoggingField(value) for value in fields) if fields is not None else None,
    )


def set_logging_prefs(connection, user_id: int, prefs: LoggingPrefs, commit: bool = True) -> None:
    """Keep the user's mode and list. With a preset only its name is written
    (§11.2.21); the list, sorted so the same choice is the same row, only with
    `custom`."""
    fields = sorted(field.value for field in prefs.fields) if prefs.fields is not None else None
    try:
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE users SET logging_mode = %(mode)s, logging_preset = %(preset)s, "
                "logging_fields = %(fields)s, updated_at = NOW() WHERE users.id = %(user_id)s;",
                {"mode": prefs.mode.value, "preset": prefs.preset.value, "fields": fields, "user_id": user_id},
            )
            if cur.rowcount == 0:
                raise NotFoundError("user_not_found")
        if commit:
            connection.commit()
    except Exception:
        if commit:
            connection.rollback()
        raise
