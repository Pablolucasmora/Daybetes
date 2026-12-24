"""AI estimates and their references (code_conventions.md §8.12, "Estimaciones
completas" and "Referencias de estimación"; measurement_conventions.md §5.6;
study_conventions.md §6.3 U1b). No database: the queries are faked."""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from DayBetes_food.domain.assistant import (
    dish_from_ingredients,
    ingredients_note,
    manual_intake_draft,
    parse_estimate_ingredients,
)
from DayBetes_food.domain.constants import EstimateBasis, MacrosSource
from DayBetes_food.domain.nutrition import NutrientValues, complete_ai_estimate, estimated_kcal_100g
from DayBetes_food.errors import ValidationError

FULL = dict(
    carbs_100g=30.0, sugars_100g=3.0, fats_100g=10.0, saturated_100g=2.0,
    proteins_100g=6.0, fiber_100g=2.0, caffeine=0.0, alcohol=0.0,
)
TOTALS = {
    "carbs_g": 30, "sugars_g": 3, "fats_g": 10, "saturated_g": 2,
    "proteins_g": 6, "fiber_g": 2, "caffeine_mg": 0, "alcohol_g": 0,
}


def test_an_estimate_needs_every_nutrient_and_its_energy_is_computed():
    estimate = complete_ai_estimate(NutrientValues(**FULL, calories_100g=999))
    # 4 × 30 + 9 × 10 + 4 × 6 + 2 × 2 + 7 × 0: the model's 999 is ignored.
    assert estimate.calories_100g == pytest.approx(238.0)
    with pytest.raises(ValidationError) as error:
        complete_ai_estimate(NutrientValues(**{**FULL, "fiber_100g": None}))
    assert error.value.fields == {"fiber_100g": "required"}


def test_alcohol_counts_in_the_energy():
    drink = NutrientValues(**{**FULL, "carbs_100g": 10.0, "fats_100g": 0.0, "saturated_100g": 0.0,
                              "proteins_100g": 0.0, "fiber_100g": 0.0, "sugars_100g": 10.0, "alcohol": 8.0})
    assert estimated_kcal_100g(drink) == pytest.approx(96.0)  # 40 + 56


def test_an_estimate_cannot_weigh_more_than_the_food():
    with pytest.raises(ValidationError, match="more than the food"):
        complete_ai_estimate(NutrientValues(**{**FULL, "carbs_100g": 60.0, "fats_100g": 45.0}))


def test_a_dish_from_its_ingredients_is_their_weighted_mean():
    ingredients = parse_estimate_ingredients([
        {"name": "masa", "ciqual_code": "7110", "percent": 60},
        {"name": "pisto", "percent": 40, "values_100g": {
            "carbs_100g": 8, "sugars_100g": 5, "fats_100g": 6, "saturated_100g": 1,
            "proteins_100g": 1.5, "fiber_100g": 2, "alcohol_g_100g": 0}},
    ])
    # Ciqual has no sugars for the dough here: the model gives just that one.
    dough = SimpleNamespace(carbs_100g=50.0, sugars_100g=None, fats_100g=12.0, saturated_100g=3.0,
                            proteins_100g=8.0, fiber_100g=2.5, alcohol=0.0)
    with pytest.raises(ValidationError, match="masa: sugars_100g"):
        dish_from_ingredients(ingredients, {7110: dough}, 0.0)
    ingredients = parse_estimate_ingredients([
        {"name": "masa", "ciqual_code": "7110", "percent": 60, "values_100g": {"sugars_100g": 2}},
        {"name": "pisto", "percent": 40, "values_100g": {
            "carbs_100g": 8, "sugars_100g": 5, "fats_100g": 6, "saturated_100g": 1,
            "proteins_100g": 1.5, "fiber_100g": 2, "alcohol_g_100g": 0}},
    ])
    dish = dish_from_ingredients(ingredients, {7110: dough}, 0.0)
    assert dish.carbs_100g == pytest.approx(0.6 * 50 + 0.4 * 8)
    assert dish.sugars_100g == pytest.approx(0.6 * 2 + 0.4 * 5)
    assert dish.fats_100g == pytest.approx(0.6 * 12 + 0.4 * 6)
    assert ingredients_note(ingredients, "por la foto") == "Ingredients: masa 60 %, pisto 40 %. por la foto"


