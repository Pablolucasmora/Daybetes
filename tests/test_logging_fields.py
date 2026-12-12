"""How much each user logs: mode, field list and `More detail`
(frontend_conventions.md §9.27, code_conventions.md §11.2.21). Pure logic and
rendering, no database."""

import re
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from DayBetes_food.domain.constants import (
    AmountMethod,
    FoodPhysicalState,
    IntakeEventState,
    LoggingField,
    LoggingMode,
    LoggingPreset,
    MealType,
    PortionDestination,
    PortionOrigin,
    ServingMethod,
)
from DayBetes_food.domain.logging_fields import (
    ALL_FIELDS,
    FIELD_GROUP,
    GROUP_FIELDS,
    PRESET_FIELDS,
    SHOW_ALL,
    USERS_LOGGING_FIELDS_CHECK,
    LoggingPrefs,
    prefs_for_preset,
    prefs_with_field,
)
from DayBetes_food.errors import ValidationError

MINIMUM = prefs_for_preset(LoggingMode.MEALS, LoggingPreset.MINIMUM)
NORMAL = prefs_for_preset(LoggingMode.MEALS, LoggingPreset.NORMAL)


# --- the list --------------------------------------------------------------


def test_every_field_is_in_exactly_one_group():
    listed = [field for fields in GROUP_FIELDS.values() for field in fields]
    assert sorted(listed) == sorted(LoggingField)
    assert set(FIELD_GROUP) == set(LoggingField)


def test_the_presets_are_the_agreed_ones():
    assert PRESET_FIELDS[LoggingPreset.MINIMUM] == frozenset()
    assert PRESET_FIELDS[LoggingPreset.ALL] == ALL_FIELDS
    assert PRESET_FIELDS[LoggingPreset.NORMAL] == {
        LoggingField.OFFSET,
        LoggingField.PLATES,
        LoggingField.AMOUNT_METHOD,
        LoggingField.COOKED_WEIGHT,
        LoggingField.MACROS_SOURCE,
        LoggingField.EATING_OUT,
        LoggingField.PREPARATION,
        LoggingField.NOTES,
        LoggingField.BRAND,
        LoggingField.ORIGIN,
        LoggingField.CAFFEINE_ALCOHOL,
    }


def test_the_database_check_names_every_key():
    for field in LoggingField:
        assert f"'{field.value}'" in USERS_LOGGING_FIELDS_CHECK


def test_a_field_list_goes_only_with_custom():
    with pytest.raises(ValidationError):
        LoggingPrefs(preset=LoggingPreset.CUSTOM)
    with pytest.raises(ValidationError):
        LoggingPrefs(preset=LoggingPreset.NORMAL, fields=frozenset())
    with pytest.raises(ValidationError):
        prefs_for_preset(LoggingMode.MEALS, LoggingPreset.CUSTOM)


def test_a_new_user_sees_everything():
    assert SHOW_ALL.mode is LoggingMode.MEALS
    assert SHOW_ALL.visible == ALL_FIELDS


def test_quick_mode_draws_no_extra_field_but_keeps_the_list():
    quick = prefs_for_preset(LoggingMode.QUICK, LoggingPreset.NORMAL)
    assert quick.visible == frozenset()
    assert quick.ticked == PRESET_FIELDS[LoggingPreset.NORMAL]


def test_a_field_with_a_value_is_drawn_even_if_hidden():
    assert not MINIMUM.shows(LoggingField.NOTES)
    assert not MINIMUM.shows(LoggingField.NOTES, "   ")
    assert MINIMUM.shows(LoggingField.NOTES, "late lunch")
    # False and 0 are things the user said.
    assert MINIMUM.shows(LoggingField.EATING_OUT, False)
    assert MINIMUM.shows(LoggingField.CAFFEINE_ALCOHOL, 0)


def test_a_hidden_field_starts_empty_and_a_visible_one_keeps_its_default():
    assert NORMAL.initial(LoggingField.EATING_OUT, False) is False
    assert MINIMUM.initial(LoggingField.EATING_OUT, False) is None
    assert MINIMUM.hidden((LoggingField.NOTES, LoggingField.OFFSET)) == (LoggingField.NOTES, LoggingField.OFFSET)
    assert NORMAL.hidden((LoggingField.NOTES, LoggingField.BARCODE)) == (LoggingField.BARCODE,)


def test_touching_a_box_makes_it_custom_and_matching_a_shortcut_snaps_back():
    custom = prefs_with_field(NORMAL, LoggingField.BARCODE, True)
    assert custom.preset is LoggingPreset.CUSTOM
    assert LoggingField.BARCODE in custom.fields
    back = prefs_with_field(custom, LoggingField.BARCODE, False)
    assert back == NORMAL and back.fields is None
    # Ticking the same box twice changes nothing.
    assert prefs_with_field(custom, LoggingField.BARCODE, True) == custom


