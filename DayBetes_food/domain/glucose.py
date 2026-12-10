"""Pure logic of the sensor and pen data (measurement_conventions.md §14.2–§14.4,
study_conventions.md §4.2, frontend_conventions.md §9.24): reading a LibreView
export, resolving the pen records into injections, crossing them with the app,
the meal windows, the trend arrow and the figures of a day. No database here:
services/glucose.py reads, writes and calls."""

import csv
import io
import statistics
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from DayBetes_food.domain.constants import CgmReadingKind, PenDoseStatus
from DayBetes_food.domain.study_log import GLUCOSE_MG_DL_RANGE
from DayBetes_food.domain.zones import ZoneTimeline
from DayBetes_food.errors import ValidationError

# Upload limit of one export (code §11.2.17): a year of data is about 8 MB.
GLUCOSE_IMPORT_MAX_BYTES = 25 * 1024 * 1024

# Range of the chart and the figures (study §4.7 and §5.4, Battelino 2019 and 2023).
GLUCOSE_VERY_LOW = 54
GLUCOSE_LOW = 70
GLUCOSE_HIGH = 180
GLUCOSE_VERY_HIGH = 250
# Fewer historic readings than this in a day: no figures (§9.24, 6 h of 15 min).
GLUCOSE_STATS_MIN_READINGS = 24
# Two historic readings further apart than this break the line (measurement §14.3).
CGM_GAP_MINUTES = 20
# Longest warm-up drawn after a sensor change (§9.24).
SENSOR_WARMUP_MAX = timedelta(hours=2)

# Pen rules (study §4.2).
PEN_GROUP_GAP_MIN = 10
PEN_REINJECTION_GAP_MIN = 2
PEN_FIRST_PURGE_UNITS = Decimal("1")
PEN_MATCH_TOLERANCE = timedelta(minutes=30)
PEN_CHECK_MAX_UNITS = Decimal("0.5")

# Meal window without an end (measurement §14.4, meal_window_v1).
MEAL_SPEED_SAMPLE = 30
MEAL_SPEED_MIN_SAMPLE = 5
MEAL_SPEED_DEFAULT_KCAL_MIN = 25.0
MEAL_WINDOW_MINUTES_MIN = 5
MEAL_WINDOW_MINUTES_MAX = 60

# Trend arrow (§9.24): mg/dL per minute against the reading 10-20 min before.
TREND_LOOKBACK = (timedelta(minutes=10), timedelta(minutes=20))

_TIMESTAMP_FORMAT = "%d-%m-%Y %H:%M"
_COL_TIME = "Device Timestamp"
_COL_TYPE = "Record Type"
_COL_HISTORIC = "Historic Glucose mg/dL"
_COL_SCAN = "Scan Glucose mg/dL"
_COL_PEN = "Rapid-Acting Insulin (units)"
_TYPE_HISTORIC, _TYPE_SCAN, _TYPE_PEN = "0", "1", "4"

_NOT_LIBREVIEW = "That file is not a LibreView export."
_MMOL = "That export is in mmol/L. Export it from LibreView in mg/dL."


@dataclass(frozen=True)
class CgmReading:
    measured_at: datetime  # aware
    kind: CgmReadingKind
    glucose_mg_dl: int
    zone: str | None = None  # IANA, the one the user was in (measurement §14.6)


@dataclass(frozen=True)
class PenRecord:
    recorded_at: datetime  # aware, to the minute
    seq: int
    units: Decimal
    zone: str | None = None


@dataclass(frozen=True)
class LibreViewExport:
    readings: list[CgmReading]
    pen_records: list[PenRecord]
    skipped: int  # rows with a bad value or out of range
    ambiguous: int  # rows in an hour repeated or skipped by a clock change or a trip


@dataclass(frozen=True)
class PenInjection:
    """One injection resolved from the pen (code §11.2.17)."""

    injected_at: datetime
    units: Decimal
    purge_units: Decimal
    status: PenDoseStatus
    insulin_injection_id: int | None = None
    confirmed: bool | None = None
    id: int | None = None
    zone: str | None = None


@dataclass(frozen=True)
class AppRapid:
    """What the pen resolution needs of an app rapid injection."""

    id: int
    shot_time: datetime
    units: Decimal | None


# --- Reading an export ------------------------------------------------------


