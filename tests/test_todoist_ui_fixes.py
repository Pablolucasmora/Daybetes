"""The To review banner that follows a review, the injection zone chosen on the
body map alone and what one serving weighs in a rescue line
(frontend_conventions.md §9.3, §9.6, §9.9). Rendering only, no database."""

from pathlib import Path

import pytest
from fasthtml.common import to_xml


@pytest.fixture
def components(app_config):
    from DayBetes_food.components.food import food_list, rescue
    from DayBetes_food.components import injection_zone

    return food_list, rescue, injection_zone


def test_the_banner_asks_for_itself_again_when_a_review_changes(components):
    food_list, _, _ = components
    html = to_xml(food_list.ReviewBannerSlot(food_list.FoodView(), 2))
    assert 'hx-get="/food/review_banner"' in html
    assert "dbReviewChanged from:body" in html
    assert "2 foods to review" in html


def test_an_empty_slot_draws_no_banner(components):
    food_list, _, _ = components
    assert "to review" not in to_xml(food_list.ReviewBannerSlot(food_list.FoodView(), 0)).lower()


def test_with_nothing_left_the_banner_goes_even_in_the_review_list(components):
    food_list, _, _ = components
    view = food_list.FoodView(filter=food_list.FOOD_FILTER_REVIEW)
    assert food_list.ReviewBanner(view, 0) is None


def test_saving_a_food_or_dish_tells_the_dot_and_the_banner():
    source = open("DayBetes_food/routes/food/entries.py").read()
    for route in ('@rt("/food/edit/catalog/{entry_id}")', '@rt("/food/edit/manual_intake/{manual_intake_id}")'):
        body = source[source.index(route):]
        body = body[: body.index("\n    @rt(", 1)] if "\n    @rt(" in body[1:] else body
        assert '"HX-Trigger": "dbReviewChanged"' in body


def test_every_zone_is_chosen_on_the_map_alone(components):
    _, _, injection_zone = components
    from DayBetes_food.domain.constants import InjectionZone

    html = to_xml(injection_zone.InjectionZonePicker())
    for zone in InjectionZone:
        # One button per zone, even for those drawn twice.
        assert html.count(f'data-zone="{zone.value}" ') == len(injection_zone.INJECTION_ZONE_HOTSPOTS[zone])
        assert html.count(f'aria-label="{injection_zone.injection_zone_label(zone)}"') == 1
    assert "<button" not in html
    assert 'name="zone" value=""' in html
    assert "Tap where you injected" in html


def test_a_marked_zone_says_which_and_how_to_clear_it(components):
    _, _, injection_zone = components
    from DayBetes_food.domain.constants import InjectionZone

    html = to_xml(injection_zone.InjectionZonePicker(InjectionZone.LEFT_ARM))
    assert "Left arm · tap again to clear" in html
    assert 'name="zone" value="left_arm"' in html
    assert html.count('aria-pressed="true"') == 1
    assert "injection_zones_left_arm" in html


def test_the_hotspots_stay_inside_the_map_and_apart(components):
    _, _, injection_zone = components
    width, height = injection_zone.INJECTION_ZONE_MAP_SIZE
    boxes = [box for boxes in injection_zone.INJECTION_ZONE_HOTSPOTS.values() for box in boxes]
    for x, y, w, h in boxes:
        assert 0 <= x and x + w <= width and 0 <= y and y + h <= height
    for i, (x1, y1, w1, h1) in enumerate(boxes):
        for x2, y2, w2, h2 in boxes[i + 1:]:
            overlap = x1 < x2 + w2 and x2 < x1 + w1 and y1 < y2 + h2 and y2 < y1 + h1
            assert not overlap


def test_a_rescue_line_says_what_one_serving_weighs(components):
    _, rescue, _ = components
    assert "1 serving = 40 g" in to_xml(rescue.RescueLine("catalog", 1, "Gel", 40.0))
    assert "1 serving = 12.5 g" in to_xml(rescue.RescueLine("catalog", 1, "Gel", 12.5))


def test_without_a_serving_the_line_says_nothing_of_it(components):
    _, rescue, _ = components
    assert "serving =" not in to_xml(rescue.RescueLine("catalog", 1, "Juice", None))


def test_every_unit_of_a_rescue_line_carries_its_grams(components):
    _, rescue, _ = components
    html = to_xml(rescue.RescueLine("catalog", 1, "Gel", 40.0))
    for unit, factor in (("portion", "40"), ("g", "1"), ("oz", "28.3495231"), ("lb", "453.59237")):
        assert f'value="{unit}"' in html and f'data-factor="{factor}"' in html
    assert 'data-amount-convert="true"' in html and 'data-amount-row="true"' in html
    assert 'value="portion"' not in to_xml(rescue.RescueLine("catalog", 1, "Juice", None))


