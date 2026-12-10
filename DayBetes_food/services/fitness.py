"""The `Fitness` tab of the History and the detail of a workout
(frontend_conventions.md §9.25, measurement_conventions.md §14.5), and the end
and the pauses the user corrects. The route owns the connection and the rules
are in domain/health.py."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from DayBetes_food.database.queries import get_daily_log
from DayBetes_food.database.queries.glucose import list_cgm_readings
from DayBetes_food.database.queries.health import (
    get_health_coverage,
    list_body_days,
    list_body_intervals,
    list_similar_workouts,
    list_sleep_of_days,
    list_workout_minutes,
    set_stop_answer,
    set_workout_end,
)
from DayBetes_food.domain.constants import InsulinType, SleepKind, StopAnswer
from DayBetes_food.domain.health import (
    ACTING_BEFORE,
    INTERVAL_MINUTES,
    SIMILAR_WORKOUTS,
    USUAL_DAYS,
    SleepSession,
    Usual,
    Workout,
    glucose_change,
    usual,
    value_at,
    was_mixed,
)
from DayBetes_food.errors import NotFoundError
from DayBetes_food.services.glucose import (
    DayInjection,
    DayMeal,
    GlucoseDay,
    ReadingsWindow,
    historic_points,
    load_injections,
    load_meals,
    readings_between,
)

# The chart of a workout (frontend §9.25).
DETAIL_BEFORE = timedelta(minutes=30)
DETAIL_AFTER = timedelta(hours=2)
# How far back the last meal before a workout is looked for.
LAST_MEAL_WITHIN = timedelta(hours=12)
VO2_MONTHS = 12


@dataclass(frozen=True)
class Measure:
    """A value of the day with the user's usual, when there are days enough."""

    value: float
    usual: Usual | None


@dataclass(frozen=True)
class Night:
    start: datetime  # local
    end: datetime
    asleep: Measure  # minutes
    glucose: tuple[int, int] | None  # lowest and highest of the sensor


@dataclass(frozen=True)
class HalfHour:
    mets: float | None
    kind: str  # still, active or workout


@dataclass(frozen=True)
class FitnessDay:
    imported: bool  # some import covers the day
    last_import: datetime | None
    night: Night | None
    said: int | None  # sleep quality of the morning check-in, 0-4
    naps: list[SleepSession]
    sleep_bpm: Measure | None
    night_hrv: Measure | None
    half_hours: list[HalfHour]
    active_minutes: int
    steps: int | None
    vo2_months: list[tuple[date, float]]  # (first day of the month, mean)
    vo2_last: tuple[date, float] | None


