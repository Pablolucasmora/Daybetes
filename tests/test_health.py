"""Watch data: the cleaning script, its file, time zones and the rules shown in
Fitness (measurement_conventions.md §14.5, §14.6). All the data is invented."""

import gzip
import importlib.util
import io
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fasthtml.common import to_xml

from DayBetes_food.components.fitness import KIND_LABELS, WorkoutModal, icon_svg, kind_icon, workout_row
from DayBetes_food.components.history.weight_trend import WeightModal
from DayBetes_food.database.queries.health import KnownWeight
from DayBetes_food.domain.constants import SleepKind, WorkoutKind, WorkoutOrigin
from DayBetes_food.domain.health import (
    HEALTH_IMPORT_MAX_UNPACKED_BYTES,
    BodyInterval,
    ImportedWeight,
    active_stretches,
    glucose_change,
    is_health_file,
    parse_health_file,
    parse_workout_form,
    usual,
    value_at,
    was_mixed,
)
from DayBetes_food.domain.zones import ZoneChange, ZoneTimeline, keep_confirmed
from DayBetes_food.errors import ValidationError
from DayBetes_food.services import health as health_service
from DayBetes_food.services.glucose import DayWorkout

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "health" / "clean_health.py"
_spec = importlib.util.spec_from_file_location("clean_health", _SCRIPT)
clean_health = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(clean_health)

UTC = timezone.utc
T0 = datetime(2026, 5, 4, 8, 0, tzinfo=UTC)
NOW = datetime(2026, 5, 11, 12, 0, tzinfo=UTC)
WATCH = "Test Watch"


# --- The script ----------------------------------------------------------------


def _record(kind, start, end, value, source=WATCH, zone=None):
    meta = f'<MetadataEntry key="HKTimeZone" value="{zone}"/>' if zone else ""
    prefix = "HKCategoryTypeIdentifier" if kind == "SleepAnalysis" else "HKQuantityTypeIdentifier"
    return f'<Record type="{prefix}{kind}" sourceName="{source}" startDate="{start}" endDate="{end}" value="{value}">{meta}</Record>'


def _workout(kind, start, end, minutes, source=WATCH, inside=""):
    return (
        f'<Workout workoutActivityType="HKWorkoutActivityType{kind}" duration="{minutes}" durationUnit="min" '
        f'sourceName="{source}" startDate="{start}" endDate="{end}">{inside}</Workout>'
    )


def _clean(*elements, exported="2026-05-10 12:00:00 +0200"):
    xml = f'<HealthData locale="es"><ExportDate value="{exported}"/>{"".join(elements)}</HealthData>'
    export = clean_health.read_export(io.BytesIO(xml.encode()))
    return clean_health.build(export, clean_health.choose_watch(export, None))[0]


def _beat(at, bpm=60, source=WATCH):
    return _record("HeartRate", at, at, bpm, source)


ASLEEP = "HKCategoryValueSleepAnalysisAsleepCore"
EXAMPLE = (
    _beat("2026-05-04 10:05:00 +0200", 140),
    _beat("2026-05-04 10:05:30 +0200", 150),
    _record("SleepAnalysis", "2026-05-04 00:30:00 +0200", "2026-05-04 04:00:00 +0200", ASLEEP, zone="Europe/Madrid"),
    _record("SleepAnalysis", "2026-05-04 04:30:00 +0200", "2026-05-04 08:00:00 +0200", ASLEEP, zone="Europe/Madrid"),
    _record("StepCount", "2026-05-04 10:00:00 +0200", "2026-05-04 10:10:00 +0200", 900),
    _record("StepCount", "2026-05-04 10:00:00 +0200", "2026-05-04 10:10:00 +0200", 880, "Phone"),
    _workout(
        "Running", "2026-05-04 10:00:00 +0200", "2026-05-04 10:50:00 +0200", 50,
        inside='<WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" sum="9.5" unit="km"/>',
    ),
    _record("WorkoutEffortScore", "2026-05-04 10:00:00 +0200", "2026-05-04 10:50:00 +0200", 7),
)


