"""Rule of the probable meals and its calibration (study_conventions.md §4.6).
Invented data: no real day is in the repository."""

from datetime import date, datetime, time, timedelta, timezone

from DayBetes_food.domain.meal_guess import (
    CALIBRATION_MIN_DAYS,
    DEFAULT_RULE,
    MealRule,
    RapidDose,
    TeachingDay,
    calibrate,
    count_day,
    glucose_at,
    glucose_rises,
    possible_times,
    probable_meals,
)

TODAY = date(2026, 6, 1)


def at(hour: int, minute: int = 0, day: date = TODAY) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=timezone.utc)


def hours(doses) -> list[str]:
    return [f"{dose.at:%H:%M}" for dose in probable_meals(doses, DEFAULT_RULE)]


def test_dose_after_a_long_gap_is_a_meal_even_if_small():
    assert hours([RapidDose(at(9), 1, 120), RapidDose(at(14), 1, 110)]) == ["09:00", "14:00"]


def test_correction_with_high_glucose_is_not_a_meal():
    assert hours([RapidDose(at(9), 4, 110), RapidDose(at(11, 30), 3, 230)]) == ["09:00"]


def test_high_glucose_after_a_gap_is_not_a_meal():
    assert hours([RapidDose(at(9), 4, 260)]) == []


def test_split_bolus_is_one_meal_and_adds_up():
    doses = [RapidDose(at(9), 4, 110), RapidDose(at(11, 30), 1.5, 120), RapidDose(at(11, 40), 1.5, 120)]
    assert hours(doses) == ["09:00", "11:30"]


def test_glucose_of_a_dose_is_the_last_recent_reading():
    points = [(at(9), 100), (at(9, 15), 120)]
    assert glucose_at(points, at(9, 20)) == 120
    assert glucose_at(points, at(9, 40)) is None
    assert glucose_at(points, at(8, 55)) is None


def test_each_meal_takes_one_guess_and_a_light_one_is_neutral():
    day = TeachingDay(TODAY, at(0), at(23), meals=(at(9), at(14)), minor=(at(18),))
    counts = count_day(day, [at(9, 10), at(9, 50), at(18, 20)])
    assert (counts.hits, counts.wrong, counts.missed) == (1, 1, 1)


def _days(n: int, snack_units: float):
    """Breakfast, lunch, a snack 2 h after lunch, and dinner. Every second day
    also a small correction with normal glucose 2 h after dinner."""
    doses, days = [], []
    for back in range(1, n + 1):
        day = TODAY - timedelta(days=back)
        meals = (at(8, day=day), at(13, day=day), at(15, day=day), at(20, day=day))
        doses += [RapidDose(meal, 4, 110) for meal in (meals[0], meals[1], meals[3])]
        doses.append(RapidDose(meals[2], snack_units, 110))
        if back % 2:
            doses.append(RapidDose(at(22, day=day), 1, 110))
        days.append(TeachingDay(day, at(0, day=day), at(0, day=day) + timedelta(days=1), meals))
    return doses, days


def test_learns_smaller_meals_than_the_general_limit():
    found = calibrate(*_days(30, 2.0), DEFAULT_RULE, TODAY)
    assert found is not None
    assert 1 < found.rule.min_units <= 2.0
    assert found.score_after > found.score_before
    # With the new rule there is nothing more to learn.
    assert calibrate(*_days(30, 2.0), found.rule, TODAY) is None


def test_changes_only_what_moves_the_least():
    found = calibrate(*_days(30, 2.0), DEFAULT_RULE, TODAY)
    assert found.rule == MealRule(DEFAULT_RULE.gap_minutes, 2.0, DEFAULT_RULE.max_glucose, DEFAULT_RULE.separation_minutes)


def test_nothing_changes_when_the_rule_already_guesses_well():
    assert calibrate(*_days(30, 4.0), DEFAULT_RULE, TODAY) is None


def test_nothing_changes_with_few_days():
    assert calibrate(*_days(CALIBRATION_MIN_DAYS - 1, 2.0), DEFAULT_RULE, TODAY) is None


def test_a_rule_the_user_went_back_from_is_not_learned_again():
    data = _days(30, 2.0)
    first = calibrate(*data, DEFAULT_RULE, TODAY)
    again = calibrate(*data, DEFAULT_RULE, TODAY, frozenset({first.rule}))
    assert again is None or again.rule != first.rule


def line(*values, start: datetime = at(8)) -> list[tuple[datetime, int]]:
    """A point every 15 min."""
    return [(start + timedelta(minutes=15 * i), value) for i, value in enumerate(values)]


def offered(doses, points=(), meals=(), answered=()) -> list[tuple[str, float | None]]:
    return [(f"{t.at:%H:%M}", t.units) for t in possible_times(doses, list(points), list(meals), set(answered))]


RISE = (100, 98, 95, 120, 145, 165, 170, 160)  # from its lowest point, 08:30


def test_a_rise_starts_at_its_last_lowest_point_and_counts_once():
    assert glucose_rises(line(*RISE)) == [at(8, 30)]
    assert glucose_rises(line(100, 160, 220, 280, 300)) == [at(8)]


def test_a_small_slow_or_broken_climb_is_not_a_rise():
    assert glucose_rises(line(100, 120, 140, 155, 150)) == []
    assert glucose_rises(line(*range(100, 200, 8))) == []
    assert glucose_rises([(at(8), 100), (at(8, 45), 180)]) == []


def test_a_dose_left_out_is_offered_and_a_split_one_only_once():
    doses = [RapidDose(at(14), 1, 110), RapidDose(at(14, 10), 0.5, 115)]
    assert offered(doses) == [("14:00", 1.5)]


def test_a_dose_answered_or_next_to_a_meal_is_not_offered():
    doses = [RapidDose(at(9), 1, 110), RapidDose(at(14), 1, 110)]
    assert offered(doses, meals=[at(9, 30)], answered=[at(14)]) == []


def test_a_rise_is_offered_only_when_nothing_explains_it():
    points = line(*RISE)
    assert offered([], points) == [("08:30", None)]
    assert offered([], points, meals=[at(6, 30)]) == []  # the meal of 2 h before
    assert offered([], points, meals=[at(9)]) == []  # a meal logged a bit late
    assert offered([RapidDose(at(8, 40), 1, 100)], points) == [("08:40", 1)]  # its dose is offered instead
    assert offered([], points, meals=[at(4)]) == [("08:30", None)]
