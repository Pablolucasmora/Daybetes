"""What each food asks for (study_conventions.md §2.1, "Qué se pide en cada
alimento", decision of the user of 2026-12-12)."""

from types import SimpleNamespace

import pytest

from DayBetes_food.domain.constants import PortionOrigin
from DayBetes_food.domain.portion_detail import (
    cooking_applies,
    cooking_asked,
    missing_preparation_fields,
    preparation_to_confirm_fields,
)
from DayBetes_food.domain.constants import PortionDestination

CATALOG = PortionOrigin.CATALOG


@pytest.mark.parametrize("category", ["beverages", "condiments", "sauces", "supplements", "sweets"])
def test_a_food_with_no_preparation_takes_none(category):
    assert not cooking_applies(CATALOG, category, None)
    assert preparation_to_confirm_fields(CATALOG, category, 5.0) == ()


def test_oil_is_the_exception():
    assert cooking_applies(CATALOG, "condiments", "oil")
    assert cooking_applies(CATALOG, "condiments", " Oil ")
    assert not cooking_asked(CATALOG, "condiments", 0.0)


@pytest.mark.parametrize("category", ["meat", "fish", "eggs", "dairy", "nuts", "vegetables", "fruits", "processed_meat"])
def test_optional_foods_take_a_cooking_but_do_not_ask_for_it(category):
    assert cooking_applies(CATALOG, category, None)
    assert not cooking_asked(CATALOG, category, 3.0)


def test_fruit_asks_only_for_its_conservation():
    assert preparation_to_confirm_fields(CATALOG, "fruits", 12.0) == ("conservation",)


@pytest.mark.parametrize("category", ["cereals", "tubers", "legumes"])
def test_starchy_foods_ask_for_both(category):
    assert preparation_to_confirm_fields(CATALOG, category, None) == ("cooking", "conservation")


def test_a_dish_and_a_food_without_category_ask_for_the_cooking():
    assert cooking_asked(PortionOrigin.MANUAL_INTAKE, None, None)
    assert cooking_asked(CATALOG, None, None)
    assert cooking_applies(PortionOrigin.MANUAL_INTAKE, None, None)


@pytest.mark.parametrize(("carbs", "asked"), [(10.0, True), (19.0, True), (9.9, False), (None, False)])
def test_a_starchy_vegetable_asks_for_its_cooking(carbs, asked):
    assert cooking_asked(CATALOG, "vegetables", carbs) is asked


def test_a_meal_row_of_corn_lacks_its_cooking_and_one_of_lettuce_nothing():
    def row(carbs):
        return SimpleNamespace(
            origin=CATALOG,
            destination=PortionDestination.INTAKE_EVENT,
            cooking=None,
            conservation=None,
            source=SimpleNamespace(is_quick_add=False, category="vegetables", carbs_100g=carbs),
        )

    assert missing_preparation_fields(row(19.0)) == ("cooking",)
    assert missing_preparation_fields(row(2.0)) == ()
