"""Pure rules of the morning check-in's day question (study_conventions.md
§2.2 O, decision of the user of 2026-12-13; frontend_conventions.md §9.22).

What stayed open from the days before is asked about instead of the usual
"a usual day yesterday?"; a day context marked in the morning becomes a period
that starts the day before; an hour context is kept without hours in the
check-in itself (`daily_log.moments`). The keys out of `MORE +` are the most
used ones of the last 90 days.

This module imports no psycopg, routes or components.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum

from DayBetes_food.domain.constants import ContextEventKind, IllnessTrend, IllnessType, PeriodKind
from DayBetes_food.domain.study_log import parse_day, parse_log_kind
from DayBetes_food.errors import ValidationError

# Days the keys out of `MORE +` look back on, and how many of each row.
USAGE_DAYS = 90
MAIN_KEYS = 3  # keys shown per row; the rest through the search field
# The sensor days with a fasting finger check (study §3).
FINGER_CHECK_SENSOR_DAYS = frozenset({1, 2, 5, 9, 12, 14})
# Without a night from the watch, a dose or a meal before this hour counts as
# waking up in the night.
NIGHT_FALLBACK_END_HOUR = 6

# The day contexts offered, in their order before there is any use.
DAY_KINDS = (
    PeriodKind.ILLNESS.value,
    PeriodKind.TRAVEL.value,
    PeriodKind.HOLIDAYS.value,
    PeriodKind.EXAMS.value,
    PeriodKind.ROUTINE_CHANGE.value,
    PeriodKind.TREATMENT_CHANGE.value,
)
# Those that ask until when.
DAY_KINDS_WITH_END = frozenset({PeriodKind.TRAVEL.value, PeriodKind.HOLIDAYS.value, PeriodKind.EXAMS.value})
# The hour contexts offered. `stress` is a key, not a kind: it asks which
# (exam, interview…) and is kept as that kind, `other_stress` if none is chosen.
STRESS_KEY = "stress"
HOUR_KEYS = (STRESS_KEY, ContextEventKind.NIGHT_OUT.value, ContextEventKind.RELAXATION.value)
STRESS_KINDS = (
    ContextEventKind.EXAM.value,
    ContextEventKind.INTERVIEW.value,
    ContextEventKind.PRESENTATION.value,
    ContextEventKind.COMPETITION.value,
    ContextEventKind.OTHER_STRESS.value,
)


def hour_key(kind: str) -> str:
    """The key an hour context is marked with: every stress kind is `stress`."""
    return STRESS_KEY if kind in STRESS_KINDS else kind


def rank_keys(defaults: Iterable[str], counts: dict[str, int]) -> tuple[str, ...]:
    """The built-in keys and the user's own ones, the most used first. Ties keep
    the built-in order, and the user's own words go after, alphabetically."""
    defaults = tuple(defaults)
    own = sorted(key for key in counts if key not in defaults)
    keys = defaults + tuple(own)
    position = {key: index for index, key in enumerate(keys)}
    return tuple(sorted(keys, key=lambda key: (-counts.get(key, 0), position[key])))


class CarriedAsk(str, Enum):
    """What the row of a period that stayed open asks."""

    ILLNESS = "illness"  # STILL ILL? same / better / worse / over
    OPEN = "open"  # STILL <KIND>? yes / over
    GOES_ON = "goes_on"  # a dated one that has not reached its end: it goes on by itself
    ENDED = "ended"  # its last day was yesterday: ended? yes / +1 day / later…


@dataclass(frozen=True)
class CarriedPeriod:
    """A period that was going on yesterday."""

    id: int
    kind: str
    started_on: date
    ended_on: date | None

    def ask(self, log_date: date) -> CarriedAsk:
        if self.ended_on is None:
            return CarriedAsk.ILLNESS if self.kind == PeriodKind.ILLNESS.value else CarriedAsk.OPEN
        return CarriedAsk.ENDED if self.ended_on < log_date else CarriedAsk.GOES_ON

    def day_number(self, log_date: date) -> int:
        """Which day of the period the morning of `log_date` is, from 1."""
        return (log_date - self.started_on).days + 1

    def length(self) -> int | None:
        return (self.ended_on - self.started_on).days + 1 if self.ended_on else None


@dataclass(frozen=True)
class NightWake:
    """The first dose or meal of the night (a rescue too): why WOKE comes on."""

    at_local: datetime
    units: float | None  # a dose's units; None for a meal
    rescue: bool = False  # the meal was a rescue


