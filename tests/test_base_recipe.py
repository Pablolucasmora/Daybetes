"""Base recipes as one row, To plate of a recipe, foods without macros and the
caffeine/alcohol defaults (measurement_conventions.md §4.7, §6.6;
frontend_conventions.md §9.5, §9.7, §9.15)."""

from types import SimpleNamespace

import pytest
from starlette.datastructures import FormData

from DayBetes_food.components.cart.cart_shared import group_portions
from DayBetes_food.components.food.food_forms import _caffeine_alcohol
from DayBetes_food.domain.constants import FractionMethod, PortionDestination, PortionOrigin, StorageLocation
from DayBetes_food.domain.portion_detail import has_no_macros
from DayBetes_food.domain.recipe import base_recipe_serving_g, recipe_scale, recipe_total_grams, scaled_recipe_amount
from DayBetes_food.errors import ValidationError
from DayBetes_food.routes.food.helpers import _parse_recipe_add_request
from DayBetes_food.services import recipe_group
from DayBetes_food.services.intake_event import cart_preparation_to_confirm


def _source(carbs=10.0, fats=1.0, proteins=2.0):
    return SimpleNamespace(
        carbs_100g=carbs, fats_100g=fats, proteins_100g=proteins, is_quick_add=False, subtype=None, category=None
    )


def _portion(portion_id, amount, *, origin_id=1, group=None, plate_id=7, source=None, serving=None):
    return SimpleNamespace(
        recipe_group_serving_g=serving,
        id=portion_id,
        origin=PortionOrigin.CATALOG,
        origin_id=origin_id,
        destination=PortionDestination.INTAKE_EVENT,
        destination_id=99,
        plate_id=plate_id,
        amount=amount,
        cooking=None,
        conservation=None,
        final_state=None,
        is_cooked_weight=False,
        source_fridge_id=None,
        ripeness=None,
        recipe_group=group,
        source=source or _source(),
    )


# ---- Foods without macros (§6.6) ----


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ((0, 0, 0), True),
        ((0.0, 0.0, 0.0), True),
        ((0, 0, None), False),  # unknown protein: a normal food
        ((None, None, None), False),
        ((0, 0.1, 0), False),
    ],
)
def test_a_food_has_no_macros_only_with_three_known_zeros(values, expected):
    assert has_no_macros(*values) is expected


def test_a_food_without_macros_is_never_asked_its_preparation():
    water = _portion(1, 200, source=_source(0, 0, 0))
    # Nothing pending: the connection is never used.
    assert cart_preparation_to_confirm(None, 1, [water]) == {}


# ---- Base recipe in the cart (§4.7) ----


def test_the_milk_of_a_base_recipe_is_not_merged_with_milk_on_its_own():
    grouped = group_portions([_portion(1, 100, group="Bechamel"), _portion(2, 50, group=None)])
    assert [item["total_amount_g"] for item in grouped] == [100, 50]


def test_the_grams_of_a_base_recipe_scale_every_ingredient(monkeypatch):
    portions = [
        _portion(1, 110, origin_id=1, group="Bechamel"),
        _portion(2, 40, origin_id=2, group="Bechamel"),
        _portion(3, 80, origin_id=3, group=None),  # same plate, not in the recipe
        _portion(4, 30, origin_id=1, group="Bechamel", plate_id=8),  # another plate
    ]
    written = {}
    monkeypatch.setattr(recipe_group, "list_portions_by_event", lambda connection, user_id, event_id: portions)
    monkeypatch.setattr(
        recipe_group,
        "update_portion_amount",
        lambda connection, user_id, portion_id, amount, commit=True: written.__setitem__(portion_id, amount),
    )
    recipe_group.set_group_amount(None, 1, portions[0], 300.0)
    assert written == pytest.approx({1: 220.0, 2: 80.0})


def test_a_base_recipe_kept_with_its_serving_takes_servings_in_the_cart(monkeypatch):
    """Its serving was copied with its name when it was added (measurement §4.7)."""
    from DayBetes_food.domain.constants import AmountInputUnit

    portions = [
        _portion(1, 150, origin_id=1, group="Bechamel", serving=100.0),
        _portion(2, 50, origin_id=2, group="Bechamel", serving=100.0),
    ]
    written = {}
    monkeypatch.setattr(recipe_group, "list_portions_by_event", lambda *args: portions)
    monkeypatch.setattr(
        recipe_group,
        "update_portion_amount",
        lambda connection, user_id, portion_id, amount, commit=True: written.__setitem__(portion_id, amount),
    )
    # 1.5 servings of 100 g: 150 g in all, shared out as 3 to 1.
    recipe_group.set_group_amount_in(None, 1, portions[0], 1.5, AmountInputUnit.PORTION)
    assert written == pytest.approx({1: 112.5, 2: 37.5})
    # Added before it was kept, or without servings: grams only.
    without = [_portion(3, 200, group="Bechamel")]
    monkeypatch.setattr(recipe_group, "list_portions_by_event", lambda *args: without)
    with pytest.raises(ValidationError):
        recipe_group.set_group_amount_in(None, 1, without[0], 1.0, AmountInputUnit.PORTION)