def test_the_script_keeps_the_run_its_effort_and_its_minutes():
    (run,) = _clean(*EXAMPLE)["workouts"]
    assert (run["kind"], run["distance_m"], run["effort_user"], run["source"]) == ("running", 9500, 7, "watch")
    assert run["heart"] == [[5, 145]]


def test_the_script_joins_the_pieces_of_a_night_and_counts_only_sleep():
    (night,) = _clean(*EXAMPLE)["sleep"]
    assert (night["kind"], night["asleep_minutes"], night["day"]) == ("night", 420, "2026-05-04")


def test_watch_and_phone_steps_are_not_added_up():
    assert sum(row[3] or 0 for row in _clean(*EXAMPLE)["intervals"]) == 900


def test_a_workout_saved_twice_is_kept_once_and_short_ones_go():
    data = _clean(
        _beat("2026-05-04 10:05:00 +0200"),
        _workout("TraditionalStrengthTraining", "2026-05-04 10:00:00 +0200", "2026-05-04 11:00:00 +0200", 60),
        _workout("TraditionalStrengthTraining", "2026-05-04 10:03:00 +0200", "2026-05-04 11:02:00 +0200", 59, "Bevel"),
        _workout("Walking", "2026-05-04 18:00:00 +0200", "2026-05-04 18:06:00 +0200", 6),
    )
    assert [w["source"] for w in data["workouts"]] == ["watch"]


def test_a_trip_is_found_with_both_ends_of_the_doubt():
    data = _clean(
        _beat("2026-05-04 10:05:00 +0200"),
        _record("SleepAnalysis", "2026-05-04 00:00:00 +0200", "2026-05-04 08:00:00 +0200", ASLEEP, zone="Europe/Madrid"),
        _record("SleepAnalysis", "2026-05-05 00:00:00 +0100", "2026-05-05 08:00:00 +0100", ASLEEP, zone="Europe/London"),
    )
    change = data["zones"][1]
    assert change["zone"] == "Europe/London"
    assert change["after"] < change["at"] < change["before"]


def test_the_file_does_not_carry_the_name_of_the_watch():
    assert WATCH not in json.dumps(_clean(*EXAMPLE))


def test_the_script_refuses_what_is_not_an_export():
    with pytest.raises(clean_health.CleanError):
        clean_health.read_export(io.BytesIO(b"<Other><a/></Other>"))
    with pytest.raises(clean_health.CleanError):
        clean_health.read_export(io.BytesIO(b"<HealthData><Rec"))


def _hrv(at, value, beats):
    inner = "".join(f'<InstantaneousBeatsPerMinute bpm="{bpm}" time="{clock}"/>' for clock, bpm in beats)
    return (
        f'<Record type="HKQuantityTypeIdentifierHeartRateVariabilitySDNN" sourceName="{WATCH}" startDate="{at}" endDate="{at}" '
        f'value="{value}"><HeartRateVariabilityMetadataList>{inner}</HeartRateVariabilityMetadataList></Record>'
    )


def _beats(minute, count=40):
    """Beats whose gaps go 1.00 s, 1.05 s, 1.00 s...: an RMSSD of 50 ms."""
    moment, beats = 0.0, []
    for index in range(count):
        beats.append((f"4:{minute:02d}:{moment:05.2f}".replace(".", ","), 60 if index % 2 else 57))
        moment += 1.05 if index % 2 else 1.0
    return beats


def test_variability_is_measured_from_one_beat_to_the_next():
    assert clean_health.beat_variability(_beats(10)) == pytest.approx(50, abs=1)
    # A lost beat is left out, not read as a jump of one second.
    beats = _beats(10)
    del beats[20]
    assert clean_health.beat_variability(beats) == pytest.approx(50, abs=1)
    assert clean_health.beat_variability(beats[:10]) is None


