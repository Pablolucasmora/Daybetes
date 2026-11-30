"""Adding to a meal already eaten, from the history mode of Food
(frontend_conventions.md §9.14, measurement_conventions.md §6.9.3): what was
forgotten goes into it as eaten, and a meal without detail becomes a normal one
with its first food (study_conventions.md §6.3)."""

from DayBetes_food.database.queries import detail_rough_intake_event, get_intake_event
from DayBetes_food.domain.constants import IntakeEventState, parse_optional_id
from DayBetes_food.errors import NotFoundError, ValidationError
from DayBetes_food.services.intake_event import resolve_target_event, resync_consumed_snapshot

# The history mode of Food lives in this cookie, so it follows into a food's
# detail page; `Done` clears it (frontend §9.14).
EATEN_MEAL_COOKIE = "daybetes_eaten_meal"
EATEN_MEAL_COOKIE_SECONDS = 2 * 60 * 60


def get_eaten_meal(connection, user_id: int, event_id: int | None):
    """The user's active, consumed meal with that id, or None."""
    if not event_id:
        return None
    event = get_intake_event(connection, user_id, event_id)
    if event is None or event.state is not IntakeEventState.CONSUMED:
        return None
    return event


def eaten_meal_from_cookie(connection, user_id: int, raw: str | None):
    """The meal of the history mode, from its cookie; None when there is none or
    it is no longer valid (eaten, the user's and not archived)."""
    if not raw or not str(raw).isdigit():
        return None
    return get_eaten_meal(connection, user_id, int(raw))


def resolve_add_target(connection, user_id: int, intake_event_id: str, eaten_event_id: str) -> tuple[int, bool, bool]:
    """Meal a food goes to: an eaten one only when the request says it in
    `eaten_event_id` (the selector of the history mode); otherwise a planned one,
    as always (`resolve_target_event`). Returns `(event id, created, eaten)`.

    Raises:
        ValidationError: a malformed id.
        NotFoundError: the eaten meal is not the user's, not eaten or archived.
        ConflictError: from `resolve_target_event`.
    """
    eaten_id = parse_optional_id(eaten_event_id, "meal")
    if eaten_id:
        if get_eaten_meal(connection, user_id, eaten_id) is None:
            raise NotFoundError("That meal is not in your history.")
        return eaten_id, False, True
    event_id, created = resolve_target_event(connection, user_id, parse_optional_id(intake_event_id, "meal"))
    return event_id, created, False


def after_eaten_add(connection, user_id: int, event_id: int) -> None:
    """What adding to an eaten meal brings with it, in the caller's transaction:
    a meal without detail becomes normal (keeping its rough fields), and what
    was stored at confirm is computed again (measurement §6.9.3)."""
    detail_rough_intake_event(connection, user_id, event_id)
    resync_consumed_snapshot(connection, user_id, event_id)


def reject_leftovers_in_eaten_meal(eaten: bool, leftover: bool) -> None:
    """A past meal does not send what was left to the fridge (frontend §9.14)."""
    if eaten and leftover:
        raise ValidationError("What was left cannot go to the fridge from a past meal: plate all of it.")
