"""Bootstrap of the answers about probable meals (code_conventions.md §11.2.19)."""

from DayBetes_food.database.bootstrap.helpers import _create_index_once


def _ensure_meal_guess_schema(cursor):
    """The answers are read by user and dose through their unique constraint and
    the days by their key; the FK to the meal and the rules need their own index."""
    _create_index_once(
        cursor,
        "idx_meal_guess_answer_intake_event_id",
        "ON meal_guess_answer (intake_event_id) WHERE intake_event_id IS NOT NULL",
    )
    _create_index_once(cursor, "ix_meal_rule_version_users_id_created_at", "ON meal_rule_version (users_id, created_at)")
