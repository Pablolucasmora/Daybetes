"""Pure logic of the probable meals of a day without logged meals and of the
calibration of its rule (study_conventions.md §4.6, frontend_conventions.md
§9.26). No database here: services/meal_guess.py reads, writes and calls.

The rule says which rapid doses were probably a meal. It starts from general
limits and only moves to others that guess better on days it did not learn from."""

import bisect
import itertools
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from DayBetes_food.domain.constants import MealType
from DayBetes_food.domain.glucose import GLUCOSE_HIGH

# Days asked about, yesterday the first. Older ones are not remembered well.
GUESS_WINDOW_DAYS = 7
# A day with this many logged meals or fewer is asked about.
UNLOGGED_MAX_MEALS = 1
# A dose and a meal this close are the same moment.
MEAL_MATCH = timedelta(minutes=60)
# Doses this close are added up: a bolus split in two.
SPLIT_DOSE = timedelta(minutes=15)
# Two probable meals are never closer than this.
MIN_BETWEEN_MEALS = timedelta(minutes=45)
# The sensor value of a dose is the last one, at most this old.
READING_MAX_AGE = timedelta(minutes=16)

# Times offered to add a meal the rule did not propose.
# A climb of this much, from its lowest point, within this time.
RISE_MIN_MG_DL = 60
RISE_WINDOW = timedelta(minutes=90)
# The sensor gives a point every 15 min: further apart there is a gap.
RISE_MAX_GAP = timedelta(minutes=20)
# A meal explains the rises from a bit before it (the times are approximate) to
# some hours later; a dose, those close to it: it is already offered itself.
RISE_BEFORE = timedelta(minutes=45)
RISE_AFTER_MEAL = timedelta(minutes=180)
RISE_AFTER_DOSE = timedelta(minutes=60)

# Calibration (meal_rule_v1).
# TRUE during the 12 weeks of the study: the rule must not change halfway (study §4.6).
RULE_FROZEN = False
CALIBRATION_WINDOW_DAYS = 180
CALIBRATION_MIN_DAYS = 20
CALIBRATION_FOLDS = 5
CALIBRATION_MIN_GAIN = 0.03  # of F1, on held-out days
CALIBRATION_HALF_LIFE_DAYS = 90
ODD_DAY_WEIGHT = 0.5
# After the user goes back from a change nothing is learned for a while, or the
# next import would bring almost the same one.
CALIBRATION_PAUSE = timedelta(days=30)
# A logged day teaches when it has at least these meals.
LOGGED_DAY_MIN_MEALS = 3
# A lighter one neither counts as missed nor makes a guess wrong.
TEACHING_MEAL_MIN_CARBS = 15.0

# Taken with a purpose of their own, or a drink on its own: not a meal of the day.
NOT_A_DAY_MEAL = (MealType.RESCUE, MealType.EXERCISE, MealType.DRINK)


@dataclass(frozen=True)
class DaySkip:
    """A past day with no card: it can still be skipped, so it is not used to
    learn the meal times (frontend §9.26)."""

    day: date
    skipped: bool


@dataclass(frozen=True)
class MealRule:
    """Limits of the rule. A dose opens a probable meal after `gap_minutes`
    without any, or when it is of `min_units` or more with the glucose at
    `max_glucose` or less and `separation_minutes` after the previous one."""

    gap_minutes: int = 240
    min_units: float = 2.5
    max_glucose: int = 160
    separation_minutes: int = 120


DEFAULT_RULE = MealRule()

RULE_OPTIONS = tuple(
    MealRule(*values)
    for values in itertools.product(
        (180, 240, 300), (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0, 8.0), (140, 160, 180), (90, 120, 150)
    )
)


@dataclass(frozen=True)
class RapidDose:
    at: datetime  # aware
    units: float  # 0 when not known
    glucose: int | None = None  # mg/dL when injected


def glucose_at(points: list[tuple[datetime, int]], at: datetime) -> int | None:
    """The sensor value at `at`, from its points in time order."""
    index = bisect.bisect_right(points, at, key=lambda point: point[0]) - 1
    if index < 0 or at - points[index][0] > READING_MAX_AGE:
        return None
    return points[index][1]


