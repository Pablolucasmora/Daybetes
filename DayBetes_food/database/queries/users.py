"""Queries for the `users` table."""

from DayBetes_food.domain.constants import HistoryChart, LabelMode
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