def test_percentages_are_normalized_and_must_add_up_to_about_100():
    shares = parse_estimate_ingredients([{"name": "a", "percent": 51}, {"name": "b", "percent": 51}])
    values = {"carbs_100g": 10, "sugars_100g": 0, "fats_100g": 0, "saturated_100g": 0,
              "proteins_100g": 0, "fiber_100g": 0, "alcohol_g_100g": 0}
    shares = parse_estimate_ingredients([
        {"name": "a", "percent": 51, "values_100g": values},
        {"name": "b", "percent": 51, "values_100g": {**values, "carbs_100g": 30}},
    ])
    assert dish_from_ingredients(shares, {}, 0.0).carbs_100g == pytest.approx(20.0)
    for bad in ([{"name": "a", "percent": 80}], [], "masa", [{"name": "a", "percent": 0}]):
        with pytest.raises(ValidationError):
            parse_estimate_ingredients(bad)


def test_a_dish_draft_estimated_by_the_ai_needs_every_nutrient():
    draft = {"name": "Coca de pisto", "carbs_100g": 25, "macros_source": "ai_estimate"}
    with pytest.raises(ValidationError):
        manual_intake_draft(draft)
    # Saved before the rule and read again by its form: as it was.
    assert manual_intake_draft(draft, strict=False).nutrients.calories_100g is None
    # From the place's menu, what it lacks stays unknown.
    assert manual_intake_draft({**draft, "macros_source": "official"}).nutrients.fats_100g is None
    full = {**draft, "sugars_100g": 3, "fats_100g": 10, "saturated_100g": 2, "proteins_100g": 6,
            "fiber_100g": 2, "caffeine_mg_100g": 0, "alcohol_g_100g": 0}
    assert manual_intake_draft(full).nutrients.calories_100g == pytest.approx(218.0)


# ---- add_estimate, with the queries faked ----


def _reference(id_=5, *, basis=EstimateBasis.WHOLE_DISH, origin="Bar Paco", group=None, carbs=25.0):
    return SimpleNamespace(
        id=id_, name="Coca de pisto", origin=origin, description="Ingredients: masa 60 %.",
        estimate_basis=basis, estimate_reference_id=group, estimate_group_id=group or id_,
        created_at=datetime(2026, 11, 20, 12, tzinfo=timezone.utc),
        calories_100g=200.0, carbs_100g=carbs, sugars_100g=3.0, fats_100g=10.0, saturated_100g=2.0,
        proteins_100g=6.0, fiber_100g=2.0, caffeine=0.0, alcohol=0.0,
    )


@pytest.fixture
def tools(monkeypatch):
    from DayBetes_food.services import assistant_tools

    added = []
    state = {"references": [], "by_id": {}}
    monkeypatch.setattr(assistant_tools, "_target_plate", lambda ctx, event_id, plate_id: 3)
    monkeypatch.setattr(
        assistant_tools, "add_quick_add_to_meal",
        lambda connection, user_id, request, event_id, plate_id: added.append(request) or (10, 20),
    )
    monkeypatch.setattr(assistant_tools, "count_similar_quick_adds", lambda *args: 1)
    monkeypatch.setattr(assistant_tools, "list_estimate_references", lambda *args: state["references"])
    monkeypatch.setattr(assistant_tools, "get_estimate_reference", lambda c, u, id_: state["by_id"].get(id_))
    dough = SimpleNamespace(carbs_100g=50.0, sugars_100g=2.0, fats_100g=12.0, saturated_100g=3.0,
                            proteins_100g=8.0, fiber_100g=2.5, alcohol=0.0)
    monkeypatch.setattr(assistant_tools, "get_ciqual_food", lambda c, code: dough if code == 7110 else None)
    ctx = SimpleNamespace(connection=None, user_id=1, target_event=lambda: 7)
    return SimpleNamespace(module=assistant_tools, added=added, state=state, ctx=ctx)


ESTIMATE = {"name": "Coca de pisto", "weight_g": 120, "origin": "Bar Paco", **TOTALS}
INGREDIENTS = [{"name": "masa", "ciqual_code": "7110", "percent": 100}]


def test_a_first_estimate_opens_its_group_as_a_whole_dish(tools):
    result = tools.module._add_estimate(tools.ctx, ESTIMATE)
    request = tools.added[0]
    assert request.estimate_basis is EstimateBasis.WHOLE_DISH and request.estimate_reference_id is None
    assert request.macros_source is MacrosSource.AI_ESTIMATE
    assert request.nutrients.carbs_100g == pytest.approx(25.0)  # 30 g in 120 g
    assert request.nutrients.calories_100g is not None
    assert result["added"]["estimate_basis"] == "whole_dish"


