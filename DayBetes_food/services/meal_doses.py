"""The rapid doses joined to their meals, for the list of a day and the page of a
meal (study_conventions.md §4.7, code_conventions.md §11.2.20). The route owns the
connection; the rule is in domain/meal_doses.py."""

from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from DayBetes_food.database.queries import (
    create_insulin_injection,
    create_intake_event,
    create_rough_intake_event,
    get_intake_event,
    list_consumed_intake_events_between,
    list_planned_intake_events,
    set_event_insulin_pen,
    set_event_insulin_units,
    set_injection_zone,
    update_intake_event,
)
from DayBetes_food.domain.constants import InsulinType, IntakeEventState
from DayBetes_food.domain.insulin import InsulinInjectionCreate
from DayBetes_food.domain.intake_event import IntakeEventCreate, IntakeEventUpdate, RoughMealCreate
from DayBetes_food.domain.meal_doses import BOLUS_WINDOW, LATE_DOSE_WINDOW, likely_meal, meal_of_dose
from DayBetes_food.domain.meal_guess import NOT_A_DAY_MEAL, UNLOGGED_MAX_MEALS
from DayBetes_food.errors import ValidationError
from DayBetes_food.services.glucose import DayInjection, GlucoseDay, ReadingsWindow, day_bounds, load_injections, meal_title
from DayBetes_food.services.intake_event import meal_type_for_time, starting_eating_out
from DayBetes_food.services.meal_guess import load_open_guesses

_DAY = timedelta(days=1)
_NOT_CONFIRMED = 0  # in place of the id of a probable meal without answer


def _join(
    connection, user_id: int, injections: list[DayInjection], zone: ZoneInfo, window: ReadingsWindow | None = None
) -> list[DayInjection]:
    """The same injections, each rapid one with its meal if it has one."""
    rapid = [i for i in injections if i.insulin_type is InsulinType.RAPID and not i.awaiting]
    if not rapid:
        return injections
    # Whole days: a day with one meal or none does not follow the same rule.
    start = day_bounds(rapid[0].at.date() - _DAY, zone)[0]
    end = day_bounds(rapid[-1].at.date() + _DAY, zone)[1]
    events = [
        e for e in list_consumed_intake_events_between(connection, user_id, start, end) if e.meal_type not in NOT_A_DAY_MEAL
    ]
    # A dose logged for a meal still in the cart is that meal's, not one eaten
    # near it by time (frontend §9.9, decision of the user of 2026-12-14).
    eaten_ids = {e.id for e in events}
    if any(i.event_id is not None and i.event_id not in eaten_ids for i in rapid):
        in_cart = {e.id for e in list_planned_intake_events(connection, user_id)}
    else:
        in_cart = set()
    if not events:
        return [replace(i, in_cart=True) if i in rapid and i.event_id in in_cart else i for i in injections]
    meals = [(e.id, e.meal_time) for e in events]
    guesses = load_open_guesses(connection, user_id, start, end, zone, window)
    logged = Counter(e.meal_time.astimezone(zone).date() for e in events if e.id not in guesses.confirmed_ids)
    # On a day without logged meals, a probable meal not confirmed yet keeps its
    # doses: they are not late ones of the meal before (study §4.6).
    meals += [
        (_NOT_CONFIRMED, at)
        for at in guesses.open_times
        if logged[at.astimezone(zone).date()] <= UNLOGGED_MAX_MEALS
        and not any(abs(at - e.meal_time) <= BOLUS_WINDOW for e in events)
    ]

    def joined(injection: DayInjection) -> DayInjection:
        if injection.insulin_type is not InsulinType.RAPID or injection.awaiting or injection.is_logged_correction:
            return injection
        if injection.event_id in in_cart:
            return replace(injection, in_cart=True)
        meal = meal_of_dose(injection.at, guesses.glucose.get(injection.at), meals, injection.event_id)
        return injection if meal is None or meal.meal_id == _NOT_CONFIRMED else replace(injection, meal=meal)

    return [joined(injection) for injection in injections]


def join_day_doses(
    connection, user_id: int, glucose_day: GlucoseDay, window: ReadingsWindow | None = None
) -> GlucoseDay:
    """The day with every rapid dose joined to its meal, also to one of the
    evening before."""
    injections = _join(connection, user_id, glucose_day.injections, ZoneInfo(glucose_day.zone), window)
    return replace(glucose_day, injections=injections)


def load_meal_doses(connection, user_id: int, event_id: int, meal_time: datetime, zone: ZoneInfo) -> list[DayInjection]:
    """The rapid doses of one meal, in time order."""
    found = load_injections(connection, user_id, meal_time - BOLUS_WINDOW, meal_time + LATE_DOSE_WINDOW + timedelta(minutes=1), zone)
    return [i for i in _join(connection, user_id, found, zone) if i.meal is not None and i.meal.meal_id == event_id]


@dataclass(frozen=True)
class MealChoice:
    """A meal that can be chosen for an injection."""

    id: int
    at: datetime | None  # local; None only for a meal in the cart without time
    title: str
    in_cart: bool = False  # planned, not confirmed yet


def _can_take_dose(event) -> bool:
    """An eaten meal, or one still in the cart (frontend §9.9, 2026-12-14)."""
    return (
        event is not None
        and event.state in (IntakeEventState.CONSUMED, IntakeEventState.PLANNED)
        and event.deleted_at is None
    )


