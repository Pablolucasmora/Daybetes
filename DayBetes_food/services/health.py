"""Import of the watch data and the zone of each day (code_conventions.md
§11.2.18, measurement_conventions.md §14.5 and §14.6). The route owns the
connection; the rules are in domain/health.py and domain/zones.py."""

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from DayBetes_food.database.queries import list_insulin_injections_between
from DayBetes_food.database.queries.glucose import (
    Move,
    list_pen_injections,
    list_pen_records,
    list_reading_zones,
    list_stored_moments,
    move_stored_rows,
    replace_pen_injections,
)
from DayBetes_food.database.queries.health import (
    confirm_zone_change,
    correct_imported_weight,
    create_health_import,
    get_health_coverage,
    list_imported_spans,
    list_known_weights,
    list_own_weight_days,
    list_zone_changes,
    lock_user,
    move_imported_workout,
    refresh_body_zones,
    replace_body_data,
    replace_zone_changes,
    save_known_weight,
    upsert_imported_workout,
)
from DayBetes_food.database.queries.meal_guess import move_meal_guess_answers
from DayBetes_food.database.queries.study_log import create_study_log
from DayBetes_food.domain.constants import InsulinType, SleepKind, StudyLogKind
from DayBetes_food.domain.glucose import AppRapid, PenInjection, carry_answers, resolve_pen
from DayBetes_food.domain.health import ImportedWeight, ImportedWorkout, parse_health_file
from DayBetes_food.domain.study_log import WeightValues
from DayBetes_food.domain.zones import ZoneChange, ZoneTimeline, keep_confirmed
from DayBetes_food.errors import NotFoundError, ValidationError
from DayBetes_food.time_utils import utc_now


@dataclass(frozen=True)
class HealthImportSummary:
    workouts: int  # new ones
    nights: int  # in the file after the last import
    weights: int  # new ones
    skipped: int
    moved: int  # glucose and pen rows placed in their zone


# --- Zones (measurement §14.6) ------------------------------------------------------


def user_timeline(connection, user_id: int, fallback: str) -> ZoneTimeline:
    """The zone of every moment of the user: the changes of the watch, then the
    zones of what is already stored, then `fallback`, the one of the request."""
    changes = list_zone_changes(connection, user_id)
    coverage = get_health_coverage(connection, user_id)
    until = coverage.covered_until if coverage else None
    stored, last = list_reading_zones(connection, user_id, until)
    for at, zone in stored:
        # The first one starts where the watch ends, so no hour is left out.
        since = until if until is not None and at == stored[0][0] else at
        changes.append(ZoneChange(since, zone))
    return ZoneTimeline(fallback, changes, last if last is not None and stored else until)


def _rapid_of_app(connection, user_id: int):
    injections = list_insulin_injections_between(
        connection, user_id, datetime(1970, 1, 1, tzinfo=timezone.utc), datetime(2200, 1, 1, tzinfo=timezone.utc)
    )
    return [
        AppRapid(i.id, i.shot_time, Decimal(str(i.units)) if i.units is not None else None)
        for i in injections
        if i.insulin_type is InsulinType.RAPID
    ]


def rebuild_pen_injections(connection, user_id: int, old: list[PenInjection] | None = None) -> list[PenInjection]:
    """Resolve the whole pen history again, with the answers already given.
    Caller-owned transaction."""
    if old is None:
        old = list_pen_injections(connection, user_id)
    injections = carry_answers(resolve_pen(list_pen_records(connection, user_id), _rapid_of_app(connection, user_id)), old)
    replace_pen_injections(connection, user_id, injections)
    return injections


def place_stored_glucose(connection, user_id: int) -> int:
    """Put every stored reading and pen record in the zone the user was in. The
    local time of the file is what it is; only its instant changes. Returns how
    many rows moved. Caller-owned transaction."""
    changes = list_zone_changes(connection, user_id)
    coverage = get_health_coverage(connection, user_id)
    if not changes or coverage is None:
        return 0
    timelines: dict[str, ZoneTimeline] = {}

    def placed(at: datetime, zone: str) -> tuple[datetime, str] | None:
        # After what the watch covers, a row keeps the zone it was read in.
        timeline = timelines.setdefault(zone, ZoneTimeline(zone, changes, coverage.covered_until))
        return timeline.instant(at.astimezone(ZoneInfo(zone)).replace(tzinfo=None))

    total = 0
    for table in ("cgm_reading", "pen_record"):
        moves = []
        for row in list_stored_moments(connection, user_id, table):
            target = placed(row.at, row.zone)
            if target is None:
                moves.append(Move(row.id, None, None))
            elif target != (row.at, row.zone):
                moves.append(Move(row.id, *target))
        move_stored_rows(connection, user_id, table, moves)
        total += len(moves)
    if total:
        # The answers to "Real dose?" travel with their dose.
        old = []
        answered_moves = []
        for injection in list_pen_injections(connection, user_id):
            target = placed(injection.injected_at, injection.zone)
            if target is not None:
                old.append(replace(injection, injected_at=target[0], zone=target[1]))
                answered_moves.append((injection.injected_at, *target))
        # So do the ones about probable meals (code §11.2.19).
        move_meal_guess_answers(connection, user_id, answered_moves)
        rebuild_pen_injections(connection, user_id, old)
    return total


