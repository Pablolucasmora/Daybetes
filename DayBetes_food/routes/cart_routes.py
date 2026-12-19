import json

from fasthtml.common import *
from DayBetes_food.components.cart.cart_main import cart_main, cart_events_list
from DayBetes_food.components.cart.cart_components import (
    CartCard,
    ChangeFoodOptions,
    MacrosSummary,
    plate_display_name,
)
from DayBetes_food.components.cart.cart_leftovers import (
    CART_LEFTOVERS_BODY_ID,
    CART_LEFTOVERS_MESSAGE_ID,
    LeftoversForm,
)
from DayBetes_food.components.modal import ModalFormError
from DayBetes_food.components.cart.cart_shared import calculate_macro_summary_metrics
from DayBetes_food.components.ui import render_fragment, render_page
from DayBetes_food.components.menu.layout import CartSummaryText
from DayBetes_food.domain.intake_event import CartSummary
import math
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries import (
    get_cart_summary,
    get_logging_prefs,
    has_planned_intake_events,
    get_rescue_entries_suggestions,
    search_ciqual_foods,
    search_off_products,
    list_insulin_brands,
    list_open_insulin_pens,
    set_event_default_pen,
    set_event_insulin_pen,
    set_event_insulin_units,
    get_portion_detail,
    list_portions_by_event,
    list_portions_by_events,
    move_portion_to_plate,
    update_portion_amount,
    update_portion_detail_fields,
    update_portion_flag,
    update_portion_offset,
    update_intake_plate_offset,
    apply_plate_offset_to_portions,
    create_intake_plate,
    delete_intake_plate,
    list_intake_plates,
    list_intake_plates_by_events,
    update_intake_plate_name,
    set_injection_zone,
    archive_intake_event,
    restore_intake_event,
    get_intake_event,
    get_planned_intake_event,
    lock_intake_event_state,
    list_insulin_injections_for_event,
    list_planned_intake_events,
    list_splash_buttons,
    update_intake_event_name,
    update_intake_event_notes,
    update_intake_event,
)
from DayBetes_food.domain.constants import (
    CLEAR,
    LoggingMode,
    PathId,
    PortionDestination,
    PortionOrigin,
    AmountInputUnit,
    AmountMethod,
    ConservationMethod,
    CookingMethod,
    FoodPhysicalState,
    InjectionZone,
    InsulinType,
    IntakeEventState,
    KeepPartMode,
    MealType,
    Ripeness,
    StorageLocation,
    parse_enum,
    parse_optional_id,
)
from DayBetes_food.domain.insulin import parse_insulin_units
from DayBetes_food.domain.intake_event import (
    INTAKE_EVENT_INGESTED_UNITS,
    INTAKE_EVENT_NAME_MAX_LENGTH,
    INTAKE_EVENT_NOTES_MAX_LENGTH,
    IntakeEventUpdate,
    parse_meal_date,
    parse_meal_hour,
)
from DayBetes_food.domain.intake_plate import (
    INTAKE_PLATE_NAME_MAX_LENGTH,
    MAX_EATEN_FRACTION,
    IntakePlateCreate,
    PlateEaten,
    parse_eaten_method,
)
from DayBetes_food.domain.fridge import (
    LeftoverPlan,
    parse_fridge_name,
    parse_keep_part,
    parse_optional_containers,
)
from DayBetes_food.domain.portion_detail import (
    PortionDetailUpdate,
    amount_to_grams,
    check_cooked_weight,
    ripeness_applies,
)
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.services.meal_doses import load_meal_doses
from DayBetes_food.time_utils import current_timezone
from DayBetes_food.services.intake_event import (
    cart_preparation_to_confirm,
    confirm_planned_event,
    plates_with_leftovers,
    delete_planned_event,
    delete_meal_portion,
    plate_event_id,
    lock_meal_portion,
    lock_planned_portion,
    resync_consumed_snapshot,
    portion_event_id,
    OFFSET_MODE_MINUTES,
    resolve_offset_input,
    update_meal_time,
    END_MODE_TIME,
    set_event_end,
    set_plate_end,
)
from DayBetes_food.domain.recipe import parse_recipe_name
from DayBetes_food.services.fridge import keep_part_in_fridge
from DayBetes_food.services.change_food import change_portion_food
from DayBetes_food.services.recipe_group import (
    delete_group,
    keep_group_part,
    set_group_amount_in,
    set_group_amount_method,
    set_group_offset,
)
from DayBetes_food.services.recipe import save_event_as_recipe, save_plate_as_recipe
from DayBetes_food.services.splash_button import SPLASH_GONE, add_splash_to_plate
from DayBetes_food.errors import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    MalformedRequestError,
    NotFoundError,
    ValidationError,
)
from DayBetes_food.auth.context import get_current_user_id


def _no_user_cart():
    return Div(H2("No users"), cls="flex flex-col items-center")


def _error(request: Request, error, message: str = ""):
    """Alias of `http_errors.app_error_response` (shared helper, §7.1)."""
    return app_error_response(request, error, message)


def _load_events_and_portions(connection, user_id: int):
    """
    Loads the planned events and their portions for a user (§1.4: components
    don't query). Shared by the full-cart render and the local #cart_events_list
    refresh so both stay in sync with a single query pattern.
    """
    events = list_planned_intake_events(connection, user_id)
    event_ids = [event.id for event in events]
    all_portions = list_portions_by_events(connection, user_id, event_ids)
    portions_by_event = {event_id: [] for event_id in event_ids}
    for portion in all_portions:
        portions_by_event.setdefault(portion.destination_id, []).append(portion)
    # The plates of every event in a single query, already ordered by the
    # query (§4.6.1); here they are only distributed by event, never reordered.
    plates_by_event = {event_id: [] for event_id in event_ids}
    for plate in list_intake_plates_by_events(connection, user_id, event_ids):
        plates_by_event.setdefault(plate.intake_event_id, []).append(plate)
    return events, portions_by_event, plates_by_event


def _preparation_to_confirm(connection, user_id: int, portions_by_event: dict) -> dict:
    """The preparation to confirm of every row of the cart (§7.1), keyed by row id."""
    return cart_preparation_to_confirm(
        connection, user_id, [portion for portions in portions_by_event.values() for portion in portions]
    )


def _load_cart_main(connection):
    user_id = get_current_user_id()
    if not user_id:
        return _no_user_cart()
    events, portions_by_event, plates_by_event = _load_events_and_portions(connection, int(user_id))
    return cart_main(
        events,
        portions_by_event,
        plates_by_event,
        rapid_pens=list_open_insulin_pens(connection, int(user_id), InsulinType.RAPID),
        brands=list_insulin_brands(connection, int(user_id)),
        preparation=_preparation_to_confirm(connection, int(user_id), portions_by_event),
        prefs=get_logging_prefs(connection, int(user_id)),
        splashes=list_splash_buttons(connection, int(user_id)),
    )


def _cart_response(connection):
    """
    Full refresh of the cart page. Reserved for the actions that have no UI
    element of their own in the cart (archive/restore, finding n/a: no card
    links to them today). The actions triggered from the cart use a local
    refresh: the card (`_card_response`), the list (`_events_list_response`)
    or, if the event stops being planned, `_removal_response` (decision
    2026-09-10, local cart refresh).
    """
    return render_fragment(_load_cart_main(connection))


