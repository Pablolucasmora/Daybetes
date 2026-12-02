"""Automatic insulin of a planned meal (measurement_conventions.md §8.2)."""

import pytest

from DayBetes_food.domain.insulin import (
    AUTO_INSULIN_MIN_CARBS_DEFAULT,
    auto_insulin_dose,
    parse_auto_insulin_min_carbs,
)
from DayBetes_food.errors import ValidationError


def test_an_empty_meal_carries_no_insulin():
    assert auto_insulin_dose([], AUTO_INSULIN_MIN_CARBS_DEFAULT) is False


def test_it_turns_on_when_the_served_carbs_reach_the_threshold(portion):
    snack = [portion(50, carbs=10.0)]  # 5 g
    assert auto_insulin_dose(snack, 10) is False
    # The quinoa added later takes the meal over the threshold.
    assert auto_insulin_dose(snack + [portion(80, carbs=64.0, name="Quinoa")], 10) is True
    assert auto_insulin_dose([portion(100, carbs=10.0)], 10) is True  # exactly 10 g


def test_cooked_weight_counts_as_its_raw_carbs(portion):
    # 100 g cooked with factor 2.5 are 40 g raw: 40 * 20 % = 8 g of carbs.
    assert auto_insulin_dose([portion(100, carbs=20.0, cooked=True, factor=2.5)], 10) is False


def test_unknown_carbs_turn_it_on(portion):
    assert auto_insulin_dose([portion(10, carbs=None)], 10) is True


def test_zero_turns_it_on_for_every_meal(portion):
    assert auto_insulin_dose([], 0) is True
    assert auto_insulin_dose([portion(100, carbs=0.0, name="Water")], 0) is True


@pytest.mark.parametrize("raw, expected", [("10", 10), (" 0 ", 0), ("100", 100)])
def test_the_threshold_is_whole_grams_from_0_to_100(raw, expected):
    assert parse_auto_insulin_min_carbs(raw) == expected


@pytest.mark.parametrize("raw", ["", "-1", "101", "7.5", "ten"])
def test_a_wrong_threshold_is_rejected(raw):
    with pytest.raises(ValidationError):
        parse_auto_insulin_min_carbs(raw)