def _months_before(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 - months
    return date(index // 12, index % 12 + 1, 1)


def _half_hours(intervals, glucose_day: GlucoseDay) -> list[HalfHour]:
    """The METs of the day by half hours from its midnight."""
    groups: dict[int, list] = {}
    for interval in intervals:
        if interval.mets is not None:
            groups.setdefault(int((interval.started_at - glucose_day.start).total_seconds() // 1800), []).append(interval)
    step = timedelta(minutes=INTERVAL_MINUTES)

    def inside(group, spans) -> bool:
        return any(span.start < i.started_at + step and span.end > i.started_at for i in group for span in spans)

    result = []
    for index in range(48):
        group = groups.get(index, [])
        if not group:
            result.append(HalfHour(None, "still"))
            continue
        kind = "workout" if inside(group, glucose_day.workouts) else "active" if inside(group, glucose_day.stretches) else "still"
        result.append(HalfHour(sum(i.mets for i in group) / len(group), kind))
    return result


def load_fitness_day(
    connection, user_id: int, glucose_day: GlucoseDay, window: ReadingsWindow | None = None
) -> FitnessDay:
    day = glucose_day.day
    zone = ZoneInfo(glucose_day.zone)
    end = glucose_day.start + timedelta(days=1)
    coverage = get_health_coverage(connection, user_id)

    first = day - timedelta(days=USUAL_DAYS)
    sleep = list_sleep_of_days(connection, user_id, first, day)
    nights = [s for s in sleep if s.kind is SleepKind.NIGHT]
    tonight = next((s for s in nights if s.wake_date == day), None)
    night = None
    if tonight is not None:
        readings = readings_between(connection, user_id, tonight.started_at, tonight.ended_at, window)
        values = [v for _, v in historic_points(readings)]
        night = Night(
            start=tonight.started_at.astimezone(zone),
            end=tonight.ended_at.astimezone(zone),
            asleep=Measure(tonight.asleep_minutes, usual([s.asleep_minutes for s in nights if s.wake_date < day])),
            glucose=(min(values), max(values)) if values else None,
        )

    days = list_body_days(connection, user_id, min(first, _months_before(day, VO2_MONTHS - 1)), day)

    def measure(name: str) -> Measure | None:
        today = next((getattr(d, name) for d in days if d.day == day), None)
        if today is None:
            return None
        before = [getattr(d, name) for d in days if first <= d.day < day and getattr(d, name) is not None]
        return Measure(today, usual(before))

    months: dict[date, list[float]] = {}
    for d in days:
        if d.vo2_max is not None and d.day >= _months_before(day, VO2_MONTHS - 1):
            months.setdefault(d.day.replace(day=1), []).append(d.vo2_max)
    vo2_days = [(d.day, d.vo2_max) for d in days if d.vo2_max is not None]

    intervals = list_body_intervals(connection, user_id, glucose_day.start, end)
    steps = [i.steps for i in intervals if i.steps is not None]
    check_in = get_daily_log(connection, user_id, day)
    return FitnessDay(
        imported=coverage is not None and coverage.covered_from < end and coverage.covered_until > glucose_day.start,
        last_import=coverage.covered_until.astimezone(zone) if coverage else None,
        night=night,
        said=check_in.values.sleep_quality if check_in else None,
        naps=[s for s in sleep if s.kind is SleepKind.NAP and s.wake_date == day],
        sleep_bpm=measure("sleep_bpm"),
        night_hrv=measure("night_rmssd_ms"),
        half_hours=_half_hours(intervals, glucose_day),
        active_minutes=sum(s.minutes for s in glucose_day.stretches),
        steps=sum(steps) if steps else None,
        vo2_months=[(month, sum(v) / len(v)) for month, v in sorted(months.items())],
        vo2_last=vo2_days[-1] if vo2_days else None,
    )


# --- A workout ------------------------------------------------------------------------


@dataclass(frozen=True)
class SimilarWorkout:
    id: int
    change: int
    mixed: bool  # something else was also acting


@dataclass(frozen=True)
class WorkoutDetail:
    workout: Workout
    start: datetime  # local to where it was
    end: datetime
    glucose: list[tuple[datetime, int]]  # around it
    heart: list[tuple[datetime, int]]
    start_value: int | None
    end_value: int | None
    average_bpm: int | None
    rapid: list[DayInjection]  # from 3 h before to the end
    during: list[DayMeal]  # eaten during it
    after: list[DayMeal]  # eaten after it, inside the chart
    last_meal: DayMeal | None  # before it
    similar: list[SimilarWorkout]  # itself included, the earliest first

    @property
    def change(self) -> int | None:
        return None if self.start_value is None or self.end_value is None else self.end_value - self.start_value


def _with_carbs(meals: list[DayMeal]) -> list[DayMeal]:
    """Without what certainly had no carbs: a coffee does not move the line."""
    return [m for m in meals if m.carbs is None or m.carbs > 0]


def _rapid(connection, user_id: int, workout: Workout, zone: ZoneInfo) -> list[DayInjection]:
    injections = load_injections(
        connection, user_id, workout.started_at - ACTING_BEFORE, workout.ended_at + timedelta(seconds=1), zone
    )
    return [i for i in injections if i.insulin_type is InsulinType.RAPID and not i.awaiting]


def _similar(connection, user_id: int, workout: Workout, zone: ZoneInfo) -> list[SimilarWorkout]:
    result = []
    for other in list_similar_workouts(connection, user_id, workout, SIMILAR_WORKOUTS):
        margin = timedelta(minutes=30)
        points = historic_points(list_cgm_readings(connection, user_id, other.started_at - margin, other.ended_at + margin))
        change = glucose_change(points, other.started_at, other.ended_at)
        if change is None:
            continue
        meals = _with_carbs(load_meals(connection, user_id, other.started_at - ACTING_BEFORE, other.ended_at, zone))
        rapid = _rapid(connection, user_id, other, zone)
        mixed = was_mixed(other.kind, other.started_at, other.ended_at, [i.at for i in rapid], [m.start for m in meals])
        result.append(SimilarWorkout(other.id, change, mixed))
    return result


def load_workout_detail(connection, user_id: int, workout: Workout) -> WorkoutDetail:
    zone = ZoneInfo(workout.timezone_at_event)
    start, end = workout.started_at, workout.ended_at
    chart_start, chart_end = start - DETAIL_BEFORE, end + DETAIL_AFTER
    points = historic_points(list_cgm_readings(connection, user_id, chart_start - DETAIL_BEFORE, chart_end + DETAIL_BEFORE))

    minutes = list_workout_minutes(connection, user_id, workout.id)
    first_minute = start.replace(second=0, microsecond=0)
    half = timedelta(minutes=INTERVAL_MINUTES / 2)
    # Around the workout, the quarters of an hour; inside, its minutes.
    heart = [
        (i.started_at + half, i.bpm)
        for i in list_body_intervals(connection, user_id, chart_start - half, chart_end)
        if i.bpm is not None and not start <= i.started_at + half <= workout.recorded_end_at and chart_start <= i.started_at + half <= chart_end
    ]
    beats = [(first_minute + timedelta(minutes=minute), bpm) for minute, bpm in minutes]
    heart += [(at, bpm) for at, bpm in beats if at <= chart_end]
    during = [bpm for at, bpm in beats if at < end and not any(a <= at < b for a, b in workout.pauses)]

    meals = _with_carbs(load_meals(connection, user_id, start - LAST_MEAL_WITHIN, chart_end, zone))
    before = [m for m in meals if m.start < start]
    return WorkoutDetail(
        workout=workout,
        start=start.astimezone(zone),
        end=end.astimezone(zone),
        glucose=[(at.astimezone(zone), v) for at, v in points if chart_start <= at <= chart_end],
        heart=sorted((at.astimezone(zone), bpm) for at, bpm in heart),
        start_value=value_at(points, start),
        end_value=value_at(points, end),
        average_bpm=round(sum(during) / len(during)) if during else None,
        rapid=_rapid(connection, user_id, workout, zone),
        during=[m for m in meals if start <= m.start <= end],
        after=[m for m in meals if m.start > end],
        last_meal=before[-1] if before else None,
        similar=_similar(connection, user_id, workout, zone),
    )


# --- Corrections of the user ----------------------------------------------------------


def answer_stop(connection, user_id: int, workout: Workout, stop_id: int, answer: StopAnswer | None) -> None:
    """Accept or reject a stop the watch suggests, or take the answer back with
    None. Accepting the one at the end trims the workout there."""
    stop = next((s for s in workout.stops if s.id == stop_id), None)
    if stop is None:
        raise NotFoundError("That stop is no longer there.")
    try:
        if stop.is_end and (answer is StopAnswer.ACCEPTED or stop.answer is StopAnswer.ACCEPTED):
            set_workout_end(connection, user_id, workout.id, stop.started_at if answer is StopAnswer.ACCEPTED else None)
        set_stop_answer(connection, user_id, stop_id, answer)
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def correct_end(connection, user_id: int, workout: Workout, end: datetime | None) -> None:
    """The end the user writes by hand, or None for the recorded one. A trim
    accepted before is taken back: the hour of the user replaces it."""
    try:
        for stop in workout.stops:
            if stop.is_end and stop.answer is StopAnswer.ACCEPTED:
                set_stop_answer(connection, user_id, stop.id, None)
        set_workout_end(connection, user_id, workout.id, end)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
