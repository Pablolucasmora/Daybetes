"""Pure logic of the history page (frontend_conventions.md §9.14): what a day
is, its totals, the share of energy of each macro, the time bands and the
month of the calendar. No database here: services/history.py reads and calls."""

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from DayBetes_food.domain.constants import InsulinType, MealType
from DayBetes_food.domain.portion_detail import portion_macro_amount

# Days before the open one that make its average (§9.14).
HISTORY_AVERAGE_DAYS = 90

# Nutrients of a day: the three of the bars, then the ones under `More`.
BAR_NUTRIENTS = ("carbs", "proteins", "fats")
MORE_NUTRIENTS = ("sugars", "saturated", "fiber", "caffeine", "alcohol")
DAY_NUTRIENTS = ("calories",) + BAR_NUTRIENTS + MORE_NUTRIENTS

# kcal per gram of each macro of the bars, for its share of energy.
KCAL_PER_GRAM = {"carbs": 4.0, "proteins": 4.0, "fats": 9.0}

# The bigger of a bar and its average mark fills this share of the width.
BAR_SCALE_FILL = 0.8

# Time bands of the list, by local hour: [start, end) (§9.14). Night is the rest.
BAND_MORNING = "morning"
BAND_AFTERNOON = "afternoon"
BAND_NIGHT = "night"
_BAND_HOURS = ((BAND_MORNING, 6, 14), (BAND_AFTERNOON, 14, 21))

# Widest gap between UTC and a local zone: a day's meals are read with this
# margin on each side and then kept by the zone they were logged in.
_ZONE_MARGIN = timedelta(hours=14)


def event_local_time(event) -> datetime:
    """`meal_time` in the zone the meal was logged in (measurement §9.1)."""
    return event.meal_time.astimezone(ZoneInfo(event.timezone_at_event))


def event_day(event) -> date:
    return event_local_time(event).date()


def injection_day(injection) -> date:
    return injection.shot_time.astimezone(ZoneInfo(injection.timezone_at_event)).date()


def days_window(first_day: date, last_day: date) -> tuple[datetime, datetime]:
    """UTC instants that surely hold every meal of `first_day`..`last_day`,
    whatever zone each was logged in."""
    start = datetime.combine(first_day, datetime.min.time(), tzinfo=timezone.utc) - _ZONE_MARGIN
    end = datetime.combine(last_day + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc) + _ZONE_MARGIN
    return start, end


def time_band(local_time: datetime) -> str:
    for band, start, end in _BAND_HOURS:
        if start <= local_time.hour < end:
            return band
    return BAND_NIGHT


def portion_nutrient(portion, key: str) -> float | None:
    """Grams (mg for caffeine) of one nutrient in a stored portion; None when its
    food does not give it. Per 100 g of the amount macros are computed on."""
    if key in ("caffeine", "alcohol"):
        per_100 = getattr(portion.source, key, None)
    else:
        per_100 = getattr(portion.source, f"{key}_100g", None)
    if per_100 is None:
        return None
    return portion_macro_amount(portion) * float(per_100) / 100.0


def nutrient_totals(portions) -> dict[str, float | None]:
    """Each nutrient summed over the portions. None when no portion gives it:
    an unknown value is never shown as 0 (frontend §6)."""
    totals: dict[str, float | None] = {key: None for key in DAY_NUTRIENTS}
    for portion in portions:
        for key in DAY_NUTRIENTS:
            value = portion_nutrient(portion, key)
            if value is not None:
                totals[key] = (totals[key] or 0.0) + value
    return totals


def energy_shares(totals: dict) -> dict[str, float | None]:
    """Share (0-1) of each bar macro in the energy of the three together."""
    energy = {key: (totals.get(key) or 0.0) * KCAL_PER_GRAM[key] for key in BAR_NUTRIENTS}
    whole = sum(energy.values())
    if whole <= 0:
        return {key: None for key in BAR_NUTRIENTS}
    return {key: energy[key] / whole for key in BAR_NUTRIENTS}


def daily_average(day_totals: list[dict]) -> dict[str, float | None]:
    """Mean of each nutrient over the given days; a day without the nutrient
    counts as 0 once some day has it, since the days are the ones with meals."""
    if not day_totals:
        return {key: None for key in DAY_NUTRIENTS}
    averages = {}
    for key in DAY_NUTRIENTS:
        values = [totals.get(key) for totals in day_totals]
        known = [value for value in values if value is not None]
        averages[key] = sum(known) / len(day_totals) if known else None
    return averages


def bar_widths(value: float | None, average: float | None) -> tuple[float, float | None]:
    """Width (0-1) of a bar and position (0-1) of its average mark, on one scale
    where the bigger of the two fills BAR_SCALE_FILL."""
    top = max(value or 0.0, average or 0.0)
    if top <= 0:
        return 0.0, (0.0 if average is not None else None)
    scale = BAR_SCALE_FILL / top
    mark = None if average is None else average * scale
    return (value or 0.0) * scale, mark


def weighed_share(events) -> float | None:
    """Share of the day's eaten weight that was weighed: each meal's
    `amount_confidence` weighted by its `ingested_amount`."""
    weighed = total = 0.0
    for event in events:
        if event.amount_confidence is None or not event.ingested_amount:
            continue
        weighed += float(event.amount_confidence) * float(event.ingested_amount)
        total += float(event.ingested_amount)
    return weighed / total if total > 0 else None


@dataclass(frozen=True)
class InsulinDay:
    rapid_units: float | None
    rapid_count: int
    basal_units: float | None


def insulin_day(injections) -> InsulinDay:
    """Rapid units and boluses, and basal units. An injection without units
    counts as a bolus but adds nothing."""
    rapid_units = basal_units = None
    rapid_count = 0
    for injection in injections:
        units = None if injection.units is None else float(injection.units)
        if injection.insulin_type is InsulinType.RAPID:
            rapid_count += 1
            if units is not None:
                rapid_units = (rapid_units or 0.0) + units
        elif units is not None:
            basal_units = (basal_units or 0.0) + units
    return InsulinDay(rapid_units, rapid_count, basal_units)


def is_flagged_meal_type(meal_type: MealType | None) -> bool:
    """Types that carry their own pill in the list: the rest read from the time."""
    return meal_type in (MealType.RESCUE, MealType.EXERCISE, MealType.DRINK)


def month_weeks(year: int, month: int) -> list[list[date | None]]:
    """The month in weeks from Monday; None fills the days of other months."""
    return [
        [day if day.month == month else None for day in week]
        for week in calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)
    ]


def shift_month(year: int, month: int, step: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + step
    return index // 12, index % 12 + 1
