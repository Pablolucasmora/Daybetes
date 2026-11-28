"""Reads of the history page (frontend_conventions.md §9.14): one day with its
meals, totals, average and insulin, and the days of a month that have meals.
The route owns the connection; the arithmetic is in domain/history.py."""

from dataclasses import dataclass
from datetime import date, timedelta

from DayBetes_food.database.queries import (
    list_consumed_intake_events_between,
    list_insulin_injections_between,
    list_intake_plates_by_events,
    list_portions_by_events,
)
from DayBetes_food.domain.constants import MealType
from DayBetes_food.domain.history import (
    HISTORY_AVERAGE_DAYS,
    InsulinDay,
    daily_average,
    days_window,
    event_day,
    insulin_day,
    injection_day,
    nutrient_totals,
    weighed_share,
)


@dataclass(frozen=True)
class HistoryPlate:
    plate: object
    portions: list


@dataclass(frozen=True)
class HistoryMeal:
    event: object
    plates: list[HistoryPlate]
    portions: list
    totals: dict


@dataclass(frozen=True)
class HistoryDay:
    day: date
    meals: list[HistoryMeal]
    totals: dict
    # None when no day before has meals: there is no mark then.
    averages: dict | None
    average_days: int
    insulin: InsulinDay
    weighed_share: float | None
    rescue_count: int
    rescue_carbs: float | None


def _portions_by_event(connection, user_id: int, events) -> dict[int, list]:
    by_event = {event.id: [] for event in events}
    for portion in list_portions_by_events(connection, user_id, [event.id for event in events]):
        by_event.setdefault(portion.destination_id, []).append(portion)
    return by_event


def load_history_day(connection, user_id: int, day: date) -> HistoryDay:
    """The open day and the average of the HISTORY_AVERAGE_DAYS before it."""
    first_day = day - timedelta(days=HISTORY_AVERAGE_DAYS)
    start, end = days_window(first_day, day)
    events = list_consumed_intake_events_between(connection, user_id, start, end)
    portions = _portions_by_event(connection, user_id, events)

    day_events = [event for event in events if event_day(event) == day]
    plates = {event.id: [] for event in day_events}
    for plate in list_intake_plates_by_events(connection, user_id, [event.id for event in day_events]):
        plates.setdefault(plate.intake_event_id, []).append(plate)

    meals = []
    for event in day_events:
        event_portions = portions.get(event.id, [])
        meals.append(
            HistoryMeal(
                event=event,
                plates=[
                    HistoryPlate(plate, [p for p in event_portions if p.plate_id == plate.id])
                    for plate in plates.get(event.id, [])
                ],
                portions=event_portions,
                totals=nutrient_totals(event_portions),
            )
        )

    # The days before, by the zone each meal was logged in.
    before: dict[date, list] = {}
    for event in events:
        event_date = event_day(event)
        if first_day <= event_date < day:
            before.setdefault(event_date, []).extend(portions.get(event.id, []))
    averages = daily_average([nutrient_totals(day_portions) for day_portions in before.values()]) if before else None

    injections = [
        injection
        for injection in list_insulin_injections_between(connection, user_id, *days_window(day, day))
        if injection_day(injection) == day
    ]
    rescues = [meal for meal in meals if meal.event.meal_type is MealType.RESCUE]
    rescue_carbs = [meal.totals["carbs"] for meal in rescues if meal.totals["carbs"] is not None]
    return HistoryDay(
        day=day,
        meals=meals,
        totals=nutrient_totals([p for meal in meals for p in meal.portions]),
        averages=averages,
        average_days=len(before),
        insulin=insulin_day(injections),
        weighed_share=weighed_share(day_events),
        rescue_count=len(rescues),
        rescue_carbs=sum(rescue_carbs) if rescue_carbs else None,
    )


def load_month_days(connection, user_id: int, first_day: date, last_day: date) -> set[date]:
    """Days of `first_day`..`last_day` with some consumed meal."""
    start, end = days_window(first_day, last_day)
    return {
        event_day(event)
        for event in list_consumed_intake_events_between(connection, user_id, start, end)
        if first_day <= event_day(event) <= last_day
    }
