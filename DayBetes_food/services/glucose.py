"""Glucose of a day and the LibreView import (code_conventions.md §11.2.17,
frontend_conventions.md §9.24). The route owns the connection; the rules are in
domain/glucose.py."""

from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from DayBetes_food.database.queries import (
    list_consumed_intake_events_between,
    list_insulin_injections_between,
    list_portions_by_events,
    list_study_logs,
)
from DayBetes_food.database.queries.glucose import (
    insert_cgm_readings,
    insert_pen_records,
    has_cgm_readings,
    list_cgm_readings,
    list_ended_meals,
    list_pen_injections,
)
from DayBetes_food.database.queries.health import (
    list_body_intervals,
    list_sleep_between,
    list_workouts_between,
    list_zone_changes,
    lock_user,
)
from DayBetes_food.domain.constants import CgmReadingKind, InsulinType, MealType, PenDoseStatus, SleepKind, StudyLogKind, WorkoutKind
from DayBetes_food.domain.glucose import (
    MEAL_SPEED_SAMPLE,
    SENSOR_WARMUP_MAX,
    GlucoseStats,
    awaiting_answer,
    counts_as_dose,
    estimated_meal_minutes,
    glucose_level,
    glucose_stats,
    meal_speed,
    parse_libreview_csv,
    trend_arrow,
)
from DayBetes_food.domain.health import active_stretches, glucose_change
from DayBetes_food.domain.history import nutrient_totals
from DayBetes_food.domain.meal_doses import MealDose
from DayBetes_food.domain.zones import ZoneChange
from DayBetes_food.services.health import rebuild_pen_injections, user_timeline


@dataclass(frozen=True)
class ImportSummary:
    readings: int  # new ones
    pen_records: int  # new ones
    doses: int  # injections resolved from the whole pen history
    skipped: int
    ambiguous: int


def import_libreview(connection, user_id: int, raw: bytes, zone_name: str) -> ImportSummary:
    """Add the export's readings and pen rows and rebuild the pen injections,
    all in one transaction. Each row is read in the zone the user was in
    (measurement §14.6); `zone_name`, the one of the request, for what nothing
    else knows. Raises ValidationError on a file that is not an export."""
    try:
        lock_user(connection, user_id)
        export = parse_libreview_csv(raw, user_timeline(connection, user_id, zone_name))
        new_readings = insert_cgm_readings(connection, user_id, export.readings)
        new_records = insert_pen_records(connection, user_id, export.pen_records)
        injections = rebuild_pen_injections(connection, user_id)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    doses = sum(1 for i in injections if i.status is not PenDoseStatus.POSSIBLE_CHECK)
    return ImportSummary(new_readings, new_records, doses, export.skipped, export.ambiguous)


# --- A day for the chart and the list -----------------------------------------


@dataclass(frozen=True)
class DayReading:
    at: datetime  # local
    value: int
    kind: CgmReadingKind


@dataclass(frozen=True)
class DayInjection:
    at: datetime  # local
    insulin_type: InsulinType
    units: float | None
    from_pen: bool  # units from the pen (matched or pen only)
    app_id: int | None
    pen_id: int | None
    doubtful: bool
    awaiting: bool  # possible check not answered: listed with "Real dose?", not drawn
    event_id: int | None = None  # the meal it was logged with
    meal: MealDose | None = None  # the meal it belongs to (services/meal_doses.py)
    in_cart: bool = False  # logged for a meal still in the cart (frontend §9.9)

    @property
    def is_logged_correction(self) -> bool:
        """A rapid dose the user logged with no meal (study §4.7). A deleted meal
        is archived and keeps its doses, so no meal means none was chosen."""
        return self.insulin_type is InsulinType.RAPID and self.app_id is not None and self.event_id is None


@dataclass(frozen=True)
class DayMeal:
    id: int
    start: datetime  # local
    end: datetime  # local
    estimated_end: bool
    title: str
    kcal: float | None
    carbs: float | None
    meal_type: MealType | None = None


