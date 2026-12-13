"""The welcome and what it decides (frontend_conventions.md §9.28,
code_conventions.md §11.2.23): the level, insulin and the review of new foods,
and the external results used without review. Rules and rendering only, no
database."""

import json
import re
from types import SimpleNamespace

import pytest
from fasthtml.common import to_xml

from DayBetes_food.domain.constants import InsulinMethod, LoggingMode, LoggingPreset, WelcomeLevel
from DayBetes_food.domain.logging_fields import LoggingPrefs
from DayBetes_food.domain.onboarding import (
    SKIPPED_LEVEL,
    default_food_review,
    parse_welcome_answers,
    prefs_for_level,
    reviews_new_foods,
    takes_insulin,
)
from DayBetes_food.errors import ValidationError


@pytest.mark.parametrize(
    ("level", "mode", "preset"),
    [
        (WelcomeLevel.QUICK, LoggingMode.QUICK, LoggingPreset.MINIMUM),
        (WelcomeLevel.MEALS_BASIC, LoggingMode.MEALS, LoggingPreset.MINIMUM),
        (WelcomeLevel.MEALS_FULL, LoggingMode.MEALS, LoggingPreset.ALL),
    ],
)
def test_each_level_is_a_mode_and_a_preset(level, mode, preset):
    prefs = prefs_for_level(level)
    assert (prefs.mode, prefs.preset, prefs.fields) == (mode, preset, None)


def test_skipping_takes_the_lightest_level():
    assert SKIPPED_LEVEL is WelcomeLevel.QUICK


@pytest.mark.parametrize(
    ("level", "reviews"),
    [(WelcomeLevel.QUICK, False), (WelcomeLevel.MEALS_BASIC, False), (WelcomeLevel.MEALS_FULL, True)],
)
def test_only_the_full_level_reviews_new_foods_by_default(level, reviews):
    assert default_food_review(prefs_for_level(level)) is reviews


def test_the_users_word_wins_over_the_level():
    quick = prefs_for_level(WelcomeLevel.QUICK)
    full = prefs_for_level(WelcomeLevel.MEALS_FULL)
    assert reviews_new_foods(True, quick) is True
    assert reviews_new_foods(False, full) is False
    assert reviews_new_foods(None, LoggingPrefs(LoggingMode.MEALS, LoggingPreset.NORMAL)) is True


def test_not_said_is_pens_and_only_none_takes_no_insulin():
    assert takes_insulin(None) and takes_insulin(InsulinMethod.PUMP)
    assert not takes_insulin(InsulinMethod.NONE)


def test_the_three_answers_are_parsed():
    answers = parse_welcome_answers("meals_basic", "none", "no")
    assert answers.level is WelcomeLevel.MEALS_BASIC
    assert answers.insulin_method is InsulinMethod.NONE
    assert answers.food_review is False
    assert answers.prefs.mode is LoggingMode.MEALS


def test_every_answer_may_be_left_empty():
    answers = parse_welcome_answers("", "", "")
    assert (answers.level, answers.insulin_method, answers.food_review) == (None, None, None)
    # An empty level is the lightest one, as skipping.
    assert answers.prefs == prefs_for_level(SKIPPED_LEVEL)


@pytest.mark.parametrize(
    ("level", "method", "review", "field"),
    [("lots", "", "", "level"), ("", "syringe", "", "insulin_method"), ("", "", "maybe", "food_review")],
)
def test_an_unknown_answer_is_an_error(level, method, review, field):
    with pytest.raises(ValidationError) as caught:
        parse_welcome_answers(level, method, review)
    assert field in caught.value.fields


def test_the_welcome_asks_three_questions_explains_the_review_and_can_be_skipped():
    from DayBetes_food.components.welcome import WelcomePage

    html = to_xml(WelcomePage("newcomer"))
    assert "Hi newcomer, I&#x27;m DiaBot." in html or "Hi newcomer, I'm DiaBot." in html
    assert "required" not in html
    for name in ("level", "insulin_method", "food_review"):
        assert f'data-welcome-clear="{name}"' in html
    for name in ("level", "insulin_method", "food_review"):
        assert f'name="{name}"' in html
    assert "banana" in html
    assert 'hx-post="/welcome"' in html
    assert 'hx-post="/welcome/skip"' in html


