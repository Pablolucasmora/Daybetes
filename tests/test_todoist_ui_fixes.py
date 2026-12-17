"""The To review banner that follows a review, the tappable body map of the
injection zones and what one serving weighs in a rescue line
(frontend_conventions.md §9.3, §9.6, §9.9). Rendering only, no database."""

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


def test_in_the_review_list_with_nothing_left_the_banner_says_so(components):
    food_list, _, _ = components
    view = food_list.FoodView(filter=food_list.FOOD_FILTER_REVIEW)
    html = to_xml(food_list.ReviewBanner(view, 0))
    assert "Nothing left to review" in html
    assert "0 foods" not in html


def test_every_zone_can_be_tapped_on_the_map(components):
    _, _, injection_zone = components
    from DayBetes_food.domain.constants import InjectionZone

    html = to_xml(injection_zone.InjectionZoneHotspots("m"))
    for zone in InjectionZone:
        assert f'data-zone-hit="{zone.value}"' in html
    assert "getElementById(&#39;m&#39;)" in html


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