@dataclass(frozen=True)
class DayMark:
    """A glucometer reading or a sensor change."""

    kind: str  # StudyLogKind value
    id: int
    at: datetime  # local
    value: int | None = None  # glucometer mg/dL
    warmup_end: datetime | None = None  # sensor: first reading after it, at most 2 h


@dataclass(frozen=True)
class DaySleep:
    kind: SleepKind
    start: datetime  # local; may be of the day before
    end: datetime


@dataclass(frozen=True)
class DayWorkout:
    id: int
    kind: WorkoutKind
    name: str | None
    start: datetime  # local
    end: datetime
    minutes: float
    distance_m: int | None
    change: int | None  # glucose at the end minus at the start
    gels: int  # taken as exercise fuel during it
    ended_about: datetime | None = None  # local: it may have been left running since
    stopped_minutes: int | None = None  # a stop to ask about


@dataclass(frozen=True)
class DayStretch:
    """Active without a workout (active_stretch_v1)."""

    start: datetime  # local
    end: datetime

    @property
    def minutes(self) -> int:
        return round((self.end - self.start).total_seconds() / 60)


@dataclass(frozen=True)
class GlucoseDay:
    day: date
    zone: str
    start: datetime  # local midnight
    readings: list[DayReading]
    last: DayReading | None
    arrow: str | None
    level: str | None
    stats: GlucoseStats | None
    injections: list[DayInjection]
    meals: list[DayMeal]
    marks: list[DayMark]
    has_any_reading: bool  # the user ever imported readings
    sleep: list[DaySleep] = field(default_factory=list)
    workouts: list[DayWorkout] = field(default_factory=list)
    stretches: list[DayStretch] = field(default_factory=list)
    zone_change: ZoneChange | None = None  # on this day, with its hour not confirmed


def day_bounds(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, datetime.min.time(), tzinfo=zone)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=zone)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def meal_title(event) -> str:
    if event.name:
        return event.name
    if event.meal_type is not None:
        return event.meal_type.value.replace("_", " ").capitalize()
    return "Meal"


def load_meals(connection, user_id: int, start: datetime, end: datetime, zone: ZoneInfo) -> list[DayMeal]:
    events = list_consumed_intake_events_between(connection, user_id, start, end)
    if not events:
        return []
    portions: dict[int, list] = {}
    for portion in list_portions_by_events(connection, user_id, [e.id for e in events]):
        portions.setdefault(portion.destination_id, []).append(portion)
    ended = list_ended_meals(connection, user_id, MEAL_SPEED_SAMPLE)
    ended_portions: dict[int, list] = {}
    for portion in list_portions_by_events(connection, user_id, [event_id for event_id, _ in ended]):
        ended_portions.setdefault(portion.destination_id, []).append(portion)
    speed = meal_speed(
        [((nutrient_totals(ended_portions.get(event_id, []))["calories"] or 0.0), minutes) for event_id, minutes in ended]
    )
    meals = []
    for event in events:
        totals = nutrient_totals(portions.get(event.id, []))
        kcal = totals["calories"]
        carbs = totals["carbs"] if not event.is_rough else event.rough_carbs
        begin = event.meal_time.astimezone(zone)
        if event.ended_at is not None and event.ended_at > event.meal_time:
            finish, estimated = event.ended_at.astimezone(zone), False
        else:
            finish, estimated = begin + timedelta(minutes=estimated_meal_minutes(kcal, speed)), True
        meals.append(DayMeal(event.id, begin, finish, estimated, meal_title(event), kcal, carbs, event.meal_type))
    return meals