def test_the_same_dish_at_the_same_place_must_reuse_its_reference(tools):
    tools.state["references"] = [_reference(origin="bar paco")]
    with pytest.raises(tools.module.ToolInputError, match="reference_id"):
        tools.module._add_estimate(tools.ctx, ESTIMATE)
    # Another place is only a starting point: a group of its own.
    tools.state["references"] = [_reference(origin="Mum")]
    tools.module._add_estimate(tools.ctx, ESTIMATE)
    # The user says it is another dish with that name.
    tools.state["references"] = [_reference()]
    tools.module._add_estimate(tools.ctx, {**ESTIMATE, "different_dish": True})
    assert [r.estimate_reference_id for r in tools.added] == [None, None]


def test_reusing_a_reference_copies_its_values_and_joins_its_group(tools):
    tools.state["by_id"] = {9: _reference(7, basis=EstimateBasis.INGREDIENTS, group=5, carbs=28.0)}
    result = tools.module._add_estimate(
        tools.ctx, {"name": "Coca de pisto", "weight_g": 100, "origin": "Bar Paco", "reference_id": 9}
    )
    request = tools.added[0]
    assert request.nutrients.carbs_100g == 28.0 and request.estimate_reference_id == 5
    assert request.estimate_basis is EstimateBasis.INGREDIENTS
    assert request.description == "Ingredients: masa 60 %."
    assert result["added"]["carbs_g"] == pytest.approx(28.0) and result["added"]["same_values_as"] == 7
    tools.state["by_id"] = {9: _reference(origin="Mum")}
    with pytest.raises(tools.module.ToolInputError, match="another place"):
        tools.module._add_estimate(tools.ctx, {**ESTIMATE, "reference_id": 9})


def test_ingredients_improve_a_whole_dish_reference_at_once(tools):
    tools.state["by_id"] = {5: _reference()}
    tools.module._add_estimate(tools.ctx, {**ESTIMATE, "reference_id": 5, "ingredients": INGREDIENTS})
    request = tools.added[0]
    assert request.estimate_basis is EstimateBasis.INGREDIENTS and request.estimate_reference_id == 5
    assert request.nutrients.carbs_100g == pytest.approx(50.0)
    assert request.description.startswith("Ingredients: masa 100 %.")


def test_an_ingredients_reference_is_updated_only_after_a_yes(tools):
    tools.state["by_id"] = {5: _reference(basis=EstimateBasis.INGREDIENTS)}
    with pytest.raises(tools.module.ToolInputError, match="offer_replies"):
        tools.module._add_estimate(tools.ctx, {**ESTIMATE, "reference_id": 5, "ingredients": INGREDIENTS})
    tools.module._add_estimate(
        tools.ctx, {**ESTIMATE, "reference_id": 5, "ingredients": INGREDIENTS, "update_reference": True}
    )
    assert tools.added[0].estimate_basis is EstimateBasis.INGREDIENTS


def test_the_users_correction_wins_over_any_estimate(tools):
    tools.state["by_id"] = {5: _reference(basis=EstimateBasis.USER_CORRECTED)}
    with pytest.raises(tools.module.ToolInputError, match="corrected"):
        tools.module._add_estimate(
            tools.ctx, {**ESTIMATE, "reference_id": 5, "ingredients": INGREDIENTS, "update_reference": True}
        )


def test_ingredients_need_the_caffeine_of_the_whole_dish(tools):
    estimate = {key: value for key, value in ESTIMATE.items() if key != "caffeine_mg"}
    with pytest.raises(tools.module.ToolInputError, match="caffeine_mg"):
        tools.module._add_estimate(tools.ctx, {**estimate, "ingredients": INGREDIENTS})


