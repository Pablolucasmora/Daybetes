"""Change the food of a meal row (frontend_conventions.md §7.1, Change food): for
when the assistant, or the user, chose a food that was not it. The row keeps its
grams, plate, preparation, offset and `From`; the food it leaves is deleted when
it was a quick add or an unused provisional entry. Reviewed foods are never
touched.
"""

from DayBetes_food.database.queries import (
    create_portion_detail,
    delete_portion_detail,
    delete_provisional_entry,
    delete_unused_quick_add,
    get_catalog_item,
    get_manual_intake,
    list_entry_portions,
)
from DayBetes_food.domain.constants import FoodEntryType, PortionDestination, PortionOrigin
from DayBetes_food.domain.portion_detail import PortionDetailCreate, PortionDetailRead, ripeness_applies
from DayBetes_food.errors import NotFoundError
from DayBetes_food.services.intake_event import lock_meal_portion, resync_consumed_snapshot


def _visible_food(connection, user_id: int, origin: PortionOrigin, entry_id: int):
    """The new food, if the user can see it; a quick add is never offered."""
    if origin is PortionOrigin.CATALOG:
        return get_catalog_item(connection, user_id, entry_id)
    return get_manual_intake(connection, user_id, entry_id)


def _forget_old_food(connection, user_id: int, portion: PortionDetailRead) -> None:
    """What the row leaves: a quick add only lives through its portion (code
    §11.2.3); a provisional entry nobody uses any more was never reviewed."""
    if portion.origin is PortionOrigin.MANUAL_INTAKE and portion.source.is_quick_add:
        delete_unused_quick_add(connection, user_id, portion.origin_id)
        return
    entry_type = FoodEntryType(portion.origin.value)
    if not list_entry_portions(connection, user_id, entry_type, portion.origin_id):
        # Only deletes it when it is the user's and still to review.
        delete_provisional_entry(connection, user_id, entry_type, portion.origin_id)


def change_portion_food(connection, user_id: int, portion_id: int, origin: PortionOrigin, entry_id: int) -> int:
    """Point a meal row at another food, inside the caller's transaction. If that
    food is already in the plate with the same key, the amounts add up (§4.6.4).
    Returns the meal's id.

    Raises:
        NotFoundError: the row or the new food does not exist or is not visible.
        ValidationError: an amount leaves the limits after a merge.
    """
    portion, event_id, _ = lock_meal_portion(connection, user_id, portion_id)
    food = _visible_food(connection, user_id, origin, entry_id)
    if food is None:
        raise NotFoundError("Food not found.")
    if origin is portion.origin and int(entry_id) == int(portion.origin_id):
        return event_id
    category = getattr(food, "category", None)
    category = getattr(category, "value", category)
    keeps_cooked = origin is PortionOrigin.CATALOG and getattr(food, "cooking_factor", None) is not None
    delete_portion_detail(connection, user_id, portion.id, commit=False)
    create_portion_detail(
        connection,
        user_id,
        PortionDetailCreate(
            origin=origin,
            origin_id=int(entry_id),
            destination=PortionDestination.INTAKE_EVENT,
            destination_id=event_id,
            amount=portion.amount,
            plate_id=portion.plate_id,
            cooking=portion.cooking,
            conservation=portion.conservation,
            final_state=portion.final_state,
            ripeness=portion.ripeness if ripeness_applies(PortionDestination.INTAKE_EVENT, category) else None,
            amount_method=portion.amount_method,
            is_cooked_weight=bool(portion.is_cooked_weight) and keeps_cooked,
            offset_minutes=portion.offset_minutes,
            eaten_at=portion.eaten_at,
            source_fridge_id=portion.source_fridge_id,
            split_method=portion.split_method,
            recipe_group=portion.recipe_group,
            recipe_group_serving_g=portion.recipe_group_serving_g,
        ),
        commit=False,
    )
    _forget_old_food(connection, user_id, portion)
    resync_consumed_snapshot(connection, user_id, event_id)
    return event_id