def test_the_night_counts_only_the_minutes_asleep():
    awake = [_beat(f"2026-05-04 00:{m:02d}:00 +0200", 90) for m in range(0, 30)]
    asleep = [_beat(f"2026-05-04 02:{m:02d}:00 +0200", 46) for m in range(0, 40)]
    data = _clean(
        *awake,
        *asleep,
        _record("SleepAnalysis", "2026-05-04 01:00:00 +0200", "2026-05-04 08:00:00 +0200", ASLEEP, zone="Europe/Madrid"),
        _hrv("2026-05-04 00:10:00 +0200", 20, _beats(10)),
        *[_hrv(f"2026-05-04 04:{m}:00 +0200", 80, _beats(m)) for m in (10, 20, 30)],
        _record("RestingHeartRate", "2026-05-04 00:00:00 +0200", "2026-05-04 23:00:00 +0200", 57),
    )
    (day,) = data["days"]
    assert (day["sleep_bpm"], day["resting_bpm"], day["night_sdnn_ms"], day["night_rmssd_ms"]) == (46, 57, 80, 50)


def test_tennis_and_football_keep_their_name():
    data = _clean(
        _beat("2026-05-04 10:05:00 +0200"),
        _workout("Tennis", "2026-05-04 10:00:00 +0200", "2026-05-04 11:00:00 +0200", 60),
        _workout("Soccer", "2026-05-04 18:00:00 +0200", "2026-05-04 19:00:00 +0200", 60),
    )
    assert [w["kind"] for w in data["workouts"]] == ["tennis", "football"]


def test_every_kind_has_its_label_and_its_icon():
    assert set(clean_health.WORKOUT_KINDS.values()) <= {kind.value for kind in WorkoutKind}
    assert set(KIND_LABELS) == set(WorkoutKind)
    assert all(icon_svg(kind_icon(kind)) for kind in WorkoutKind)
    assert [kind for kind in WorkoutKind if kind_icon(kind) == "active"] == [WorkoutKind.OTHER]


def test_weights_come_from_any_app_and_from_before_the_watch():
    weight = '<Record type="HKQuantityTypeIdentifierBodyMass" sourceName="App" startDate="{0}" endDate="{0}" value="{1}" unit="{2}"/>'
    data = _clean(
        _beat("2026-05-04 10:05:00 +0200"),
        weight.format("2025-10-10 09:00:00 +0200", 62.5, "kg"),
        weight.format("2026-05-04 09:00:00 +0200", 150, "lb"),
        weight.format("2026-05-05 09:00:00 +0200", 5, "kg"),
    )
    assert [kilos for _, kilos in data["weights"]] == [62.5, 68.04]
    health = parse_health_file(gzip.compress(json.dumps(data).encode()), now=NOW)
    assert [w.weight_kg for w in health.weights] == [62.5, 68.04]


# --- Importing weights ------------------------------------------------------------


def _import(monkeypatch, weights, known=None, own_days=()):
    calls = []
    monkeypatch.setattr(health_service, "list_known_weights", lambda *a: known or {})
    monkeypatch.setattr(health_service, "list_own_weight_days", lambda *a: set(own_days))
    monkeypatch.setattr(health_service, "create_study_log", lambda c, u, k, values, zone, commit: calls.append(("log", values.weight_kg)) or 9)
    monkeypatch.setattr(health_service, "correct_imported_weight", lambda c, u, i, kg: calls.append(("correct", i, kg)))
    monkeypatch.setattr(health_service, "save_known_weight", lambda c, u, w, i: calls.append(("known", i)))
    added = health_service.import_weights(None, 1, weights, ZoneTimeline("Europe/Madrid"))
    return added, calls


def test_a_new_weight_is_logged(monkeypatch):
    assert _import(monkeypatch, [ImportedWeight(T0, 70)]) == (1, [("log", 70), ("known", 9)])


def test_the_weight_written_in_the_app_wins_its_day(monkeypatch):
    assert _import(monkeypatch, [ImportedWeight(T0, 70)], own_days=[T0.date()]) == (0, [("known", None)])


def test_a_deleted_or_corrected_weight_is_left_alone(monkeypatch):
    for weight_id, logged in ((None, None), (5, 71.0)):
        known = {T0: KnownWeight(70.0, weight_id, logged)}
        assert _import(monkeypatch, [ImportedWeight(T0, 70.0)], known) == (0, [])
        assert _import(monkeypatch, [ImportedWeight(T0, 69.0)], known) == (0, [("known", weight_id)])


