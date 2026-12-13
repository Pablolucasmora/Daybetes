"""Splash buttons (code_conventions.md §11.2.24, frontend_conventions.md §9.5 and
§9.21): the grams parser, the Settings block, the cart row, the service rules
and the grams DiaBot reads. Pure: the queries are monkeypatched, no database."""

from types import SimpleNamespace

import pytest
from fasthtml.common import to_xml

import DayBetes_food.services.assistant_tools as tools
import DayBetes_food.services.splash_button as service
from DayBetes_food.components.cart.cart_components import SplashRow
from DayBetes_food.components.settings.splash_settings import splash_food_options, splash_settings_block
from DayBetes_food.domain.constants import (
    AmountMethod,
    FoodEntryType,
    FoodPhysicalState,
    IntakeEventState,
    LoggingField,
    PortionOrigin,
)
from DayBetes_food.domain.logging_fields import SHOW_ALL
from DayBetes_food.domain.splash_button import (
    SPLASH_BUTTONS_MAX,
    SplashButtonRead,
    parse_splash_grams,
    splash_label,
)
from DayBetes_food.errors import ConflictError, NotFoundError, ValidationError


def _button(id=1, position=1, name="Olive oil", amount_g=10.0, available=True, origin=PortionOrigin.CATALOG):
    return SplashButtonRead(
        id=id, position=position, origin=origin, origin_id=40 + id, name=name, amount_g=amount_g, available=available
    )


# --- Grams ---------------------------------------------------------------------


@pytest.mark.parametrize("raw, grams", [("10", 10.0), ("7,5", 7.5), (" 3000 ", 3000.0)])
def test_the_grams_take_a_comma_and_go_up_to_a_serving(raw, grams):
    assert parse_splash_grams(raw) == grams


@pytest.mark.parametrize("raw", ["", "0", "-2", "3001", "abc", "nan"])
def test_bad_grams_are_a_validation_error(raw):
    with pytest.raises(ValidationError):
        parse_splash_grams(raw)


def test_the_label_drops_a_needless_decimal():
    assert splash_label(_button(amount_g=10.0)) == "Olive oil 10 g"
    assert splash_label(_button(amount_g=7.5)) == "Olive oil 7.5 g"


# --- Settings > Meals ------------------------------------------------------------


def test_the_block_shows_each_button_with_its_saved_grams_and_the_add_form():
    html = to_xml(splash_settings_block([_button(), _button(id=2, position=2, name="Vinaigrette", amount_g=15)]))
    assert "Splash buttons" in html
    assert 'value="10"' in html and 'value="15"' in html
    assert 'hx-post="/settings/meals/splash/1/amount"' in html
    assert 'hx-post="/settings/meals/splash/2/delete"' in html
    assert 'hx-get="/settings/meals/splash/options"' in html


def test_an_empty_list_offers_only_the_form():
    html = to_xml(splash_settings_block([]))
    assert "/amount" not in html
    assert 'hx-get="/settings/meals/splash/options"' in html


def test_a_full_list_hides_the_add_form():
    buttons = [_button(id=i, position=i) for i in range(1, SPLASH_BUTTONS_MAX + 1)]
    html = to_xml(splash_settings_block(buttons))
    assert "/settings/meals/splash/options" not in html
    assert "Remove one to add another" in html


def test_a_food_no_longer_visible_stays_to_be_removed():
    html = to_xml(splash_settings_block([_button(available=False)]))
    assert "No longer in your foods" in html
    assert 'hx-post="/settings/meals/splash/1/delete"' in html


def test_a_result_adds_the_food_with_the_typed_grams():
    rows = [{"entry_type": "catalog", "entry_id": 5, "name": "Olive oil", "subtitle": "Brand"}]
    html = to_xml(splash_food_options(rows, searching=True))
    assert 'hx-post="/settings/meals/splash"' in html
    assert '"entry_id": 5' in html
    assert 'hx-include="#settings_meals_splash_grams"' in html


# --- Cart ------------------------------------------------------------------------


def _event(state=IntakeEventState.PLANNED):
    return SimpleNamespace(id=7, state=state)


def test_the_cart_row_has_one_button_per_splash():
    html = to_xml(SplashRow(_event(), SimpleNamespace(id=3), [_button(), _button(id=2, amount_g=5)], "#cart_card_event_7"))
    assert "Add a splash" in html
    assert "+ Olive oil 10 g" in html and "+ Olive oil 5 g" in html
    assert 'hx-post="/cart/plate/3/splash/1"' in html
    assert 'hx-target="#cart_card_event_7"' in html
    assert 'hx-sync="#splash_row_3:replace"' in html


def test_no_row_without_buttons_on_an_eaten_meal_or_for_a_food_no_longer_visible():
    plate = SimpleNamespace(id=3)
    assert SplashRow(_event(), plate, [], "#c") is None
    assert SplashRow(_event(IntakeEventState.CONSUMED), plate, [_button()], "#c") is None
    assert SplashRow(_event(), plate, [_button(available=False)], "#c") is None


# --- Service ---------------------------------------------------------------------


@pytest.fixture
def calls(monkeypatch):
    log = []
    monkeypatch.setattr(service, "lock_user", lambda c, u: log.append(("lock", u)))
    return log


