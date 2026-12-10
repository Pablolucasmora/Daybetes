"""Watch data: reading the file of scripts/health/clean_health.py and the rules
applied when it is shown (measurement_conventions.md §14.5, code_conventions.md
§11.2.18). Pure: no database, no components.

The file comes from the user's computer, but it is still an upload: everything
in it is checked again here. A bad row is skipped and counted; a file that is
not the script's is refused with a message.
"""

import io
import json
import zlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from DayBetes_food.domain.constants import SleepKind, StopAnswer, WorkoutKind, WorkoutOrigin, WorkoutSource, parse_enum
from DayBetes_food.domain.glucose import CGM_GAP_MINUTES
from DayBetes_food.domain.nutrition import NumericRange, parse_number
from DayBetes_food.domain.study_log import WEIGHT_KG_RANGE
from DayBetes_food.domain.zones import ZoneChange
from DayBetes_food.errors import ValidationError
from DayBetes_food.time_utils import parse_timezone

HEALTH_FILE_FORMAT = "daybetes-health"
HEALTH_FILE_VERSION = 3
# A year is about 250 KB packed and 3 MB unpacked.
HEALTH_IMPORT_MAX_BYTES = 10_000_000
HEALTH_IMPORT_MAX_UNPACKED_BYTES = 80_000_000
GZIP_MAGIC = b"\x1f\x8b"

INTERVAL_MINUTES = 15
BPM_RANGE = NumericRange(20, 250)
METS_RANGE = NumericRange(0, 30)
STEPS_RANGE = NumericRange(0, 10_000)  # in one interval
WORKOUT_MINUTES_RANGE = NumericRange(0, 1440, minimum_exclusive=True)
WORKOUT_DISTANCE_M_RANGE = NumericRange(1, 1_000_000)
EFFORT_RANGE = NumericRange(1, 10)
ASLEEP_MINUTES_RANGE = NumericRange(1, 1440)
HRV_MS_RANGE = NumericRange(1, 500)
VO2_MAX_RANGE = NumericRange(10, 100)
WORKOUT_NAME_MAX_LENGTH = 100  # = VARCHAR(100)
RULES_VERSION_MAX_LENGTH = 40  # = VARCHAR(40)
WORKOUT_MAX_SPAN = timedelta(hours=24)

# Active stretch (active_stretch_v1).
ACTIVE_METS = 2.5
ACTIVE_MIN_MINUTES = 30
# "Your usual" (usual_v1).
USUAL_DAYS = 30
USUAL_MIN_VALUES = 10
USUAL_PERCENTILES = (0.10, 0.90)
# What was also acting on the glucose of a workout.
ACTING_BEFORE = timedelta(hours=3)
SIMILAR_WORKOUTS = 8

_NOT_OURS = "That file is not a DayBetes health file. Run the script on the Apple Health export and upload the file it makes."


# --- The file -------------------------------------------------------------------


@dataclass(frozen=True)
class ImportedWorkout:
    kind: WorkoutKind
    started_at: datetime
    ended_at: datetime
    active_minutes: float
    name: str | None
    distance_m: int | None
    effort_user: int | None
    effort_watch: int | None
    source: WorkoutSource
    heart: list[tuple[int, int]]  # (minute from the start, bpm)
    stops: list[tuple[datetime, datetime]]  # where it was probably not going on


@dataclass(frozen=True)
class SleepSession:
    kind: SleepKind
    started_at: datetime
    ended_at: datetime
    asleep_minutes: int
    wake_date: date


@dataclass(frozen=True)
class BodyInterval:
    started_at: datetime
    bpm: int | None
    mets: float | None
    steps: int | None
    minutes_with_data: int


@dataclass(frozen=True)
class BodyDay:
    day: date
    resting_bpm: int | None  # Apple's, awake and still
    sleep_bpm: int | None
    night_sdnn_ms: int | None
    night_rmssd_ms: int | None
    vo2_max: float | None


@dataclass(frozen=True)
class ImportedWeight:
    measured_at: datetime
    weight_kg: float


@dataclass(frozen=True)
class HealthFile:
    exported_at: datetime
    covered_from: datetime
    rules_version: str
    zones: list[ZoneChange]
    workouts: list[ImportedWorkout]
    sleep: list[SleepSession]
    intervals: list[BodyInterval]
    days: list[BodyDay]
    weights: list[ImportedWeight]
    skipped: int