def test_a_weight_corrected_in_apple_health_is_corrected_here(monkeypatch):
    known = {T0: KnownWeight(70.0, 5, 70.0)}
    assert _import(monkeypatch, [ImportedWeight(T0, 69.0)], known) == (0, [("correct", 5, 69.0), ("known", 5)])


def test_the_whole_history_of_weights_has_its_range():
    points = [(date(2025, 2, 3), 60.0), (date(2026, 5, 4), 64.0)]
    html = to_xml(WeightModal(points, date(2026, 5, 4), date(2026, 5, 4)))
    assert "+4.0 kg since 3 Feb 2025" in html and 'data-range="all"' in html


# --- The file in the app ----------------------------------------------------------


def _file(**changes) -> bytes:
    return gzip.compress(json.dumps({**_clean(*EXAMPLE), **changes}).encode())


def test_the_app_reads_what_the_script_writes():
    health = parse_health_file(_file(), now=NOW)
    assert health.skipped == 0
    assert health.workouts[0].kind is WorkoutKind.RUNNING
    assert health.sleep[0].kind is SleepKind.NIGHT and health.sleep[0].wake_date == date(2026, 5, 4)
    assert health.zones[0].timezone == "Europe/Madrid"


def test_the_file_also_works_unpacked_by_the_browser():
    raw = gzip.decompress(_file())
    assert is_health_file(raw) and len(parse_health_file(raw, now=NOW).workouts) == 1


def test_a_libreview_csv_is_not_taken_for_a_health_file():
    assert not is_health_file(b"Glucose Data,Generated on")


def test_a_bad_row_is_skipped_and_counted():
    good = _clean(*EXAMPLE)["workouts"][0]
    bad = [{**good, "kind": "flying"}, {**good, "end": good["start"] - 5}, "nothing", {}]
    health = parse_health_file(_file(workouts=[good, *bad]), now=NOW)
    assert len(health.workouts) == 1 and health.skipped == 4


@pytest.mark.parametrize(
    "raw",
    [
        b"{}",
        b"{broken",
        b"\x1f\x8bnot gzip",
        _file()[:-20],
        _file(version=99),
        _file(zones=[]),
        _file(zones=[{"at": 1, "zone": "Mars/Base"}]),
        _file(exported_at=int((NOW + timedelta(days=9)).timestamp())),
    ],
)
def test_a_file_that_is_not_right_is_refused(raw):
    with pytest.raises(ValidationError):
        parse_health_file(raw, now=NOW)


def test_a_small_file_cannot_unpack_without_limit():
    bomb = gzip.compress(b" " * (HEALTH_IMPORT_MAX_UNPACKED_BYTES + 1000))
    with pytest.raises(ValidationError):
        parse_health_file(bomb, now=NOW)


# --- Time zones ---------------------------------------------------------------------

TRIP = ZoneChange(datetime(2026, 5, 5, 14, 0, tzinfo=UTC), "Europe/London", T0, datetime(2026, 5, 6, tzinfo=UTC))
TIMELINE = ZoneTimeline("Europe/Madrid", [ZoneChange(datetime(2026, 1, 1, tzinfo=UTC), "Europe/Madrid"), TRIP], NOW)


def test_a_local_time_is_read_in_the_zone_of_the_trip():
    assert TIMELINE.instant(datetime(2026, 5, 5, 12, 0)) == (datetime(2026, 5, 5, 10, 0, tzinfo=UTC), "Europe/Madrid")
    assert TIMELINE.instant(datetime(2026, 5, 6, 12, 0)) == (datetime(2026, 5, 6, 11, 0, tzinfo=UTC), "Europe/London")


def test_the_hour_a_trip_repeats_is_not_guessed():
    # 15:30 happened in Madrid and, one hour later, again in London.
    assert TIMELINE.instant(datetime(2026, 5, 5, 15, 30)) is None


def test_the_hours_of_a_clock_change_are_not_guessed():
    madrid = ZoneTimeline("Europe/Madrid")
    assert madrid.instant(datetime(2026, 10, 25, 2, 30)) is None
    assert madrid.instant(datetime(2026, 3, 29, 2, 30)) is None


def test_after_the_last_import_the_zone_of_the_request_is_used():
    assert TIMELINE.zone_at(NOW + timedelta(days=1)) == "Europe/Madrid"