def _events_list_response(connection, user_id: int):
    """
    Refresh only #cart_events_list. It is the target of meal_hour, the only
    action that can reorder the list (order `meal_time DESC`).
    """
    events, portions_by_event, plates_by_event = _load_events_and_portions(connection, user_id)
    rapid_pens = list_open_insulin_pens(connection, user_id, InsulinType.RAPID)
    preparation = _preparation_to_confirm(connection, user_id, portions_by_event)
    prefs = get_logging_prefs(connection, user_id)
    splashes = list_splash_buttons(connection, user_id)
    return render_fragment(
        cart_events_list(events, portions_by_event, plates_by_event, rapid_pens, preparation, prefs, splashes)
    )


def _card_response(request: Request, connection, user_id: int, event_id: int):
    """
    Refresh only #cart_card_event_{id}. Default target for any edit inside a
    card that changes neither whether the event is still 'planned' nor its
    position in the list.
    """
    event = get_intake_event(connection, user_id, event_id)
    if not event:
        return _error(request, NotFoundError, "That meal no longer exists.")
    portions = list_portions_by_event(connection, user_id, event_id)
    plates = list_intake_plates(connection, user_id, event_id)
    rapid_pens = list_open_insulin_pens(connection, user_id, InsulinType.RAPID)
    preparation = cart_preparation_to_confirm(connection, user_id, portions)
    # An eaten meal, edited from the history, shows its injections (frontend §9.14).
    injections = doses = ()
    if event.state is IntakeEventState.CONSUMED:
        injections = list_insulin_injections_for_event(connection, user_id, event_id)
        doses = load_meal_doses(connection, user_id, event_id, event.meal_time, current_timezone())
    prefs = get_logging_prefs(connection, user_id)
    # An eaten meal draws no splash buttons (frontend §9.5): no need to read them.
    splashes = () if event.state is IntakeEventState.CONSUMED else list_splash_buttons(connection, user_id)
    return render_fragment(
        CartCard(event, portions, plates, rapid_pens, preparation, injections, doses, prefs, splashes)
    )


def _removal_response(connection, user_id: int):
    """
    The event has left 'planned' (deleted or confirmed): its card is removed
    by returning an empty body on the same target (#cart_card_event_{id},
    outerHTML → node removed). If no planned event is left, an OOB swap of
    #cart_body with the "empty cart" state is added, without reloading the
    rest of the page (decision 2026-09-10, local cart refresh).
    """
    remaining = list_planned_intake_events(connection, user_id)
    if remaining:
        return render_fragment("")
    return render_fragment(cart_main([], {}, oob=True))


def _to_float(value: str):
    """
    Convert a string to a float, handling comma as decimal separator.
    """

    normalized = (value or "").strip().replace(",", ".")
    return float(normalized)


def _parse_strict_bool(raw_value: str) -> bool:
    """
    Strict parser for this route's HTML transport booleans (checkboxes with
    `value="true"`): missing or empty field -> `False` (that is how an
    unchecked checkbox arrives, the form does not send the field); `"true"`
    -> `True`; any other value present is invalid input and is rejected
    instead of silently becoming `False` (§7.6, decision 2026-09-10; finding
    31 of audit/audit_intake_event.md).
    """
    normalized = (raw_value or "").strip().lower()
    if normalized == "":
        return False
    if normalized == "true":
        return True
    raise ValidationError("boolean_not_recognized")


def _parse_ingested_unit(raw_value: str) -> AmountInputUnit:
    """
    Strict parser of the ingested amount unit of `/confirm`.

    Same criterion as `_parse_strict_bool` (§7.6/§7.7): the set is closed and
    lives in `domain/` (`AmountInputUnit`, restricted for this boundary by
    `INTAKE_EVENT_INGESTED_UNITS`); any other value —including empty— is
    rejected with `422` instead of degrading into the grams `else`. Without
    this, `ingested_unit=kg` with `ingested_value=0.05` confirmed the meal as
    0.05 g and overwrote `amount`, which is unrecoverable clinical data
    (finding 47 of audit/audit_intake_event.md).
    """
    normalized = (raw_value or "").strip()
    try:
        unit = AmountInputUnit(normalized)
    except ValueError as exc:
        raise ValidationError("ingested_unit_not_recognized") from exc
    if unit not in INTAKE_EVENT_INGESTED_UNITS:
        raise ValidationError("ingested_unit_not_accepted_here")
    return unit


def _parse_amount_unit(raw_value: str) -> AmountInputUnit:
    """Strict parser of the cart amount unit (§7.7).

    It accepts the members of `AmountInputUnit` (central enum, §11); `PERCENT`
    is not a mass and is not accepted on this route. Any other value,
    including empty, is a 422 instead of being interpreted as grams.
    """
    normalized = (raw_value or "").strip().lower()
    try:
        unit = AmountInputUnit(normalized)
    except ValueError as exc:
        raise ValidationError("amount_unit_not_recognized") from exc
    if unit is AmountInputUnit.PERCENT:
        raise ValidationError("amount_unit_not_admitted")
    return unit


def _resync_consumed_amount_confidence(connection, user_id: int, event_id: int, portions) -> None:
    """
    Recompute the `amount_confidence` snapshot of an already `consumed` event.

    `amount_confidence` is computed in `/confirm` from the event's portions.
    The portions of a consumed event **are editable** (decision 2026-09-10,
    finding 48), so every write on them has to rewrite it: otherwise the
    event is left with a value that no longer matches its portions.
    `quality_confidence` and the six `*_coverage` are not stored: they
    depend on the food and are computed live (measurement §6.9.4).

    It is an amount-weighted proportion, so it is computed on the portions as
    stored (already scaled by the fraction consumed at `confirm`, §6.9.1); a
    uniform scale does not alter it. `ingested_amount` is not touched here
    because these flags do not change `amount`; any route that does change it
    must recompute it too.

    It does nothing if the event is still `planned`: the snapshot does not
    exist yet there, and `confirm` writes it.
    """
    metrics = calculate_macro_summary_metrics(portions)
    update_intake_event(
        connection,
        user_id=user_id,
        event_id=event_id,
        data=IntakeEventUpdate(amount_confidence=metrics["amount_confidence"]),
        commit=False,
    )


_NOT_HTMX = "This action can only be done from the cart."
_NO_SESSION = "Your session has expired. Please log in again."
_EVENT_GONE = "That meal no longer exists."
_EVENT_NOT_PLANNED = "That meal is no longer in the cart."
_INGREDIENT_FAILED = "The ingredient could not be updated."
_INGREDIENT_GONE = "That ingredient no longer exists."
_INGREDIENT_AMOUNT_INVALID = (
    "The amount must be greater than 0 and at most 100000 g. "
    "To remove the ingredient, use the delete icon."
)
_PLATE_GONE = "That plate no longer exists."
_PLATE_NOT_EMPTY = "Move or delete its ingredients before removing the plate."
_PLATE_FAILED = "The plate could not be updated."
# Public message per conflict of save_plate_as_recipe (services/recipe.py).
_SAVE_RECIPE_CONFLICTS = {
    "recipe_without_portions": "Add some food before saving it as a recipe.",
    "recipe_has_quick_add": "A quick add cannot be saved in a recipe.",
    "recipe_name_taken": "You already have a recipe with this name. Choose another one.",
    "event_not_planned": "That meal has already been confirmed.",
}


