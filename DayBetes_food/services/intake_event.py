"""Use cases of `intake_event` shared by more than one endpoint (code_conventions.md §1.2)."""

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from DayBetes_food.database.queries import (
    get_logging_prefs,
    confirm_as_rough_intake_event,
    confirm_intake_event,
    create_injection_for_event,
    create_intake_event,
    create_intake_plate,
    create_rough_intake_event,
    create_manual_intake,
    get_owned_quick_add,
    create_portion_detail,
    delete_intake_event,
    delete_portion_detail,
    ensure_default_plate,
    get_intake_event,
    get_intake_plate,
    get_meal_type_schedule,
    get_planned_intake_event,
    get_portion_detail,
    list_preparation_counts,
    list_event_exact_times,
    list_intake_plates,
    list_portions_by_event,
    list_waiting_meals,
    lock_intake_event_state,
    scale_plate_portion_amounts,
    set_intake_plate_eaten_fraction,
    set_exact_time,
    update_intake_event,
    update_intake_event_ended_at,
    update_intake_plate_ended_at,
)
from DayBetes_food.domain.constants import (
    FractionMethod,
    IntakeEventState,
    LoggingField,
    MASS_SANITY_MAX_G,
    MealType,
    PortionDestination,
    PortionOrigin,
)
from DayBetes_food.domain.fridge import LeftoverPlan
from DayBetes_food.domain.intake_event import (
    INTAKE_EVENT_INGESTED_AMOUNT_MAX_G,
    IntakeEventCreate,
    IntakeEventRead,
    IntakeEventUpdate,
    RoughMealCreate,
    SEPARATE_MEAL_VALUE,
    carries_injection,
)
from DayBetes_food.domain.intake_plate import (
    IntakePlateCreate,
    PlateEaten,
    auto_offset_minutes,
    check_ended_at,
    eaten_fraction,
    offset_from_eaten_at,
    parse_eaten_time,
    parse_offset_minutes,
    plate_start,
    resolve_eaten_at,
    resolve_ended_at,
)
from DayBetes_food.domain.manual_intake import ManualIntakeCreate, QuickAddRequest
from DayBetes_food.domain.nutrition import NutrientValues
from DayBetes_food.domain.meal_type_schedule import resolve_meal_type_for_time
from DayBetes_food.domain.portion_detail import (
    PortionDetailCreate,
    PortionDetailRead,
    PREPARATION_TO_CONFIRM_FIELDS,
    USUAL_PREPARATION_DAYS,
    PreparationFood,
    calculate_macro_summary_metrics,
    missing_preparation_fields,
    portion_intake_amount,
    preparation_levels,
    rank_preparation_options,
    source_has_no_macros,
)
from DayBetes_food.errors import ConflictError, NotFoundError, ValidationError
from DayBetes_food.services.fridge import return_to_fridge, store_plate_leftovers
from DayBetes_food.time_utils import current_timezone, local_naive_to_utc_aware, local_now, to_local, utc_now


def _portions_by_plate(portions: list[PortionDetailRead]) -> dict[int, list[PortionDetailRead]]:
    by_plate: dict[int, list[PortionDetailRead]] = defaultdict(list)
    for portion in portions:
        by_plate[portion.plate_id].append(portion)
    return dict(by_plate)


def _plate_fractions(
    by_plate: dict[int, list[PortionDetailRead]], eaten: Sequence[PlateEaten]
) -> dict[int, float]:
    """What was eaten of each plate with ingredients (measurement §4.4). A plate the
    request leaves out was eaten whole; one that is not in the meal, or repeated, is
    a 422 (§7.9)."""
    eaten_by_plate: dict[int, PlateEaten] = {}
    for entry in eaten:
        if entry.plate_id not in by_plate or entry.plate_id in eaten_by_plate:
            raise ValidationError("eaten_plate_not_in_meal")
        eaten_by_plate[entry.plate_id] = entry
    return {
        plate_id: eaten_fraction(eaten_by_plate.get(plate_id), sum(portion_intake_amount(p) for p in plate_portions))
        for plate_id, plate_portions in by_plate.items()
    }


def plates_with_leftovers(
    connection, user_id: int, event_id: int, eaten: Sequence[PlateEaten]
) -> list[tuple[int, float, list[PortionDetailRead]]]:
    """The plates of a planned meal not eaten whole, as `(plate_id, fraction eaten,
    portions)`, in the meal's order: what the leftovers pop-up offers to save
    before confirming (frontend_conventions.md §7.14). It writes nothing.

    Raises:
        ValidationError: an eaten entry is out of range or not of this meal.
    """
    by_plate = _portions_by_plate(list_portions_by_event(connection, user_id, event_id))
    fractions = _plate_fractions(by_plate, eaten)
    return [
        (plate_id, fractions[plate_id], by_plate[plate_id])
        for plate_id in by_plate
        if fractions[plate_id] < 1.0
    ]