def _split_totals(doses: list[RapidDose]) -> list[float]:
    return [
        sum(d.units for d in itertools.takewhile(lambda d: d.at - dose.at <= SPLIT_DOSE, doses[index:]))
        for index, dose in enumerate(doses)
    ]


def probable_meals(doses: list[RapidDose], rule: MealRule, totals: list[float] | None = None) -> list[RapidDose]:
    """The doses that were probably a meal. `doses` in time order, from at least
    one day before the first one asked about: the gap looks back."""
    totals = totals if totals is not None else _split_totals(doses)
    gap, separation = timedelta(minutes=rule.gap_minutes), timedelta(minutes=rule.separation_minutes)
    meals: list[RapidDose] = []
    previous: RapidDose | None = None
    for dose, total in zip(doses, totals):
        since_meal = dose.at - meals[-1].at if meals else None
        # Without a reading the glucose says nothing against it.
        glucose = dose.glucose if dose.glucose is not None else 0
        after_gap = (previous is None or dose.at - previous.at >= gap) and glucose <= GLUCOSE_HIGH
        big = total >= rule.min_units and glucose <= rule.max_glucose and (since_meal is None or since_meal >= separation)
        if (after_gap or big) and (since_meal is None or since_meal >= MIN_BETWEEN_MEALS):
            meals.append(dose)
        previous = dose
    return meals


def near(at: datetime, times) -> bool:
    return any(abs(at - other) <= MEAL_MATCH for other in times)


# --- Other times of the day --------------------------------------------------


@dataclass(frozen=True)
class PossibleTime:
    """A time offered to add a meal with one tap. Nothing is asked about it."""

    at: datetime
    units: float | None = None  # None: the start of a glucose rise


def glucose_rises(points: list[tuple[datetime, int]]) -> list[datetime]:
    """Where the clear climbs of the line start: their last lowest point. One
    per climb, until it stops going up."""
    starts: list[datetime] = []
    index = 0
    while index < len(points) - 1:
        top = None
        for other in range(index + 1, len(points)):
            if (
                points[other][0] - points[other - 1][0] > RISE_MAX_GAP
                or points[other][0] - points[index][0] > RISE_WINDOW
                or points[other][1] <= points[index][1]  # the climb starts there, or later
            ):
                break
            if points[other][1] - points[index][1] >= RISE_MIN_MG_DL:
                top = other
                break
        if top is None:
            index += 1
            continue
        starts.append(points[index][0])
        index = top
        while (
            index < len(points) - 1
            and points[index + 1][1] >= points[index][1]
            and points[index + 1][0] - points[index][0] <= RISE_MAX_GAP
        ):
            index += 1
    return starts


def possible_times(
    doses: list[RapidDose],
    points: list[tuple[datetime, int]],
    meals: list[datetime],
    answered: set[datetime],
) -> list[PossibleTime]:
    """The doses the rule left out and the glucose rises nothing explains, in
    time order. `meals`: the known ones and the ones being asked about;
    `answered`: the doses with an answer. Both lists in time order."""
    result: list[PossibleTime] = []
    previous: RapidDose | None = None
    for dose, total in zip(doses, _split_totals(doses)):
        first_of_split = previous is None or dose.at - previous.at > SPLIT_DOSE
        previous = dose
        if first_of_split and dose.at not in answered and all(abs(dose.at - meal) >= MIN_BETWEEN_MEALS for meal in meals):
            result.append(PossibleTime(dose.at, total or None))
    for start in glucose_rises(points):
        by_meal = any(-RISE_BEFORE <= start - meal <= RISE_AFTER_MEAL for meal in meals)
        by_dose = any(-RISE_BEFORE <= start - dose.at <= RISE_AFTER_DOSE for dose in doses)
        if not by_meal and not by_dose:
            result.append(PossibleTime(start))
    return sorted(result, key=lambda time: time.at)


# --- Calibration --------------------------------------------------------------


