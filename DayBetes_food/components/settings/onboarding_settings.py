"""What the welcome asked, kept in Settings > Meals (frontend_conventions.md
§9.28): how the user takes insulin and whether new foods are checked before
use. Each touch saves at once; the answer is the block read again (§6)."""

import json

from fasthtml.common import Div, Input, Label, P, Span

from DayBetes_food.components.cart.cart_components import PillRadio
from DayBetes_food.components.cart.cart_shared import CHECKBOX_CLS, check_icon
from DayBetes_food.components.welcome import INSULIN_CHOICES
from DayBetes_food.domain.constants import InsulinMethod

ONBOARDING_SETTINGS_ID = "settings_meals_onboarding"
INSULIN_METHOD_URL = "/settings/meals/insulin_method"
FOOD_REVIEW_URL = "/settings/meals/food_review"


def onboarding_settings_block(insulin_method: InsulinMethod | None, reviews: bool):
    """`insulin_method` not said shows as pens, as the app treats it; `reviews`
    is the rule in force (the user's word or the level's default)."""
    shown = insulin_method or InsulinMethod.PENS
    box_id = f"{ONBOARDING_SETTINGS_ID}_review"
    return Div(
        P("How you take insulin", cls="web_section_label"),
        Div(
            *[
                PillRadio(
                    "insulin_method",
                    method.value,
                    label,
                    method is shown,
                    hx_post=INSULIN_METHOD_URL,
                    hx_trigger="change",
                    hx_target=f"#{ONBOARDING_SETTINGS_ID}",
                    hx_swap="outerHTML",
                )
                for method, label, *_rest in INSULIN_CHOICES
            ],
            role="radiogroup",
            aria_label="How you take insulin",
            cls="flex flex-wrap gap-2",
        ),
        P("With no insulin, meals never turn insulin on by themselves.", cls="text-xs text-gray-600"),
        Label(
            Div(
                Span("Check new foods", cls="text-sm font-semibold text-stone-900"),
                Span(
                    "A food from a food table or from DiaBot shows its values first. "
                    "Off, it goes straight into your foods.",
                    cls="text-xs text-muted",
                ),
                cls="flex flex-col text-left",
            ),
            Div(
                Input(
                    type="checkbox",
                    id=box_id,
                    checked=reviews,
                    aria_label="Check new foods",
                    cls=CHECKBOX_CLS,
                    hx_post=FOOD_REVIEW_URL,
                    # The state it asks for, so repeating a request never undoes it (§9.3.2).
                    hx_vals=json.dumps({"review": "no" if reviews else "yes"}),
                    hx_trigger="change",
                    hx_target=f"#{ONBOARDING_SETTINGS_ID}",
                    hx_swap="outerHTML",
                ),
                check_icon(),
                cls="relative flex items-center",
            ),
            **{"for": box_id},
            cls="mt-2 flex items-center justify-between gap-3 cursor-pointer",
        ),
        id=ONBOARDING_SETTINGS_ID,
        cls="web_container w-full flex flex-col gap-2 p-4",
    )
