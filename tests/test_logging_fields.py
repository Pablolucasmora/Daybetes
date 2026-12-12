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