def meals_for_dose(
    connection, user_id: int, at: datetime, zone: ZoneInfo, keep_id: int | None = None
) -> tuple[list[MealChoice], int | None]:
    """The meals a dose at `at` can be for, the latest first, and the one to
    propose: the eaten ones around it and every one in the cart, whatever its
    time, since a dose is often logged for a meal not confirmed yet (frontend
    §9.9, decision of the user of 2026-12-14). `keep_id`: the one already
    chosen, listed even when it does not fit."""
    # The end is exclusive: a minute more keeps a meal exactly 60 min later.
    events = [
        e
        for e in list_consumed_intake_events_between(
            connection, user_id, at - LATE_DOSE_WINDOW, at + BOLUS_WINDOW + timedelta(minutes=1)
        )
        if e.meal_type not in NOT_A_DAY_MEAL or e.id == keep_id
    ]
    events += list_planned_intake_events(connection, user_id)
    proposed = likely_meal(at, [(e.id, e.meal_time) for e in events if e.meal_time is not None])
    if keep_id is not None and all(e.id != keep_id for e in events):
        kept = get_intake_event(connection, user_id, keep_id)
        if _can_take_dose(kept):
            events.append(kept)
    # A meal in the cart without time goes first, as the newest.
    events.sort(key=lambda e: (e.meal_time is None, e.meal_time or at), reverse=True)
    return [
        MealChoice(
            e.id,
            e.meal_time.astimezone(zone) if e.meal_time else None,
            meal_title(e),
            in_cart=e.state is IntakeEventState.PLANNED,
        )
        for e in events
    ], proposed


@dataclass(frozen=True)
class DoseMealChoice:
    """What the Meal field of an injection offers (frontend §9.9): the meals
    around it, the one selected (None: no meal) and its local day."""

    meals: list[MealChoice]
    selected_id: int | None
    day: object


def dose_meal_choice(
    connection, user_id: int, at: datetime, zone: ZoneInfo, insulin_type: InsulinType,
    chosen_id: int | None = None, is_chosen: bool = False,
) -> DoseMealChoice | None:
    """The Meal field of a dose at `at`: None for one that is not rapid (no
    field). `is_chosen`: the dose already says its meal, `chosen_id` (or none),
    and it is kept; else the likely one is proposed."""
    if insulin_type is not InsulinType.RAPID:
        return None
    meals, proposed_id = meals_for_dose(connection, user_id, at, zone, keep_id=chosen_id if is_chosen else None)
    selected_id = chosen_id if is_chosen else proposed_id
    if all(meal.id != selected_id for meal in meals):
        selected_id = None
    return DoseMealChoice(meals, selected_id, at.astimezone(zone).date())


def check_dose_meal(connection, user_id: int, event_id: int) -> None:
    """The meal chosen for an injection is one of the user's, eaten or in the
    cart. Deleting one from the cart later leaves the injection with no meal,
    that is a correction (ON DELETE SET NULL, study §4.7)."""
    if not _can_take_dose(get_intake_event(connection, user_id, event_id)):
        raise ValidationError("That meal is no longer there. Choose another one.", fields={"intake_event_id": "invalid"})


def plan_meal_with_injection(connection, payload: InsulinInjectionCreate) -> int:
    """A new meal in the cart at the time of the injection, with its pen, dose and
    zone as the meal's bolus, and return its id (frontend §9.9). No injection is
    saved yet: confirming the meal creates it, once (measurement §8.2).
    Caller-owned transaction.

    Raises:
        NotFoundError: the pen is not an open rapid pen of the user.
        ValidationError: the dose is not valid.
    """
    user_id = payload.user_id
    local = payload.shot_time.astimezone(ZoneInfo(payload.timezone_at_event))
    event_id = create_intake_event(
        connection,
        IntakeEventCreate(
            user_id=user_id,
            state=IntakeEventState.PLANNED,
            meal_type=meal_type_for_time(connection, user_id, local.time()),
            meal_time=payload.shot_time,
            eating_out=starting_eating_out(connection, user_id),
        ),
        commit=False,
    )
    update_intake_event(
        connection, user_id=user_id, event_id=event_id, data=IntakeEventUpdate(insulin_dose=True), commit=False
    )
    set_event_insulin_pen(connection, user_id, event_id, payload.insulin_pen_id, commit=False)
    set_event_insulin_units(connection, user_id, event_id, payload.units, commit=False)
    set_injection_zone(connection, user_id, event_id, payload.injection_zone, commit=False)
    return event_id


def log_injection_with_new_meal(connection, payload: InsulinInjectionCreate) -> int:
    """Quick mode, which has no cart (frontend §9.27): save the injection and the
    meal it is for, already eaten, at its same time and still without detail, and
    return the id of the meal. Caller-owned transaction; raises
    as `create_insulin_injection`, and then there is no meal either."""
    local = payload.shot_time.astimezone(ZoneInfo(payload.timezone_at_event))
    meal = RoughMealCreate(
        user_id=payload.user_id,
        meal_time=payload.shot_time,
        meal_type=meal_type_for_time(connection, payload.user_id, local.time()),
        rough_carbs=None,
        rough_high_fat=None,
        rough_high_protein=None,
        insulin=True,
        timezone_at_event=payload.timezone_at_event,
    )
    # Not `log_rough_meal`: it would add its own automatic injection.
    event_id = create_rough_intake_event(connection, meal, commit=False)
    create_insulin_injection(connection, replace(payload, intake_event_id=event_id), commit=False)
    return event_id
