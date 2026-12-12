"""What each food asks for (study_conventions.md §2.1, "Qué se pide en cada
alimento", decision of the user of 2026-12-12)."""

import pytest

from DayBetes_food.domain.constants import PortionOrigin
from DayBetes_food.domain.portion_detail import (
    cooking_applies,
    cooking_asked,
    preparation_to_confirm_fields,
)

CATALOG = PortionOrigin.CATALOG


@pytest.mark.parametrize("category", ["beverages", "condiments", "sauces", "supplements", "sweets"])
def test_a_food_with_no_preparation_takes_none(category):
    assert not cooking_applies(CATALOG, category, None)
    assert preparation_to_confirm_fields(CATALOG, category) == ()


def test_oil_is_the_exception():
    assert cooking_applies(CATALOG, "condiments", "oil")
    assert cooking_applies(CATALOG, "condiments", " Oil ")
    assert not cooking_asked(CATALOG, "condiments")


@pytest.mark.parametrize("category", ["meat", "fish", "eggs", "dairy", "nuts", "vegetables", "fruits", "processed_meat"])
def test_optional_foods_take_a_cooking_but_do_not_ask_for_it(category):
    assert cooking_applies(CATALOG, category, None)
    assert not cooking_asked(CATALOG, category)


def test_fruit_asks_only_for_its_conservation():
    assert preparation_to_confirm_fields(CATALOG, "fruits") == ("conservation",)


@pytest.mark.parametrize("category", ["cereals", "tubers", "legumes"])
def test_starchy_foods_ask_for_both(category):
    assert preparation_to_confirm_fields(CATALOG, category) == ("cooking", "conservation")


def test_a_dish_and_a_food_without_category_ask_for_the_cooking():
    assert cooking_asked(PortionOrigin.MANUAL_INTAKE, None)
    assert cooking_asked(CATALOG, None)
    assert cooking_applies(PortionOrigin.MANUAL_INTAKE, None, None)


def test_no_vegetable_asks_for_its_cooking():
    # Carrot, onion or beetroot: sugars, not starch; corn is a cereal (2026-12-12).
    assert preparation_to_confirm_fields(CATALOG, "vegetables") == ()
    assert preparation_to_confirm_fields(CATALOG, "cereals") == ("cooking", "conservation")