def starting_eating_out(connection, user_id: int) -> bool | None:
    """`Eating out` a new meal is born with: "no" while the user's list asks
    for it, not said (NULL) when it is left out (frontend §9.27)."""
    return get_logging_prefs(connection, user_id).initial(LoggingField.EATING_OUT, False)


def confirm_planned_event(
    connection,
    user_id: int,
    event_id: int,
    *,
    eaten: Sequence[PlateEaten] = (),
    leftovers: Sequence[LeftoverPlan] = (),
) -> None:
    """Move a planned event to consumed (measurement_conventions.md §6.9.1).

    The single confirm path, used by the cart and by the rescue pop-up
    (frontend_conventions.md §9.6). It runs inside the caller's transaction
    and never commits: the caller opens `connection.transaction()`, which is
    what makes reading the portions and scaling them a single unit (finding
    46 of audit/audit_intake_event.md).

    `eaten` says how much of each plate was eaten (decision 2026-11-07, per
    plate): a plate left out was eaten whole. `leftovers` says what to do with
    what was left of a plate not eaten whole: it is stored, before the portions
    are scaled, into new containers (§4.8.5).

    Raises:
        ConflictError("intake_event_without_portions"): nothing to confirm.
        ConflictError: the event is no longer planned.
        NotFoundError: the event does not exist or is not the user's.
        ValidationError: total or fraction out of range, or a plate that is not
            of this meal or has nothing left.
    """
    # Locked before its portions are read (§6.8): an edit of the cart or of the
    # assistant that is running waits here or ends before, so every portion that
    # is confirmed counts in the totals.
    get_planned_intake_event(connection, user_id, event_id, lock=True)
    portions = list_portions_by_event(connection, user_id, event_id)
    if not portions:
        # Rule that depends on the database state (§7.10): an event
        # without portions cannot be confirmed; a disallowed state
        # transition → conflict (error_conventions.md §3.6). Finding 34
        # of audit/audit_intake_event.md, decision 2026-09-10.
        raise ConflictError("intake_event_without_portions")
    total_amount = sum(portion_intake_amount(p) for p in portions)
    if not math.isfinite(total_amount) or total_amount > INTAKE_EVENT_INGESTED_AMOUNT_MAX_G:
        # Defense in depth: total_amount is computed live from
        # portion_detail (outside this table's scope), but an
        # ingested_amount derived from it must still respect this
        # table's sanity limit (§6.9.2, finding 32/35).
        raise ValidationError("total_amount_out_of_range")

    by_plate = _portions_by_plate(portions)
    fractions = _plate_fractions(by_plate, eaten)
    methods = {entry.plate_id: entry.method for entry in eaten}
    # By eye unless marked, while the user asks how amounts were obtained; left
    # out of their list, an unmarked plate says nothing (frontend §9.27).
    default_method = get_logging_prefs(connection, user_id).initial(LoggingField.AMOUNT_METHOD, FractionMethod.EYEBALL)
    plans: dict[int, LeftoverPlan] = {}
    for plan in leftovers:
        if fractions.get(plan.plate_id, 1.0) >= 1.0 or plan.plate_id in plans:
            raise ValidationError("leftover_plate_without_leftovers")
        plans[plan.plate_id] = plan

    # amount_confidence is a proportion of the eaten amounts: with a different
    # fraction per plate, scaling changes it, so it is computed on the portions
    # as they will be stored (§6.9.1, decision 2026-11-07). quality_confidence
    # and *_coverage are not stored: they are computed live (§6.9.4).
    eaten_portions = [replace(p, amount=p.amount * fractions[p.plate_id]) for p in portions]
    ingested = sum(portion_intake_amount(p) for p in eaten_portions)
    # A dish repeated (more than 100 %) must stay within the sanity limit of a
    # portion and of the meal (measurement §4.4, §6.9.2): a 422, not a CHECK error.
    if ingested > INTAKE_EVENT_INGESTED_AMOUNT_MAX_G or any(float(p.amount) > MASS_SANITY_MAX_G for p in eaten_portions):
        raise ValidationError("eaten_amount_too_large")
    update_payload = IntakeEventUpdate(
        ingested_amount=ingested,
        amount_confidence=calculate_macro_summary_metrics(eaten_portions)["amount_confidence"],
    )

    # Ownership + idempotency in a single statement (§6.6).
    confirm_intake_event(connection, user_id=user_id, event_id=event_id, commit=False)
    for plate_id, plate_portions in by_plate.items():
        # Kept so that what was served (amount / fraction) and the share left
        # can be known after the portions are scaled (study §6.3).
        # How the fraction was obtained, as the user marked it; none for a plate
        # eaten whole (study §6.3).
        method = (methods.get(plate_id) or default_method) if fractions[plate_id] != 1.0 else None
        set_intake_plate_eaten_fraction(connection, user_id, plate_id, fractions[plate_id], method, commit=False)
        if plate_id in plans:
            store_plate_leftovers(
                connection, user_id, plate_portions, fractions[plate_id], plans[plate_id], method
            )
        if fractions[plate_id] != 1.0:
            # amount = amount * fraction for the whole plate, in one statement (§6.9.1);
            # above 1 for a dish repeated.
            scale_plate_portion_amounts(connection, user_id, plate_id, fractions[plate_id], commit=False)
    update_intake_event(connection, user_id=user_id, event_id=event_id, data=update_payload, commit=False)
    # Automatic injection: returns an id or None (event without insulin).
    create_injection_for_event(connection, user_id=user_id, intake_event_id=event_id, commit=False)