def test_the_welcome_comes_whole_with_the_steps_its_chat_plays():
    """The page is all there without the script; welcome.js plays the steps in
    order and waits on each question, which can be skipped on its own."""
    from DayBetes_food.components.welcome import WelcomePage

    html = to_xml(WelcomePage("newcomer"))
    assert "data-welcome-page" in html
    assert "data-flow" not in html
    assert "data-shown" not in html
    # Three greeting bubbles, three questions, the example and DiaBot at the end.
    assert html.count('data-step="say"') == 8
    assert html.count('data-step="choices"') == 3
    assert html.count('data-step="block"') == 1
    for name in ("level", "insulin_method", "food_review"):
        assert f'data-question="{name}"' in html
        assert f'data-welcome-next="{name}"' in html
    assert "<template data-welcome-typing" in html


def test_the_settings_block_shows_the_method_and_the_review_in_force():
    from DayBetes_food.components.settings.onboarding_settings import onboarding_settings_block

    html = to_xml(onboarding_settings_block(None, False))
    # Not said shows as pens, the way the app treats it.
    assert re.search(r'<input[^>]*value="pens"[^>]*\schecked[\s>]', html)
    assert re.search(r'name="insulin_method"', html)
    box = re.search(r'<input[^>]*type="checkbox"[^>]*>', html).group(0)
    assert not re.search(r"\schecked[\s>]", box)
    # The box asks for the opposite state, so repeating the request never undoes it.
    assert "&quot;yes&quot;" in box or '"yes"' in box


def _ciqual_food(**overrides):
    values = dict(
        code=13001,
        name_es="Plátano",
        name_en="Banana",
        category_hint="fruits",
        subtype="plátano",
        calories_100g=90.0,
        carbs_100g=20.0,
        sugars_100g=15.0,
        fats_100g=0.3,
        saturated_100g=0.1,
        proteins_100g=1.1,
        fiber_100g=2.0,
        alcohol=None,
        carbs_confidence="A",
        fats_confidence="A",
        proteins_confidence="A",
        value_notes=None,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def test_without_review_an_external_result_posts_to_create_it():
    from DayBetes_food.components.food.food_list import ciqual_food_cards

    direct = to_xml(ciqual_food_cards([_ciqual_food()], direct=True)[0])
    assert 'hx-post="/food/create/catalog/direct"' in direct
    assert "13001" in direct
    assert "/food/create/catalog/form" not in direct


def test_with_review_an_external_result_opens_its_form():
    from DayBetes_food.components.food.food_list import off_product_cards

    product = SimpleNamespace(code="3017620422003", name="Spread", brand="Brand", carbs_100g=57.0, fats_100g=31.0, proteins_100g=6.0)
    html = to_xml(off_product_cards([product])[0])
    assert 'hx-get="/food/create/catalog/form?barcode=3017620422003"' in html
    assert "hx-post" not in html


def test_the_category_picker_is_one_tap_per_category():
    from DayBetes_food.components.food.direct_food import DirectCategoryPicker
    from DayBetes_food.domain.constants import FoodCategory

    html = to_xml(DirectCategoryPicker("Mystery bar", {"barcode": "123"}))
    assert html.count('hx-post="/food/create/catalog/direct"') == len(FoodCategory)
    vals = re.findall(r"""hx-vals=(?:'([^']+)'|"([^"]+)")""", html)
    chosen = {json.loads((single or double).replace("&quot;", '"'))["category"] for single, double in vals}
    assert chosen == {c.value for c in FoodCategory}


def test_diabot_reviews_its_foods_unless_told_otherwise():
    from DayBetes_food.services.assistant_tools import ToolContext

    assert ToolContext(None, 1, None, None).review_new_foods is True