def test_the_hour_the_user_gave_survives_the_next_import():
    given = ZoneChange(TRIP.changed_at + timedelta(hours=2), TRIP.timezone, TRIP.earliest_at, TRIP.latest_at, True)
    (kept,) = keep_confirmed([TRIP], [given])
    assert kept.is_confirmed and kept.changed_at == given.changed_at


# --- Rules of the tab -----------------------------------------------------------------


def _interval(quarter: int, mets: float | None) -> BodyInterval:
    return BodyInterval(T0 + timedelta(minutes=15 * quarter), None, mets, None, 15)


def test_half_an_hour_moving_is_an_active_stretch():
    found = active_stretches([_interval(0, 3), _interval(1, 2.5), _interval(2, 1.2), _interval(3, 4)], [])
    assert [(s.started_at, s.minutes) for s in found] == [(T0, 30)]


def test_a_workout_or_a_hole_in_the_data_is_not_a_stretch():
    assert not active_stretches([_interval(0, 5), _interval(1, 5)], [(T0, T0 + timedelta(minutes=30))])
    assert not active_stretches([_interval(0, 5), _interval(2, 5)], [])


def test_the_usual_needs_ten_days():
    assert usual([50] * 9) is None
    found = usual(list(range(1, 12)))
    assert (found.low, found.high) == (2, 10)
    assert [found.place(v) for v in (1, 2, 11)] == ["below", "in", "above"]


def test_the_change_of_glucose_needs_the_sensor_at_both_ends():
    points = [(T0 + timedelta(minutes=m), v) for m, v in ((0, 150), (15, 120), (30, 90))]
    assert value_at(points, T0 + timedelta(minutes=5)) == 140
    assert glucose_change(points, T0, T0 + timedelta(minutes=30)) == -60
    assert glucose_change(points, T0, T0 + timedelta(hours=3)) is None


def test_what_else_was_acting_depends_on_the_sport():
    end = T0 + timedelta(hours=1)
    dose, gel = T0 - timedelta(hours=2), T0 + timedelta(minutes=40)
    assert was_mixed(WorkoutKind.STRENGTH, T0, end, [dose], [])
    assert not was_mixed(WorkoutKind.STRENGTH, T0, end, [T0 - timedelta(hours=4)], [])
    assert was_mixed(WorkoutKind.RUNNING, T0, end, [], [gel])


# --- Writing a workout -------------------------------------------------------------------


def _form(**changes):
    values = {
        "origin": "manual", "kind": "swimming", "name": "  Pool ", "hour": "10:00", "day": "2026-05-04", "minutes": "45", "effort": "",
        **changes,
    }
    return parse_workout_form(**values, now_local=datetime(2026, 5, 4, 12, 0))


def test_a_workout_without_the_watch():
    values = _form(effort="6")
    assert (values.kind, values.name, values.minutes, values.effort_user) == (WorkoutKind.SWIMMING, "Pool", 45, 6)


@pytest.mark.parametrize(
    "changes",
    [{"origin": "imported"}, {"kind": ""}, {"day": "soon"}, {"minutes": ""}, {"minutes": "0"}, {"minutes": "9999"}, {"effort": "11"}, {"hour": "11:50"}],
)
def test_a_wrong_workout_is_refused(changes):
    with pytest.raises(ValidationError):
        _form(**changes)


def test_no_field_of_the_form_is_called_like_a_header():
    """FastHTML looks in the headers before the form: `origin` gave the address
    of the page instead of the field."""
    html = to_xml(WorkoutModal("new", origin=WorkoutOrigin.MANUAL, start=T0, minutes=None))
    assert 'name="entry"' in html
    assert not any(f'name="{header}"' in html for header in ("origin", "host", "referer", "accept", "cookie"))


def test_the_name_of_a_workout_is_escaped():
    row = DayWorkout(1, WorkoutKind.RUNNING, "<script>x</script>", T0, T0 + timedelta(hours=1), 60, None, -20, 1)
    html = to_xml(workout_row(row))
    assert "<script>" not in html and "−20" in html and "1 gel" in html