def log_rough_meal(connection, payload: RoughMealCreate) -> int:
    """Create a meal without detail and, if it carries insulin, its automatic
    injection (study_conventions.md §6.3, measurement_conventions.md §8.2).
    Runs inside the caller's transaction and returns the meal's id.

    Raises:
        ValidationError: insulin without an open rapid pen.
    """
    event_id = create_rough_intake_event(connection, payload, commit=False)
    create_injection_for_event(connection, user_id=payload.user_id, intake_event_id=event_id, commit=False)
    return event_id


def chosen_waiting_meal(connection, user_id: int, raw_choice: str) -> int | None:
    """The meal of the cart, waiting with its injection, that the bolt adds to, or
    None for a separate meal. With meals waiting and no answer it is an error: the
    app never picks one for the user (frontend §9.6).

    Raises:
        ValidationError: no answer, or a meal that is not waiting any more.
    """
    choice = (raw_choice or "").strip()
    if choice == SEPARATE_MEAL_VALUE:
        return None
    waiting = {str(event.id): event.id for event in list_waiting_meals(connection, user_id)}
    if not choice and not waiting:
        return None
    if choice not in waiting:
        raise ValidationError("Choose which meal it is for. If it is not listed, open this again.")
    return waiting[choice]


def lock_waiting_meal(connection, user_id: int, event_id: int) -> IntakeEventRead:
    """The waiting meal, locked until the caller's transaction ends and still empty,
    so two taps cannot fill it in twice.

    Raises:
        NotFoundError / ConflictError: it is not a waiting meal of the user any more.
    """
    get_planned_intake_event(connection, user_id, event_id, lock=True)
    event = get_intake_event(connection, user_id, event_id)
    if event is None or not carries_injection(event) or list_portions_by_event(connection, user_id, event_id):
        raise ConflictError("intake_event_not_waiting")
    return event


def log_waiting_meal_as_rough(connection, event_id: int, payload: RoughMealCreate) -> None:
    """The Rough tab on a waiting meal: it becomes an eaten meal without detail and
    its injection is created. Runs inside the caller's transaction.

    Raises:
        NotFoundError / ConflictError: as `lock_waiting_meal`.
        ValidationError: its pen is missing or no longer open.
    """
    lock_waiting_meal(connection, payload.user_id, event_id)
    confirm_as_rough_intake_event(connection, payload.user_id, event_id, payload, commit=False)
    create_injection_for_event(connection, user_id=payload.user_id, intake_event_id=event_id, commit=False)


def meal_type_for_time(connection, user_id: int, local_time: time) -> MealType | None:
    """Automatic `meal_type` for a meal at that local time, with the user's
    slots (decision 2026-09-11). None outside every slot."""
    return resolve_meal_type_for_time(local_time, get_meal_type_schedule(connection, user_id))


def delete_planned_event(connection, user_id: int, event_id: int, *, keep_injection: bool = False) -> int | None:
    """Delete a planned meal (decision 2026-09-08), giving back to their containers
    what was taken from them (measurement §4.8.6). Runs inside the caller's
    transaction, like `confirm_planned_event`.

    `keep_injection` saves the injection of its draft first; deleting the meal then
    leaves it with no meal, a correction (ON DELETE SET NULL, study §4.7). Its id is
    returned, so that undoing the deletion takes it away (frontend §9.17).

    Raises:
        NotFoundError: it does not exist or is not the user's.
        ConflictError: it is no longer planned.
        ValidationError: the injection to keep has no open pen.
    """
    get_planned_intake_event(connection, user_id, event_id, lock=True)
    injection_id = None
    if keep_injection:
        injection_id = create_injection_for_event(connection, user_id=user_id, intake_event_id=event_id, commit=False)
    return_to_fridge(connection, user_id, list_portions_by_event(connection, user_id, event_id))
    delete_intake_event(connection, user_id=user_id, event_id=event_id, commit=False)
    return injection_id