def load_injections(connection, user_id: int, start: datetime, end: datetime, zone: ZoneInfo) -> list[DayInjection]:
    # A margin around the day: the "app wins" check looks 30 min to each side.
    margin = timedelta(hours=1)
    app = list_insulin_injections_between(connection, user_id, start - margin, end + margin)
    app_rapid_times = [i.shot_time for i in app if i.insulin_type is InsulinType.RAPID]
    pen = list_pen_injections(connection, user_id, start, end)
    pen_by_app = {p.insulin_injection_id: p for p in pen if p.insulin_injection_id is not None}
    result: list[DayInjection] = []
    for injection in app:
        if not start <= injection.shot_time < end:
            continue
        matched = pen_by_app.get(injection.id)
        result.append(
            DayInjection(
                at=(matched.injected_at if matched else injection.shot_time).astimezone(zone),
                insulin_type=injection.insulin_type,
                units=float(matched.units) if matched else injection.units,
                from_pen=matched is not None,
                app_id=injection.id,
                pen_id=matched.id if matched else None,
                doubtful=bool(matched and matched.status is PenDoseStatus.DOUBTFUL),
                awaiting=False,
                event_id=injection.intake_event_id,
            )
        )
    for injection in pen:
        if injection.insulin_injection_id is not None and injection.insulin_injection_id in {i.id for i in app}:
            continue
        waiting = awaiting_answer(injection, app_rapid_times)
        if not waiting and not counts_as_dose(injection, app_rapid_times):
            continue
        result.append(
            DayInjection(
                at=injection.injected_at.astimezone(zone),
                insulin_type=InsulinType.RAPID,
                units=float(injection.units),
                from_pen=True,
                app_id=None,
                pen_id=injection.id,
                doubtful=injection.status is PenDoseStatus.DOUBTFUL,
                awaiting=waiting,
            )
        )
    result.sort(key=lambda i: i.at)
    return result


def day_zone(connection, user_id: int, day: date, zone: ZoneInfo) -> ZoneInfo:
    """The zone a day is shown in: the one the user was in (measurement §14.6),
    or `zone`, the one of the request, for today and for what nothing knows."""
    if day >= datetime.now(zone).date():
        return zone
    return ZoneInfo(user_timeline(connection, user_id, zone.key).zone_of_day(day))


@dataclass(frozen=True)
class ReadingsWindow:
    """The stored readings of a stretch of time, read once for a whole page."""

    start: datetime
    end: datetime
    rows: list  # as `list_cgm_readings`


def load_readings_window(connection, user_id: int, day: date, zone: ZoneInfo) -> ReadingsWindow:
    """What the services of a day look at: that day and the ones next to it, with
    half a day more because the day may be shown in another zone."""
    margin = timedelta(days=1, hours=12)
    start, end = day_bounds(day, zone)
    start, end = start - margin, end + margin
    return ReadingsWindow(start, end, list_cgm_readings(connection, user_id, start, end))


def readings_between(connection, user_id: int, start: datetime, end: datetime, window: ReadingsWindow | None = None):
    """As `list_cgm_readings`, from `window` when it holds that whole stretch."""
    if window is None or start < window.start or end > window.end:
        return list_cgm_readings(connection, user_id, start, end)
    first, last = (bisect_left(window.rows, at, key=lambda row: row[0].measured_at) for at in (start, end))
    return window.rows[first:last]


def historic_points(readings) -> list[tuple[datetime, int]]:
    """The line of the sensor, from `list_cgm_readings`."""
    return [(r.measured_at, r.glucose_mg_dl) for r, _ in readings if r.kind is CgmReadingKind.HISTORIC]