def test_the_user_corrects_an_estimate_through_update_food(tools, monkeypatch):
    from DayBetes_food.domain.constants import PortionOrigin

    module = tools.module
    corrected = []
    quick_add = SimpleNamespace(**{**_reference().__dict__, "macros_source": MacrosSource.AI_ESTIMATE})
    portion = SimpleNamespace(origin=PortionOrigin.MANUAL_INTAKE, origin_id=5, amount=120.0,
                              is_cooked_weight=False, source=SimpleNamespace(cooking_factor=None))
    monkeypatch.setattr(module, "get_portion_detail", lambda *args: portion)
    monkeypatch.setattr(module, "get_owned_quick_add", lambda *args: quick_add)
    monkeypatch.setattr(module, "portion_macro_amount", lambda p: 120.0)
    monkeypatch.setattr(module, "correct_quick_add_estimate", lambda c, u, id_, n: corrected.append(n) or True)

    text = module._correct_estimate(tools.ctx, 20, {"carbs_g": 36})
    assert corrected[0].carbs_100g == pytest.approx(30.0)  # 36 g in 120 g
    assert corrected[0].fats_100g == 10.0  # the rest stay
    assert corrected[0].calories_100g == pytest.approx(4 * 30 + 9 * 10 + 4 * 6 + 2 * 2)
    assert "carbs_g 36" in text
    assert module._correct_estimate(tools.ctx, 20, {"grams": 100}) is None
    quick_add.macros_source = MacrosSource.OFFICIAL
    with pytest.raises(module.ToolInputError, match="Only the values"):
        module._correct_estimate(tools.ctx, 20, {"carbs_g": 36})


# ---- The macros a menu prints (§8.12, "Cartas") ----


@pytest.fixture
def menu(tools, monkeypatch):
    from DayBetes_food.domain.constants import MenuSection
    from DayBetes_food.domain.menu import MenuItemRead

    def save(text, amount="whole dish"):
        item = MenuItemRead(
            4, "Bar Paco", "Coca de pisto", None, MenuSection.MAIN, None,
            datetime(2026, 12, 24, tzinfo=timezone.utc), text, amount,
        )
        monkeypatch.setattr(tools.module, "get_menu_item", lambda c, u, id_: item if id_ == 4 else None)

    return save


FROM_MENU = {**ESTIMATE, "origin": None, "weight_g": 200, "menu_item_id": 4, "menu_portions": 0.5}


def test_printed_carbs_make_it_official(tools, menu):
    menu("650 kcal 80 carbs 30 fats")
    result = tools.module._add_estimate(tools.ctx, FROM_MENU)
    request = tools.added[0]
    # Half the dish: 40 g of carbs, 15 of fats and 325 kcal in 200 g.
    assert request.nutrients.carbs_100g == pytest.approx(20.0)
    assert request.nutrients.fats_100g == pytest.approx(7.5)
    assert request.nutrients.calories_100g == pytest.approx(162.5)
    assert request.nutrients.proteins_100g == pytest.approx(3.0)  # not printed: DiaBot's
    assert request.macros_source is MacrosSource.OFFICIAL and request.origin == "Bar Paco"
    assert request.estimate_basis is None and request.estimate_reference_id is None
    assert "From the menu: 650 kcal 80 carbs 30 fats (whole dish) x 0.5." in request.description
    # Its carbs are not DiaBot's, so they stay out of the calibration.
    assert result["added"]["kind"] == "menu" and result["added"]["carbs_g"] == pytest.approx(40.0)


def test_only_kcal_is_still_an_estimate(tools, menu):
    menu("650 kcal")
    tools.module._add_estimate(tools.ctx, FROM_MENU)
    request = tools.added[0]
    assert request.macros_source is MacrosSource.AI_ESTIMATE
    assert request.estimate_basis is EstimateBasis.WHOLE_DISH
    assert request.nutrients.carbs_100g == pytest.approx(15.0)
    assert request.nutrients.calories_100g == pytest.approx(119.0)


def test_the_users_correction_wins_over_the_menu(tools, menu):
    menu("80 carbs")
    tools.state["references"] = [_reference(basis=EstimateBasis.USER_CORRECTED)]
    with pytest.raises(tools.module.ToolInputError, match="corrected"):
        tools.module._add_estimate(tools.ctx, FROM_MENU)
    # An earlier estimate of DiaBot does not.
    tools.state["references"] = [_reference()]
    tools.module._add_estimate(tools.ctx, FROM_MENU)
    assert len(tools.added) == 1


@pytest.mark.parametrize("wrong", [{"menu_item_id": 9}, {"menu_portions": None}, {"menu_portions": 0}, {"reference_id": 5}])
def test_a_wrong_menu_dish_is_rejected(tools, menu, wrong):
    menu("80 carbs")
    with pytest.raises(tools.module.ToolInputError):
        tools.module._add_estimate(tools.ctx, {**FROM_MENU, **wrong})