def delete_planned_portion(connection, user_id: int, portion: PortionDetailRead) -> None:
    """Delete an ingredient of a planned meal, already resolved by the caller, giving
    it back to its container if it came from one (measurement §4.8.6). Runs inside
    the caller's transaction."""
    return_to_fridge(connection, user_id, [portion])
    delete_portion_detail(connection, user_id, portion.id, commit=False)


# Edits of a planned meal shared by the cart and the assistant (code_conventions.md §8.12).


def portion_event_id(connection, user_id: int, portion: PortionDetailRead, *, require_planned: bool = True) -> int:
    """Resolve a portion to its event, checking ownership and state (§5.3, §6.9.3).

    Portion actions travel by `portion_id`, so the event never comes from the
    request: it is derived from the portion, whose ownership `get_portion_detail`
    already validated inside the SQL.

    A planned event stays locked until the caller's transaction ends (§6.8).
    `require_planned=False` for the actions valid on a consumed event
    (measurement_conventions.md §6.9.3).

    Raises:
        NotFoundError: the portion does not belong to an event (recipe/fridge).
        NotFoundError/ConflictError: from the event, as `get_planned_intake_event` decides.
    """
    if portion.destination is not PortionDestination.INTAKE_EVENT:
        raise NotFoundError("portion_not_in_event")
    if require_planned:
        get_planned_intake_event(connection, user_id, portion.destination_id, lock=True)
    elif not get_intake_event(connection, user_id, portion.destination_id):
        raise NotFoundError("intake_event_not_found")
    return portion.destination_id


def lock_planned_portion(connection, user_id: int, portion_id: int) -> tuple[PortionDetailRead, int]:
    """A portion of a planned meal, to change it, and its event. The event is locked
    first and the portion read again after it, so that an amount computed from it
    is never stale (§6.8). Runs inside the caller's transaction. Raises as
    `portion_event_id`."""
    portion = get_portion_detail(connection, user_id, portion_id)
    event_id = portion_event_id(connection, user_id, portion)
    return get_portion_detail(connection, user_id, portion_id), event_id


def lock_meal_portion(connection, user_id: int, portion_id: int) -> tuple[PortionDetailRead, int, IntakeEventState]:
    """A portion of an active meal, planned or consumed, to change it: its event is
    locked first and the portion read again after it, as `lock_planned_portion`.
    Returns the portion, its event and the event's state; a write on a consumed
    one ends with `resync_consumed_snapshot` (measurement_conventions.md §6.9.3).

    Raises:
        NotFoundError: the portion or its event does not exist, is not the
        user's, is not in a meal or the meal is archived.
    """
    portion = get_portion_detail(connection, user_id, portion_id)
    if portion.destination is not PortionDestination.INTAKE_EVENT:
        raise NotFoundError("portion_not_in_event")
    state = lock_intake_event_state(connection, user_id, portion.destination_id)
    return get_portion_detail(connection, user_id, portion_id), portion.destination_id, state


def delete_meal_portion(connection, user_id: int, portion: PortionDetailRead, state: IntakeEventState) -> None:
    """Delete an ingredient of a meal. Only a planned one gives it back to its
    container: what a confirmed meal took was eaten (measurement §4.8.6)."""
    if state is IntakeEventState.PLANNED:
        delete_planned_portion(connection, user_id, portion)
    else:
        delete_portion_detail(connection, user_id, portion.id, commit=False)


def resync_consumed_snapshot(connection, user_id: int, event_id: int) -> None:
    """Rewrite what a consumed meal stored at confirm from its portions as they
    are now: `amount_confidence` and `ingested_amount` (measurement §6.9.3).
    Inside the caller's transaction; nothing to do on a planned meal."""
    event = get_intake_event(connection, user_id, event_id)
    if event is None or event.state is not IntakeEventState.CONSUMED:
        return
    portions = list_portions_by_event(connection, user_id, event_id)
    metrics = calculate_macro_summary_metrics(portions)
    update_intake_event(
        connection,
        user_id=user_id,
        event_id=event_id,
        data=IntakeEventUpdate(
            amount_confidence=metrics["amount_confidence"],
            ingested_amount=sum(float(portion.amount) for portion in portions),
        ),
        commit=False,
    )


def plate_event_id(connection, user_id: int, plate_id: int, *, require_planned: bool = True) -> int:
    """Resolve a plate to its event, checking ownership in the SQL (§5.3).

    Plate actions travel by `plate_id`, so the event never comes from the
    request: it is derived from the plate, which `get_intake_plate` validates
    against the user who owns the event.

    A planned event stays locked until the caller's transaction ends (§6.8).
    `require_planned=False` for the actions that are also valid on an already
    consumed event (measurement_conventions.md §6.9.3).

    Raises:
        NotFoundError: the plate does not exist or is not the user's.
        ConflictError: 'planned' was required and the event is already confirmed.
    """
    plate = get_intake_plate(connection, user_id, plate_id)
    if require_planned:
        get_planned_intake_event(connection, user_id, plate.intake_event_id, lock=True)
    return plate.intake_event_id


