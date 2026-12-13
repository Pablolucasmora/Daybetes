"""What the iPhone shortcut does (code_conventions.md §5.2.1, study_conventions.md
§6 N, frontend_conventions.md §9.16): offer the foods of a list and log a tap as
a meal of its own, already eaten and left to review; then review it in Food."""

from DayBetes_food.auth.security import generate_token, hash_token
from DayBetes_food.config import SHORTCUT_LOG_MAX_PER_HOUR
from DayBetes_food.database.queries import (
    get_logging_prefs,
    accept_shortcut_event,
    count_recent_shortcut_logs,
    create_intake_event,
    create_intake_plate,
    create_portion_detail,
    create_shortcut_token,
    delete_shortcut_tap,
    find_shortcut_event,
    get_catalog_item,
    get_intake_event,
    get_manual_intake,
    get_rescue_entries_suggestions,
    list_meal_ids_near,
    list_portions_by_event,
    mark_shortcut_event,
    update_intake_event,
    update_portion_amount,
)
from DayBetes_food.domain.constants import FoodEntryType, IntakeEventState, PortionDestination, PortionOrigin, SystemTag
from DayBetes_food.domain.intake_event import IntakeEventCreate, IntakeEventUpdate
from DayBetes_food.domain.intake_plate import IntakePlateCreate
from DayBetes_food.domain.nutrition import NumericRange, parse_number
from DayBetes_food.domain.portion_detail import PortionDetailCreate, portion_defaults
from DayBetes_food.domain.shortcut import SHORTCUT_GRAMS_WITHOUT_SERVING, ShortcutLog, parse_token_name
from DayBetes_food.domain.tag import SYSTEM_TAG_MEAL_TYPE
from DayBetes_food.errors import ConflictError, NotFoundError, RateLimitError, ValidationError
from DayBetes_food.services.change_food import change_portion_food
from DayBetes_food.services.intake_event import (
    confirm_planned_event,
    delete_meal_portion,
    resync_consumed_snapshot,
    starting_eating_out,
)
from DayBetes_food.services.recipe import BaseRecipeFood, add_base_recipe_portions, base_recipe_food
from DayBetes_food.services.recipe_group import set_group_amount

# Servings of one tap, or grams for a food without a serving.
TAP_AMOUNT_RANGE = NumericRange(0.01, 2000)


def new_shortcut_token(connection, user_id: int, raw_name) -> str:
    """Create a token and return it: the only time it is seen (§11.2.13)."""
    name = parse_token_name(raw_name)
    token = generate_token()
    create_shortcut_token(connection, user_id, name, hash_token(token))
    return token


def shortcut_foods(connection, user_id: int, tag: SystemTag) -> list[dict]:
    """The foods of a list, as its tab of the quick log pop-up offers them: tagged
    or already eaten in a meal of that type, most recently used first."""
    return get_rescue_entries_suggestions(connection, user_id, tag, search="", limit=40)


def _visible_food(connection, user_id: int, entry_type: FoodEntryType, entry_id: int):
    """A food or dish the user sees, or a base recipe (measurement §4.7); None if not."""
    if entry_type is FoodEntryType.RECIPE:
        return base_recipe_food(connection, user_id, entry_id)
    if entry_type is FoodEntryType.CATALOG:
        return get_catalog_item(connection, user_id, entry_id)
    return get_manual_intake(connection, user_id, entry_id)


def _add_food(connection, user_id: int, food, entry_type: FoodEntryType, event_id: int, plate_id: int) -> None:
    """One serving of a food into the tap's plate (100 g without one); a base
    recipe, its serving shared out over its ingredients."""
    if isinstance(food, BaseRecipeFood):
        add_base_recipe_portions(connection, user_id, food, food.serving_g, event_id, plate_id)
        return
    create_portion_detail(
        connection,
        user_id,
        PortionDetailCreate(
            origin=PortionOrigin(entry_type.value),
            origin_id=int(food.id),
            destination=PortionDestination.INTAKE_EVENT,
            destination_id=event_id,
            amount=food.default_portion or SHORTCUT_GRAMS_WITHOUT_SERVING,
            offset_minutes=0,
            plate_id=plate_id,
            # Quick mode has no field list: born empty (frontend §9.27).
            **portion_defaults(food, get_logging_prefs(connection, user_id)),
        ),
        commit=False,
    )


def log_shortcut_tap(connection, user_id: int, log: ShortcutLog) -> tuple[int, bool, str]:
    """Log a tap: a meal of the list's type at the time of the tap, one serving
    (100 g without one), no insulin, eaten and left to review. In one transaction.
    Returns `(meal id, created, food name)`; a tap already logged returns its meal.

    Raises:
        NotFoundError: the food is not visible to the user, or the recipe is not base.
        RateLimitError: too many logs in the last hour.
    """
    with connection.transaction():
        existing = find_shortcut_event(connection, user_id, log.request_id)
        food = _visible_food(connection, user_id, log.entry_type, log.entry_id)
        if food is None:
            raise NotFoundError("Food not found.")
        if existing is not None:
            return existing, False, food.name
        if count_recent_shortcut_logs(connection, user_id) >= SHORTCUT_LOG_MAX_PER_HOUR:
            raise RateLimitError("Too many logs in the last hour.")
        event_id = create_intake_event(
            connection,
            IntakeEventCreate(
                user_id=user_id,
                state=IntakeEventState.PLANNED,
                meal_type=SYSTEM_TAG_MEAL_TYPE[log.tag],
                meal_time=log.tapped_at,
                eating_out=starting_eating_out(connection, user_id),
            ),
            commit=False,
        )
        # Never an automatic injection, as in the quick log pop-up (frontend §9.6).
        update_intake_event(
            connection, user_id=user_id, event_id=event_id, data=IntakeEventUpdate(insulin_dose=False), commit=False
        )
        plate_id = create_intake_plate(
            connection, IntakePlateCreate(intake_event_id=event_id, offset_minutes=0), commit=False
        )
        _add_food(connection, user_id, food, log.entry_type, event_id, plate_id)
        confirm_planned_event(connection, user_id, event_id)
        mark_shortcut_event(connection, user_id, event_id, log.request_id, commit=False)
    return event_id, True, food.name


