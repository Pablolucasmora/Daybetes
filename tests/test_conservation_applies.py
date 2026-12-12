"""Conservation only in starchy foods, fruit and dishes (study_conventions.md §2.1,
call with Serafín Murillo of 2026-12-02)."""

from types import SimpleNamespace

import pytest

from DayBetes_food.domain.constants import PortionDestination, PortionOrigin
from DayBetes_food.domain.portion_detail import (
    conservation_applies,
    missing_preparation_fields,
    missing_recipe_preparation_fields,
    preparation_to_confirm_fields,
)


@pytest.mark.parametrize("category", ["cereals", "tubers", "legumes", "fruits"])
def test_starchy_foods_and_fruit_keep_a_conservation(category):
    assert conservation_applies(PortionOrigin.CATALOG, category)


@pytest.mark.parametrize("category", ["meat", "fish", "dairy", "eggs", "vegetables", "nuts", None])
def test_other_foods_do_not(category):
    assert not conservation_applies(PortionOrigin.CATALOG, category)


def test_a_dish_always_does():
    assert conservation_applies(PortionOrigin.MANUAL_INTAKE, None)


def test_the_preparation_to_confirm_asks_nothing_of_chicken():
    # Cooking only where it changes the glucose (study §2.1, 2026-12-12).
    assert preparation_to_confirm_fields(PortionOrigin.CATALOG, "meat") == ()
    assert preparation_to_confirm_fields(PortionOrigin.CATALOG, "cereals") == ("cooking", "conservation")


def _row(category, destination=PortionDestination.INTAKE_EVENT, origin=PortionOrigin.CATALOG):
    return SimpleNamespace(
        origin=origin,
        destination=destination,
        cooking=None,
        conservation=None,
        source=SimpleNamespace(is_quick_add=False, category=category, carbs_100g=None),
    )


def test_a_meal_row_of_meat_lacks_nothing():
    assert missing_preparation_fields(_row("meat")) == ()
    assert missing_preparation_fields(_row("legumes")) == ("cooking", "conservation")


def test_a_recipe_ingredient_follows_the_same_rule():
    assert missing_recipe_preparation_fields(_row("dairy", PortionDestination.RECIPE)) == ()
    assert missing_recipe_preparation_fields(_row(None, PortionDestination.RECIPE, PortionOrigin.MANUAL_INTAKE)) == (
        "cooking",
        "conservation",
    )