def update_meal_time(
    connection, user_id: int, event_id: int, local_time: time, local_date: date | None, *, commit: bool = True
) -> None:
    """Move a planned meal to a local time and, optionally, date; without a date it
    keeps its own day (code_conventions.md §10.4). The offsets written as an
    exact time are derived again from it (measurement_conventions.md §4.5.1), in
    the same transaction.

    Raises:
        NotFoundError: the meal does not exist or is not the user's.
        ConflictError: it is no longer planned.
        ValidationError: the resulting time is not valid.
    """
    event = get_intake_event(connection, user_id, event_id)
    if not event or not event.meal_time:
        raise NotFoundError("intake_event_not_found")
    chosen_date = local_date or to_local(event.meal_time).date()
    update_intake_event(
        connection,
        user_id=user_id,
        event_id=event_id,
        data=IntakeEventUpdate(
            meal_time=local_naive_to_utc_aware(datetime.combine(chosen_date, local_time)),
            timezone_at_event=current_timezone().key,
        ),
        commit=False,
    )
    refresh_exact_time_offsets(connection, user_id, event_id)
    refresh_end_times(connection, user_id, event_id)
    if commit:
        connection.commit()


def refresh_exact_time_offsets(connection, user_id: int, event_id: int) -> None:
    """After a meal's `meal_time` changes, place each exact time again (§4.5.1).

    Each keeps its local `HH:MM` and moves to the day closest to the new
    `meal_time`: "the snack at 13:30" stays at 13:30 when the meal moves from
    00:44 to 14:00, instead of staying on the day before. Its offset is derived
    again. Runs inside the caller's transaction.
    """
    event = get_intake_event(connection, user_id, event_id)
    if event is None:
        raise NotFoundError("intake_event_not_found")
    zone = ZoneInfo(event.timezone_at_event)
    for table, row_id, eaten_at in list_event_exact_times(connection, event_id):
        local_time = eaten_at.astimezone(zone).time()
        moved = resolve_eaten_at(event.meal_time, event.timezone_at_event, local_time, utc_now())
        set_exact_time(connection, table, row_id, moved, offset_from_eaten_at(event.meal_time, moved))


def refresh_end_times(connection, user_id: int, event_id: int) -> None:
    """After a meal's `meal_time` changes, place its end and its plates' ends
    again (study_conventions.md §6.3), like the exact times (§4.5.1): each keeps
    its local `HH:MM` and moves to the first such instant from its new start.
    One that would fall on its start is cleared. Runs inside the caller's
    transaction, after `refresh_exact_time_offsets`."""
    event = get_intake_event(connection, user_id, event_id)
    if event is None or event.meal_time is None:
        raise NotFoundError("intake_event_not_found")
    zone = ZoneInfo(event.timezone_at_event)

    def _moved(start, ended_at):
        moved = resolve_ended_at(start, event.timezone_at_event, ended_at.astimezone(zone).time())
        return moved if moved > start.replace(second=0, microsecond=0) else None

    if event.ended_at is not None:
        update_intake_event_ended_at(
            connection, user_id, event_id, _moved(event.meal_time, event.ended_at), commit=False
        )
    for plate in list_intake_plates(connection, user_id, event_id):
        if plate.ended_at is not None:
            start = plate_start(event.meal_time, plate)
            update_intake_plate_ended_at(connection, user_id, plate.id, _moved(start, plate.ended_at), commit=False)


# How the end of a meal or a plate is written in the cart (study_conventions.md §6.3).
END_MODE_TIME = "time"
END_MODE_NOW = "now"


def _resolve_end_input(start: datetime | None, timezone_name: str, mode: str, time_raw: str) -> datetime | None:
    """The end to store: the typed `HH:MM` from `start`, or this minute with
    `Now`. An empty time clears it.

    Raises:
        ValidationError: unknown mode, a time that does not parse, an end not
            after its start or in the future.
    """
    now = utc_now()
    if mode == END_MODE_NOW:
        ended_at = now.replace(second=0, microsecond=0)
    elif mode == END_MODE_TIME:
        ended_time = parse_eaten_time(time_raw)
        if ended_time is None:
            return None
        ended_at = resolve_ended_at(start or now, timezone_name, ended_time)
    else:
        raise ValidationError("The end mode is not valid.")
    check_ended_at(start, ended_at, now)
    return ended_at


