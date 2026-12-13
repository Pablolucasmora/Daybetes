"""`Splash buttons` in Settings > Meals (frontend_conventions.md §9.21): the oils
and dressings the cart adds to a plate with one tap (code_conventions.md
§11.2.24). Every change saves at once and the answer is this block read again
(§6), so it always shows what is stored."""

import json

from fasthtml.common import Button, Div, Img, Input, Label, P, Span

from DayBetes_food.domain.splash_button import (
    SPLASH_BUTTON_AMOUNT_RANGE,
    SPLASH_BUTTON_DEFAULT_GRAMS,
    SPLASH_BUTTONS_MAX,
    SplashButtonRead,
)

SPLASH_SETTINGS_ID = "settings_meals_splash"
_TARGET = {"hx_target": f"#{SPLASH_SETTINGS_ID}", "hx_swap": "outerHTML"}
_GRAMS_ID = f"{SPLASH_SETTINGS_ID}_grams"
_RESULTS_ID = f"{SPLASH_SETTINGS_ID}_results"
_INPUT_CLS = "web_input w-20 rounded-lg border border-white px-2 py-1 text-sm text-center"
_ROW_CLS = (
    "w-full flex items-center justify-between gap-2 rounded-xl bg-surface px-3 py-2 "
    "text-left cursor-pointer active:scale-[0.99] transition"
)


def _grams_attrs() -> dict:
    return {
        "type": "number",
        "min": "0",
        "max": f"{SPLASH_BUTTON_AMOUNT_RANGE.maximum:g}",
        "step": "any",
        "inputmode": "decimal",
        "required": True,
        "cls": _INPUT_CLS,
    }


def _button_row(button: SplashButtonRead):
    field_id = f"{SPLASH_SETTINGS_ID}_amount_{button.id}"
    return Div(
        Div(
            Span(button.name, cls="text-sm font-semibold text-gray-900 min-w-0 break-words"),
            # Kept so it can be removed; the cart no longer offers it.
            Span("No longer in your foods", cls="text-xs text-muted") if not button.available else None,
            cls="flex flex-col min-w-0 flex-1",
        ),
        Input(
            id=field_id,
            name="amount_g",
            value=f"{button.amount_g:g}",
            aria_label=f"Grams of {button.name}",
            hx_post=f"/settings/meals/splash/{button.id}/amount",
            hx_trigger="change",
            **_TARGET,
            **_grams_attrs(),
        ),
        Span("g", cls="text-sm"),
        Button(
            Img(src="/images/content/dismiss.svg", alt="", cls="w-5 h-5"),
            type="button",
            aria_label=f"Remove {button.name}",
            title="Remove",
            cls="w-8 h-8 shrink-0 rounded-full flex items-center justify-center bg-transparent "
            "hover:bg-control cursor-pointer transition-colors active:scale-95",
            hx_post=f"/settings/meals/splash/{button.id}/delete",
            **_TARGET,
        ),
        cls="flex items-center gap-2",
    )


def _add_form():
    """Grams first, then the food: touching a result adds it with those grams."""
    return Div(
        Div(
            Label("New button with", **{"for": _GRAMS_ID}),
            Input(
                id=_GRAMS_ID,
                name="amount_g",
                value=str(SPLASH_BUTTON_DEFAULT_GRAMS),
                aria_label="Grams of the new splash button",
                **_grams_attrs(),
            ),
            Span("g of"),
            cls="flex flex-wrap items-center gap-2 text-sm",
        ),
        Input(
            type="search",
            name="q",
            placeholder="Search one of your foods",
            autocomplete="off",
            aria_label="Search the food of the new splash button",
            cls="web_input w-full rounded-lg border border-white px-3 py-2 text-sm",
            hx_get="/settings/meals/splash/options",
            hx_trigger="input changed delay:300ms, search",
            hx_target=f"#{_RESULTS_ID}",
            hx_swap="innerHTML",
            hx_sync="this:replace",
            onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}",
        ),
        Div(id=_RESULTS_ID, cls="max-h-64 overflow-y-auto flex flex-col gap-1.5"),
        cls="flex flex-col gap-2",
    )


def splash_settings_block(buttons):
    """The user's splash buttons in their order and, while there is room, the form
    to add one."""
    return Div(
        P("Splash buttons", cls="web_section_label"),
        P(
            "Oils and dressings you add to a plate with one tap, from its card in "
            f"the cart. Up to {SPLASH_BUTTONS_MAX}. DiaBot also uses these grams when "
            "you say a food was made with that oil.",
            cls="text-xs text-gray-600",
        ),
        Div(*[_button_row(button) for button in buttons], cls="flex flex-col gap-2") if buttons else None,
        _add_form() if len(buttons) < SPLASH_BUTTONS_MAX else P(
            f"You have {SPLASH_BUTTONS_MAX} buttons. Remove one to add another.", cls="text-xs text-gray-600"
        ),
        id=SPLASH_SETTINGS_ID,
        cls="web_container w-full flex flex-col gap-2 p-4",
    )


def splash_food_options(rows, searching: bool):
    """The user's foods that match the search; touching one adds it with the grams
    typed above (`hx-include`)."""
    if not searching:
        return P("Type the oil or dressing.", cls="text-xs text-gray-600 px-1")
    if not rows:
        return P("No foods match that search.", cls="text-xs text-gray-600 px-1")
    return Div(
        *[
            Button(
                Div(
                    Span(row["name"] or "Unnamed", cls="text-sm font-semibold text-gray-900 break-words"),
                    Span(row["subtitle"], cls="text-[11px] text-gray-500 truncate") if row.get("subtitle") else None,
                    cls="flex flex-col items-start min-w-0 flex-1",
                ),
                Span("+", aria_hidden="true", cls="shrink-0 text-lg leading-none text-gray-500"),
                type="button",
                aria_label=f"Add {row['name']} as a splash button",
                cls=_ROW_CLS,
                hx_post="/settings/meals/splash",
                hx_vals=json.dumps({"entry_type": row["entry_type"], "entry_id": row["entry_id"]}),
                hx_include=f"#{_GRAMS_ID}",
                hx_disabled_elt="this",
                **_TARGET,
            )
            for row in rows
        ],
        cls="flex flex-col gap-1.5",
    )