@dataclass(frozen=True)
class TeachingDay:
    """A day whose meals are known: well logged, or with its card answered."""

    day: date
    start: datetime
    end: datetime
    meals: tuple[datetime, ...]
    minor: tuple[datetime, ...] = ()  # light, rescue, exercise or a drink: they neither count nor make a guess wrong
    odd: bool = False


@dataclass(frozen=True)
class Calibration:
    rule: MealRule
    score_before: float  # F1 on held-out days
    score_after: float
    days: int


@dataclass
class _Counts:
    hits: float = 0.0
    wrong: float = 0.0
    missed: float = 0.0

    def add(self, other: "_Counts", weight: float = 1.0) -> None:
        self.hits += other.hits * weight
        self.wrong += other.wrong * weight
        self.missed += other.missed * weight

    @property
    def f1(self) -> float:
        total = 2 * self.hits + self.wrong + self.missed
        return 2 * self.hits / total if total else 0.0


def count_day(day: TeachingDay, guesses: list[datetime]) -> _Counts:
    """Each meal takes its closest free guess within MEAL_MATCH."""
    pairs = sorted(
        (abs(guess - meal), g, m)
        for g, guess in enumerate(guesses)
        for m, meal in enumerate(day.meals)
        if abs(guess - meal) <= MEAL_MATCH
    )
    used_guesses: set[int] = set()
    used_meals: set[int] = set()
    for _, g, m in pairs:
        if g not in used_guesses and m not in used_meals:
            used_guesses.add(g)
            used_meals.add(m)
    wrong = sum(1 for g, guess in enumerate(guesses) if g not in used_guesses and not near(guess, day.minor))
    return _Counts(len(used_meals), wrong, len(day.meals) - len(used_meals))


def _distance(rule: MealRule, other: MealRule) -> float:
    return (
        abs(rule.gap_minutes - other.gap_minutes) / 60
        + abs(rule.min_units - other.min_units)
        + abs(rule.max_glucose - other.max_glucose) / 20
        + abs(rule.separation_minutes - other.separation_minutes) / 30
    )


def calibrate(
    doses: list[RapidDose],
    days: list[TeachingDay],
    current: MealRule,
    today: date,
    rejected: frozenset[MealRule] = frozenset(),
) -> Calibration | None:
    """Another rule that guesses better than `current` on days it did not learn
    from, or None. `rejected`: the ones the user went back from.

    Cross-validation: the days are dealt into folds; for each one the best rule
    of the others is scored on it, against the current rule on the same days."""
    days = sorted(days, key=lambda d: d.day)
    if len(days) < CALIBRATION_MIN_DAYS:
        return None
    doses = sorted(doses, key=lambda d: d.at)
    totals = _split_totals(doses)
    options = [rule for rule in dict.fromkeys((current, *RULE_OPTIONS)) if rule == current or rule not in rejected]
    weights = [
        (ODD_DAY_WEIGHT if d.odd else 1.0) * 0.5 ** ((today - d.day).days / CALIBRATION_HALF_LIFE_DAYS) for d in days
    ]

    counts: dict[MealRule, list[_Counts]] = {}
    for rule in options:
        times = [dose.at for dose in probable_meals(doses, rule, totals)]
        counts[rule] = [
            count_day(d, times[bisect.bisect_left(times, d.start) : bisect.bisect_left(times, d.end)]) for d in days
        ]

    def total(rule: MealRule, indexes) -> _Counts:
        result = _Counts()
        for index in indexes:
            result.add(counts[rule][index], weights[index])
        return result

    def best(indexes) -> MealRule:
        indexes = list(indexes)
        # On a tie, the one that moves the least.
        return max(options, key=lambda rule: (round(total(rule, indexes).f1, 6), -_distance(rule, current)))

    everything = range(len(days))
    held_out = _Counts()
    for fold in range(CALIBRATION_FOLDS):
        learned = best(i for i in everything if i % CALIBRATION_FOLDS != fold)
        held_out.add(total(learned, (i for i in everything if i % CALIBRATION_FOLDS == fold)))
    before = total(current, everything).f1
    chosen = best(everything)
    if chosen == current or held_out.f1 - before < CALIBRATION_MIN_GAIN:
        return None
    return Calibration(chosen, round(before, 3), round(held_out.f1, 3), len(days))