def set_event_end(connection, user_id: int, event_id: int, mode: str, time_raw: str) -> None:
    """Write or clear when a meal ended (study_conventions.md §6.3).

    Raises:
        NotFoundError: the meal does not exist or is not the user's.
        ValidationError: see `_resolve_end_input`.
    """
    event = get_intake_event(connection, user_id, event_id)
    if event is None:
        raise NotFoundError("intake_event_not_found")
    ended_at = _resolve_end_input(event.meal_time, event.timezone_at_event, mode, time_raw)
    update_intake_event_ended_at(connection, user_id, event_id, ended_at)


def set_plate_end(connection, user_id: int, plate_id: int, mode: str, time_raw: str) -> int:
    """Write or clear when a plate was finished (study_conventions.md §6.3), and
    return its meal's id. Its start is its exact time or `meal_time + offset`.

    Raises:
        NotFoundError: the plate does not exist or is not the user's.
        ValidationError: see `_resolve_end_input`.
    """
    plate = get_intake_plate(connection, user_id, plate_id)
    event = get_intake_event(connection, user_id, plate.intake_event_id)
    if event is None:
        raise NotFoundError("intake_event_not_found")
    ended_at = _resolve_end_input(plate_start(event.meal_time, plate), event.timezone_at_event, mode, time_raw)
    update_intake_plate_ended_at(connection, user_id, plate_id, ended_at)
    return event.id


# Where a food added to the cart goes (measurement_conventions.md §4.6.1, §7.7).
# Shared by the adds of Food and by the assistant (code_conventions.md §8.12).


def default_meal_type_now(connection, user_id: int) -> MealType | None:
    """Automatic `meal_type` for an `intake_event` created without going through
    the cart (adding a food directly), from the current local time and the
    user's time slots (or the defaults if they have not customized them in
    /settings/meal_type_schedule).

    It is computed when the row is created, and not in the component that
    shows it: the `<select>` in `EventHeader` (cart_components.py) must be able
    to trust that `event.meal_type` already is the real value, never one it has
    to infer at render time (code_conventions.md §7.14, decision 2026-09-11).
    """
    overrides = get_meal_type_schedule(connection, user_id)
    return resolve_meal_type_for_time(local_now().time(), overrides)


# How an offset is written in the cart (measurement_conventions.md §4.5.1).
OFFSET_MODE_MINUTES = "minutes"
OFFSET_MODE_TIME = "time"


def resolve_offset_input(
    event: IntakeEventRead, mode: str, minutes_raw: str, time_raw: str
) -> tuple[int | None, datetime | None]:
    """`(offset_minutes, eaten_at)` to store from what the user typed.

    In minutes, the integer and no time. As a time, the instant closest to
    `meal_time` and the offset derived from it (None out of range, the time is
    kept). An empty time clears both: the offset is unknown (§4.5).

    Raises:
        ValidationError: unknown mode, or a value that does not parse.
    """
    if mode == OFFSET_MODE_TIME:
        eaten_time = parse_eaten_time(time_raw)
        if eaten_time is None:
            return None, None
        eaten_at = resolve_eaten_at(event.meal_time, event.timezone_at_event, eaten_time, utc_now())
        return offset_from_eaten_at(event.meal_time, eaten_at), eaten_at
    if mode != OFFSET_MODE_MINUTES:
        raise ValidationError("The offset mode is not valid.")
    return parse_offset_minutes(minutes_raw), None


def new_plate_offset_minutes(event: IntakeEventRead | None) -> int | None:
    """Offset of a new plate (measurement_conventions.md §4.5, §4.6.2). From then
    on its portions inherit it, which avoids correcting them one by one."""
    return auto_offset_minutes(event.meal_time if event else None, utc_now())


def resolve_target_event(connection, user_id: int, chosen_event_id: int | None) -> tuple[int, bool]:
    """Planned event a food goes to, and whether it was created now: the chosen one
    (checked in SQL, NotFoundError or ConflictError otherwise) or, with no id, a new
    one with the automatic meal_type (§7.14). Runs inside the caller's transaction."""
    if chosen_event_id:
        return get_planned_intake_event(connection, user_id, chosen_event_id, lock=True), False
    event_id = create_intake_event(
        connection,
        IntakeEventCreate(
            user_id=user_id,
            state=IntakeEventState.PLANNED,
            meal_type=default_meal_type_now(connection, user_id),
            eating_out=starting_eating_out(connection, user_id),
        ),
        commit=False,
    )
    return event_id, True


