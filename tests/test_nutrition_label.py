"""The create pages as a nutrition label (frontend_conventions.md §9.1): the
label posts only the smart-macros text, which the server parses as before."""

import re
from pathlib import Path

import pytest

from DayBetes_food.domain.nutrition import parse_smart_macros

ROOT = Path(__file__).resolve().parents[1]


PREFILL = {
    "calories_100g": 120,
    "carbs_100g": 4.5,
    "sugars_100g": 4.5,
    "fiber_100g": 0,
    "proteins_100g": 9,
    "fats_100g": 10,
    "saturated_100g": 6.5,
}


def test_the_text_of_a_prefill_reads_back_as_the_same_values(app_config):
    from DayBetes_food.components.food.food_label import smart_text

    parsed = parse_smart_macros(smart_text(PREFILL))
    assert parsed == {field: float(value) for field, value in PREFILL.items()}


def test_the_script_writes_the_same_words_the_server_reads(app_config):
    """nutrition_label.js composes the text with its own word per field."""
    from DayBetes_food.components.food.food_label import _SMART_WORDS

    script = (ROOT / "DayBetes_food/static/js/nutrition_label.js").read_text()
    for field, word in _SMART_WORDS.items():
        assert re.search(rf'{field}: "{word}"', script), field
        assert parse_smart_macros(f"3 {word}")[field] == 3.0


@pytest.mark.parametrize("page", ["catalog", "manual", "quick"])
def test_the_label_posts_only_the_smart_macros_text(app_config, page):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food import food_forms

    builders = {
        "catalog": lambda: food_forms.CreateCatalogPage(["Hacendado"], ["yogurt"], prefill=PREFILL),
        "manual": lambda: food_forms.CreateManualPage(["stew"], ["grandma"]),
        "quick": lambda: food_forms.QuickAddPage([], [], None, ["Casa Pepe"]),
    }
    html = to_xml(builders[page]())
    assert html.count(f'name="{page}_smart_macros_raw"') == 1
    # The values of the label have no name of their own.
    assert html.count("data-label-macro=") == 7
    for field in PREFILL:
        assert f'name="{field}"' not in html
    assert "data-label-mode=\"fields\"" in html and "data-label-mode=\"type\"" in html