# --- The import ---------------------------------------------------------------------


def _same_workout(start: datetime, end: datetime, other: ImportedWorkout) -> bool:
    """Two copies of one workout: they overlap over half of the shorter."""
    shared = min(end, other.ended_at) - max(start, other.started_at)
    return shared > min(end - start, other.ended_at - other.started_at) / 2


def import_weights(connection, user_id: int, weights: list[ImportedWeight], timeline: ZoneTimeline) -> int:
    """Log the weights of Apple Health; returns how many are new. A day with a
    weight written in the app keeps only that one, and what the user corrected or
    deleted here stays so: each weight is brought in once. One corrected in Apple
    Health is corrected here. Caller-owned transaction."""
    known = list_known_weights(connection, user_id)
    own_days = list_own_weight_days(connection, user_id)
    added = 0
    for weight in weights:
        before = known.get(weight.measured_at)
        if before is not None:
            if before.weight_kg != weight.weight_kg:
                if before.logged_kg == before.weight_kg:
                    correct_imported_weight(connection, user_id, before.weight_id, weight.weight_kg)
                save_known_weight(connection, user_id, weight, before.weight_id)
            continue
        zone = timeline.zone_at(weight.measured_at)
        weight_id = None
        if weight.measured_at.astimezone(ZoneInfo(zone)).date() not in own_days:
            values = WeightValues(measured_at=weight.measured_at, weight_kg=weight.weight_kg, note=None)
            weight_id = create_study_log(connection, user_id, StudyLogKind.WEIGHT, values, zone, commit=False)
            added += 1
        save_known_weight(connection, user_id, weight, weight_id)
    return added


def import_health(connection, user_id: int, raw: bytes) -> HealthImportSummary:
    """Store the file of the script, all or nothing. Importing it again changes
    nothing; what the user wrote is never touched."""
    file = parse_health_file(raw, now=utc_now())
    try:
        lock_user(connection, user_id)
        before = get_health_coverage(connection, user_id)
        if before is not None and file.exported_at < before.covered_until:
            raise ValidationError(
                "That export is older than the last one you imported. Export it again from the phone.", fields={"file": "older"}
            )
        stored = list_zone_changes(connection, user_id)
        replace_zone_changes(connection, user_id, file.covered_from, keep_confirmed(file.zones, stored))
        create_health_import(connection, user_id, file)
        timeline = ZoneTimeline(file.zones[-1].timezone, list_zone_changes(connection, user_id))

        starts = {w.started_at for w in file.workouts}
        spans = list_imported_spans(connection, user_id, file.covered_from)
        taken = {start for _, start, _ in spans}
        for workout_id, start, end in spans:
            if start in starts:
                continue
            copy = next((w for w in file.workouts if w.started_at not in taken and _same_workout(start, end, w)), None)
            if copy is not None:
                move_imported_workout(connection, user_id, workout_id, copy.started_at, copy.ended_at)
                taken.add(copy.started_at)
        new_workouts = 0
        for workout in file.workouts:
            new_workouts += upsert_imported_workout(connection, user_id, workout, timeline.zone_at(workout.started_at))

        first_day = file.covered_from.astimezone(ZoneInfo(timeline.zone_at(file.covered_from))).date()
        replace_body_data(connection, user_id, file, first_day, timeline.zone_at)
        new_weights = import_weights(connection, user_id, file.weights, timeline)
        moved = place_stored_glucose(connection, user_id)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    nights = sum(1 for s in file.sleep if s.kind is SleepKind.NIGHT and (before is None or s.ended_at > before.covered_until))
    return HealthImportSummary(new_workouts, nights, new_weights, file.skipped, moved)


def correct_zone_change(connection, user_id: int, change_id: int, local: datetime) -> None:
    """The hour the user gives to a change, read in the zone they arrived to."""
    try:
        lock_user(connection, user_id)
        change = next((c for c in list_zone_changes(connection, user_id) if c.id == change_id), None)
        if change is None or change.earliest_at is None:
            raise NotFoundError("That change of time zone no longer exists.")
        moment = local.replace(tzinfo=ZoneInfo(change.timezone)).astimezone(timezone.utc)
        if not change.earliest_at <= moment <= change.latest_at:
            zone = ZoneInfo(change.timezone)
            first, last = (f"{d.astimezone(zone):%-d %b %H:%M}" for d in (change.earliest_at, change.latest_at))
            raise ValidationError(f"The watch says it was between {first} and {last}.", fields={"time": "out_of_range"})
        confirm_zone_change(connection, user_id, change_id, moment)
        refresh_body_zones(connection, user_id, change.earliest_at, change.latest_at)
        place_stored_glucose(connection, user_id)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
