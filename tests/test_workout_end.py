"""A workout left running, or with a stop inside (measurement_conventions.md
§14.5): what the script proposes, what the user answers and what changes.
Invented data only."""

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fasthtml.common import to_xml

from DayBetes_food.components.fitness import workout_page, workout_row
from DayBetes_food.domain.constants import StopAnswer, WorkoutKind, WorkoutOrigin
from DayBetes_food.domain.health import Workout, WorkoutStop, corrected_minutes, parse_health_file, parse_workout_end
from DayBetes_food.errors import NotFoundError, ValidationError
from DayBetes_food.services import fitness
from DayBetes_food.services.glucose import DayWorkout
from tests.test_health import NOW as EXPORT_NOW, _clean, _record, _workout, clean_health

UTC = timezone.utc
MADRID = ZoneInfo("Europe/Madrid")
FIRST = 1_000_000  # a minute of the clock


# --- What the script proposes -----------------------------------------------------


def _stops(kind, steps, *, bpm=None, mets=None, sleep_bpm=None):
    """`steps`, `bpm` and `mets`: one value a minute. The stops, in minutes."""
    source = clean_health.Source()
    for minute, count in enumerate(steps):
        source.step_minutes[FIRST + minute] = count
    for minute, value in enumerate(bpm or []):
        source.heart_minutes[FIRST + minute] = [value, 1]
    for minute, value in enumerate(mets or []):
        source.effort_minutes[FIRST + minute] = [value * 60, 60]
    workout = {"kind": kind, "start": FIRST * 60, "end": (FIRST + len(steps)) * 60}
    return [[a // 60 - FIRST, b // 60 - FIRST] for a, b in clean_health.find_stops(workout, source, sleep_bpm)]


def test_a_walk_left_running_is_found():
    ((start, end),) = _stops("walking", [110] * 25 + [0] * 15)
    assert end == 40 and 23 <= start <= 27


def test_a_stop_in_the_middle_of_a_walk_is_found():
    ((start, end),) = _stops("walking", [110] * 25 + [10] * 20 + [110] * 25)
    assert 23 <= start <= 27 and 43 <= end <= 47


def test_a_short_stop_or_a_slow_start_is_not_one():
    assert _stops("walking", [110] * 25 + [0] * 4 + [110] * 25) == []
    assert _stops("walking", [0] * 12 + [110] * 25) == []


def test_a_bike_inside_a_walk_is_not_a_stop():
    steps = [110] * 25 + [0] * 15 + [110] * 10
    assert _stops("walking", steps, mets=[3.5] * 25 + [7] * 15 + [3.5] * 10) == []


def test_walking_home_ends_the_gym():
    ((start, end),) = _stops("strength", [8] * 70 + [110] * 12 + [0] * 10)
    assert end == 92 and 67 <= start <= 72


def test_the_warm_up_on_the_treadmill_does_not_end_the_gym():
    assert _stops("strength", [110] * 12 + [8] * 60) == []


def test_the_pulse_coming_down_ends_any_sport():
    bpm = [140] * 60 + [70] * 25
    assert _stops("tennis", [30] * 85, bpm=bpm, sleep_bpm=50) == [[60, 85]]
    # A few calm minutes are the end of any workout, and without nights there is nothing to compare with.
    assert _stops("tennis", [30] * 66, bpm=bpm[:66], sleep_bpm=50) == []
    assert _stops("tennis", [30] * 85, bpm=bpm) == []


def test_the_stops_travel_in_the_file():
    walked = _workout("Walking", "2026-05-04 18:00:00 +0200", "2026-05-04 18:40:00 +0200", 40)
    steps = _record("StepCount", "2026-05-04 18:00:00 +0200", "2026-05-04 18:25:00 +0200", 2750)
    beat = _record("HeartRate", "2026-05-04 18:05:00 +0200", "2026-05-04 18:05:00 +0200", 95)
    data = _clean(beat, steps, walked)
    (walk,) = parse_health_file(json.dumps(data).encode(), now=EXPORT_NOW).workouts
    ((_, end),) = walk.stops
    assert end == walk.ended_at
    data["workouts"][0]["stops"] = [[walk.started_at.timestamp() - 60, end.timestamp()]]
    assert parse_health_file(json.dumps(data).encode(), now=EXPORT_NOW).workouts == []


# --- What the user corrects ---------------------------------------------------------

START = datetime(2026, 5, 4, 16, 0, tzinfo=UTC)  # 18:00 in Madrid
NOW = datetime(2026, 5, 6, tzinfo=UTC)


def _at(minute):
    return START + timedelta(minutes=minute)


def _stop(first, last, answer=None, *, is_end=False, id=7):
    return WorkoutStop(id, _at(first), _at(last), answer, is_end)


def _stored(*stops, origin=WorkoutOrigin.IMPORTED, end=None):
    return Workout(
        3, origin, WorkoutKind.WALKING, None, START, _at(end or 120), 120.0, None, None, None, None, "Europe/Madrid",
        recorded_end_at=_at(120), is_end_corrected=end is not None, stops=list(stops),
    )


def test_the_time_left_out_does_not_count():
    assert corrected_minutes(120, START, _at(90), []) == 90
    assert corrected_minutes(120, START, _at(120), [(_at(40), _at(84))]) == 76
    # The pause the watch had already taken off is not taken off twice.
    assert corrected_minutes(70, START, _at(90), []) == 70


def test_a_pause_after_the_new_end_does_not_count():
    inside, after = _stop(20, 100, StopAnswer.ACCEPTED), _stop(95, 110, StopAnswer.ACCEPTED)
    assert _stored(inside, after, end=90).pauses == [(_at(20), _at(90))]


def test_only_what_is_not_answered_is_asked():
    open_stop = _stop(90, 120, is_end=True)
    assert _stored(open_stop).open_stops == [open_stop]
    assert _stored(_stop(90, 120, StopAnswer.REJECTED, is_end=True)).open_stops == []
    assert _stored(open_stop, end=100).open_stops == []


def test_the_end_written_by_hand():
    assert parse_workout_end("19:30", _stored(), MADRID, now=NOW) == _at(90)
    assert parse_workout_end("20:00", _stored(), MADRID, now=NOW) is None  # the recorded one
    own = _stored(origin=WorkoutOrigin.MANUAL)
    assert parse_workout_end("21:00", own, MADRID, now=NOW) == _at(180)
    assert parse_workout_end("00:10", own, MADRID, now=NOW) == _at(370)  # past midnight


@pytest.mark.parametrize("raw", ["", "nope", "20:01", "17:59", "18:00"])
def test_a_wrong_end_is_refused(raw):
    with pytest.raises(ValidationError):
        parse_workout_end(raw, _stored(), MADRID, now=NOW)


def test_an_own_workout_does_not_end_in_the_future():
    with pytest.raises(ValidationError):
        parse_workout_end("21:00", _stored(origin=WorkoutOrigin.MANUAL), MADRID, now=_at(150))


class _Connection:
    def commit(self):
        pass

    rollback = commit


def _answer(monkeypatch, stop, answer):
    done = []
    monkeypatch.setattr(fitness, "set_workout_end", lambda c, u, w, end: done.append(("end", end)))
    monkeypatch.setattr(fitness, "set_stop_answer", lambda c, u, s, value: done.append(("answer", value)))
    fitness.answer_stop(_Connection(), 1, _stored(stop), stop.id, answer)
    return done


def test_trimming_and_undoing_it(monkeypatch):
    yes = StopAnswer.ACCEPTED
    assert _answer(monkeypatch, _stop(90, 120, is_end=True), yes) == [("end", _at(90)), ("answer", yes)]
    assert _answer(monkeypatch, _stop(90, 120, yes, is_end=True), None) == [("end", None), ("answer", None)]


def test_a_pause_or_a_no_does_not_move_the_end(monkeypatch):
    assert _answer(monkeypatch, _stop(40, 84), StopAnswer.ACCEPTED) == [("answer", StopAnswer.ACCEPTED)]
    no = StopAnswer.REJECTED
    assert _answer(monkeypatch, _stop(90, 120, is_end=True), no) == [("answer", no)]


def test_the_stop_of_another_workout_is_not_found():
    with pytest.raises(NotFoundError):
        fitness.answer_stop(_Connection(), 1, _stored(), 99, StopAnswer.ACCEPTED)


# --- What is shown ------------------------------------------------------------------


def _page(workout):
    detail = SimpleNamespace(
        workout=workout, start=workout.started_at.astimezone(MADRID), end=workout.ended_at.astimezone(MADRID),
        glucose=[], heart=[], change=None, start_value=None, end_value=None, average_bpm=None, rapid=[], during=[], after=[],
        last_meal=None, similar=[],
    )
    return to_xml(workout_page(detail, "/history"))


def test_the_page_asks_and_shows_what_was_changed():
    asks = _page(_stored(_stop(90, 120, is_end=True)))
    assert "Looks like you finished at 19:30" in asks and ">Trim<" in asks and "Undo" not in asks
    assert "Looks like you stopped for 44 min" in _page(_stored(_stop(40, 84)))
    trimmed = _page(_stored(_stop(90, 120, StopAnswer.ACCEPTED, is_end=True), end=90))
    assert "Ends at 19:30 · recorded, 20:00" in trimmed and "Undo" in trimmed and "Looks like" not in trimmed
    assert "Pause: 18:40 – 19:24" in _page(_stored(_stop(40, 84, StopAnswer.ACCEPTED)))


def test_the_row_hints_there_is_something_to_check():
    row = DayWorkout(3, WorkoutKind.WALKING, None, _at(0).astimezone(MADRID), _at(120).astimezone(MADRID), 120.0, None, None, 0)
    assert "finished at 19:30?" in to_xml(workout_row(replace(row, ended_about=_at(90).astimezone(MADRID))))
    assert "stopped for 44 min?" in to_xml(workout_row(replace(row, stopped_minutes=44)))