@dataclass(frozen=True)
class CheckInContext:
    """What the clock needs to ask the day question of the morning of `log_date`."""

    log_date: date
    carried: tuple[CarriedPeriod, ...]
    day_keys: tuple[str, ...]  # ranked: the first MAIN_KEYS are shown, the rest searched
    hour_keys: tuple[str, ...]
    logged_moments: tuple[str, ...]  # hour kinds already logged with hours yesterday
    wake: NightWake | None
    finger_check: bool


def finger_check_due(sensor_day: int | None, has_morning_reading: bool) -> bool:
    """The fasting finger check is due on the sensor days of study §3 until it is done."""
    return sensor_day in FINGER_CHECK_SENSOR_DAYS and not has_morning_reading


@dataclass(frozen=True)
class NewPeriod:
    kind: str
    until: date | None
    illness_type: IllnessType | None


@dataclass(frozen=True)
class PeriodEnd:
    """A carried period whose end the morning moves."""

    period_id: int
    ended_on: date


@dataclass(frozen=True)
class PeriodAnswers:
    new: tuple[NewPeriod, ...]
    ends: tuple[PeriodEnd, ...]

    @property
    def empty(self) -> bool:
        return not self.new and not self.ends


_ILLNESS_KIND_ANSWERS = {
    "respiratory": IllnessType.RESPIRATORY,
    "gastrointestinal": IllnessType.GASTROINTESTINAL,
    "local_infection": IllnessType.LOCAL_INFECTION,
    "other": IllnessType.OTHER,
}


def _until(raw, *, not_before: date, field: str) -> date | None:
    day = parse_day(raw, field=field, required=False)
    if day is not None and day < not_before:
        raise ValidationError("That end has already passed.", fields={field: "past"})
    return day


def parse_period_answers(
    get: Callable[[str], str | None],
    getlist: Callable[[str], list[str]],
    carried: Iterable[CarriedPeriod],
    log_date: date,
    illness_trend: IllnessTrend | None,
) -> PeriodAnswers:
    """The periods the morning starts and the ends it moves. The carried
    periods come from the database, so a form can only name its own."""
    yesterday = log_date - timedelta(days=1)
    carried = tuple(carried)
    ends: list[PeriodEnd] = []
    for period in carried:
        ask = period.ask(log_date)
        answer = (get(f"carry_{period.id}") or "").strip()
        if ask is CarriedAsk.ILLNESS:
            if illness_trend is IllnessTrend.OVER:
                ends.append(PeriodEnd(period.id, yesterday))
        elif ask is CarriedAsk.OPEN:
            if answer == "over":
                ends.append(PeriodEnd(period.id, yesterday))
        elif ask is CarriedAsk.ENDED:
            if answer == "plus1":
                ends.append(PeriodEnd(period.id, log_date))
            elif answer == "later":
                until = _until(get(f"until_{period.id}"), not_before=log_date, field=f"until_{period.id}")
                if until is None:
                    raise ValidationError("Choose until when it goes on.", fields={f"until_{period.id}": "required"})
                ends.append(PeriodEnd(period.id, until))
        else:
            until = _until(get(f"until_{period.id}"), not_before=yesterday, field=f"until_{period.id}")
            if until is not None and until != period.ended_on:
                ends.append(PeriodEnd(period.id, until))

    going_on = {period.kind for period in carried}
    kinds = getlist("period_kind")
    untils = getlist("period_until")
    if len(untils) != len(kinds):
        raise ValidationError("Mark the day again.", fields={"period_until": "invalid"})
    new: list[NewPeriod] = []
    for raw_kind, raw_until in zip(kinds, untils):
        kind = parse_log_kind(raw_kind, "Choose or write what was different.")
        # Already going on (or marked twice): nothing new to start.
        if kind in going_on or any(period.kind == kind for period in new):
            continue
        until = _until(raw_until, not_before=yesterday, field="period_until")
        illness_type = None
        if kind == PeriodKind.ILLNESS.value:
            illness_type = _ILLNESS_KIND_ANSWERS.get((get("illness_type") or "").strip())
        new.append(NewPeriod(kind, until, illness_type))
    return PeriodAnswers(tuple(new), tuple(ends))


def day_was_unusual(carried: Iterable[CarriedPeriod], answers: PeriodAnswers, moments) -> bool:
    """Something marked or carried over makes yesterday not a usual day."""
    return bool(tuple(carried)) or bool(answers.new) or bool(moments)