def is_health_file(raw: bytes) -> bool:
    """Whether an upload is the script's file and not the CSV of LibreView."""
    return raw[:2] == GZIP_MAGIC or raw.lstrip()[:1] == b"{"


def _refuse(message: str = _NOT_OURS, cause: Exception | None = None):
    raise ValidationError(message, fields={"file": "invalid"}) from cause


def _unpack(raw: bytes) -> bytes:
    """The JSON inside, also when Safari already unpacked it. It stops at the
    limit, so a small file cannot fill the memory."""
    if raw[:2] != GZIP_MAGIC:
        return raw
    unpacker = zlib.decompressobj(wbits=31)
    try:
        data = unpacker.decompress(raw, HEALTH_IMPORT_MAX_UNPACKED_BYTES)
    except zlib.error as exc:
        _refuse("That file is damaged. Run the script again.", exc)
    if unpacker.unconsumed_tail:
        _refuse("That file is too big for one export.")
    if not unpacker.eof:
        _refuse("That file is cut. Upload it again.")
    return data


def _moment(value) -> datetime:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("not a time")
    return datetime.fromtimestamp(int(value), timezone.utc)


def _number(value, limits: NumericRange, *, digits: int | None = None, required: bool = False):
    """A number within its limits, None when absent; ValueError otherwise."""
    if value is None:
        if required:
            raise ValueError("missing")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("not a number")
    number = round(value, digits) if digits else round(value)
    if not limits.minimum <= number <= limits.maximum or (limits.minimum_exclusive and number <= limits.minimum):
        raise ValueError("out of range")
    return number