def test_saving_the_last_one_to_review_goes_back_to_food(monkeypatch):
    import inspect
    from DayBetes_food.routes.food import entries

    source = inspect.getsource(entries)
    assert source.count("redirect = _saved_redirect(connection, int(user_id), return_to,") == 2
    helper = source[source.index("def _saved_redirect"):]
    helper = helper[: helper.index("\n\n")]
    assert 'EDIT_RETURN_REVIEW and not count_needs_review(connection, user_id)' in helper
    assert 'return "/food"' in helper


def test_the_chat_title_is_cut_inside_its_pill():
    """`items-start` sizes each line by its text: without max-w-full it ran out."""
    from DayBetes_food.components.assistant.assistant_page import MealBar

    html = to_xml(MealBar(None, [], title="Cena larga de domingo en casa de los abuelos"))
    assert '<span class="max-w-full truncate leading-tight">Cena larga' in html


def test_the_whole_chat_page_draws_its_title(app_config):
    """Opening a chat lost its title until the next message repainted the bar."""
    from DayBetes_food.components.assistant.assistant_page import AssistantPage

    assert "Cena de domingo" in to_xml(AssistantPage(None, [], 1, [], None, title="Cena de domingo"))


def test_only_what_floats_blurs_what_is_behind():
    # Phones pay the blur per element while scrolling (frontend §8).
    css = Path("DayBetes_food/static/css/output.css").read_text()
    rule = css.split(".web_container, .web_button {", 1)[1].split("}", 1)[0]
    assert "backdrop-filter: none" in rule
    assert "isolation: isolate" in rule
    floating = Path("DayBetes_food/components/ui.py").read_text()
    assert floating.count("web_container web_glass_floating") == 2
    assert "web_button web_glass_floating" in Path("DayBetes_food/components/menu/layout.py").read_text()


def test_a_drifting_finger_on_a_control_is_still_a_tap():
    """iOS gives no click once the swipe cancels the touch, so the gesture
    gives it, and the page does not move until it is a swipe (§13)."""
    script = Path("DayBetes_food/static/js/swipe_nav.js").read_text()

    move = script.split("function onMove(event)")[1].split("function onEnd(event)")[0]
    assert move.index("if (Math.abs(gesture.dx) < gesture.slack) return;") < move.index("follow(")
    end = script.split("function onEnd(event)")[1].split("function bind()")[0]
    assert end.index("tap(g);") < end.index("goToPreview(")
    # Without it, a browser that gives its own click would make it two.
    assert "event.preventDefault()" in end.split("tap(g);")[0]
    assert 'addEventListener("touchend", onEnd, { passive: false })' in script


def test_small_buttons_answer_beyond_their_edge():
    from DayBetes_food.components.guide import GuideHelpButton

    assert "tap_area" in to_xml(GuideHelpButton("cooking", "Cooking"))
    styles = Path("DayBetes_food/static/css/input.css").read_text()
    assert "inset: -10px" in styles.split(".tap_area::after")[1].split("}")[0]


def test_food_is_come_back_to_where_it_was_left():
    """§5: Back, the swipe and the cart return to the height of the list, and
    the browser does not put its own back over it."""
    scripts = Path("DayBetes_food/static/js")
    food = (scripts / "food_view.js").read_text()

    # Taken in the capture phase, before navigation.js goes to the top.
    remember = food.split('document.addEventListener("htmx:beforeSwap"')[1]
    assert "rememberScroll();\n  }, true);" in remember
    assert 'addEventListener("db:page-left", rememberScroll)' in food
    assert 'new CustomEvent("db:page-left")' in (scripts / "navigation.js").read_text()
    assert "window.dbFoodScroll(target.url)" in (scripts / "swipe_nav.js").read_text()
    cart = (scripts / "cart_button.js").read_text()
    assert "window.dbFoodScroll(url)" in cart
    assert "[data-food-view]" in cart.split("function syncRestoration()")[1].split("}")[0]


def test_htmx_is_told_the_page_of_a_full_load():
    """Otherwise it keeps that page under the path of the one before it, and
    Back shows the wrong page."""
    script = Path("DayBetes_food/static/js/navigation.js").read_text()
    assert "\n  setCurrent(here());\n" in script