def _glucose(text: str) -> int | None:
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        return None
    if value != value.to_integral_value() or not (GLUCOSE_MG_DL_RANGE.minimum <= value <= GLUCOSE_MG_DL_RANGE.maximum):
        return None
    return int(value)


def parse_libreview_csv(raw: bytes, timeline: ZoneTimeline) -> LibreViewExport:
    """Readings and pen records of a LibreView export. Raises ValidationError
    when the file is not one, or is in mmol/L. The file gives local times: the
    timeline says in which zone each one was (measurement §14.6). Pen rows keep
    the file order within a minute (stable sort, measurement §14.2)."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError(_NOT_LIBREVIEW, fields={"file": "invalid"}) from exc
    lines = text.splitlines()
    # Line 1 is metadata (who exported, when); the header is line 2.
    if len(lines) < 2:
        raise ValidationError(_NOT_LIBREVIEW, fields={"file": "invalid"})
    reader = csv.DictReader(io.StringIO("\n".join(lines[1:])))
    columns = set(reader.fieldnames or [])
    if any("mmol/L" in column and "Glucose" in column for column in columns) and _COL_HISTORIC not in columns:
        raise ValidationError(_MMOL, fields={"file": "invalid"})
    if not {_COL_TIME, _COL_TYPE, _COL_HISTORIC, _COL_SCAN} <= columns:
        raise ValidationError(_NOT_LIBREVIEW, fields={"file": "invalid"})

    readings: list[CgmReading] = []
    pen_rows: list[tuple[datetime, Decimal, str]] = []
    skipped = ambiguous = 0
    for row in reader:
        record_type = (row.get(_COL_TYPE) or "").strip()
        if record_type not in (_TYPE_HISTORIC, _TYPE_SCAN, _TYPE_PEN):
            continue
        try:
            located = timeline.instant(datetime.strptime((row.get(_COL_TIME) or "").strip(), _TIMESTAMP_FORMAT))
        except ValueError:
            skipped += 1
            continue
        if located is None:
            ambiguous += 1
            continue
        instant, zone = located
        if record_type == _TYPE_PEN:
            try:
                units = Decimal((row.get(_COL_PEN) or "").strip())
            except InvalidOperation:
                skipped += 1
                continue
            if units <= 0:
                skipped += 1
                continue
            pen_rows.append((instant, units, zone))
            continue
        column, kind = (
            (_COL_HISTORIC, CgmReadingKind.HISTORIC) if record_type == _TYPE_HISTORIC else (_COL_SCAN, CgmReadingKind.SCAN)
        )
        value = _glucose(row.get(column) or "")
        if value is None:
            skipped += 1
            continue
        readings.append(CgmReading(instant, kind, value, zone))

    pen_rows.sort(key=lambda item: item[0])  # stable: file order within a minute
    pen_records: list[PenRecord] = []
    for instant, units, zone in pen_rows:
        seq = pen_records[-1].seq + 1 if pen_records and pen_records[-1].recorded_at == instant else 0
        pen_records.append(PenRecord(instant, seq, units, zone))
    if not readings and not pen_records:
        raise ValidationError(_NOT_LIBREVIEW, fields={"file": "invalid"})
    return LibreViewExport(readings, pen_records, skipped, ambiguous)


# --- Pen resolution (study §4.2) --------------------------------------------


def group_pen_records(records: list[PenRecord]) -> list[list[PenRecord]]:
    """Records at most PEN_GROUP_GAP_MIN apart, in (time, seq) order."""
    groups: list[list[PenRecord]] = []
    gap = timedelta(minutes=PEN_GROUP_GAP_MIN)
    for record in sorted(records, key=lambda r: (r.recorded_at, r.seq)):
        if groups and record.recorded_at - groups[-1][-1].recorded_at <= gap:
            groups[-1].append(record)
        else:
            groups.append([record])
    return groups


def _split_injections(group: list[PenRecord]) -> list[list[PenRecord]]:
    """A 1 U record 2 min or more after the previous one starts a new injection."""
    parts = [[group[0]]]
    for previous, record in zip(group, group[1:]):
        gap = record.recorded_at - previous.recorded_at
        if record.units == PEN_FIRST_PURGE_UNITS and gap >= timedelta(minutes=PEN_REINJECTION_GAP_MIN):
            parts.append([record])
        else:
            parts[-1].append(record)
    return parts


def resolve_pen_group(group: list[PenRecord]) -> list[PenInjection]:
    """The injections of one group, by the pen alone: the last record of each
    injection is the dose; a lone record before another injection is a purge."""
    if len(group) == 1:
        return [PenInjection(group[0].recorded_at, group[0].units, Decimal("0"), PenDoseStatus.SURE)]
    if len(group) == 2:
        return [PenInjection(group[1].recorded_at, group[1].units, group[0].units, PenDoseStatus.SURE)]
    parts = _split_injections(group)
    doubtful = (len(parts) > 1 and len(parts[-1]) == 1) or any(
        record.units == PEN_FIRST_PURGE_UNITS and previous.units > PEN_FIRST_PURGE_UNITS
        for part in parts
        for previous, record in zip(part, part[1:])
    )
    status = PenDoseStatus.DOUBTFUL if doubtful else PenDoseStatus.SURE
    injections: list[PenInjection] = []
    carried = Decimal("0")  # a lone purge goes with the next injection
    for index, part in enumerate(parts):
        if len(part) == 1 and index < len(parts) - 1:
            carried += part[0].units
            continue
        purge = carried + sum((record.units for record in part[:-1]), Decimal("0"))
        injections.append(PenInjection(part[-1].recorded_at, part[-1].units, purge, status))
        carried = Decimal("0")
    return injections


def _resolve_with_app(group: list[PenRecord], injections: list[PenInjection], app: AppRapid) -> list[PenInjection]:
    """The app dose picks among the readings of the group: the last record, or
    the sum of the last ones, was the injection. If none fits, it is doubtful."""
    if app.units is None:
        last = replace(injections[-1], insulin_injection_id=app.id)
        return injections[:-1] + [last]
    units = [record.units for record in group]
    for count in range(1, len(units) + 1):
        if sum(units[-count:], Decimal("0")) == app.units:
            if count == 1:
                last = replace(injections[-1], status=PenDoseStatus.SURE, insulin_injection_id=app.id)
                return injections[:-1] + [last]
            return [
                PenInjection(
                    group[-1].recorded_at,
                    app.units,
                    sum(units[:-count], Decimal("0")),
                    PenDoseStatus.SURE,
                    insulin_injection_id=app.id,
                )
            ]
    return [replace(injection, status=PenDoseStatus.DOUBTFUL) for injection in injections[:-1]] + [
        replace(injections[-1], status=PenDoseStatus.DOUBTFUL, insulin_injection_id=app.id)
    ]


def _match_ordered(groups: list[list[PenRecord]], app: list[AppRapid]) -> dict[int, AppRapid]:
    """One-to-one matching that never crosses (study §4.5): group index -> app
    injection, each the closest within PEN_MATCH_TOLERANCE of the group start."""
    matches: dict[int, AppRapid] = {}
    next_group = 0
    for injection in sorted(app, key=lambda a: a.shot_time):
        best = None
        index = next_group
        while index < len(groups) and groups[index][0].recorded_at <= injection.shot_time + PEN_MATCH_TOLERANCE:
            delta = abs(groups[index][0].recorded_at - injection.shot_time)
            if delta <= PEN_MATCH_TOLERANCE and (best is None or delta < best[1]):
                best = (index, delta)
            index += 1
        if best is not None:
            matches[best[0]] = injection
            next_group = best[0] + 1
    return matches


def _near_app(instant: datetime, app: list[AppRapid]) -> bool:
    return any(abs(a.shot_time - instant) <= PEN_MATCH_TOLERANCE for a in app)


def resolve_pen(records: list[PenRecord], app: list[AppRapid]) -> list[PenInjection]:
    """Every injection of the pen records, crossed with the app rapid injections
    (study §4.2 and §4.5). A lone record of PEN_CHECK_MAX_UNITS or less with no
    app injection near is a possible check, not a dose until confirmed."""
    groups = group_pen_records(records)
    matches = _match_ordered(groups, app)
    result: list[PenInjection] = []
    for index, group in enumerate(groups):
        injections = resolve_pen_group(group)
        if index in matches:
            injections = _resolve_with_app(group, injections, matches[index])
        elif len(group) == 1 and group[0].units <= PEN_CHECK_MAX_UNITS and not _near_app(group[0].recorded_at, app):
            injections = [replace(injections[0], status=PenDoseStatus.POSSIBLE_CHECK)]
        result.extend(injections)
    zones = {record.recorded_at: record.zone for record in records}
    return [replace(injection, zone=zones[injection.injected_at]) for injection in result]


def carry_answers(new: list[PenInjection], old: list[PenInjection]) -> list[PenInjection]:
    """Keep the user's "Real dose?" answers across a re-import: same instant
    and units (code §11.2.17)."""
    answers = {(o.injected_at, o.units): o.confirmed for o in old if o.confirmed is not None}
    return [
        replace(injection, confirmed=answers.get((injection.injected_at, injection.units)))
        if injection.status is PenDoseStatus.POSSIBLE_CHECK
        else injection
        for injection in new
    ]


def counts_as_dose(injection: PenInjection, app_times: list[datetime]) -> bool:
    """A possible check counts once confirmed or when the app has a rapid
    injection near it, even one logged after the import (§11.2.17)."""
    if injection.status is not PenDoseStatus.POSSIBLE_CHECK:
        return True
    if injection.confirmed is not None:
        return injection.confirmed
    return any(abs(t - injection.injected_at) <= PEN_MATCH_TOLERANCE for t in app_times)


def awaiting_answer(injection: PenInjection, app_times: list[datetime]) -> bool:
    return (
        injection.status is PenDoseStatus.POSSIBLE_CHECK
        and injection.confirmed is None
        and not any(abs(t - injection.injected_at) <= PEN_MATCH_TOLERANCE for t in app_times)
    )


# --- Meal windows (measurement §14.4) ----------------------------------------


def meal_speed(samples: list[tuple[float, float]]) -> float:
    """kcal per minute of the user: the median of (kcal, minutes) samples of
    their last meals with an end, or the default with too few."""
    speeds = [kcal / minutes for kcal, minutes in samples[:MEAL_SPEED_SAMPLE] if kcal > 0 and minutes > 0]
    if len(speeds) < MEAL_SPEED_MIN_SAMPLE:
        return MEAL_SPEED_DEFAULT_KCAL_MIN
    return statistics.median(speeds)


def estimated_meal_minutes(kcal: float | None, speed: float) -> float:
    if not kcal or kcal <= 0:
        return float(MEAL_WINDOW_MINUTES_MIN)
    return min(max(kcal / speed, MEAL_WINDOW_MINUTES_MIN), MEAL_WINDOW_MINUTES_MAX)


# --- Trend and figures (frontend §9.24) ---------------------------------------


def trend_arrow(readings: list[CgmReading]) -> str | None:
    """Arrow of the last reading against the one 10-20 min before it."""
    if not readings:
        return None
    ordered = sorted(readings, key=lambda r: r.measured_at)
    last = ordered[-1]
    low, high = TREND_LOOKBACK
    candidates = [r for r in ordered if low <= last.measured_at - r.measured_at <= high]
    if not candidates:
        return None
    target = timedelta(minutes=15)
    before = min(candidates, key=lambda r: abs(last.measured_at - r.measured_at - target))
    minutes = (last.measured_at - before.measured_at).total_seconds() / 60
    slope = (last.glucose_mg_dl - before.glucose_mg_dl) / minutes
    if slope >= 2:
        return "↑"
    if slope >= 1:
        return "↗"
    if slope > -1:
        return "→"
    if slope > -2:
        return "↘"
    return "↓"


def glucose_level(value: int) -> str:
    """'very_low', 'low', 'in', 'high' or 'very_high' against the range (§9.24)."""
    if value < GLUCOSE_VERY_LOW:
        return "very_low"
    if value < GLUCOSE_LOW:
        return "low"
    if value > GLUCOSE_VERY_HIGH:
        return "very_high"
    if value > GLUCOSE_HIGH:
        return "high"
    return "in"


@dataclass(frozen=True)
class GlucoseStats:
    in_range: float  # share 0-1
    below: float
    above: float
    average: float
    cv: float  # coefficient of variation, share 0-1


def glucose_stats(values: list[int]) -> GlucoseStats | None:
    """Figures of a day's historic readings, or None with too few."""
    if len(values) < GLUCOSE_STATS_MIN_READINGS:
        return None
    count = len(values)
    average = statistics.fmean(values)
    return GlucoseStats(
        in_range=sum(GLUCOSE_LOW <= v <= GLUCOSE_HIGH for v in values) / count,
        below=sum(v < GLUCOSE_LOW for v in values) / count,
        above=sum(v > GLUCOSE_HIGH for v in values) / count,
        average=average,
        cv=statistics.pstdev(values) / average if average else 0.0,
    )