def test_the_cart_row_of_a_base_recipe_offers_servings_only_when_it_kept_them():
    from fasthtml.common import Div, to_xml

    from DayBetes_food.components.cart.cart_components import _group_amount_controls

    with_serving = to_xml(Div(*_group_amount_controls("Bechamel", 1, "k", 150.0, 100.0, "#card")))
    assert 'value="1,50"' in with_serving and 'name="amount_unit"' in with_serving and "serving (100g)" in with_serving
    grams_only = to_xml(Div(*_group_amount_controls("Bechamel", 1, "k", 150.0, None, "#card")))
    assert 'value="150"' in grams_only and "amount_unit" not in grams_only


def test_a_base_recipe_needs_a_positive_amount(monkeypatch):
    portions = [_portion(1, 110, group="Bechamel")]
    monkeypatch.setattr(recipe_group, "list_portions_by_event", lambda *args: portions)
    with pytest.raises(ValidationError):
        recipe_group.set_group_amount(None, 1, portions[0], 0.0)


def test_a_loose_ingredient_is_its_own_group():
    loose = _portion(3, 80)
    assert recipe_group.group_portions_of(None, 1, loose) == [loose]


# ---- Adding a recipe from its page (§4.7, frontend §9.7) ----

_RECIPE = SimpleNamespace(servings=None)
_FOUR_SERVINGS = SimpleNamespace(servings=4)


def _add(recipe, total_g=1000.0, **fields):
    return _parse_recipe_add_request(FormData(list(fields.items())), recipe, total_g)


def test_the_plus_adds_one_serving_or_the_whole_recipe():
    assert (_add(_FOUR_SERVINGS).servings, _add(_FOUR_SERVINGS).grams) == (1.0, None)
    whole = _add(_RECIPE, intake_event_id="0")
    assert (whole.servings, whole.grams, whole.to_plate) == (None, None, None)


def test_a_recipe_is_added_by_servings_or_by_weight():
    assert _add(_FOUR_SERVINGS, amount_value="1,5", amount_unit="portion").servings == 1.5
    assert _add(_FOUR_SERVINGS, amount_value="125", amount_unit="g").grams == 125.0
    assert _add(_RECIPE, amount_value="2", amount_unit="oz").grams == pytest.approx(56.699, abs=0.01)
    for bad in (dict(amount_value="1", amount_unit="portion"), dict(amount_value="0", amount_unit="g")):
        with pytest.raises(ValidationError):
            _add(_RECIPE, **bad)


def test_to_plate_in_percent_or_all_of_it():
    assert _add(_RECIPE, plate_value="100", plate_unit="%").to_plate is None
    half = _add(_RECIPE, plate_value="50", plate_unit="%", leftover_location="freezer", leftover_containers="2")
    assert half.to_plate.fraction == pytest.approx(0.5)
    assert (half.leftover_location, half.leftover_containers) == (StorageLocation.FREEZER, 2)


def test_to_plate_in_grams_against_the_cooked_total():
    request = _add(_RECIPE, plate_value="50", plate_unit="g", cooked_total="200")
    assert request.to_plate.fraction == pytest.approx(0.25)
    assert request.to_plate.rest_weight == pytest.approx(150.0)
    assert request.to_plate.split_method is FractionMethod.WEIGHED
    # Without a cooked total, the amount chosen: one serving of 1000 g is 250 g.
    assert _add(_FOUR_SERVINGS, plate_value="125", plate_unit="g").to_plate.fraction == pytest.approx(0.5)
    assert _add(_RECIPE, plate_value="1000", plate_unit="g").to_plate is None


def test_grams_share_out_over_the_ingredients_as_written():
    # Rum 50 g and cola 200 g: 125 g is half of each.
    total = recipe_total_grams([50, 200])
    factor = recipe_scale(None, 125.0, None, total)
    assert (scaled_recipe_amount(50, factor), scaled_recipe_amount(200, factor)) == (25.0, 100.0)
    assert recipe_scale(2, None, 4, total) == 0.5
    assert recipe_scale(None, None, 4, total) == 1.0
    with pytest.raises(ValidationError):
        scaled_recipe_amount(50, 10_000)


def test_the_serving_of_a_base_recipe_is_its_total_over_its_servings():
    assert base_recipe_serving_g(250.0, None) == 250.0
    assert base_recipe_serving_g(1000.0, 4) == 250.0


# ---- Caffeine and alcohol start at 0 in a new form (§6.6) ----


def test_a_new_form_starts_caffeine_and_alcohol_at_zero():
    assert [value for *_, value in _caffeine_alcohol()] == ["0", "0"]
    assert [value for *_, value in _caffeine_alcohol("80", "")] == ["80", "0"]


def test_an_edit_form_keeps_an_unknown_value_empty():
    assert [value for *_, value in _caffeine_alcohol("", "", new=False)] == ["", ""]


def test_a_base_recipe_row_shows_the_timing_its_ingredients_share():
    """Its offset is set in Adjust for all of them (frontend §9.5)."""
    from DayBetes_food.components.cart.cart_components import recipe_group_summary

    def items(*offsets):
        return [{"sample": SimpleNamespace(offset_minutes=offset)} for offset in offsets]

    assert recipe_group_summary(items(15, 15)) == "Base recipe · 2 ingredients · +15 min"
    assert recipe_group_summary(items(-10)) == "Base recipe · 1 ingredient · -10 min"
    assert recipe_group_summary(items(0, 0)) == "Base recipe · 2 ingredients"
    assert recipe_group_summary(items(None, 5)) == "Base recipe · 2 ingredients"