def resolve_event_plate(
    connection, user_id: int, event_id: int, plate_choice: int | None, offset_minutes: int | None
) -> int:
    """Plate a food added to an event goes to (§4.6.1, §7.7).

    - A specific id: that plate, checking inside the SQL that it belongs to
      the user and to the event (§5.3); the request's `event_id` is not proof.
    - `0`: the selector's `+ New plate` option, which creates the plate on the spot.
    - `None`: the event's last plate and, if there is none, a first one
      created implicitly.

    Raises:
        NotFoundError: the plate does not exist, is not the user's or belongs to another event.
    """
    if plate_choice:
        plate = get_intake_plate(connection, user_id, plate_choice)
        if plate.intake_event_id != int(event_id):
            raise NotFoundError(f"Intake plate {plate_choice} does not belong to event {event_id}")
        return plate.id
    # A new plate only for whom plates are in the list: an old page that still
    # offers it adds to the last plate instead (frontend §9.27).
    if plate_choice == 0 and LoggingField.PLATES in get_logging_prefs(connection, user_id).visible:
        return create_intake_plate(
            connection,
            IntakePlateCreate(intake_event_id=int(event_id), offset_minutes=offset_minutes),
            commit=False,
        )
    return ensure_default_plate(connection, int(event_id), offset_minutes=offset_minutes, commit=False)


def add_quick_add_to_meal(
    connection, user_id: int, request: QuickAddRequest, event_id: int, plate_choice: int | None
) -> int:
    """Create a quick add and its portion in a planned meal (code_conventions.md
    §11.2.3), inside the caller's transaction: row + portion, all or nothing (§2.3).

    A quick add stores only what its form asks: the weight becomes
    default_portion, its U1 and U2 (study §6.3) and its origin are the ones
    given, or NULL, and everything else stays NULL. The portion is born with the quick add's own U2
    (measurement §6.11). Repeating it creates another quick add (§9.6).

    Returns:
        The ids of the new `manual_intake` row and of its portion.
    """
    offset_minutes = new_plate_offset_minutes(get_intake_event(connection, user_id, event_id))
    plate_id = resolve_event_plate(connection, user_id, event_id, plate_choice, offset_minutes)
    manual_intake_id = create_manual_intake(
        connection,
        ManualIntakeCreate(
            created_by=user_id,
            origin_root_id=None,
            name=request.name,
            description=request.description,
            subtype=None,
            origin=request.origin,
            default_portion=request.weight_g,
            nutrients=request.nutrients,
            glycemic_index=None,
            ig_confidence=None,
            macros_confidence=None,
            macros_source=request.macros_source,
            default_amount_method=request.amount_method,
            serving_method=None,
            is_quick_add=True,
            estimate_basis=request.estimate_basis,
            estimate_reference_id=request.estimate_reference_id,
        ),
        commit=False,
    )
    portion_id = create_portion_detail(
        connection,
        user_id,
        PortionDetailCreate(
            origin=PortionOrigin.MANUAL_INTAKE,
            origin_id=manual_intake_id,
            destination=PortionDestination.INTAKE_EVENT,
            destination_id=event_id,
            plate_id=plate_id,
            amount=request.weight_g,
            amount_method=request.amount_method,
        ),
        commit=False,
    )
    return manual_intake_id, portion_id


def save_quick_add_as_dish(connection, user_id: int, quick_add_id: int) -> tuple[int, str]:
    """A repeated quick add saved as a provisional dish (code_conventions.md §8.12,
    "Repeticiones"), inside the caller's transaction. The quick add stays as it
    is; the new dish copies its name, origin, serving and macros, and waits for
    the user's review.

    Raises:
        NotFoundError: not one of the user's quick adds.
        ConflictError: the user already has a dish with that name and origin.

    Returns:
        The id and the name of the new dish.
    """
    quick_add = get_owned_quick_add(connection, user_id, quick_add_id)
    if quick_add is None:
        raise NotFoundError("That food no longer exists.")
    dish_id = create_manual_intake(
        connection,
        ManualIntakeCreate(
            created_by=user_id,
            origin_root_id=None,
            name=quick_add.name,
            description=quick_add.description,
            subtype=None,
            origin=quick_add.origin,
            default_portion=quick_add.default_portion,
            nutrients=NutrientValues(
                calories_100g=quick_add.calories_100g,
                carbs_100g=quick_add.carbs_100g,
                sugars_100g=quick_add.sugars_100g,
                fats_100g=quick_add.fats_100g,
                saturated_100g=quick_add.saturated_100g,
                proteins_100g=quick_add.proteins_100g,
                fiber_100g=quick_add.fiber_100g,
                caffeine=quick_add.caffeine,
                alcohol=quick_add.alcohol,
            ),
            glycemic_index=None,
            ig_confidence=None,
            macros_confidence=None,
            macros_source=quick_add.macros_source,
            default_amount_method=None,
            serving_method=None,
            needs_review=True,
        ),
        commit=False,
    )
    return dish_id, quick_add.name


