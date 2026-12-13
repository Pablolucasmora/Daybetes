"""The ingredients of a base recipe in a meal, handled as one row of the cart
(measurement_conventions.md §4.7, frontend_conventions.md §9.5).

A group is every portion of a plate with the same `recipe_group`, the name of
the base recipe copied when it was added. Each action names it by one of its
portions (the anchor): the group is derived from that portion's plate and name,
never from the request. Every function runs inside the caller's transaction,
after `lock_meal_portion` or `lock_planned_portion` locked the meal.
"""

from DayBetes_food.database.queries import (
    list_portions_by_event,
    update_portion_amount,
    update_portion_flag,
    update_portion_offset,
)
from DayBetes_food.domain.constants import AmountInputUnit, IntakeEventState, StorageLocation
from DayBetes_food.domain.fridge import KeepPart
from DayBetes_food.domain.portion_detail import PortionDetailRead, amount_to_grams, group_serving_g
from DayBetes_food.errors import ValidationError
from DayBetes_food.services.fridge import keep_portions_in_fridge
from DayBetes_food.services.intake_event import delete_meal_portion


def group_portions_of(connection, user_id: int, anchor: PortionDetailRead) -> list[PortionDetailRead]:
    """The portions of the anchor's group, in their order; just the anchor when it
    did not come with a base recipe."""
    if anchor.recipe_group is None:
        return [anchor]
    return [
        portion
        for portion in list_portions_by_event(connection, user_id, anchor.destination_id)
        if portion.plate_id == anchor.plate_id and portion.recipe_group == anchor.recipe_group
    ]


def set_group_amount_in(
    connection, user_id: int, anchor: PortionDetailRead, value: float, unit: AmountInputUnit
) -> None:
    """New amount of the group in grams, ounces, pounds or servings (§4.7)."""
    serving = group_serving_g(group_portions_of(connection, user_id, anchor))
    set_group_amount(connection, user_id, anchor, amount_to_grams(value, unit, serving))


def set_group_amount(connection, user_id: int, anchor: PortionDetailRead, grams: float) -> None:
    """New total grams of the group: each ingredient is multiplied by
    `grams / current total`, so the recipe keeps its proportions (§4.7).

    Raises:
        ValidationError: the total is not positive, or an ingredient leaves the
        limits (nothing is written: the caller's transaction rolls back).
    """
    portions = group_portions_of(connection, user_id, anchor)
    total = sum(float(portion.amount) for portion in portions)
    if not grams or grams <= 0 or total <= 0:
        raise ValidationError("The amount must be greater than 0 g.")
    factor = grams / total
    for portion in portions:
        update_portion_amount(connection, user_id, portion.id, float(portion.amount) * factor, commit=False)


def delete_group(connection, user_id: int, anchor: PortionDetailRead, state: IntakeEventState) -> None:
    """Delete every ingredient of the group, as deleting each one (§4.8.6)."""
    for portion in group_portions_of(connection, user_id, anchor):
        delete_meal_portion(connection, user_id, portion, state)


def set_group_amount_method(connection, user_id: int, anchor: PortionDetailRead, value: str | None) -> None:
    """`From` of the group: the same `amount_method` for each ingredient (U2)."""
    for portion in group_portions_of(connection, user_id, anchor):
        update_portion_flag(connection, user_id, portion.id, "amount_method", value, commit=False)


def set_group_offset(
    connection, user_id: int, anchor: PortionDetailRead, minutes: int | None, eaten_at=None
) -> None:
    """The same offset, or exact time, for each ingredient of the group (§4.5.1)."""
    for portion in group_portions_of(connection, user_id, anchor):
        update_portion_offset(connection, user_id, portion.id, minutes, eaten_at=eaten_at, commit=False)


def keep_group_part(
    connection,
    user_id: int,
    anchor: PortionDetailRead,
    keep: KeepPart,
    location: StorageLocation,
    containers: int,
) -> None:
    """Keep part in fridge for the whole group: the same fraction of each ingredient
    stays, and each container gets the rest of all of them, named after the recipe
    (§4.8.5)."""
    portions = group_portions_of(connection, user_id, anchor)
    keep_portions_in_fridge(connection, user_id, portions, keep, location, containers, name=anchor.recipe_group)