def test_unticking_the_last_field_is_minimum():
    only_notes = LoggingPrefs(preset=LoggingPreset.CUSTOM, fields=frozenset({LoggingField.NOTES}))
    assert prefs_with_field(only_notes, LoggingField.NOTES, False) == MINIMUM


# --- what a new portion is born with ---------------------------------------


def _food(serving=None, serving_method=None):
    return SimpleNamespace(
        default_amount_method=AmountMethod.KITCHEN_SCALE,
        initial_state=FoodPhysicalState.SOLID,
        default_portion=serving,
        serving_method=serving_method,
    )


def test_hidden_fields_are_not_copied_into_a_new_portion():
    from DayBetes_food.domain.portion_detail import one_click_portion_defaults, portion_defaults

    food = _food()
    assert portion_defaults(food)["amount_method"] is AmountMethod.KITCHEN_SCALE
    assert portion_defaults(food)["final_state"] is not None
    assert portion_defaults(food, MINIMUM) == {"amount_method": None, "final_state": None}
    served = _food(60, ServingMethod.PACKAGE)
    assert one_click_portion_defaults(served, NORMAL)["amount_method"] is AmountMethod.PACKAGE
    assert one_click_portion_defaults(served, MINIMUM)["amount_method"] is None


# --- Settings --------------------------------------------------------------


