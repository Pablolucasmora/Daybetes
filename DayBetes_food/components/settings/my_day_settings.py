"""The morning check-in switch of Settings (frontend_conventions.md §9.18).
A touch saves at once and the answer is the row read again (§6)."""

import json

from fasthtml.common import Div, Input, Label, P, Span

from DayBetes_food.components.cart.cart_shared import CHECKBOX_CLS, check_icon

MORNING_CHECK_IN_URL = "/settings/morning_check_in"
MORNING_CHECK_IN_ROW_ID = "settings_morning_check_in"


def morning_check_in_row(enabled: bool):
    return Label(
        Div(
            Span("Morning check-in", cls="text-sm font-semibold text-stone-900"),
            Span("How you slept, in the kit of the home page. It opens by itself each morning.", cls="text-xs text-muted"),
            cls="flex flex-col text-left",
        ),
        Div(
            Input(
                type="checkbox",
                id=f"{MORNING_CHECK_IN_ROW_ID}_box",
                checked=enabled,
                aria_label="Morning check-in",
                cls=CHECKBOX_CLS,
                hx_post=MORNING_CHECK_IN_URL,
                # The state it asks for, so repeating a request never undoes it (§9.3.2).
                hx_vals=json.dumps({"enabled": "false" if enabled else "true"}),
                hx_trigger="change",
                hx_target=f"#{MORNING_CHECK_IN_ROW_ID}",
                hx_swap="outerHTML",
            ),
            check_icon(),
            cls="relative flex items-center",
        ),
        id=MORNING_CHECK_IN_ROW_ID,
        **{"for": f"{MORNING_CHECK_IN_ROW_ID}_box"},
        cls="web_button food_entry flex items-center justify-between gap-3 cursor-pointer",
    )