# A plate can be repeated (decision of the user of 2026-12-13, measurement §4.4).
_EATEN_OUT_OF_RANGE = f"Eaten must be more than 0 and at most {MAX_EATEN_FRACTION * 100:.0f} %."


def _parse_eaten(form) -> tuple[PlateEaten, ...]:
    """What was eaten of each plate in the confirm form (§7.1): the `plate_id` list,
    and per plate `ingested_value_<plate_id>` and `ingested_unit_<plate_id>` (named
    after the plate so the browser draft keeps each one, frontend §7.14). An empty
    value is the whole plate; anything else must be a finite number >= 0 (findings
    32 and 33); the range is checked against the plate in the service. A missing
    unit is a 422, never grams by default (finding 47). `eaten_method_<plate_id>`
    is `weighed` when the user marked it; absent, by eye."""
    eaten = []
    for raw_id in form.getlist("plate_id"):
        plate_id = parse_optional_id(str(raw_id), "plate")
        if plate_id is None:
            raise ValidationError("eaten_plate_missing")
        unit = _parse_ingested_unit(str(form.get(f"ingested_unit_{plate_id}") or ""))
        text = str(form.get(f"ingested_value_{plate_id}") or "").strip()
        value = None
        if text:
            try:
                value = _to_float(text)
            except ValueError as exc:
                raise ValidationError("eaten_value_not_valid") from exc
            if not math.isfinite(value) or value < 0:
                raise ValidationError("eaten_value_not_valid")
        # `Weighed` next to `Eaten`: unmarked is by eye (study §6.3).
        method = parse_eaten_method(form.get(f"eaten_method_{plate_id}"))
        eaten.append(PlateEaten(plate_id=plate_id, value=value, unit=unit, method=method))
    return tuple(eaten)


def _parse_leftover_plans(form) -> tuple[LeftoverPlan, ...]:
    """The plan of the leftovers pop-up (§7.1): the aligned `leftover_plate_id` /
    `leftover_containers` / `leftover_name` lists, and the place of each plate in
    `leftover_location_<plate_id>` (radios, one group per plate). An empty place is
    "don't keep"; empty containers is one; the name is optional."""
    plate_ids = form.getlist("leftover_plate_id")
    containers = form.getlist("leftover_containers")
    names = form.getlist("leftover_name")
    if not len(plate_ids) == len(containers) == len(names):
        raise ValidationError("The leftovers of the form are incomplete.")
    plans = []
    for raw_id, raw_containers, raw_name in zip(plate_ids, containers, names):
        plate_id = parse_optional_id(str(raw_id), "plate")
        if plate_id is None:
            raise ValidationError("The leftovers of the form are incomplete.")
        location_field = f"leftover_location_{plate_id}"
        if location_field not in form:
            raise ValidationError("Choose where to keep each plate.")
        plans.append(
            LeftoverPlan(
                plate_id=plate_id,
                location=parse_enum(StorageLocation, str(form.get(location_field)), field="location"),
                containers=parse_optional_containers(raw_containers),
                name=parse_fridge_name(raw_name),
            )
        )
    return tuple(plans)


def _leftovers_form_error(message: str):
    """Validation message of the leftovers pop-up, inside it (§9.5): its confirm
    targets the card, so the message is retargeted."""
    response = render_fragment(ModalFormError(message))
    response.headers["HX-Retarget"] = f"#{CART_LEFTOVERS_MESSAGE_ID}"
    response.headers["HX-Reswap"] = "innerHTML"
    return response


def _leftovers_response(connection, user_id: int, event_id: int, eaten, pending):
    """The leftovers pop-up instead of the card (the same pattern as the favorite
    removal of food_routes): nothing has been written yet."""
    portions = list_portions_by_event(connection, user_id, event_id)
    labels = {
        plate.id: plate_display_name(plate, [p for p in portions if p.plate_id == plate.id])
        for plate in list_intake_plates(connection, user_id, event_id)
    }
    plates = [(plate_id, labels[plate_id], fraction, plate_portions) for plate_id, fraction, plate_portions in pending]
    response = render_fragment(LeftoversForm(event_id, list(eaten), plates))
    response.headers["HX-Retarget"] = f"#{CART_LEFTOVERS_BODY_ID}"
    response.headers["HX-Reswap"] = "innerHTML"
    return response


