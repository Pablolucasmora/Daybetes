"""Splash buttons (code_conventions.md §11.2.22): the list a user keeps in
Settings > Meals and the cart button that adds one to a plate. The route owns
the connection and the transaction; every function here is caller-owned."""

from DayBetes_food.database.queries import (
    create_portion_detail,
    create_splash_button,
    delete_splash_button,
    get_catalog_item,
    get_manual_intake,
    get_splash_button,
    get_splash_button_for_food,
    list_splash_buttons,
    update_splash_button_amount,
)
from DayBetes_food.database.queries.health import lock_user
from DayBetes_food.domain.constants import LoggingField, PortionDestination, PortionOrigin
from DayBetes_food.domain.portion_detail import PortionDetailCreate, portion_defaults
from DayBetes_food.domain.splash_button import SPLASH_AMOUNT_METHOD, SPLASH_BUTTONS_MAX
from DayBetes_food.errors import ConflictError, NotFoundError
from DayBetes_food.services.intake_event import plate_event_id

_FULL = f"You can keep up to {SPLASH_BUTTONS_MAX} splash buttons. Remove one first."
SPLASH_GONE = "That splash button no longer exists."


def save_splash_button(connection, user_id: int, origin: PortionOrigin, origin_id: int, amount_g: float) -> None:
    """Add a food to the user's buttons, last, with these grams. A food already in
    the list keeps its place and takes the new grams (one button per food).

    The user's row is locked first, so two adds at once cannot both take the last
    free place (§6.8).

    Raises:
        NotFoundError: the food does not exist or the user cannot see it.
        ConflictError: the list is full.
    """
    lock_user(connection, user_id)
    existing = get_splash_button_for_food(connection, user_id, origin, origin_id)
    if existing is not None:
        update_splash_button_amount(connection, user_id, existing.id, amount_g, commit=False)
        return
    taken = len(list_splash_buttons(connection, user_id))
    if taken >= SPLASH_BUTTONS_MAX:
        raise ConflictError(_FULL)
    create_splash_button(connection, user_id, origin, origin_id, amount_g, taken + 1, commit=False)


def remove_splash_button(connection, user_id: int, splash_button_id: int) -> None:
    """Delete a button; the next ones move up. Raises NotFoundError when it is not
    the user's."""
    lock_user(connection, user_id)
    delete_splash_button(connection, user_id, splash_button_id, commit=False)


def add_splash_to_plate(connection, user_id: int, plate_id: int, splash_button_id: int, prefs) -> int:
    """The cart's `+ <food> <g> g`: add the button's food with its grams to a plate
    of a planned meal (frontend_conventions.md §9.5). Returns the meal's id.

    It is an ordinary portion: it merges with the same food and preparation and
    sums the grams, keeping that row's amount method (measurement §4.6.4); a new
    one is `household` (§6.11) and inherits the plate's offset.

    Raises:
        NotFoundError: the plate or the button is not the user's, or the user no
            longer sees the food.
        ConflictError: the meal is no longer planned.
    """
    event_id = plate_event_id(connection, user_id, plate_id, require_planned=True)
    button = get_splash_button(connection, user_id, splash_button_id)
    if button is None or not button.available:
        raise NotFoundError(SPLASH_GONE)
    if button.origin is PortionOrigin.CATALOG:
        item = get_catalog_item(connection, user_id, button.origin_id)
    else:
        item = get_manual_intake(connection, user_id, button.origin_id)
    if item is None:
        raise NotFoundError(SPLASH_GONE)
    defaults = portion_defaults(item, prefs)
    # A hidden amount method is still born empty (frontend §9.27).
    defaults["amount_method"] = prefs.initial(LoggingField.AMOUNT_METHOD, SPLASH_AMOUNT_METHOD)
    create_portion_detail(
        connection,
        user_id,
        PortionDetailCreate(
            origin=button.origin,
            origin_id=button.origin_id,
            destination=PortionDestination.INTAKE_EVENT,
            destination_id=event_id,
            plate_id=plate_id,
            amount=button.amount_g,
            **defaults,
        ),
        commit=False,
    )
    return event_id
