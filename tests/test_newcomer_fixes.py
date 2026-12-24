"""What a newcomer meets first (frontend_conventions.md §7.12, §9.2, §9.11,
§9.18): the kit and its check-in switch, the home page in Quick mode,
DiaBot's single carbs number and plain words. Rendering only, no database."""

import re
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from fasthtml.common import Div, to_xml

from DayBetes_food.domain.constants import AmountMethod, LoggingMode, MacrosSource, PortionOrigin
from DayBetes_food.domain.intake_plate import derive_plate_name

MORNING = datetime(2026, 12, 3, 8, 0)


def _menu_block(**kwargs) -> str:
    from DayBetes_food.components.menu.sections import quick_actions
    from DayBetes_food.components.study_log import check_in_due

    assert check_in_due(MORNING, False)
    with patch("DayBetes_food.components.menu.sections.local_now", lambda: MORNING):
        return to_xml(quick_actions(None, [], **kwargs))


def test_with_the_check_in_on_it_opens_by_itself_and_has_its_button():
    html = _menu_block(morning_check_in=True)
    assert "data-check-in-auto" in html
    assert ">Check-in<" in html
    assert "study_log_new_daily" in html


def test_with_the_check_in_off_there_is_no_button_no_pop_up_and_no_auto_open():
    html = _menu_block(morning_check_in=False)
    assert "data-check-in-auto" not in html
    assert ">Check-in<" not in html
    assert "study_log_new_daily" not in html
    # The other devices share out the row.
    assert "--tools:2" in html


def test_the_home_has_a_direct_way_to_each_quick_log():
    for mode in LoggingMode:
        html = _home(mode)
        assert 'hx-get="/food/rescue/form"' in html
        for kind in ("exercise", "snack", "drinks", "rough"):
            assert f"/food/rescue/form?kind={kind}" in html
        # Only Rescue and Rough are kept in memory (§12).
        assert html.count("data-rescue-preload") == 2
        # The ticket opens the cart: no floating button over the page (§14).
        assert 'data-hide-cart="true"' in html


def _pen(pen_id, brand, kind, pen_format=None):
    from DayBetes_food.domain.constants import PenFormat

    return SimpleNamespace(id=pen_id, brand_name=brand, insulin_type=kind, format=pen_format or PenFormat.PREFILLED_PEN,
                           remaining_units=140, remaining_is_estimate=False)


def test_a_pen_is_drawn_as_the_real_one():
    from DayBetes_food.components.pen_art import PenDrawing
    from DayBetes_food.domain.constants import InsulinType, PenFormat

    def drawn(*pen):
        return to_xml(PenDrawing(_pen(1, *pen)))

    assert "fiasp_flextouch.webp" in drawn("Fiasp", InsulinType.RAPID)
    assert "toujeo.webp" in drawn("Toujeo SoloStar", InsulinType.BASAL)
    other = drawn("Tresiba", InsulinType.BASAL)
    assert "plain_basal.svg" in other and ">Tresiba<" in other
    # A cartridge goes inside the smart pen; with no picture of its own, with its name.
    inside = drawn("Fiasp", InsulinType.RAPID, PenFormat.CARTRIDGE)
    assert "smart.webp" in inside and "cartridge_fiasp.webp" in inside
    named = drawn("Humalog", InsulinType.RAPID, PenFormat.CARTRIDGE)
    assert "smart.webp" in named and ">Humalog<" in named


def test_the_kit_has_the_usual_pen_of_each_type_and_the_form_every_open_one():
    from DayBetes_food.domain.constants import InsulinType

    pens = [_pen(1, "Fiasp", InsulinType.RAPID), _pen(2, "Toujeo", InsulinType.BASAL), _pen(3, "Humalog", InsulinType.RAPID)]
    usual = {InsulinType.RAPID: 3, InsulinType.BASAL: 2}
    html = _menu_block(pens=pens, usual_pens=usual, default_pen_id=2)
    opened = re.findall(r"dbOpenInjection\((?:'|&#x27;|&#39;)\w+(?:'|&#x27;|&#39;),(?:'|&#x27;|&#39;)(\d+)", html)
    assert opened == ["3", "2"]
    assert html.count("data-dose-pen=") == 4  # and the plain one, with none chosen
    assert html.count('name="units"') == 1
    # The basal of the day is missing: no tick yet.
    assert "Basal ✓" not in html
    assert "Basal ✓" in _menu_block(pens=pens, usual_pens=usual, default_pen_id=3)


