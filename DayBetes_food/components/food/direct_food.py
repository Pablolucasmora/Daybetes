"""A food from Ciqual or Open Food Facts used without review (frontend_conventions.md
§9.28): the card asks to create it at once, and only a food without a category
stops here, for one tap."""

import json

from fasthtml.common import H1, Button, Div, P

from DayBetes_food.domain.constants import FoodCategory

DIRECT_CREATE_URL = "/food/create/catalog/direct"


def direct_create_attrs(source_vals: dict) -> dict:
    """What an external result card carries instead of opening the form."""
    return {
        "hx_post": DIRECT_CREATE_URL,
        "hx_vals": json.dumps(source_vals),
        "hx_target": "#main_content",
        "hx_swap": "innerHTML",
    }


def category_label(category: FoodCategory) -> str:
    return category.value.replace("_", " ").capitalize()


def DirectCategoryPicker(name: str, source_vals: dict):
    return Div(
        H1(name, cls="text-xl font-bold text-stone-900 text-center"),
        P("Which group is it? One tap and it goes into your foods.", cls="text-sm text-gray-600 text-center"),
        Div(
            *[
                Button(
                    category_label(category),
                    type="button",
                    cls="web_button rounded-full px-3 py-2 text-sm font-medium",
                    **direct_create_attrs({**source_vals, "category": category.value}),
                )
                for category in FoodCategory
            ],
            cls="flex flex-wrap justify-center gap-2",
        ),
        data_hide_cart="true",
        cls="w-xs md:w-md mx-auto flex flex-col items-center gap-4 pt-6 pb-40",
    )