def test_saving_a_food_already_there_changes_its_grams(monkeypatch, calls):
    monkeypatch.setattr(service, "get_splash_button_for_food", lambda c, u, o, i: _button(id=9))
    monkeypatch.setattr(
        service, "update_splash_button_amount", lambda c, u, b, g, commit: calls.append(("update", b, g))
    )
    monkeypatch.setattr(service, "create_splash_button", lambda *a, **k: pytest.fail("created"))
    service.save_splash_button(None, 1, PortionOrigin.CATALOG, 49, 12.0)
    assert calls == [("lock", 1), ("update", 9, 12.0)]


def test_a_new_food_goes_last(monkeypatch, calls):
    monkeypatch.setattr(service, "get_splash_button_for_food", lambda *a: None)
    monkeypatch.setattr(service, "list_splash_buttons", lambda c, u: [_button(), _button(id=2)])
    monkeypatch.setattr(
        service, "create_splash_button", lambda c, u, o, i, g, position, commit: calls.append(("create", position))
    )
    service.save_splash_button(None, 1, PortionOrigin.CATALOG, 49, 12.0)
    assert calls[-1] == ("create", 3)


def test_a_full_list_is_a_conflict(monkeypatch, calls):
    monkeypatch.setattr(service, "get_splash_button_for_food", lambda *a: None)
    monkeypatch.setattr(service, "list_splash_buttons", lambda c, u: [_button(id=i) for i in range(SPLASH_BUTTONS_MAX)])
    with pytest.raises(ConflictError):
        service.save_splash_button(None, 1, PortionOrigin.CATALOG, 49, 12.0)


def _plate_patches(monkeypatch, button, created):
    monkeypatch.setattr(service, "plate_event_id", lambda c, u, p, require_planned: 70)
    monkeypatch.setattr(service, "get_splash_button", lambda c, u, b: button)
    item = SimpleNamespace(default_amount_method=AmountMethod.KITCHEN_SCALE, initial_state=FoodPhysicalState.LIQUID)
    monkeypatch.setattr(service, "get_catalog_item", lambda c, u, i: item)
    monkeypatch.setattr(service, "get_manual_intake", lambda c, u, i: item)
    monkeypatch.setattr(service, "create_portion_detail", lambda c, u, payload, commit: created.append(payload))


def test_a_splash_is_a_household_portion_of_its_grams_on_that_plate(monkeypatch):
    created = []
    _plate_patches(monkeypatch, _button(amount_g=7.5), created)
    assert service.add_splash_to_plate(None, 1, 3, 1, SHOW_ALL) == 70
    payload = created[0]
    assert (payload.origin, payload.origin_id, payload.amount) == (PortionOrigin.CATALOG, 41, 7.5)
    assert (payload.destination_id, payload.plate_id) == (70, 3)
    assert payload.amount_method is AmountMethod.HOUSEHOLD
    assert payload.final_state is FoodPhysicalState.LIQUID
    # No offset given: the portion inherits the plate's (measurement §4.6.2).
    assert payload.offset_minutes is None


def test_a_hidden_amount_method_is_born_empty(monkeypatch):
    created = []
    _plate_patches(monkeypatch, _button(), created)
    prefs = SimpleNamespace(
        initial=lambda field, default: None if field is LoggingField.AMOUNT_METHOD else default,
        shows=lambda field, value=None: field is not LoggingField.AMOUNT_METHOD,
    )
    service.add_splash_to_plate(None, 1, 3, 1, prefs)
    assert created[0].amount_method is None


@pytest.mark.parametrize("button", [None, _button(available=False)])
def test_a_button_gone_or_unavailable_is_not_found(monkeypatch, button):
    _plate_patches(monkeypatch, button, [])
    with pytest.raises(NotFoundError):
        service.add_splash_to_plate(None, 1, 3, 1, SHOW_ALL)


# --- DiaBot ----------------------------------------------------------------------


def test_search_my_foods_gives_the_splash_grams_of_an_oil_in_the_list(monkeypatch):
    rows = [
        SimpleNamespace(
            entry_type=FoodEntryType.CATALOG, entry_id=41, name="Olive oil", subtitle=None,
            carbs_100g=0.0, serving_g=None, is_favorite=False,
        ),
        SimpleNamespace(
            entry_type=FoodEntryType.CATALOG, entry_id=99, name="Rice", subtitle=None,
            carbs_100g=77.0, serving_g=None, is_favorite=False,
        ),
    ]
    monkeypatch.setattr(tools, "get_mention_suggestions", lambda *a, **k: rows)
    monkeypatch.setattr(tools, "get_usual_preparation", lambda *a, **k: {})
    monkeypatch.setattr(tools, "list_estimate_references", lambda *a, **k: [])
    monkeypatch.setattr(
        tools, "list_splash_buttons", lambda c, u: [_button(amount_g=8.0), _button(id=2, available=False)]
    )
    ctx = SimpleNamespace(connection=None, user_id=1)
    results = tools._search_my_foods(ctx, {"query": "aceite"})["results"]
    assert results[0]["splash_g"] == 8.0
    assert "splash_g" not in results[1]


def test_the_prompt_keeps_five_grams_only_without_a_splash():
    from DayBetes_food.services.assistant import SYSTEM_PROMPT

    assert "splash_g" in SYSTEM_PROMPT
    assert "about 5 g per person" in SYSTEM_PROMPT