def repeat_meal(connection, user_id: int, source_event_id: int) -> int:
    """`Repeat today` of a past chat (frontend_conventions.md §9.11, decision of the
    user of 2026-11-22): a new planned meal for now with what the confirmed meal
    served, inside the caller's transaction. Its name, its plates with their name
    and offset in minutes, and each food with its preparation and its U2; the
    amount is the one served, before what was left (measurement_conventions.md
    §4.4: `amount / eaten_fraction` of its plate, the stored amount when the
    fraction was not recorded). Exact times and fridge links are not copied: they
    belonged to that day. Returns the new meal's id.

    Raises:
        NotFoundError: not a consumed meal of the user.
    """
    source = get_intake_event(connection, user_id, source_event_id)
    if source is None or source.state is IntakeEventState.PLANNED:
        raise NotFoundError("Meal not found.")
    event_id = create_intake_event(
        connection,
        IntakeEventCreate(
            user_id=user_id,
            state=IntakeEventState.PLANNED,
            meal_type=default_meal_type_now(connection, user_id),
            name=source.name,
            eating_out=starting_eating_out(connection, user_id),
        ),
        commit=False,
    )
    portions = _portions_by_plate(list_portions_by_event(connection, user_id, source_event_id))
    for plate in list_intake_plates(connection, user_id, source_event_id):
        plate_portions = portions.get(plate.id, [])
        if not plate_portions:
            continue
        new_plate_id = create_intake_plate(
            connection,
            IntakePlateCreate(intake_event_id=event_id, name=plate.name, offset_minutes=plate.offset_minutes),
            commit=False,
        )
        fraction = plate.eaten_fraction if plate.eaten_fraction else 1.0
        for portion in plate_portions:
            create_portion_detail(
                connection,
                user_id,
                PortionDetailCreate(
                    origin=portion.origin,
                    origin_id=portion.origin_id,
                    destination=PortionDestination.INTAKE_EVENT,
                    destination_id=event_id,
                    plate_id=new_plate_id,
                    amount=portion.amount / fraction,
                    cooking=portion.cooking,
                    conservation=portion.conservation,
                    final_state=portion.final_state,
                    ripeness=portion.ripeness,
                    amount_method=portion.amount_method,
                    is_cooked_weight=portion.is_cooked_weight,
                ),
                commit=False,
            )
    return event_id


def preparation_suggestions(
    connection, user_id: int, foods: Sequence[PreparationFood], fields: Sequence[str]
) -> dict[tuple[PortionOrigin, int], dict[str, tuple[str, ...]]]:
    """The values offered for each field of the preparation to confirm of each
    food (frontend_conventions.md §7.1): from the user's confirmed meals of the
    last USUAL_PREPARATION_DAYS days, the food first, then its subtype and its
    category. A field with no value is left out."""
    if not foods:
        return {}
    rows = list_preparation_counts(
        connection,
        user_id,
        sorted({f.origin_id for f in foods if f.origin is PortionOrigin.CATALOG}),
        sorted({f.origin_id for f in foods if f.origin is PortionOrigin.MANUAL_INTAKE}),
        sorted({f.subtype for f in foods if f.origin is PortionOrigin.CATALOG and f.subtype}),
        sorted({f.subtype for f in foods if f.origin is PortionOrigin.MANUAL_INTAKE and f.subtype}),
        sorted({f.category for f in foods if f.origin is PortionOrigin.CATALOG and f.category}),
        USUAL_PREPARATION_DAYS,
    )
    counts: dict[tuple[str, str, str], list] = defaultdict(list)
    for row in rows:
        counts[(row.level, row.key, row.field)].append((row.value, row.times, row.last_at))
    result = {}
    for food in foods:
        levels = preparation_levels(food)
        options = {name: rank_preparation_options(counts, levels, name) for name in fields}
        result[(food.origin, food.origin_id)] = {name: values for name, values in options.items() if values}
    return result


def cart_preparation_to_confirm(
    connection, user_id: int, portions: Sequence[PortionDetailRead], missing_fields=missing_preparation_fields
) -> dict[int, dict[str, tuple[str, ...]]]:
    """Per meal row that still lacks cooking or conservation, the values offered
    for each missing field (frontend_conventions.md §7.1). Rows with nothing to
    offer are left out, so they show no block. `missing_fields` says what a row
    lacks: a recipe's ingredients use their own (§9.7)."""
    # A food without macros asks for no preparation (frontend §9.15).
    missing = {p.id: () if source_has_no_macros(p.source) else missing_fields(p) for p in portions}
    pending = [p for p in portions if missing[p.id]]
    if not pending:
        return {}
    foods = {
        (p.origin, p.origin_id): PreparationFood(p.origin, p.origin_id, p.source.subtype, p.source.category)
        for p in pending
    }
    offered = preparation_suggestions(connection, user_id, list(foods.values()), PREPARATION_TO_CONFIRM_FIELDS)
    result = {}
    for portion in pending:
        fields = offered.get((portion.origin, portion.origin_id), {})
        chosen = {name: fields[name] for name in missing[portion.id] if name in fields}
        if chosen:
            result[portion.id] = chosen
    return result