def setup_cart_routes(rt):
    @rt("/cart")
    def get(req):
        """
        Render cart page (cart_main), without the cart button (show_cart=False), when request to /cart
        """
        with get_connection() as connection:
            content = _load_cart_main(connection)
        return render_page(req, content, show_cart=False)

    @rt("/cart/visibility")
    def get(request: Request):
        """Whether the cart button shows on every page (frontend §9.27): in the
        quick mode only while a meal is left in the cart. No body: the answer
        travels in HX-Trigger (static/js/cart_button.js)."""
        if request.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return HTMLResponse(status_code=401)
        with get_connection() as connection:
            quick = get_logging_prefs(connection, int(user_id)).mode is LoggingMode.QUICK
            hidden = quick and not has_planned_intake_events(connection, int(user_id))
        return HTMLResponse("", headers={"HX-Trigger": json.dumps({"cartVisibility": {"hidden": hidden}})})

    @rt("/cart/summary")
    def get(request: Request):
        """The text of the floating cart button (frontend §14), asked for by
        the button on load, after every save and when it shows again."""
        user_id = get_current_user_id()
        summary = CartSummary(meals=0)
        if user_id:
            with get_connection() as connection:
                summary = get_cart_summary(connection, int(user_id))
        return render_fragment(CartSummaryText(summary))

    @rt("/cart/event/{event_id}/meal_hour")
    def post(request: Request, event_id: PathId, meal_hour: str = "", meal_date: str = ""):
        """
        Update meal_hour from a specific event, returning the response to the request
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            parsed_time = parse_meal_hour(meal_hour)
            chosen_date = parse_meal_date(meal_date)
        except ValidationError as error:
            # Value present and well formed as a request, invalid content:
            # validation_error → 422, not 400 (error_conventions.md §3.2).
            return _error(request, ValidationError, str(error))

        with get_connection() as connection:
            try:
                update_meal_time(connection, int(user_id), event_id, parsed_time, chosen_date)
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, "The meal time is not valid.")
            event = get_intake_event(connection, int(user_id), event_id)
            # Only the cart's list reorders; an eaten meal is a card of its own (§9.14).
            if event is not None and event.state is IntakeEventState.CONSUMED:
                return _card_response(request, connection, int(user_id), event_id)
            return _events_list_response(connection, int(user_id))

    @rt("/cart/event/{event_id}/end")
    def post(request: Request, event_id: PathId, end_mode: str = END_MODE_TIME, ended_time: str = ""):
        """When the meal ended: a typed time, or this minute with `Now`
        (study_conventions.md §6.3). An empty time clears it."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                set_event_end(connection, int(user_id), event_id, end_mode, ended_time)
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ValidationError as error:
                return _error(request, ValidationError, str(error))
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/event/{event_id}/meal_type")
    def post(request: Request, event_id: PathId, meal_type: str = ""):
        """
        Update meal_type from a specific event, returning the response to the request
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        clean_meal_type = (meal_type or "").strip()
        if not clean_meal_type:
            return _error(request, ValidationError, "Choose a meal type.")
        try:
            parsed = MealType(clean_meal_type)
        except ValueError:
            return _error(request, ValidationError, "That meal type does not exist.")
        with get_connection() as connection:
            try:
                update_intake_event(
                    connection,
                    user_id=int(user_id),
                    event_id=event_id,
                    data=IntakeEventUpdate(meal_type=parsed),
                )
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, "That meal type does not exist.")
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/event/{event_id}/name")
    def post(request: Request, event_id: PathId, event_name: str = ""):
        """
        Update event meal name, returning the response to the request
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        clean_name = (event_name or "").strip()
        if len(clean_name) > INTAKE_EVENT_NAME_MAX_LENGTH:
            # §7.3: never truncate silently; the excess is rejected as
            # validation_error (decision 2026-09-09).
            return _error(request, 
                ValidationError,
                f"The name cannot be longer than {INTAKE_EVENT_NAME_MAX_LENGTH} characters.",
            )
        with get_connection() as connection:
            try:
                update_intake_event_name(
                    connection,
                    user_id=int(user_id),
                    event_id=event_id,
                    name=clean_name or None,
                )
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, "The meal name is not valid.")
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/event/{event_id}/notes")
    def post(request: Request, event_id: PathId, notes: str = ""):
        """
        Update the meal note, returning the refreshed card.

        Same contract as /name: it is saved when leaving the field, the empty
        string clears the note (§7.3) and excess length is rejected with 422
        instead of being truncated (finding 44 of audit/audit_intake_event.md,
        decision 2026-09-10).
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        clean_notes = (notes or "").strip()
        if len(clean_notes) > INTAKE_EVENT_NOTES_MAX_LENGTH:
            return _error(request, 
                ValidationError,
                f"The note cannot be longer than {INTAKE_EVENT_NOTES_MAX_LENGTH} characters.",
            )
        with get_connection() as connection:
            try:
                update_intake_event_notes(
                    connection,
                    user_id=int(user_id),
                    event_id=event_id,
                    notes=clean_notes or None,
                )
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, "The note is not valid.")
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/event/{event_id}/delete")
    def post(request: Request, event_id: PathId, keep_injection: str = ""):
        """`keep_injection` saves the injection of the meal without a meal (§9.5)."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            keep = _parse_strict_bool(keep_injection)
        except ValidationError:
            return _error(request, ValidationError, "Say whether to keep the injection.")
        with get_connection() as connection:
            try:
                with connection.transaction():
                    kept_id = delete_planned_event(connection, int(user_id), event_id, keep_injection=keep)
                # `Undo` brings the meal back with its dose: the kept one goes (§9.17).
                request.state.undo_created_injection_id = kept_id
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, 
                    ConflictError,
                    "A confirmed meal cannot be deleted: archive it instead.",
                )
            except ValidationError as error:
                if error.fields.get("insulin_pen_id"):
                    return _error(request, ValidationError, "Choose the pen of the injection before keeping it.")
                return _error(request, ValidationError)
            return _removal_response(connection, int(user_id))

    @rt("/cart/event/{event_id}/archive")
    def post(request: Request, event_id: PathId):
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                archive_intake_event(connection, user_id=int(user_id), event_id=event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, 
                    ConflictError,
                    "Only confirmed meals can be archived.",
                )
            except ValidationError:
                return _error(request, ValidationError)
            # Deleted from its detail in the history, which goes back to its day
            # itself (DeleteMealModal, frontend §9.14).
            return render_fragment("")

    @rt("/cart/event/{event_id}/restore")
    def post(request: Request, event_id: PathId):
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                restore_intake_event(connection, user_id=int(user_id), event_id=event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, "That meal is not archived.")
            except ValidationError:
                return _error(request, ValidationError)
            return _cart_response(connection)

    @rt("/cart/event/{event_id}/eating_out")
    def post(request: Request, event_id: PathId, eating_out: str = ""):
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            value = _parse_strict_bool(eating_out)
        except ValidationError:
            return _error(request, ValidationError, "The 'Eating out' checkbox could not be read.")
        with get_connection() as connection:
            try:
                update_intake_event(
                    connection,
                    user_id=int(user_id),
                    event_id=event_id,
                    data=IntakeEventUpdate(eating_out=value),
                )
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, "The 'Eating out' checkbox could not be read.")
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/event/{event_id}/insulin_dose")
    def post(request: Request, event_id: PathId, insulin_dose: str = ""):
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            value = _parse_strict_bool(insulin_dose)
        except ValidationError:
            return _error(request, ValidationError, "The 'Insulin' checkbox could not be read.")
        with get_connection() as connection:
            try:
                with connection.transaction():
                    update_intake_event(
                        connection,
                        user_id=int(user_id),
                        event_id=event_id,
                        data=IntakeEventUpdate(insulin_dose=value),
                        commit=False,
                    )
                    # Turned on: the pen of the bolus gets its default, written now
                    # and not guessed when drawn (code §7.14, measurement §8.4).
                    if value:
                        set_event_default_pen(connection, int(user_id), event_id, commit=False)
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, "The 'Insulin' checkbox could not be read.")
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/event/{event_id}/insulin_pen")
    def post(request: Request, event_id: PathId, insulin_pen_id: str = ""):
        """Pen of the bolus: an open rapid pen of the user (measurement §8.4)."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            pen_id = parse_optional_id(insulin_pen_id, "insulin_pen_id")
        except ValidationError:
            return _error(request, ValidationError, "That pen could not be read.")
        if pen_id is None:
            return _error(request, ValidationError, "Choose the pen you injected with.")
        with get_connection() as connection:
            try:
                set_event_insulin_pen(connection, int(user_id), event_id, pen_id)
            except NotFoundError:
                if get_intake_event(connection, int(user_id), event_id) is None:
                    return _error(request, NotFoundError, _EVENT_GONE)
                return _error(request, NotFoundError, "That pen is no longer in use.")
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/event/{event_id}/insulin_units")
    def post(request: Request, event_id: PathId, insulin_units: str = ""):
        """Dose of the bolus in U; empty is "not recorded" (measurement §8.1)."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            units = parse_insulin_units(insulin_units)
        except ValidationError:
            return _error(request, ValidationError, "The dose is not a valid number.")
        with get_connection() as connection:
            try:
                set_event_insulin_units(connection, int(user_id), event_id, units)
            except ValidationError as error:
                return _error(request, ValidationError, str(error))
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/event/{event_id}/injection_zone")
    def post(request: Request, event_id: PathId, zone: str = ""):
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)

        # Parse the zone; empty clears it: tapping the chosen zone unmarks it
        # (frontend §9.5, decision of the user of 2026-11-29).
        parsed_zone = None
        if zone and zone.strip():
            try:
                parsed_zone = InjectionZone(zone.strip().lower())
            except ValueError:
                return _error(request, ValidationError, "That injection zone does not exist.")

        # Record the zone
        with get_connection() as connection:
            try:
                set_injection_zone(
                    connection,
                    user_id=int(user_id),
                    intake_event_id=event_id,
                    zone=parsed_zone,
                )
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, "That injection zone does not exist.")
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/amount")
    def post(request: Request, portion_id: PathId, amount_value: str = "", amount_unit: str = AmountInputUnit.GRAMS.value):
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            unit = _parse_amount_unit(amount_unit)
        except ValidationError as error:
            return _error(request, ValidationError, str(error))
        try:
            value = _to_float(amount_value)
        except (TypeError, ValueError):
            # Non-numeric amount: validation_error → 422.
            return _error(request, ValidationError, "The amount is not a valid number.")

        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id, _ = lock_meal_portion(connection, int(user_id), portion_id)
                    grams = amount_to_grams(value, unit, portion.source.unit_g)
                    # update_portion_amount validates finiteness, > 0 and the upper
                    # bound (T2.7): a 0 or invalid amount is a 422 and deletes
                    # nothing (T0.7: deletion has its own route).
                    update_portion_amount(connection, int(user_id), portion_id, grams, commit=False)
                    resync_consumed_snapshot(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, _INGREDIENT_AMOUNT_INVALID)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/offset")
    def post(
        request: Request,
        portion_id: PathId,
        offset_minutes: str = "",
        eaten_time: str = "",
        offset_mode: str = OFFSET_MODE_MINUTES,
    ):
        """The ingredient's offset, in minutes or as an exact time (§4.5.1)."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id, _ = lock_meal_portion(connection, int(user_id), portion_id)
                    event = get_intake_event(connection, int(user_id), event_id)
                    if event is None:
                        raise NotFoundError("intake_event_not_found")
                    value, eaten_at = resolve_offset_input(event, offset_mode, offset_minutes, eaten_time)
                    update_portion_offset(
                        connection, int(user_id), portion_id, value, eaten_at=eaten_at, commit=False
                    )
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError as error:
                return _error(request, ValidationError, str(error))
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/delete")
    def post(request: Request, portion_id: PathId):
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id, state = lock_meal_portion(connection, int(user_id), portion_id)
                    delete_meal_portion(connection, int(user_id), portion, state)
                    resync_consumed_snapshot(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/fridge")
    def post(
        request: Request,
        portion_id: PathId,
        keep_mode: str = "",
        plate_percent: str = "",
        cooked_total: str = "",
        plated_grams: str = "",
        location: str = "",
        containers: str = "",
    ):
        """Keep part of a cooked ingredient on its plate and the rest in new containers
        (measurement_conventions.md §4.8.5, frontend §7.15): what stays is given in %
        or weighed (`cooked_total` and `plated_grams`). Planned meals only.

        Inline action of the cart: it answers with the card and `fridgeStored`, and an
        error keeps its semantic status (§9.5). Repeating it splits the rest again.
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            mode = parse_enum(KeepPartMode, keep_mode, field="keep_mode")
            if mode is None:
                raise ValidationError("Say how much stays on the plate.")
            keep = parse_keep_part(mode, plate_percent, cooked_total, plated_grams)
            storage = parse_enum(StorageLocation, location, field="location")
            if storage is None:
                raise ValidationError("Choose the fridge or the freezer.")
            count = parse_optional_containers(containers)
        except ValidationError as error:
            return _error(request, ValidationError, str(error))
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id = lock_planned_portion(connection, int(user_id), portion_id)
                    keep_part_in_fridge(connection, int(user_id), portion, keep, storage, count)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError as error:
                return _error(request, ValidationError, str(error))
            response = _card_response(request, connection, int(user_id), event_id)
        response.headers["HX-Trigger"] = json.dumps({"fridgeStored": {"location": storage.value}})
        return response

    # ---- A base recipe as one row (measurement §4.7, frontend §9.5) ----
    # Each route names the recipe by one of its ingredients: the group is the
    # ingredients of that plate with its `recipe_group`, read from the database.

    @rt("/cart/portion/{portion_id}/group/amount")
    def post(request: Request, portion_id: PathId, amount_value: str = "", amount_unit: str = AmountInputUnit.GRAMS.value):
        """New amount of a base recipe, in its unit (servings when it kept them,
        measurement §4.7): every ingredient scales with it."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            unit = _parse_amount_unit(amount_unit)
        except ValidationError as error:
            return _error(request, ValidationError, str(error))
        try:
            value = _to_float(amount_value)
        except (TypeError, ValueError):
            return _error(request, ValidationError, "The amount is not a valid number.")
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id, _ = lock_meal_portion(connection, int(user_id), portion_id)
                    set_group_amount_in(connection, int(user_id), portion, value, unit)
                    resync_consumed_snapshot(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, _INGREDIENT_AMOUNT_INVALID)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/group/delete")
    def post(request: Request, portion_id: PathId):
        """Delete a base recipe from its plate: all of its ingredients."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id, state = lock_meal_portion(connection, int(user_id), portion_id)
                    delete_group(connection, int(user_id), portion, state)
                    resync_consumed_snapshot(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/group/amount_method")
    def post(request: Request, portion_id: PathId, value: str = ""):
        """`From` of a base recipe, written to each of its ingredients (U2)."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            method = parse_enum(AmountMethod, value, field="amount_method")
        except ValidationError:
            return _error(request, ValidationError, "The 'Amount from' value could not be read.")
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id, _ = lock_meal_portion(connection, int(user_id), portion_id)
                    set_group_amount_method(
                        connection, int(user_id), portion, method.value if method is not None else None
                    )
                    resync_consumed_snapshot(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/group/offset")
    def post(
        request: Request,
        portion_id: PathId,
        offset_minutes: str = "",
        eaten_time: str = "",
        offset_mode: str = OFFSET_MODE_MINUTES,
    ):
        """The same offset, or exact time, for every ingredient of a base recipe."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id, _ = lock_meal_portion(connection, int(user_id), portion_id)
                    event = get_intake_event(connection, int(user_id), event_id)
                    if event is None:
                        raise NotFoundError("intake_event_not_found")
                    value, eaten_at = resolve_offset_input(event, offset_mode, offset_minutes, eaten_time)
                    set_group_offset(connection, int(user_id), portion, value, eaten_at=eaten_at)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError as error:
                return _error(request, ValidationError, str(error))
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/group/fridge")
    def post(
        request: Request,
        portion_id: PathId,
        keep_mode: str = "",
        plate_percent: str = "",
        cooked_total: str = "",
        plated_grams: str = "",
        location: str = "",
        containers: str = "",
    ):
        """Keep part in fridge for a whole base recipe (§7.15): the same fraction of
        each ingredient stays, and each container gets the rest of all of them."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            mode = parse_enum(KeepPartMode, keep_mode, field="keep_mode")
            if mode is None:
                raise ValidationError("Say how much stays on the plate.")
            keep = parse_keep_part(mode, plate_percent, cooked_total, plated_grams)
            storage = parse_enum(StorageLocation, location, field="location")
            if storage is None:
                raise ValidationError("Choose the fridge or the freezer.")
            count = parse_optional_containers(containers)
        except ValidationError as error:
            return _error(request, ValidationError, str(error))
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id = lock_planned_portion(connection, int(user_id), portion_id)
                    keep_group_part(connection, int(user_id), portion, keep, storage, count)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError as error:
                return _error(request, ValidationError, str(error))
            response = _card_response(request, connection, int(user_id), event_id)
        response.headers["HX-Trigger"] = json.dumps({"fridgeStored": {"location": storage.value}})
        return response

    # ---- Change the food of a row (frontend §7.1) ----

    @rt("/cart/portion/{portion_id}/change/options")
    def get(request: Request, portion_id: PathId, q: str = ""):
        """What `Change food` offers for `q`: the user's foods, then Ciqual and OFF."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        search = (q or "").strip()[:100]
        with get_connection() as connection:
            try:
                portion = get_portion_detail(connection, int(user_id), portion_id)
                if portion.destination is not PortionDestination.INTAKE_EVENT:
                    raise NotFoundError("portion_not_in_event")
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            own = ciqual = off = []
            if search:
                own = get_rescue_entries_suggestions(connection, int(user_id), search=search, limit=12)
                ciqual = search_ciqual_foods(connection, int(user_id), search, limit=5)
                off = search_off_products(connection, int(user_id), search, limit=5)
        return render_fragment(
            ChangeFoodOptions(portion_id, portion.destination_id, own, ciqual, off, searching=bool(search))
        )

    @rt("/cart/portion/{portion_id}/change/{entry_type}/{entry_id}")
    def post(request: Request, portion_id: PathId, entry_type: str, entry_id: PathId):
        """Point the row at another food of the user; the rest of the row stays."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            origin = PortionOrigin(entry_type)
        except ValueError:
            return _error(request, ValidationError, "Unknown kind of food.")
        with get_connection() as connection:
            try:
                with connection.transaction():
                    event_id = change_portion_food(connection, int(user_id), portion_id, origin, entry_id)
            except NotFoundError as error:
                message = "That food is no longer available." if str(error) == "Food not found." else _INGREDIENT_GONE
                return _error(request, NotFoundError, message)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError:
                return _error(request, ValidationError, _INGREDIENT_AMOUNT_INVALID)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/move")
    def post(request: Request, portion_id: PathId, target_plate_id: str = ""):
        """Move a portion to another plate of the same event, or to a new one.

        An empty or "0" `target_plate_id` is the selector's `+ New plate` option
        (frontend_conventions.md §7.5): the plate is created on the spot,
        inherits the offset of the source portion and receives it.
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)

        try:
            target_id = parse_optional_id(target_plate_id, "plate")
        except ValidationError as error:
            return _error(request, ValidationError, str(error))
        with get_connection() as connection:
            try:
                with connection.transaction():
                    try:
                        portion, event_id, _ = lock_meal_portion(connection, int(user_id), portion_id)
                    except NotFoundError:
                        return _error(request, NotFoundError, _INGREDIENT_GONE)
                    if not target_id:
                        target_id = create_intake_plate(
                            connection,
                            IntakePlateCreate(
                                intake_event_id=event_id,
                                offset_minutes=portion.offset_minutes,
                                eaten_at=portion.eaten_at,
                            ),
                            commit=False,
                        )
                    move_portion_to_plate(connection, int(user_id), portion_id, target_id, commit=False)
                    # A merge into a sibling can mix amount methods (measurement §4.6.4).
                    resync_consumed_snapshot(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _PLATE_GONE)
            except ValidationError:
                return _error(request, ValidationError, _INGREDIENT_FAILED)
            return _card_response(request, connection, int(user_id), event_id)

    def _portion_flag_route(request: Request, portion_id: int, field_name: str, raw_value: str, label: str):
        """
        Common body of the two data quality fields of a portion
        (`amount_method`, U2 since 2026-11-12, and `is_cooked_weight`; the
        origin of the macros is the food's since 2026-10-09, measurement
        §6.11): same HTMX contract (target #macros_summary_event_{id}, swap
        outerHTML) and same error mapping, as §9.5 requires ("equivalent
        actions must use the same pattern").

        `amount_method` is a closed list whose empty value is "not given"
        (`None`, study §6.3); `is_cooked_weight` has two states.

        Unlike its sibling amount/offset routes, it also accepts a `consumed`
        event: the portions of a confirmed event are editable (decision
        2026-09-10, finding 48). The trade-off is that the event's
        `amount_confidence` snapshot, computed at `confirm`, no longer matches
        its portions, so it is recomputed and rewritten in the same
        transaction as the flag. The rest of the metrics are live (§6.9.4).
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            if field_name == "amount_method":
                method = parse_enum(AmountMethod, raw_value, field="amount_method")
                value = method.value if method is not None else None
            else:
                value = _parse_strict_bool(raw_value)
        except ValidationError:
            return _error(request, ValidationError, f"The '{label}' value could not be read.")
        with get_connection() as connection:
            try:
                # require_planned=False: a consumed event stays editable in
                # these three fields (decision 2026-09-10).
                portion = get_portion_detail(connection, int(user_id), portion_id)
                event_id = portion_event_id(connection, int(user_id), portion, require_planned=False)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            event = get_intake_event(connection, int(user_id), event_id)
            if not event:
                return _error(request, NotFoundError, _EVENT_GONE)
            if field_name == "is_cooked_weight":
                try:
                    check_cooked_weight(
                        portion.origin, portion.source.cooking_factor, value, current=portion.is_cooked_weight
                    )
                except ValidationError as error:
                    return _error(request, ValidationError, str(error))
            is_consumed = event.state == IntakeEventState.CONSUMED
            try:
                # Writing the flag and rewriting the snapshot are a single
                # operation: if the recompute fails, the flag is not saved
                # either (§2.3, §6.5). For a 'planned' event there is no
                # snapshot to touch yet —confirm writes it—, so the
                # transaction only wraps the flag write.
                with connection.transaction():
                    update_portion_flag(connection, int(user_id), portion_id, field_name, value, commit=False)
                    portions = list_portions_by_event(connection, int(user_id), event_id)
                    if is_consumed:
                        _resync_consumed_amount_confidence(connection, int(user_id), event_id, portions)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ValidationError as error:
                # A merge over the limit (measurement §4.6.4).
                return _error(request, ValidationError, str(error))
            if field_name == "is_cooked_weight":
                # Part of the uniqueness key (4.6.4, decision 2026-09-23):
                # toggling it can merge the row into another one or change the
                # difference labels, so the whole card is repainted.
                return _card_response(request, connection, int(user_id), event_id)
            if is_consumed:
                # The fragment must show the snapshot just saved, not the one
                # read before recomputing it.
                event = get_intake_event(connection, int(user_id), event_id)
                if not event:
                    return _error(request, NotFoundError, _EVENT_GONE)
            # A native select or checkbox already shows its own new state.
            return render_fragment(Div(MacrosSummary(event, portions), id=f"macros_summary_event_{event_id}"))

    @rt("/cart/portion/{portion_id}/amount_method")
    def post(request: Request, portion_id: PathId, value: str = ""):
        return _portion_flag_route(request, portion_id, "amount_method", value, "Amount from")

    @rt("/cart/portion/{portion_id}/is_cooked_weight")
    def post(request: Request, portion_id: PathId, is_cooked_weight: str = ""):
        return _portion_flag_route(request, portion_id, "is_cooked_weight", is_cooked_weight, "Cooked weight")

    @rt("/cart/portion/{portion_id}/preparation")
    def post(
        request: Request,
        portion_id: PathId,
        cooking: str = "",
        final_state: str = "",
        conservation: str = "",
        ripeness: str = "",
    ):
        """Correct how an ingredient was prepared from the cart.

        The three fields are always sent together: an empty one means "no
        data" and is written as NULL. A fruit also sends `ripeness` (study
        §6.3); for any other food the field is absent and nothing is written. They are part of the unique key
        (measurement_conventions.md §4.6.4), so the change can merge the row
        into a sibling of the same plate: the whole card is repainted.
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            parsed_cooking = parse_enum(CookingMethod, cooking, field="cooking")
            parsed_final_state = parse_enum(FoodPhysicalState, final_state, field="final_state")
            parsed_conservation = parse_enum(ConservationMethod, conservation, field="conservation")
            parsed_ripeness = parse_enum(Ripeness, ripeness, field="ripeness")
        except ValidationError as error:
            return _error(request, ValidationError, str(error))
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id, _ = lock_meal_portion(connection, int(user_id), portion_id)
                    # Only a fruit of a meal shows the field; elsewhere its absence touches nothing.
                    fruit = ripeness_applies(portion.destination, portion.source.category)
                    update_portion_detail_fields(
                        connection,
                        int(user_id),
                        portion_id,
                        PortionDetailUpdate(
                            cooking=(CLEAR if parsed_cooking is None else parsed_cooking),
                            final_state=(CLEAR if parsed_final_state is None else parsed_final_state),
                            conservation=(CLEAR if parsed_conservation is None else parsed_conservation),
                            ripeness=(
                                (CLEAR if parsed_ripeness is None else parsed_ripeness) if fruit else parsed_ripeness
                            ),
                        ),
                        commit=False,
                    )
                    resync_consumed_snapshot(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError as error:
                # A merge over the limit (measurement §4.6.4).
                return _error(request, ValidationError, str(error))
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/portion/{portion_id}/preparation/confirm")
    def post(request: Request, portion_id: PathId, cooking: str | None = None, conservation: str | None = None):
        """The tick of the preparation to confirm (frontend_conventions.md §7.1).

        Only the fields of the block are sent: an empty one is written as NULL
        and an absent one is left as is, so texture and ripeness never change
        here. The values are not checked against the ones offered, which only
        order the buttons, as in `Adjust`. Like `Save preparation`, it can merge
        the row into a sibling (measurement_conventions.md §4.6.4): the whole
        card is repainted.
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            parsed_cooking = parse_enum(CookingMethod, cooking, field="cooking")
            parsed_conservation = parse_enum(ConservationMethod, conservation, field="conservation")
        except ValidationError as error:
            return _error(request, ValidationError, str(error))
        update = PortionDetailUpdate(
            cooking=None if cooking is None else (parsed_cooking or CLEAR),
            conservation=None if conservation is None else (parsed_conservation or CLEAR),
        )
        with get_connection() as connection:
            try:
                with connection.transaction():
                    portion, event_id, _ = lock_meal_portion(connection, int(user_id), portion_id)
                    update_portion_detail_fields(connection, int(user_id), portion_id, update, commit=False)
                    resync_consumed_snapshot(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _INGREDIENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            except ValidationError as error:
                # A merge over the limit (measurement §4.6.4).
                return _error(request, ValidationError, str(error))
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/event/{event_id}/plate")
    def post(request: Request, event_id: PathId):
        """`+ Add plate`: create an empty plate at the end of the event.

        It is born without a name —it will derive it from its ingredients
        (§4.6.3)— and without an offset: it inherits the one the user types in
        its header before adding anything, or stays NULL if they add first and
        adjust it afterwards.
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                with connection.transaction():
                    lock_intake_event_state(connection, int(user_id), event_id)
                    create_intake_plate(connection, IntakePlateCreate(intake_event_id=event_id), commit=False)
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/plate/{plate_id}/splash/{splash_button_id}")
    def post(request: Request, plate_id: PathId, splash_button_id: PathId):
        """`+ <food> <g> g` under a plate: add that splash button's food with its
        grams to the plate (frontend §9.5, code §11.2.24). It merges with the same
        food and preparation, summing the grams (measurement §4.6.4)."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                with connection.transaction():
                    prefs = get_logging_prefs(connection, int(user_id))
                    event_id = add_splash_to_plate(connection, int(user_id), plate_id, splash_button_id, prefs)
            except NotFoundError as error:
                # The button's own message, or the plate's (plate_event_id).
                return _error(request, NotFoundError, SPLASH_GONE if str(error) == SPLASH_GONE else _PLATE_GONE)
            except ConflictError:
                return _error(request, ConflictError, _EVENT_NOT_PLANNED)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/plate/{plate_id}/name")
    def post(request: Request, plate_id: PathId, name: str = ""):
        """Own name of the plate. Empty clears it and goes back to the derived one (§4.6.3)."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        clean_name = (name or "").strip()
        if len(clean_name) > INTAKE_PLATE_NAME_MAX_LENGTH:
            # §7.3: the excess is rejected with 422, never truncated.
            return _error(
                request,
                ValidationError,
                f"The plate name cannot be longer than {INTAKE_PLATE_NAME_MAX_LENGTH} characters.",
            )
        with get_connection() as connection:
            try:
                event_id = plate_event_id(connection, int(user_id), plate_id, require_planned=False)
                update_intake_plate_name(connection, plate_id, clean_name or None)
            except NotFoundError:
                return _error(request, NotFoundError, _PLATE_GONE)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/plate/{plate_id}/offset")
    def post(
        request: Request,
        plate_id: PathId,
        offset_minutes: str = "",
        eaten_time: str = "",
        offset_mode: str = OFFSET_MODE_MINUTES,
    ):
        """Template offset of the plate, in minutes or as an exact time (§4.5.1).

        It does not rewrite its portions: that is `Apply all` (§4.6.2). It only
        changes what the foods added afterwards will inherit.
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                event_id = plate_event_id(connection, int(user_id), plate_id, require_planned=False)
                event = get_intake_event(connection, int(user_id), event_id)
                if event is None:
                    raise NotFoundError("intake_event_not_found")
                value, eaten_at = resolve_offset_input(event, offset_mode, offset_minutes, eaten_time)
                update_intake_plate_offset(connection, plate_id, value, eaten_at=eaten_at)
            except NotFoundError:
                return _error(request, NotFoundError, _PLATE_GONE)
            except ValidationError as error:
                return _error(request, ValidationError, str(error))
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/plate/{plate_id}/end")
    def post(request: Request, plate_id: PathId, end_mode: str = END_MODE_TIME, ended_time: str = ""):
        """When the plate was finished, as the meal's end (§6.3)."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                event_id = set_plate_end(connection, int(user_id), plate_id, end_mode, ended_time)
            except NotFoundError:
                return _error(request, NotFoundError, _PLATE_GONE)
            except ValidationError as error:
                return _error(request, ValidationError, str(error))
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/plate/{plate_id}/apply_offset")
    def post(
        request: Request,
        plate_id: PathId,
        offset_minutes: str = "",
        eaten_time: str = "",
        offset_mode: str = OFFSET_MODE_MINUTES,
    ):
        """`Apply all`: set the plate's offset and propagate it to its portions.

        Same endpoint for the header button and for a row's button
        (frontend_conventions.md §7.4): in both cases the value sent becomes the
        plate's and that of all its rows.
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                event_id = plate_event_id(connection, int(user_id), plate_id, require_planned=False)
                event = get_intake_event(connection, int(user_id), event_id)
                if event is None:
                    raise NotFoundError("intake_event_not_found")
                value, eaten_at = resolve_offset_input(event, offset_mode, offset_minutes, eaten_time)
            except NotFoundError:
                return _error(request, NotFoundError, _PLATE_GONE)
            except ValidationError as error:
                return _error(request, ValidationError, str(error))
            if not apply_plate_offset_to_portions(connection, plate_id, value, eaten_at=eaten_at):
                return _error(request, MalformedRequestError, _PLATE_FAILED)
            return _card_response(request, connection, int(user_id), event_id)

    @rt("/cart/plate/{plate_id}/delete")
    def post(request: Request, plate_id: PathId):
        """Delete a plate and its ingredients, after the pop-up (measurement §4.6.5,
        decision 2026-11-30): each ingredient goes as when deleted on its own (in a
        planned meal, back to its container), then the plate; in an eaten meal,
        what was stored at confirm is computed again."""
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                # require_planned=False so that the only possible ConflictError
                # is the RESTRICT of a plate with ingredients, and it is not
                # confused with "the event is no longer in the cart".
                with connection.transaction():
                    event_id = plate_event_id(connection, int(user_id), plate_id, require_planned=False)
                    event = get_intake_event(connection, int(user_id), event_id)
                    for portion in list_portions_by_event(connection, int(user_id), event_id):
                        if portion.plate_id == plate_id:
                            delete_meal_portion(connection, int(user_id), portion, event.state)
                    delete_intake_plate(connection, plate_id, commit=False)
                    resync_consumed_snapshot(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _PLATE_GONE)
            except ConflictError:
                return _error(request, ConflictError, _PLATE_NOT_EMPTY)
            return _card_response(request, connection, int(user_id), event_id)

    def _save_as_recipe(request: Request, name: str, gone_message: str, save):
        """Common contract of saving a plate or a meal as a recipe (frontend §7.13).

        Nothing in the card changes, so the answer is an empty body and the
        `recipeSaved` event, which shows the success notice (cart contract,
        code_conventions.md §9.5). Repeating it answers 409: the first recipe
        already took the name.
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)
        try:
            parsed_name = parse_recipe_name(name)
        except ValidationError as error:
            return _error(request, ValidationError, str(error))
        with get_connection() as connection:
            try:
                save(connection, int(user_id), parsed_name)
            except NotFoundError:
                return _error(request, NotFoundError, gone_message)
            except ConflictError as error:
                return _error(
                    request,
                    ConflictError,
                    _SAVE_RECIPE_CONFLICTS.get(str(error), ConflictError.public_message),
                )
        return HTMLResponse("", headers={"HX-Trigger": "recipeSaved"})

    @rt("/cart/plate/{plate_id}/recipe")
    def post(request: Request, plate_id: PathId, name: str = ""):
        """Save the plate as a new personal recipe, in favorites."""
        return _save_as_recipe(
            request,
            name,
            _PLATE_GONE,
            lambda connection, user_id, parsed: save_plate_as_recipe(connection, user_id, plate_id, parsed),
        )

    @rt("/cart/event/{event_id}/recipe")
    def post(request: Request, event_id: PathId, name: str = ""):
        """Save the whole meal as a new personal recipe, in favorites."""
        return _save_as_recipe(
            request,
            name,
            _EVENT_GONE,
            lambda connection, user_id, parsed: save_event_as_recipe(connection, user_id, event_id, parsed),
        )


    @rt("/cart/event/{event_id}/confirm")
    async def post(request: Request, event_id: PathId):
        """
        Confirm the event (planned -> consumed), measurement_conventions.md §4.4/§6.9.1.

        The form says how much of each plate was eaten (decision 2026-11-07): the
        `plate_id` list, `ingested_value_<plate_id>` and `ingested_unit_<plate_id>`. An empty value is the
        whole plate; `%` is a percentage and `g` a mass against the plate's live
        total. There are no other units: any other value is a 422, never grams by
        default (finding 47). The fraction must end up in
        (0, MAX_EATEN_FRACTION] (decision 2026-12-13); out of range is a 422.

        If a plate was not eaten whole and the form does not say
        `leftovers_reviewed=true`, nothing is written: the answer is the leftovers
        pop-up, retargeted to its body (frontend_conventions.md §7.14), whose own
        confirm comes back here with the aligned `leftover_*` lists. A validation
        error of those is a message inside the pop-up (200, §9.5). On success the
        card goes away and `mealConfirmed` closes the pop-up.
        """
        if request.headers.get("HX-Request") != "true":
            return _error(request, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return _error(request, AuthenticationError, _NO_SESSION)

        # 1) Validation of the HTTP payload that does not depend on the database
        # state (§7.1): it happens before opening anything.
        form = await request.form()
        try:
            eaten = _parse_eaten(form)
            reviewed = _parse_strict_bool(str(form.get("leftovers_reviewed") or ""))
        except ValidationError:
            return _error(request, ValidationError, "The amount eaten is not valid.")
        try:
            plans = _parse_leftover_plans(form)
        except ValidationError as error:
            return _leftovers_form_error(str(error))

        with get_connection() as connection:
            # 2) Authorize before reading anything from the event (§5.3; closes finding 19).
            try:
                get_planned_intake_event(connection, int(user_id), event_id)
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError:
                return _error(request, ConflictError, "That meal has already been confirmed.")

            if not reviewed:
                try:
                    pending = plates_with_leftovers(connection, int(user_id), event_id, eaten)
                except ValidationError:
                    return _error(request, ValidationError, _EATEN_OUT_OF_RANGE)
                if pending:
                    return _leftovers_response(connection, int(user_id), event_id, eaten, pending)

            try:
                # 3) Everything that depends on the database state happens
                # inside the same transaction: reading the portions outside it
                # left a window in which another request could insert a
                # portion that would be scaled without having counted in
                # total_amount, so the stored ingested_amount did not match the
                # real sum of amount (finding 46, item 11 of §13).
                with connection.transaction():
                    # Shared confirm path, also used by the rescue pop-up
                    # (services/intake_event.py, frontend_conventions.md §9.6).
                    confirm_planned_event(connection, int(user_id), event_id, eaten=eaten, leftovers=plans)
            except NotFoundError:
                return _error(request, NotFoundError, _EVENT_GONE)
            except ConflictError as error:
                if str(error) == "intake_event_without_portions":
                    return _error(request,
                        ConflictError,
                        "A meal without ingredients cannot be confirmed.",
                    )
                return _error(request, ConflictError, "That meal has already been confirmed.")
            except ValidationError as error:
                # Without an open pen the automatic injection cannot be logged (§8.4).
                if "insulin_pen_id" in error.fields:
                    return _error(request, ValidationError, str(error))
                if str(error) == "eaten_amount_too_large":
                    return _error(request, ValidationError, "That much would pass 100 kg of food.")
                return _error(request, ValidationError, _EATEN_OUT_OF_RANGE)
            response = _removal_response(connection, int(user_id))
        response.headers["HX-Trigger"] = json.dumps({"mealConfirmed": {"event_id": event_id}})
        return response
