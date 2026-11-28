"""The history page's arithmetic (frontend_conventions.md §9.14)."""

from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from DayBetes_food.domain.constants import InsulinType, MealType, PortionOrigin
from DayBetes_food.domain.history import (
    BAND_AFTERNOON,
    BAND_MORNING,
    BAND_NIGHT,
    bar_widths,
    daily_average,
    days_window,
    energy_shares,
    event_day,
    insulin_day,
    month_weeks,
    nutrient_totals,
    shift_month,
    time_band,
    weighed_share,
)


def _portion(amount, *, carbs=None, fats=None, proteins=None, caffeine=None, cooked=False, factor=None):
    source = SimpleNamespace(
        calories_100g=None,
        carbs_100g=carbs,
        proteins_100g=proteins,
        fats_100g=fats,
        sugars_100g=None,
        saturated_100g=None,
        fiber_100g=None,
        caffeine=caffeine,
        alcohol=None,
        cooking_factor=factor,
    )
    return SimpleNamespace(amount=amount, origin=PortionOrigin.CATALOG, is_cooked_weight=cooked, source=source)


def test_a_nutrient_no_food_gives_is_unknown_not_zero():
    totals = nutrient_totals([_portion(200, carbs=10.0)])
    assert totals["carbs"] == pytest.approx(20.0)
    assert totals["fats"] is None
    assert totals["caffeine"] is None


def test_caffeine_is_per_100_g_like_the_rest():
    assert nutrient_totals([_portion(250, caffeine=40.0)])["caffeine"] == pytest.approx(100.0)


def test_a_cooked_weight_is_converted_back_to_raw():
    totals = nutrient_totals([_portion(300, carbs=30.0, cooked=True, factor=3.0)])
    assert totals["carbs"] == pytest.approx(30.0)


def test_shares_of_energy_add_up_to_one():
    shares = energy_shares({"carbs": 100.0, "proteins": 50.0, "fats": 20.0})
    assert sum(shares.values()) == pytest.approx(1.0)
    assert shares["fats"] == pytest.approx(180.0 / 780.0)


def test_no_energy_gives_no_shares():
    assert energy_shares({"carbs": None, "proteins": None, "fats": None}) == {
        "carbs": None,
        "proteins": None,
        "fats": None,
    }


def test_the_average_divides_by_every_day_with_meals():
    averages = daily_average([{"carbs": 100.0, "fats": None}, {"carbs": None, "fats": None}])
    assert averages["carbs"] == pytest.approx(50.0)
    assert averages["fats"] is None


def test_the_bigger_of_bar_and_mark_fills_eighty_percent():
    width, mark = bar_widths(200.0, 100.0)
    assert width == pytest.approx(0.8)
    assert mark == pytest.approx(0.4)
    assert bar_widths(50.0, None) == (pytest.approx(0.8), None)


@pytest.mark.parametrize(
    ("hour", "band"),
    [(5, BAND_NIGHT), (6, BAND_MORNING), (13, BAND_MORNING), (14, BAND_AFTERNOON), (20, BAND_AFTERNOON), (21, BAND_NIGHT), (0, BAND_NIGHT)],
)
def test_time_bands(hour, band):
    assert time_band(datetime(2026, 11, 28, hour, 30)) == band


def test_a_meal_counts_on_its_own_zone_day():
    # 23:30 UTC on the 27th is already the 28th in Madrid.
    event = SimpleNamespace(meal_time=datetime(2026, 11, 27, 23, 30, tzinfo=timezone.utc), timezone_at_event="Europe/Madrid")
    assert event_day(event) == date(2026, 11, 28)
    start, end = days_window(date(2026, 11, 28), date(2026, 11, 28))
    assert start <= event.meal_time < end


def test_the_weighed_share_is_weighted_by_eaten_weight():
    events = [
        SimpleNamespace(amount_confidence=1.0, ingested_amount=300.0),
        SimpleNamespace(amount_confidence=0.0, ingested_amount=100.0),
        SimpleNamespace(amount_confidence=None, ingested_amount=500.0),
    ]
    assert weighed_share(events) == pytest.approx(0.75)
    assert weighed_share([]) is None


def test_a_bolus_without_units_counts_but_adds_nothing():
    shots = [
        SimpleNamespace(insulin_type=InsulinType.RAPID, units=4.0),
        SimpleNamespace(insulin_type=InsulinType.RAPID, units=None),
        SimpleNamespace(insulin_type=InsulinType.BASAL, units=20.0),
    ]
    summary = insulin_day(shots)
    assert (summary.rapid_units, summary.rapid_count, summary.basal_units) == (4.0, 2, 20.0)


def test_month_grid_starts_on_monday_and_blanks_other_months():
    weeks = month_weeks(2026, 11)
    assert weeks[0][:6] == [None] * 6 and weeks[0][6] == date(2026, 11, 1)
    assert all(day is None or day.month == 11 for week in weeks for day in week)


def test_shift_month_crosses_years():
    assert shift_month(2026, 1, -1) == (2025, 12)
    assert shift_month(2026, 12, 1) == (2027, 1)


def test_rescue_and_exercise_are_the_flagged_types():
    from DayBetes_food.domain.history import is_flagged_meal_type

    assert is_flagged_meal_type(MealType.RESCUE) and is_flagged_meal_type(MealType.EXERCISE)
    assert not is_flagged_meal_type(MealType.LUNCH) and not is_flagged_meal_type(None)