def test_the_glucometer_is_beside_the_glucose_and_without_pens_the_kit_offers_one():
    html = _menu_block()
    assert html.index("glucose_strip_meter") < html.index("meal_ticket")
    assert "+ New pen" in html


def test_a_new_check_in_offers_dont_ask_me_again_and_a_correction_does_not():
    from DayBetes_food.components.alarm_clock import AlarmClockModal
    from DayBetes_food.components.settings.my_day_settings import MORNING_CHECK_IN_URL

    new = to_xml(AlarmClockModal("clock_new", MORNING, post_url="/log/daily", error_id="clock_new_error"))
    assert "Don&#x27;t ask me again" in new or "Don't ask me again" in new
    assert MORNING_CHECK_IN_URL in new
    assert '"enabled": "false"' in new.replace("&quot;", '"')
    editing = to_xml(
        AlarmClockModal("clock_edit", MORNING, post_url="/log/daily/1/update", error_id="e", delete_modal_id="del")
    )
    assert MORNING_CHECK_IN_URL not in editing


def test_the_settings_switch_asks_for_the_opposite_of_what_it_shows():
    from DayBetes_food.components.settings.my_day_settings import morning_check_in_row

    on = to_xml(morning_check_in_row(True)).replace("&quot;", '"')
    off = to_xml(morning_check_in_row(False)).replace("&quot;", '"')
    ticked = re.compile(r"<input[^>]*\schecked[\s>]")
    assert '"enabled": "false"' in on and ticked.search(on)
    assert '"enabled": "true"' in off and not ticked.search(off)


def _home(mode, latest_event=None) -> str:
    from DayBetes_food.components.menu.sections import quick_actions

    return to_xml(quick_actions(latest_event, [], logging_mode=mode))


def test_quick_mode_home_has_no_cart_ways_in_and_no_empty_current_meal():
    html = _home(LoggingMode.QUICK)
    assert "Log a meal" in html
    assert "Add to your meal" not in html
    assert "Current meal" not in html
    assert "/food/quick_add/form" not in html


def test_meals_mode_home_keeps_its_ways_in():
    html = _home(LoggingMode.MEALS)
    assert "Add to your meal" in html
    assert "Current meal" in html
    assert "Log a meal" not in html


def test_a_plate_name_drops_the_comma_of_a_ciqual_name():
    assert derive_plate_name(["Plátano, pulpa, cruda"]) == "Plátano"
    assert derive_plate_name(["Arroz, blanco, cocido", "Pechuga de pollo"]) == "Arroz, Pechuga"


def _portion(grams, carbs_100g, amount_method, macros_source):
    source = SimpleNamespace(name="Food", carbs_100g=carbs_100g, macros_source=macros_source, cooking_factor=None)
    return SimpleNamespace(
        origin=PortionOrigin.CATALOG,
        origin_id=1,
        amount=grams,
        amount_method=amount_method,
        is_cooked_weight=False,
        source=source,
        cooking=None,
        final_state=None,
        conservation=None,
    )


def test_diabot_shows_one_carbs_number_not_a_range():
    from DayBetes_food.components.assistant.assistant_page import _total_text

    guessed = _portion(100, 50, AmountMethod.EYEBALL, MacrosSource.AI_ESTIMATE)
    weighed = _portion(100, 20, AmountMethod.KITCHEN_SCALE, MacrosSource.LABEL)
    assert _total_text([guessed, weighed]) == "70 g"


def test_the_account_created_notice_is_not_an_error():
    from DayBetes_food.routes.auth_routes import ACCOUNT_CREATED_NOTICE, _form_shell

    response = _form_shell("Log in", "/auth/login/submit", "", "", "Log in", "", "", notice=ACCOUNT_CREATED_NOTICE)
    html = response.body.decode()
    assert ACCOUNT_CREATED_NOTICE in html
    assert "text-red-700" not in html