def _workouts(
    connection, user_id: int, start: datetime, end: datetime, zone: ZoneInfo, meals: list[DayMeal], window: ReadingsWindow | None
) -> list[DayWorkout]:
    rows = list_workouts_between(connection, user_id, start, end)
    if not rows:
        return []
    # One may start before midnight or end after it.
    margin = timedelta(minutes=30)
    points = historic_points(
        readings_between(
            connection, user_id, min(w.started_at for w in rows) - margin, max(w.ended_at for w in rows) + margin, window
        )
    )

    def asks(workout) -> dict:
        stop = next(iter(workout.open_stops), None)
        if stop is None:
            return {}
        return {"ended_about": stop.started_at.astimezone(zone)} if stop.is_end else {"stopped_minutes": stop.minutes}

    return [
        DayWorkout(
            id=w.id,
            kind=w.kind,
            name=w.name,
            start=w.started_at.astimezone(zone),
            end=w.ended_at.astimezone(zone),
            minutes=w.active_minutes,
            distance_m=w.distance_m,
            change=glucose_change(points, w.started_at, w.ended_at),
            gels=sum(1 for m in meals if m.meal_type is MealType.EXERCISE and w.started_at <= m.start <= w.ended_at),
            **asks(w),
        )
        for w in rows
    ]


def _day_zone_change(connection, user_id: int, start: datetime, end: datetime) -> ZoneChange | None:
    return next(
        (
            c
            for c in list_zone_changes(connection, user_id)
            if c.earliest_at is not None and not c.is_confirmed and start <= c.changed_at < end
        ),
        None,
    )


def load_glucose_day(
    connection, user_id: int, day: date, zone: ZoneInfo, window: ReadingsWindow | None = None
) -> GlucoseDay:
    """The day in its zone; `zone` is the one of the request (`day_zone`)."""
    zone = day_zone(connection, user_id, day, zone)
    start, end = day_bounds(day, zone)
    rows = readings_between(connection, user_id, start, end, window)
    meals = load_meals(connection, user_id, start, end, zone)
    workouts = _workouts(connection, user_id, start, end, zone, meals, window)
    stretches = active_stretches(
        list_body_intervals(connection, user_id, start, end), [(w.start, w.end) for w in workouts]
    )
    readings = [DayReading(r.measured_at.astimezone(zone), r.glucose_mg_dl, r.kind) for r, _ in rows]
    historic = [r for r, _ in rows if r.kind is CgmReadingKind.HISTORIC]
    last_raw = max((r for r, _ in rows), key=lambda r: r.measured_at, default=None)
    has_any = bool(rows) or has_cgm_readings(connection, user_id)

    logs = list_study_logs(connection, user_id, start, end, kinds=(StudyLogKind.GLUCOMETER, StudyLogKind.SENSOR))
    marks = []
    for log in sorted(logs, key=lambda l: l.at):
        at = log.at.astimezone(zone)
        if log.kind == StudyLogKind.GLUCOMETER.value:
            marks.append(DayMark(log.kind, log.id, at, value=int(log.values.glucose_mg_dl)))
        else:
            first_after = next((r.at for r in readings if r.kind is CgmReadingKind.HISTORIC and r.at > at), None)
            limit = at + SENSOR_WARMUP_MAX
            marks.append(DayMark(log.kind, log.id, at, warmup_end=min(first_after, limit) if first_after else limit))

    last = DayReading(last_raw.measured_at.astimezone(zone), last_raw.glucose_mg_dl, last_raw.kind) if last_raw else None
    return GlucoseDay(
        day=day,
        zone=zone.key,
        start=datetime.combine(day, datetime.min.time(), tzinfo=zone),
        readings=readings,
        last=last,
        arrow=trend_arrow([r for r, _ in rows]),
        level=glucose_level(last.value) if last else None,
        stats=glucose_stats([r.glucose_mg_dl for r in historic]),
        injections=load_injections(connection, user_id, start, end, zone),
        meals=meals,
        marks=marks,
        has_any_reading=has_any,
        sleep=[
            DaySleep(s.kind, s.started_at.astimezone(zone), s.ended_at.astimezone(zone))
            for s in list_sleep_between(connection, user_id, start, end)
        ],
        workouts=workouts,
        stretches=[DayStretch(s.started_at.astimezone(zone), s.ended_at.astimezone(zone)) for s in stretches],
        zone_change=_day_zone_change(connection, user_id, start, end),
    )
