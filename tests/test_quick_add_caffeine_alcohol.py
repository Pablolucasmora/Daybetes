"""Caffeine and alcohol of a quick add (code_conventions.md §11.2.3, §8.12;
measurement_conventions.md §5.4): typed as totals, stored per 100 g, empty is
unknown, and DiaBot reads and writes them. No database: the queries are faked."""

import os
from types import SimpleNamespace

import pytest

from DayBetes_food.domain.constants import PortionOrigin
from DayBetes_food.errors import ValidationError


@pytest.fixture
def app_config(monkeypatch):
    """routes/ and services/ read the configuration on import: placeholders
    where it is missing (CI), never a connection."""
    if not os.getenv("DATABASE_URL"):
        monkeypatch.setenv("DATABASE_URL", "postgresql://unused@localhost/unused")
        monkeypatch.setenv("DB_INIT_ON_STARTUP", "false")
    for name in ("AUTH_TOKEN_PEPPER", "PASSWORD_PEPPER"):
        if not os.getenv(name):
            monkeypatch.setenv(name, "unused-in-this-test")


def _parse(app_config, **fields):
    from DayBetes_food.routes.food.helpers import _parse_quick_add_request

    values = {"name": "Beer and coffee", "weight_g": "500", "smart_raw": "20hc", "notes": ""}
    values.update(fields)
    return _parse_quick_add_request(**values)


def test_the_quick_add_form_converts_caffeine_and_alcohol_totals_to_100g(app_config):
    request = _parse(app_config, caffeine="80", alcohol="13")
    assert request.nutrients.caffeine == pytest.approx(16.0)  # 80 mg in 500 g
    assert request.nutrients.alcohol == pytest.approx(2.6)  # 13 g in 500 g
    assert request.nutrients.carbs_100g == pytest.approx(4.0)


def test_an_empty_caffeine_or_alcohol_is_unknown_never_zero(app_config):
    request = _parse(app_config, caffeine="", alcohol="0")
    assert request.nutrients.caffeine is None
    assert request.nutrients.alcohol == 0


def test_alcohol_above_its_limit_once_converted_is_rejected(app_config):
    with pytest.raises(ValidationError) as error:
        _parse(app_config, weight_g="100", alcohol="150")
    assert error.value.fields == {"alcohol": "out_of_range"}


def test_the_quick_add_label_offers_caffeine_and_alcohol(app_config):
    """On the label, under the nutrients (frontend §9.1): totals, like the macros."""
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import QuickAddPage

    html = to_xml(QuickAddPage([], [], None))
    label = html[html.index("data-nutrition-label"): html.index("Values from")]
    assert 'name="caffeine"' in label and 'name="alcohol"' in label
    assert ">Caffeine</label>" in label and ">Alcohol</label>" in label


def test_add_estimate_takes_caffeine_and_alcohol_totals(app_config, monkeypatch):
    """An estimate brings every nutrient (measurement §5.6): caffeine and alcohol
    too, as totals, and a missing one goes back to the model."""
    from DayBetes_food.services import assistant_tools as tools

    added = []
    monkeypatch.setattr(tools, "_target_plate", lambda ctx, event_id, plate_id: 3)
    monkeypatch.setattr(
        tools,
        "add_quick_add_to_meal",
        lambda connection, user_id, request, event_id, plate_id: added.append(request) or (10, 20),
    )
    monkeypatch.setattr(tools, "count_similar_quick_adds", lambda *args: 1)
    monkeypatch.setattr(tools, "list_estimate_references", lambda *args: [])
    ctx = SimpleNamespace(connection=None, user_id=1, target_event=lambda: 7)
    zero = {"sugars_g": 0, "fats_g": 0, "saturated_g": 0, "proteins_g": 0, "fiber_g": 0}

    tools._add_estimate(
        ctx, {"name": "Coffee", "weight_g": 200, "carbs_g": 0, "caffeine_mg": 90, "alcohol_g": 0, **zero}
    )
    assert added[0].nutrients.caffeine == pytest.approx(45.0)
    assert added[0].nutrients.alcohol == 0

    with pytest.raises(tools.ToolInputError, match="alcohol_g"):
        tools._add_estimate(ctx, {"name": "Coffee", "weight_g": 200, "carbs_g": 0, "caffeine_mg": 90, **zero})
    with pytest.raises(tools.ToolInputError):
        tools._add_estimate(
            ctx, {"name": "Beer", "weight_g": 330, "carbs_g": 10, "caffeine_mg": 0, "alcohol_g": -1, **zero}
        )


def test_show_meal_gives_caffeine_and_alcohol_of_what_was_eaten_only_when_known(app_config, monkeypatch):
    from DayBetes_food.services import assistant_tools as tools

    def portion(portion_id, name, caffeine, alcohol):
        source = SimpleNamespace(
            name=name, carbs_100g=4.0, caffeine=caffeine, alcohol=alcohol, cooking_factor=None
        )
        return SimpleNamespace(
            id=portion_id,
            plate_id=1,
            amount=330.0,
            origin=PortionOrigin.CATALOG,
            is_cooked_weight=False,
            amount_method=None,
            offset_minutes=0,
            eaten_at=None,
            cooking=None,
            final_state=None,
            conservation=None,
            ripeness=None,
            source=source,
        )

    event = SimpleNamespace(
        meal_time=None, meal_type=None, name=None, notes=None, eating_out=None,
        insulin_dose=None, insulin_units=None, injection_zone=None, insulin_pen_id=None,
    )
    monkeypatch.setattr(tools, "_meal_event", lambda ctx: 7)
    monkeypatch.setattr(tools, "get_intake_event", lambda *args: event)
    monkeypatch.setattr(
        tools, "list_portions_by_event",
        lambda *args: [portion(1, "Beer", None, 4.0), portion(2, "Bread", None, None)],
    )
    monkeypatch.setattr(
        tools, "list_intake_plates",
        lambda *args: [SimpleNamespace(id=1, name=None, offset_minutes=0, eaten_at=None)],
    )
    monkeypatch.setattr(tools, "list_open_insulin_pens", lambda *args: [])

    foods = tools._show_meal(SimpleNamespace(connection=None, user_id=1, event_id=7), {})["plates"][0]["foods"]
    assert foods[0]["alcohol_g"] == pytest.approx(13.2)  # 4 g/100 g in 330 g
    assert "caffeine_mg" not in foods[0]
    assert "alcohol_g" not in foods[1] and "caffeine_mg" not in foods[1]