def _workout(row: dict) -> ImportedWorkout:
    start, end = _moment(row["start"]), _moment(row["end"])
    if not timedelta(0) < end - start <= WORKOUT_MAX_SPAN:
        raise ValueError("bad span")
    name = " ".join(str(row.get("name") or "").replace("\x00", "").split())[:WORKOUT_NAME_MAX_LENGTH] or None
    last_minute = int((end - start).total_seconds() // 60) + 1
    heart = {}
    for minute, bpm in row.get("heart") or []:
        if isinstance(minute, int) and 0 <= minute <= last_minute and isinstance(bpm, int):
            if BPM_RANGE.minimum <= bpm <= BPM_RANGE.maximum:
                heart[minute] = bpm
    stops = [(_moment(a), _moment(b)) for a, b in row.get("stops") or []]
    if any(not start < a < b <= end for a, b in stops) or any(b > c for (_, b), (c, _) in zip(stops, stops[1:])):
        raise ValueError("bad stop")
    return ImportedWorkout(
        kind=WorkoutKind(row["kind"]),
        started_at=start,
        ended_at=end,
        active_minutes=_number(row["active_minutes"], WORKOUT_MINUTES_RANGE, digits=1, required=True),
        name=name,
        distance_m=_number(row.get("distance_m"), WORKOUT_DISTANCE_M_RANGE),
        effort_user=_number(row.get("effort_user"), EFFORT_RANGE),
        effort_watch=_number(row.get("effort_watch"), EFFORT_RANGE),
        source=WorkoutSource(row["source"]),
        heart=sorted(heart.items()),
        stops=stops,
    )


def _sleep(row: dict) -> SleepSession:
    start, end = _moment(row["start"]), _moment(row["end"])
    if end <= start:
        raise ValueError("bad span")
    return SleepSession(
        kind=SleepKind(row["kind"]),
        started_at=start,
        ended_at=end,
        asleep_minutes=_number(row["asleep_minutes"], ASLEEP_MINUTES_RANGE, required=True),
        wake_date=date.fromisoformat(row["day"]),
    )


def _interval(row: list) -> BodyInterval:
    start, bpm, mets, steps, minutes = row
    at = _moment(start)
    if at.timestamp() % (INTERVAL_MINUTES * 60):
        raise ValueError("not a quarter of an hour")
    return BodyInterval(
        started_at=at,
        bpm=_number(bpm, BPM_RANGE),
        mets=_number(mets, METS_RANGE, digits=2),
        steps=_number(steps, STEPS_RANGE),
        minutes_with_data=_number(minutes, NumericRange(0, INTERVAL_MINUTES), required=True),
    )


def _day(row: dict) -> BodyDay:
    return BodyDay(
        day=date.fromisoformat(row["day"]),
        resting_bpm=_number(row.get("resting_bpm"), BPM_RANGE),
        sleep_bpm=_number(row.get("sleep_bpm"), BPM_RANGE),
        night_sdnn_ms=_number(row.get("night_sdnn_ms"), HRV_MS_RANGE),
        night_rmssd_ms=_number(row.get("night_rmssd_ms"), HRV_MS_RANGE),
        vo2_max=_number(row.get("vo2_max"), VO2_MAX_RANGE, digits=1),
    )


def _weight(row: list) -> ImportedWeight:
    at, kilos = row
    return ImportedWeight(_moment(at), _number(kilos, WEIGHT_KG_RANGE, digits=2, required=True))


def _zones(rows) -> list[ZoneChange]:
    """Unlike the rest, one bad change refuses the file: a missing one would move
    the glucose of a whole trip."""
    changes = []
    for row in rows:
        zone = parse_timezone(str(row["zone"]))
        if zone is None:
            _refuse("That file names a time zone the app does not know.")
        at = _moment(row["at"])
        earliest = _moment(row["after"]) if row.get("after") is not None else None
        latest = _moment(row["before"]) if row.get("before") is not None else None
        if (earliest is None) != (latest is None) or (earliest is not None and not earliest <= at <= latest):
            _refuse()
        if changes and at <= changes[-1].changed_at:
            _refuse()
        changes.append(ZoneChange(at, zone.key, earliest, latest))
    return changes


def _unique(rows: list, key) -> list:
    """One row per key, the last one: the file should not repeat any, but a
    repeated one must not stop the import."""
    return list({key(row): row for row in rows}.values())


def parse_health_file(raw: bytes, *, now: datetime) -> HealthFile:
    """The content of the script's file. ValidationError when it is not one."""
    try:
        data = json.load(io.BytesIO(_unpack(raw)))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        _refuse(cause=exc)
    if not isinstance(data, dict) or data.get("format") != HEALTH_FILE_FORMAT:
        _refuse()
    if data.get("version") != HEALTH_FILE_VERSION:
        _refuse("That file was made by another version of the script. Update it and run it again.")
    skipped = 0

    def rows(name: str, read) -> list:
        nonlocal skipped
        result = []
        for row in data.get(name) or []:
            try:
                result.append(read(row))
            except (KeyError, TypeError, ValueError, OverflowError, OSError, AttributeError):
                skipped += 1
        return result

    try:
        exported_at, covered_from = _moment(data["exported_at"]), _moment(data["covered_from"])
        rules_version = str(data["rules_version"]).strip()
        zones = _zones(data["zones"])
        lists = all(isinstance(data.get(name) or [], list) for name in ("workouts", "sleep", "intervals", "days", "weights"))
    except (KeyError, TypeError, ValueError, OverflowError, OSError, AttributeError) as exc:
        _refuse(cause=exc)
    if not lists or not zones or not 0 < len(rules_version) <= RULES_VERSION_MAX_LENGTH or covered_from >= exported_at:
        _refuse()
    if exported_at > now + timedelta(days=1):
        _refuse("That export is dated in the future. Check the date of the phone.")

    def inside(moment: datetime) -> bool:
        return covered_from <= moment <= exported_at + timedelta(hours=1)

    return HealthFile(
        exported_at=exported_at,
        covered_from=covered_from,
        rules_version=rules_version,
        zones=zones,
        workouts=[w for w in _unique(rows("workouts", _workout), lambda w: w.started_at) if inside(w.started_at)],
        sleep=[s for s in _unique(rows("sleep", _sleep), lambda s: s.started_at) if inside(s.ended_at)],
        intervals=[i for i in _unique(rows("intervals", _interval), lambda i: i.started_at) if inside(i.started_at)],
        days=_unique(rows("days", _day), lambda d: d.day),
        # The weights go back further than the watch: only the future is out.
        weights=[w for w in _unique(rows("weights", _weight), lambda w: w.measured_at) if w.measured_at <= exported_at],
        skipped=skipped,
    )


# --- What the app stores and reads ------------------------------------------------


@dataclass(frozen=True)
class WorkoutStop:
    """A stretch of a workout in which it was probably not going on. It is only
    proposed: nothing changes until the user answers."""

    id: int
    started_at: datetime
    ended_at: datetime
    answer: StopAnswer | None
    is_end: bool  # it reaches the recorded end: the workout was left running

    @property
    def minutes(self) -> int:
        return round((self.ended_at - self.started_at).total_seconds() / 60)


@dataclass(frozen=True)
class Workout:
    """`ended_at` and `active_minutes` already carry what the user corrected."""

    id: int
    origin: WorkoutOrigin
    kind: WorkoutKind
    name: str | None
    started_at: datetime
    ended_at: datetime
    active_minutes: float
    distance_m: int | None
    effort_user: int | None
    effort_watch: int | None
    note: str | None
    timezone_at_event: str
    recorded_end_at: datetime  # as it came, or as it was first written
    is_end_corrected: bool
    stops: list[WorkoutStop]

    @property
    def pauses(self) -> list[tuple[datetime, datetime]]:
        """The stops in the middle the user accepted, inside what is left."""
        return [
            (s.started_at, min(s.ended_at, self.ended_at))
            for s in self.stops
            if s.answer is StopAnswer.ACCEPTED and not s.is_end and s.started_at < self.ended_at
        ]

    @property
    def open_stops(self) -> list[WorkoutStop]:
        """The ones still to ask about."""
        return [
            s for s in self.stops if s.answer is None and s.started_at < self.ended_at and not (s.is_end and self.is_end_corrected)
        ]


def corrected_minutes(active: float, start: datetime, end: datetime, pauses: list[tuple[datetime, datetime]]) -> float:
    """The active minutes once trimmed. The watch already leaves its own pauses
    out, so they are not taken off twice: what is left never goes over it."""
    left = (end - start - sum((b - a for a, b in pauses), timedelta(0))).total_seconds() / 60
    return round(min(active, max(left, 1.0)), 1)


def parse_workout_end(raw, workout: Workout, zone, *, now: datetime) -> datetime | None:
    """The moment of the hour the user gives as the real end, or None when it is
    the recorded one. `zone` is the tzinfo of the workout."""
    try:
        hour = datetime.strptime(str(raw or "").strip(), "%H:%M").time()
    except ValueError as exc:
        raise ValidationError("Choose a valid time.", fields={"time": "invalid"}) from exc
    recorded = workout.recorded_end_at.astimezone(zone)
    start = workout.started_at.astimezone(zone)
    if (recorded.hour, recorded.minute) == (hour.hour, hour.minute):
        return None
    end = datetime.combine(start.date(), hour, tzinfo=zone)
    if end <= start:  # past midnight
        end = datetime.combine(start.date() + timedelta(days=1), hour, tzinfo=zone)
    end = end.astimezone(timezone.utc)
    if workout.origin is WorkoutOrigin.IMPORTED and end > workout.recorded_end_at:
        raise ValidationError(f"Choose a time between {start:%H:%M} and {recorded:%H:%M}.", fields={"time": "out_of_range"})
    if end > now:
        raise ValidationError("That time has not come yet.", fields={"time": "future"})
    return end


@dataclass(frozen=True)
class WorkoutValues:
    """A workout the user writes: one without the watch, or the name of an
    active stretch. `started_at` is local and naive until the route converts it."""

    origin: WorkoutOrigin
    kind: WorkoutKind
    name: str | None
    started_at: datetime
    minutes: int
    effort_user: int | None


def parse_workout_form(origin, kind, name, hour, day, minutes, effort, *, now_local: datetime) -> WorkoutValues:
    parsed_origin = parse_enum(WorkoutOrigin, origin, field="origin")
    if parsed_origin not in (WorkoutOrigin.MANUAL, WorkoutOrigin.NAMED):
        raise ValidationError("That workout cannot be added.", fields={"origin": "invalid"})
    parsed_kind = parse_enum(WorkoutKind, kind, field="kind")
    if parsed_kind is None:
        raise ValidationError("Choose what it was.", fields={"kind": "required"})
    text = " ".join(str(name or "").split()) or None
    if text is not None and len(text) > WORKOUT_NAME_MAX_LENGTH:
        raise ValidationError(f"The name must be {WORKOUT_NAME_MAX_LENGTH} characters or fewer.", fields={"name": "too_long"})
    try:
        start = datetime.combine(
            date.fromisoformat(str(day or "").strip()), datetime.strptime(str(hour or "").strip(), "%H:%M").time()
        )
    except ValueError as exc:
        raise ValidationError("Choose a valid date and time.", fields={"started_at": "invalid"}) from exc
    try:
        length = parse_number(minutes, "minutes", WORKOUT_MINUTES_RANGE, integer=True)
        score = parse_number(effort, "effort", EFFORT_RANGE, integer=True)
    except ValidationError as error:
        message = "The effort goes from 1 to 10." if "effort" in error.fields else "Write how many minutes it lasted."
        raise ValidationError(message, fields=error.fields) from error
    if length is None:
        raise ValidationError("Write how many minutes it lasted.", fields={"minutes": "required"})
    if start + timedelta(minutes=int(length)) > now_local.replace(tzinfo=None) + timedelta(minutes=5):
        raise ValidationError("That workout has not finished yet.", fields={"started_at": "future"})
    return WorkoutValues(parsed_origin, parsed_kind, text, start, int(length), int(score) if score is not None else None)


# --- Rules applied when showing (nothing here is stored) ----------------------------


@dataclass(frozen=True)
class ActiveStretch:
    started_at: datetime
    ended_at: datetime

    @property
    def minutes(self) -> int:
        return round((self.ended_at - self.started_at).total_seconds() / 60)


def active_stretches(intervals: list[BodyInterval], workouts: list[tuple[datetime, datetime]]) -> list[ActiveStretch]:
    """Half an hour or more in a row at 2.5 METs or more, with no workout in it."""
    step = timedelta(minutes=INTERVAL_MINUTES)
    stretches: list[ActiveStretch] = []
    start = end = None
    for interval in sorted(intervals, key=lambda i: i.started_at):
        at = interval.started_at
        active = (
            interval.mets is not None
            and interval.mets >= ACTIVE_METS
            and not any(a < at + step and b > at for a, b in workouts)
        )
        if active and end == at:
            end = at + step
            continue
        if start is not None:
            stretches.append(ActiveStretch(start, end))
        start, end = (at, at + step) if active else (None, None)
    if start is not None:
        stretches.append(ActiveStretch(start, end))
    return [s for s in stretches if s.minutes >= ACTIVE_MIN_MINUTES]


@dataclass(frozen=True)
class Usual:
    low: float
    high: float

    def place(self, value: float) -> str:
        """`below`, `in` or `above` the user's usual."""
        return "below" if value < self.low else "above" if value > self.high else "in"


def _percentile(ordered: list[float], share: float) -> float:
    position = share * (len(ordered) - 1)
    below = int(position)
    above = min(below + 1, len(ordered) - 1)
    return ordered[below] + (ordered[above] - ordered[below]) * (position - below)


def usual(values: list[float]) -> Usual | None:
    """The user's usual range from the days before, or None with too few."""
    if len(values) < USUAL_MIN_VALUES:
        return None
    ordered = sorted(float(v) for v in values)
    return Usual(*(_percentile(ordered, share) for share in USUAL_PERCENTILES))


def value_at(points: list[tuple[datetime, int]], moment: datetime) -> int | None:
    """The sensor's line at a moment, or None inside a gap. `points` in order."""
    gap = timedelta(minutes=CGM_GAP_MINUTES)
    before = after = None
    for at, value in points:
        if at <= moment:
            before = (at, value)
        if at >= moment:
            after = (at, value)
            break
    if before is None or after is None or after[0] - before[0] > gap:
        return None
    if after[0] == before[0]:
        return before[1]
    share = (moment - before[0]) / (after[0] - before[0])
    return round(before[1] + (after[1] - before[1]) * share)


def glucose_change(points: list[tuple[datetime, int]], start: datetime, end: datetime) -> int | None:
    """Glucose at the end of a workout minus at its start; None if either is missing."""
    first, last = value_at(points, start), value_at(points, end)
    return None if first is None or last is None else last - first


def was_mixed(
    kind: WorkoutKind,
    start: datetime,
    end: datetime,
    rapid: list[datetime],
    meals: list[datetime],
) -> bool:
    """Whether something else was acting, so that time is drawn apart: for
    strength, rapid insulin or food from 3 h before to the end; for the rest,
    carbs during it. `meals` are the times of what was eaten with carbs."""
    if kind is WorkoutKind.STRENGTH:
        return any(start - ACTING_BEFORE <= at <= end for at in [*rapid, *meals])
    return any(start <= at <= end for at in meals)