def test_the_settings_block_shows_the_list_only_with_meals(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.settings.logging_settings import logging_settings_block

    html = to_xml(logging_settings_block(NORMAL))
    assert "What I want to log" in html
    assert html.count('type="checkbox"') == len(LoggingField)
    assert 'aria-pressed="true"' in html and ">Normal<" in html
    assert ">Custom<" not in html
    quick = to_xml(logging_settings_block(prefs_for_preset(LoggingMode.QUICK, LoggingPreset.NORMAL)))
    assert "What I want to log" not in quick


def test_a_custom_list_says_so_and_a_box_asks_for_its_new_state(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.settings.logging_settings import logging_settings_block

    custom = prefs_with_field(NORMAL, LoggingField.BARCODE, True)
    html = to_xml(logging_settings_block(custom, FIELD_GROUP[LoggingField.BARCODE]))
    assert ">Custom<" in html
    barcode = re.search(r'<input[^>]*id="logging_field_barcode"[^>]*>', html).group(0)
    assert "checked" in barcode and '"ticked": "false"' in barcode
    # The group just touched stays open after the swap.
    assert re.search(r'<details[^>]*open[^>]*data-logging-group="product"', html)


# --- the cart --------------------------------------------------------------


class _Fake:
    def __init__(self, **values):
        self.__dict__.update(values)

    def __getattr__(self, name):
        return None


def _cart(prefs, **event_values):
    from fasthtml.common import to_xml

    from DayBetes_food.components.cart.cart_components import CartCard

    meal_time = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    event = _Fake(
        id=7,
        state=IntakeEventState.PLANNED,
        meal_time=meal_time,
        meal_type=MealType.LUNCH,
        timezone_at_event="Europe/Madrid",
        is_rough=False,
        **event_values,
    )
    source = _Fake(name="Rice", category="cereals", subtype="rice", cooking_factor=2.5, carbs_100g=70.0)
    portion = _Fake(
        id=11,
        destination_id=7,
        plate_id=1,
        origin=PortionOrigin.CATALOG,
        origin_id=3,
        source=source,
        amount=100.0,
        destination=PortionDestination.INTAKE_EVENT,
    )
    return to_xml(CartCard(event, [portion], [_Fake(id=1, intake_event_id=7)], prefs=prefs))


def test_the_cart_with_everything_has_no_more_detail(app_config):
    html = _cart(SHOW_ALL, eating_out=False)
    assert "data-more-detail" not in html
    assert "+ Add plate" in html


def test_minimum_folds_the_meal_fields_into_more_detail(app_config):
    html = _cart(MINIMUM)
    fold = html[html.index('id="more_detail_event_7"'):]
    assert 'name="eating_out"' in fold and 'name="notes"' in fold and "+ Add plate" in fold
    assert 'name="eating_out"' not in html[: html.index('id="more_detail_event_7"')]
    # No `Weighed` pill next to `Eaten` when amounts are not asked.
    assert 'name="eaten_method_1"' not in html
    assert 'name="eaten_method_1"' in _cart(NORMAL)


def test_a_meal_that_did_not_say_eating_out_does_not_show_a_no(app_config):
    assert "Not said yet" in _cart(NORMAL, eating_out=None)
    assert "Not said yet" not in _cart(NORMAL, eating_out=False)


def test_a_note_already_written_stays_in_view(app_config):
    html = _cart(MINIMUM, notes="late lunch")
    assert 'value="late lunch"' in html[: html.index('id="more_detail_event_7"')]


# --- the food forms --------------------------------------------------------


def _caffeine(html):
    return re.search(r'<input[^>]*name="caffeine"[^>]*>', html).group(0)


def test_caffeine_starts_at_zero_only_when_asked(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import CreateCatalogPage

    normal = to_xml(CreateCatalogPage(prefs=NORMAL))
    assert 'value="0"' in _caffeine(normal)
    minimum = to_xml(CreateCatalogPage(prefs=MINIMUM))
    assert 'value=""' in _caffeine(minimum)
    assert minimum.index("data-more-detail") < minimum.index('name="caffeine"')


def test_a_hidden_field_with_a_saved_value_stays_in_its_place(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import EditCatalogPage

    html = to_xml(EditCatalogPage({"id": 1, "name": "Cola", "brand": "Acme", "caffeine": 10}, prefs=MINIMUM))
    fold = html.index("data-more-detail")
    assert html.index('name="brand"') < fold
    assert 'value="10"' in _caffeine(html) and html.index('name="caffeine"') < fold
    # Every field is still posted, so an edit never clears one.
    for name in ("barcode", "nutriscore", "default_amount_method", "macros_source", "serving_method", "subtype"):
        assert f'name="{name}"' in html


def test_the_quick_add_moves_notes_and_how_measured_when_hidden(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import QuickAddPage

    html = to_xml(QuickAddPage([], [], None, prefs=MINIMUM))
    fold = html.index("data-more-detail")
    assert html.index('name="description"') > fold
    assert html.index('name="amount_method"') > fold
    assert "data-more-detail" not in to_xml(QuickAddPage([], [], None))


def test_the_food_page_does_not_prefill_a_hidden_final_state(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_detail import FoodDetailPage

    entry = {"entry_type": "catalog", "id": 9, "name": "Rice", "created_by": 1, "initial_state": "solid",
             "default_amount_method": "kitchen_scale", "category": "cereals"}
    summary = {"subtitle": "", "default_amount_g": 100.0, "per100": {"carbs_100g": 70.0}, "info_rows": []}
    shown = to_xml(FoodDetailPage(1, "catalog", entry, summary, prefs=NORMAL))
    assert "data-more-detail" not in shown or 'name="final_state"' not in shown[shown.index("data-more-detail"):]
    hidden = to_xml(FoodDetailPage(1, "catalog", entry, summary, prefs=MINIMUM))
    fold = hidden[hidden.index("data-more-detail"):]
    assert 'name="final_state"' in fold and 'name="amount_method"' in fold
    assert 'value="solid"' not in fold
    assert 'selected value="kitchen_scale"' not in fold and 'value="kitchen_scale" selected' not in fold


# --- quick mode, the rescue lines and DiaBot -------------------------------

QUICK = prefs_for_preset(LoggingMode.QUICK, LoggingPreset.ALL)


def test_quick_mode_has_no_more_detail_but_still_sends_the_fields(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import EditCatalogPage

    html = to_xml(EditCatalogPage({"id": 1, "name": "Cola"}, prefs=QUICK))
    assert "data-more-detail=" not in html
    assert 'data-more-detail-hidden="true"' in html and 'name="barcode"' in html


def test_a_fruit_line_folds_its_ripeness_when_it_is_not_asked(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.rescue import RescueLine

    shown = to_xml(RescueLine("catalog", 1, "Banana", 120.0, is_fruit=True, prefs=SHOW_ALL))
    assert 'name="ripeness"' in shown and "data-more-detail" not in shown
    folded = to_xml(RescueLine("catalog", 1, "Banana", 120.0, is_fruit=True, prefs=NORMAL))
    assert folded.index("data-more-detail") < folded.index('name="ripeness"')
    # Not a fruit: one empty ripeness keeps the form's lists aligned.
    assert 'type="hidden" name="ripeness"' in to_xml(RescueLine("catalog", 2, "Bread", 40.0, prefs=NORMAL))


def test_diabot_drops_the_keys_of_hidden_fields_at_any_depth():
    from DayBetes_food.services.assistant_tools import without_hidden

    tool_input = {
        "grams": 80,
        "amount_method": "kitchen_scale",
        "cooking": "boiled",
        "foods": [{"food_id": 3, "ripeness": "ripe", "notes": "x"}],
    }
    assert without_hidden(SHOW_ALL, tool_input) == tool_input
    assert without_hidden(MINIMUM, tool_input) == {"grams": 80, "foods": [{"food_id": 3}]}
    assert without_hidden(NORMAL, tool_input)["foods"] == [{"food_id": 3, "notes": "x"}]


def test_diabot_is_told_what_the_user_does_not_log():
    from DayBetes_food.services.assistant import not_logged_line

    assert not_logged_line(SHOW_ALL) is None
    line = not_logged_line(NORMAL)
    assert "ripeness" in line and "eaten_time" not in line and "plates" not in line
    assert "plates" in not_logged_line(MINIMUM) and "amount_method" in not_logged_line(MINIMUM)


# --- the Food page of the quick mode ---------------------------------------


def _quick_body(**kwargs):
    from DayBetes_food.components.food.rescue import RescueBody

    return RescueBody("2026-01-01", "12:00", [], None, rough=True, my_meal_type=MealType.LUNCH, **kwargs)


def test_the_quick_page_opens_on_the_rough_meal_with_my_foods_last(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_quick import QuickFoodPage

    html = to_xml(QuickFoodPage(_quick_body(quick=True, inline=True), hide_cart=True))
    tabs = re.findall(r'data-rescue-tab="(\w+)"', html)
    assert tabs[0] == "rough" and tabs[-1] == "mine"
    assert re.search(r'aria-selected="true"[^>]*data-rescue-tab="rough"', html)
    assert 'data-rescue-inline="true"' in html and 'id="rescue_modal_body"' in html
    # On the page there is nothing to close or cancel.
    assert 'aria-label="Close"' not in html and ">Cancel<" not in html
    assert 'data-hide-cart="true"' in html
    assert 'data-hide-cart="true"' not in to_xml(QuickFoodPage(_quick_body(quick=True, inline=True), hide_cart=False))


def test_my_foods_logs_with_the_meal_type_of_the_time(app_config):
    from fasthtml.common import to_xml

    html = to_xml(_quick_body(quick=True, inline=True))
    assert 'name="kind" value="mine"' in html
    assert re.search(r'<option value="lunch" selected', html)


def test_the_pop_up_keeps_its_tabs_outside_the_quick_mode(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.rescue import RescueBody

    html = to_xml(RescueBody("2026-01-01", "12:00", []))
    assert re.findall(r'data-rescue-tab="(\w+)"', html) == ["rescue", "exercise", "drinks", "rough"]
    assert 'aria-label="Close"' in html


def test_the_food_tab_of_a_request():
    from DayBetes_food.domain.constants import SystemTag
    from DayBetes_food.routes.food.adding import _rescue_tab

    assert _rescue_tab("mine") is None
    assert _rescue_tab("") is SystemTag.RESCUE
    assert _rescue_tab("drinks") is SystemTag.DRINKS
    with pytest.raises(ValidationError):
        _rescue_tab("nonsense")


def test_an_offset_of_zero_is_not_something_the_user_said():
    # Every plate is born at offset 0: Minimum must not show it for that.
    assert not MINIMUM.shows(LoggingField.OFFSET, 0)
    assert MINIMUM.shows(LoggingField.OFFSET, 20)
    assert NORMAL.shows(LoggingField.OFFSET, 0)


def test_minimum_does_not_show_the_offset_of_a_new_plate(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.cart.cart_components import CartCard

    meal_time = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    event = _Fake(id=7, state=IntakeEventState.PLANNED, meal_time=meal_time, meal_type=MealType.LUNCH,
                  timezone_at_event="Europe/Madrid", is_rough=False)
    plate = _Fake(id=1, intake_event_id=7, offset_minutes=0)
    html = to_xml(CartCard(event, [], [plate], prefs=MINIMUM))
    fold = html.index('id="more_detail_event_7"')
    assert "plate_offset_1" not in html[:fold]


def test_without_plates_move_offers_no_new_plate(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.cart.cart_components import _MoveIngredientSelect

    plate, other = _Fake(id=1), _Fake(id=2)
    args = (plate, [plate, other], {2: "Second"}, 5, "k", "Rice", "#card")
    assert "+ New plate" in to_xml(_MoveIngredientSelect(*args))
    html = to_xml(_MoveIngredientSelect(*args, new_plate=False))
    assert "+ New plate" not in html and "Second" in html


def test_the_plate_selector_draws_only_the_options_it_is_given(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_list import PlateSelector

    assert "+ New plate" not in to_xml(PlateSelector([(1, "First"), (2, "Second")], selected_id=1))
    assert "+ New plate" in to_xml(PlateSelector([(1, "First"), (0, "+ New plate")], selected_id=1))