def shortcut_portions(connection, user_id: int, event_id: int):
    """The meal of a tap to review and its portions (several for a base recipe),
    or NotFoundError."""
    event = get_intake_event(connection, user_id, event_id)
    if event is None or not getattr(event, "needs_review", False):
        raise NotFoundError("That tap is no longer to review.")
    portions = list_portions_by_event(connection, user_id, event_id)
    if not portions:
        raise NotFoundError("That tap is no longer to review.")
    return event, portions


def accept_shortcut_tap(connection, user_id: int, event_id: int) -> None:
    if not accept_shortcut_event(connection, user_id, event_id):
        raise ConflictError("That tap is no longer to review.")


def set_tap_amount(connection, user_id: int, event_id: int, raw_amount) -> None:
    """The amount of a tap, in servings (in grams for a food without one, and for
    a base recipe, whose ingredients change in proportion, measurement §4.7)."""
    with connection.transaction():
        _, portions = shortcut_portions(connection, user_id, event_id)
        value = parse_number(raw_amount, "amount", TAP_AMOUNT_RANGE)
        if value is None or value <= 0:
            raise ValidationError("The amount must be greater than 0.", fields={"amount": "invalid"})
        anchor = portions[0]
        if anchor.recipe_group is not None:
            set_group_amount(connection, user_id, anchor, value)
        else:
            grams = value * anchor.source.unit_g if anchor.source.unit_g else value
            update_portion_amount(connection, user_id, anchor.id, grams, commit=False)
        resync_consumed_snapshot(connection, user_id, event_id)


def replace_tap_food(connection, user_id: int, event_id: int, entry_type: FoodEntryType, entry_id: int) -> None:
    """Another food for the tap (frontend §9.16): a food for a food keeps the grams,
    as Change food (§7.1); to or from a base recipe, the tap is made again with
    the new one at its serving."""
    with connection.transaction():
        event, portions = shortcut_portions(connection, user_id, event_id)
        if entry_type is not FoodEntryType.RECIPE and len(portions) == 1 and portions[0].recipe_group is None:
            change_portion_food(connection, user_id, portions[0].id, PortionOrigin(entry_type.value), entry_id)
            return
        food = _visible_food(connection, user_id, entry_type, entry_id)
        if food is None:
            raise NotFoundError("Food not found.")
        plate_id = portions[0].plate_id
        for portion in portions:
            delete_meal_portion(connection, user_id, portion, event.state)
        _add_food(connection, user_id, food, entry_type, event_id, plate_id)
        resync_consumed_snapshot(connection, user_id, event_id)


def delete_tap(connection, user_id: int, event_id: int) -> None:
    with connection.transaction():
        if not delete_shortcut_tap(connection, user_id, event_id, commit=False):
            raise NotFoundError("That tap is no longer to review.")


def meals_near_tap(connection, user_id: int, event_id: int) -> list:
    shortcut_portions(connection, user_id, event_id)
    meals = [get_intake_event(connection, user_id, meal_id) for meal_id in list_meal_ids_near(connection, user_id, event_id)]
    return [meal for meal in meals if meal is not None]


def move_tap_to_meal(connection, user_id: int, event_id: int, meal_id: int) -> None:
    """Put a tap into a nearby meal (frontend §9.16): a plate of its own, whose
    offset is the tap's time, with all its portions; the tap's own meal goes.
    Reviewed by doing it."""
    with connection.transaction():
        tap, portions = shortcut_portions(connection, user_id, event_id)
        if meal_id not in list_meal_ids_near(connection, user_id, event_id):
            raise NotFoundError("That meal is not near this tap.")
        meal = get_intake_event(connection, user_id, meal_id)
        offset = round((tap.meal_time - meal.meal_time).total_seconds() / 60)
        plate_id = create_intake_plate(
            connection, IntakePlateCreate(intake_event_id=meal_id, offset_minutes=offset), commit=False
        )
        for portion in portions:
            create_portion_detail(
                connection,
                user_id,
                PortionDetailCreate(
                    origin=portion.origin,
                    origin_id=portion.origin_id,
                    destination=PortionDestination.INTAKE_EVENT,
                    destination_id=meal_id,
                    amount=portion.amount,
                    plate_id=plate_id,
                    cooking=portion.cooking,
                    conservation=portion.conservation,
                    final_state=portion.final_state,
                    ripeness=portion.ripeness,
                    amount_method=portion.amount_method,
                    is_cooked_weight=portion.is_cooked_weight,
                    recipe_group=portion.recipe_group,
                    recipe_group_serving_g=portion.recipe_group_serving_g,
                ),
                commit=False,
            )
        delete_shortcut_tap(connection, user_id, event_id, commit=False)
        resync_consumed_snapshot(connection, user_id, meal_id)