def test_a_prefill_shows_on_the_label_and_in_its_text(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import CreateCatalogPage

    html = to_xml(CreateCatalogPage(prefill=PREFILL))
    assert 'value="4.5 hc' in html or "4.5 hc" in html
    assert re.search(r'value="6.5"[^>]*data-label-macro="saturated_100g"|data-label-macro="saturated_100g"[^>]*value="6.5"', html)


def test_an_inline_choice_keeps_not_said_apart_and_can_have_no_empty(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_label import InlineSelect

    with_empty = to_xml(InlineSelect("amount_method", [("eyeball", "by eye")], "", empty="how measured?"))
    assert "how measured?" in with_empty and 'value=""' in with_empty
    always = to_xml(InlineSelect("nutrient_mode", [("per_100g", "per 100 g"), ("portion_total", "in one serving")], "", empty=None))
    assert 'value=""' not in always
    assert ">per 100 g</span>" in always


def test_quick_add_keeps_the_meal_selector_out_of_its_form(app_config):
    """Its New Meal input has its own post (frontend §7.7)."""
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import QuickAddPage

    html = to_xml(QuickAddPage([], [], None))
    form = html[html.index("<form"): html.index("</form>")]
    assert 'id="meal_selector"' not in form
    assert 'id="meal_selector"' in html
    assert 'hx-include="#meal_selector, #plate_selector"' in form


def test_the_recipe_page_posts_the_same_fields_in_the_new_language(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import CreateRecipePage

    html = to_xml(CreateRecipePage())
    for name in ("name", "meal_type", "servings", "notes", "favorite"):
        assert f'name="{name}"' in html, name
    assert html.count('name="extra_meal_types"') >= 2
    assert "inline_toggle" in html and "which meal?" in html


def test_food_and_dish_say_how_sure_next_to_where_values_come_from(app_config):
    """Quick add keeps no confidence: its foot only says where they come from."""
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import CreateCatalogPage, CreateManualPage, QuickAddPage

    for page in (CreateCatalogPage(), CreateManualPage()):
        html = to_xml(page)
        foot = html[html.index("Values from"):]
        assert 'name="macros_confidence"' in foot[: foot.index("</details>") if "</details>" in foot else None]
        assert html.count('name="macros_confidence"') == 1
    assert 'name="macros_confidence"' not in to_xml(QuickAddPage([], [], None))


def _catalog_entry(**fields):
    entry = {
        "entry_type": "catalog", "id": 9, "name": "Greek yogurt", "brand": "Hacendado", "category": "dairy",
        "subtype": "yogurt", "default_portion": 125.0, "carbs_100g": 4.5, "proteins_100g": 9.0,
        "caffeine": None, "alcohol": 0.0, "macros_source": "label", "macros_confidence": 2, "needs_review": False,
    }
    entry.update(fields)
    return entry


def test_the_food_edit_page_is_the_label_posting_each_nutrient(app_config):
    """The edit route reads every nutrient by its name (frontend §9.1)."""
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import EditCatalogPage

    html = to_xml(EditCatalogPage(_catalog_entry()))
    assert "data-nutrition-label" in html
    for field in PREFILL:
        assert f'name="{field}"' in html, field
    assert 'name="catalog_smart_macros_raw"' not in html
    # A stored 125.0 reads 125; a stored 0 is a value, not empty.
    assert 'value="125"' in html and 'value="125.0"' not in html
    assert re.search(r'name="alcohol"[^>]*value="0"|value="0"[^>]*name="alcohol"', html)


def test_the_dish_edit_page_converts_its_values_with_the_mode(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import EditManualPage

    entry = {"entry_type": "manual_intake", "id": 4, "name": "Stew", "carbs_100g": 12.0, "needs_review": False}
    html = to_xml(EditManualPage(entry))
    assert 'data-manual-convert="true"' in html
    assert html.count('data-nutrient-field="true"') == 9  # seven nutrients, caffeine and alcohol
    assert 'data-manual-mode="true"' in html


def test_the_recipe_edit_page_keeps_its_fields(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import EditRecipePage

    entry = {"id": 2, "name": "Lentils", "meal_type": "lunch", "extra_meal_types": ["dinner"], "notes": "", "servings": 4}
    html = to_xml(EditRecipePage(entry))
    assert re.search(r'value="dinner"[^>]*checked|checked[^>]*value="dinner"', html)
    assert 'name="servings"' in html and 'value="4"' in html


def test_the_label_opens_in_the_users_mode(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_forms import QuickAddPage
    from DayBetes_food.domain.constants import LabelMode

    assert 'data-mode-default="type"' in to_xml(QuickAddPage([], [], None, label_mode=LabelMode.TYPE))
    assert 'data-mode-default="fields"' in to_xml(QuickAddPage([], [], None))


def test_the_detail_label_shows_per_100_g_and_the_amount(app_config):
    """Macros summary of a food's page (frontend §9.4): both columns, unknown as a dash."""
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_detail import DetailNutritionLabel

    html = to_xml(DetailNutritionLabel({"carbs_100g": 4.5, "fiber_100g": None, "caffeine": 12.0}, 200.0, label_id="x_macros"))
    assert "4,5 g" in html and "9,0 g" in html
    assert 'data-detail-macro-key="carbs_100g"' in html and 'data-per100="4.500000"' in html
    assert "in 200 g" in html and "24,0 mg" in html
    assert html.count("—") == 2
    # Keys not in per100 (a recipe has no caffeine) are not drawn.
    assert "Alcohol" not in html


def test_the_rare_actions_of_a_food_page_live_in_its_menu(app_config):
    """Edit, copy, publish and archive in the ⋯ menu; Log at the bottom (frontend §9.4)."""
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_detail import FoodDetailPage

    entry = {"entry_type": "catalog", "id": 9, "name": "Greek yogurt", "created_by": 1}
    summary = {"subtitle": "", "default_amount_g": 125.0, "per100": {"carbs_100g": 4.5}, "info_rows": []}
    html = to_xml(FoodDetailPage(1, "catalog", entry, summary, can_publish=True, can_archive=True))
    menu = html[html.index("data-detail-menu"): html.index("</details>")]
    for label in ("Edit food", "Make a copy", "Publish", "Archive food"):
        assert label in menu, label
    assert html.count("Make a copy</button>") == 1
    assert "delete.svg" not in html
    reader = to_xml(FoodDetailPage(1, "catalog", entry, summary, can_edit=False, can_archive=False))
    menu = reader[reader.index("data-detail-menu"): reader.index("</details>")]
    assert "Make a copy" in menu and "Edit food" not in menu and "Archive" not in menu
