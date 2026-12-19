"""The served totals per plate behind `Eating` in the cart summary
(frontend_conventions.md §7.14)."""

import json
import re
from types import SimpleNamespace

import pytest
from fasthtml.common import to_xml

from DayBetes_food.components.cart.cart_components import ConfirmSection, MacrosSummary, _eaten_plate_totals
from DayBetes_food.components.cart.cart_leftovers import LeftoversForm
from DayBetes_food.domain.constants import AmountInputUnit, AmountMethod, FractionMethod, PortionOrigin
from DayBetes_food.domain.intake_plate import MAX_EATEN_FRACTION, PlateEaten, parse_eaten_method
from DayBetes_food.errors import ValidationError


def _portion(plate_id, amount, carbs_100g, calories_100g=100.0):
    source = SimpleNamespace(
        name="Food",
        cooking_factor=None,
        calories_100g=calories_100g,
        carbs_100g=carbs_100g,
        sugars_100g=None,
        fats_100g=None,
        saturated_100g=None,
        proteins_100g=None,
        fiber_100g=None,
        macros_source=None,
    )
    return SimpleNamespace(
        id=1,
        plate_id=plate_id,
        amount=amount,
        origin=PortionOrigin.CATALOG,
        is_cooked_weight=False,
        amount_method=AmountMethod.KITCHEN_SCALE,
        source=source,
    )


def test_totals_are_grouped_by_plate():
    totals = _eaten_plate_totals([_portion(1, 200, 50), _portion(1, 100, 10), _portion(2, 50, None)])

    assert totals["1"]["amount"] == 300
    assert totals["1"]["carbs"] == 110
    assert totals["1"]["kcal"] == 300
    # A macro the food does not give adds nothing, as in the served totals.
    assert totals["2"]["carbs"] == 0
    assert totals["2"]["amount"] == 50


def test_portions_without_plate_are_left_out():
    assert _eaten_plate_totals([_portion(None, 100, 10)]) == {}


def test_summary_carries_the_plate_totals():
    event = SimpleNamespace(id=7, amount_confidence=None)
    html = str(MacrosSummary(event, [_portion(3, 100, 20)]))

    assert 'data-eaten-summary="7"' in html
    start = html.index("data-eaten-plates='") + len("data-eaten-plates='")
    plates = json.loads(html[start : html.index("'", start)])
    assert plates["3"]["carbs"] == 20


def test_the_summary_shows_the_carbs_large_with_how_sure_they_are():
    """Carbs first and large, each macro with its dot (frontend §9.5); the numbers
    `Eating` scales are bare, their unit drawn apart."""
    event = SimpleNamespace(id=7, amount_confidence=None)
    html = str(MacrosSummary(event, [_portion(3, 100, 20)]))
    assert 'data-eaten-value="carbs" data-eaten-bare="true"' in html
    assert ">20.0</span>" in html
    for word in ("sure", "so-so", "rough"):
        assert word in html


def test_how_sure_opens_the_detail_of_each_macro():
    """`How sure?` opens the carbs range, the shared signals and each macro's
    coverage (frontend §9.5)."""
    event = SimpleNamespace(id=7, amount_confidence=None)
    portion = _portion(3, 100, 20)
    portion.source.name = "Rice"
    html = str(MacrosSummary(event, [portion]))

    assert "dbOpenModal('macros_reliability_7')" in html
    assert 'id="macros_reliability_7"' in html
    assert "Known in" in html and "Published macros" in html and "Rice" in html
    # Kitchen scale and unknown macros source: 5 % plus 15 %.
    assert "± 20 %" in html


@pytest.mark.parametrize("method, sent", [(None, ""), (FractionMethod.WEIGHED, "weighed")])
def test_the_leftovers_form_carries_how_the_share_was_obtained(method, sent):
    """An unmarked `Weighed` is None: the pop-up sends it empty, and the final
    confirm reads it back as None."""
    eaten = PlateEaten(plate_id=3, value=70.0, unit=AmountInputUnit.PERCENT, method=method)
    html = to_xml(LeftoversForm(7, [eaten], [(3, "Rice", 0.7, [_portion(3, 100, 20)])]))

    field = re.search(r'<input[^>]*name="eaten_method_3"[^>]*>', html).group()
    value = re.search(r'value="([^"]*)"', field)
    assert (value.group(1) if value else "") == sent
    assert parse_eaten_method(sent) is method


def test_the_whole_meal_row_only_shows_with_several_plates():
    """It is a shortcut over the plates: nameless, so it is never sent (§7.14)."""
    event = SimpleNamespace(id=7)
    assert "data-eaten-all" not in to_xml(ConfirmSection(event, [(3, "Rice")]))

    html = to_xml(ConfirmSection(event, [(3, "Rice"), (4, "Bread")]))
    field = re.search(r"<input[^>]*data-eaten-all[^>]*>", html).group()
    assert not re.search(r'name="[^"]+"', field)
    assert 'name="ingested_value_3"' in html and 'name="ingested_value_4"' in html


def test_a_repeated_plate_can_be_stored(monkeypatch):
    """Up to MAX_EATEN_FRACTION (measurement §4.4): the query had kept the old limit."""
    from DayBetes_food.database.queries import intake_plate as queries

    sent = []
    monkeypatch.setattr(queries, "_execute_query", lambda c, q, params, commit: sent.append(params) or {"id": 3})
    queries.set_intake_plate_eaten_fraction(None, 1, 3, 1.5)
    assert sent[0]["fraction"] == 1.5
    with pytest.raises(ValidationError):
        queries.set_intake_plate_eaten_fraction(None, 1, 3, MAX_EATEN_FRACTION + 0.1)
