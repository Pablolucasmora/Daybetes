"""The step before adding a recipe to a meal, or saving it to the fridge
(frontend_conventions.md §9.7)."""

import json

from fasthtml.common import *

from DayBetes_food.components.food.food_shared import STORAGE_LABELS
from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.components.modal import ModalLayer, close_modal_js
from DayBetes_food.components.guide import GuideHelpButton
from DayBetes_food.domain.constants import AmountInputUnit, ConservationMethod, CookingMethod, FoodPhysicalState, StorageLocation
from DayBetes_food.domain.intake_plate import derive_plate_name
from DayBetes_food.domain.portion_detail import source_has_no_macros

RECIPE_ADD_MODAL_ID = "recipe_add_modal"
_FIELD_CLS = "web_input bg-white border border-line rounded-lg px-2 py-1.5 text-base w-full min-w-0"


def recipe_add_open_attrs(recipe_id: int) -> dict:
    """Attributes of any button that opens the step: it asks the server for the form,
    and static/js/recipe_add.js opens the layer once the form is in."""
    return {
        "hx_get": f"/food/recipe/{recipe_id}/add/form",
        "hx_target": "#recipe_add_body",
        "hx_swap": "innerHTML",
        "hx_include": "#meal_selector, #plate_selector",
        "hx_push_url": "false",
        "data_skip_page_loading": "true",
    }


def RecipeAddModal():
    """The pop-up layer. Its body arrives with `GET /food/recipe/{id}/add/form`."""
    return (
        ModalLayer(
            Div(id="recipe_add_body", cls="flex flex-col gap-3"),
            modal_id=RECIPE_ADD_MODAL_ID,
            card_cls="gap-3 max-h-[88vh] overflow-y-auto",
        ),
        Script(src=asset_busted("/js/recipe_add.js"), defer="defer"),
    )


def _preparation_select(label: str, name: str, enum_cls, selected):
    current = selected.value if selected else ""
    return Label(
        Span(label, cls="text-xs text-gray-600"),
        Select(
            Option("-", value="", selected=current == ""),
            *[Option(item.value, value=item.value, selected=item.value == current) for item in enum_cls],
            name=name,
            cls=_FIELD_CLS,
        ),
        cls="flex flex-col gap-1 min-w-0",
    )


def _ingredient_fields(portion, grams: float):
    """One line per ingredient. The preparation stays folded: it is usually right.
    A food without macros has none to unfold (frontend §9.15): its preparation
    travels as it is in the recipe."""
    if source_has_no_macros(portion.source):
        return Div(
            Span(portion.source.name or f"Ingredient #{portion.id}", cls="font-medium truncate min-w-0"),
            Span(f"{grams:.0f} g", cls="text-xs text-gray-500 shrink-0"),
            Input(type="hidden", name="portion_id", value=str(portion.id)),
            Input(type="hidden", name="cooking", value=portion.cooking.value if portion.cooking else ""),
            Input(type="hidden", name="final_state", value=portion.final_state.value if portion.final_state else ""),
            Input(type="hidden", name="conservation", value=portion.conservation.value if portion.conservation else ""),
            cls="flex items-center justify-between gap-2 rounded-xl border border-line px-3 py-2 text-sm",
        )
    return Details(
        Summary(
            Span(portion.source.name or f"Ingredient #{portion.id}", cls="font-medium truncate min-w-0"),
            Span(f"{grams:.0f} g", cls="text-xs text-gray-500 shrink-0"),
            cls="flex items-center justify-between gap-2 cursor-pointer",
        ),
        Input(type="hidden", name="portion_id", value=str(portion.id)),
        Div(
            _preparation_select("Cooking", "cooking", CookingMethod, portion.cooking),
            _preparation_select("Final state", "final_state", FoodPhysicalState, portion.final_state),
            _preparation_select("Conservation", "conservation", ConservationMethod, portion.conservation),
            cls="grid grid-cols-2 gap-2 pt-2",
        ),
        cls="rounded-xl border border-line px-3 py-2 text-sm",
    )


def _to_plate_fields():
    """To plate (frontend §9.7, measurement §4.7): the cooked total and what goes on
    the plate, both weighed; the rest goes into containers. Folded, and empty
    adds it all."""
    pill = "inline-flex px-3 py-1.5 text-sm rounded-full border border-line cursor-pointer bg-control peer-checked:bg-ink peer-checked:text-white peer-checked:border-ink"
    return Details(
        Summary(
            P("To plate", cls="web_section_label"),
            Span("›", cls="text-lg leading-none text-gray-500 transition-transform group-open:rotate-90"),
            cls="flex items-center justify-between gap-2 cursor-pointer list-none [&::-webkit-details-marker]:hidden",
        ),
        Div(
            P("Cooked more than you eat? Weigh it all and your plate; the rest goes to containers.", cls="text-xs text-gray-600"),
            Div(
                Label(
                    Span("Cooked total (g)", cls="text-xs text-gray-600"),
                    Input(type="text", name="cooked_total", inputmode="decimal", cls=_FIELD_CLS),
                    cls="flex flex-col gap-1 min-w-0",
                ),
                Label(
                    Span("On the plate (g)", cls="text-xs text-gray-600"),
                    Input(type="text", name="plated_grams", inputmode="decimal", cls=_FIELD_CLS),
                    cls="flex flex-col gap-1 min-w-0",
                ),
                cls="grid grid-cols-2 gap-2",
            ),
            Div(
                Div(
                    *[
                        Label(
                            Input(
                                type="radio",
                                name="leftover_location",
                                value=location.value,
                                checked=location is StorageLocation.FRIDGE,
                                cls="peer sr-only",
                            ),
                            Span(STORAGE_LABELS[location], cls=pill),
                            cls="cursor-pointer",
                        )
                        for location in StorageLocation
                    ],
                    cls="flex items-center gap-2",
                ),
                Div(
                    Input(
                        type="text",
                        name="leftover_containers",
                        inputmode="numeric",
                        placeholder="1",
                        aria_label="Containers",
                        cls="web_input bg-white border border-line rounded-lg px-2 py-1.5 text-base w-14",
                    ),
                    Span("containers", cls="text-xs text-gray-600"),
                    cls="flex items-center gap-2",
                ),
                cls="flex items-center justify-between gap-2 flex-wrap",
            ),
            cls="flex flex-col gap-2 pt-2",
        ),
        cls="group rounded-xl border border-line px-3 py-2",
    )


def _amount_fields(recipe, groups: list[tuple]):
    """How much (frontend §9.7, measurement §4.7): servings or grams. Without
    servings only grams, and empty adds the whole recipe."""
    total = sum(float(portion.amount or 0.0) for _, portions in groups for portion in portions)
    if recipe.servings:
        hint = f"The recipe makes {recipe.servings} servings, {total:.0f} g of ingredients."
        unit = Select(
            Option("servings", value=AmountInputUnit.PORTION.value, selected=True),
            Option("g", value=AmountInputUnit.GRAMS.value),
            name="amount_unit",
            aria_label="Unit",
            cls="web_input bg-white border border-line rounded-lg px-2 py-1.5 text-base w-28 shrink-0",
        )
        value, placeholder = "1", ""
    else:
        hint = f"Empty adds the whole recipe, {total:.0f} g of ingredients."
        unit = Span("g", cls="text-sm font-semibold shrink-0 px-1")
        value, placeholder = "", f"{total:.0f}"
    return Div(
        P("Amount", cls="web_section_label"),
        Div(
            Input(
                type="text",
                name="amount",
                inputmode="decimal",
                value=value,
                placeholder=placeholder,
                aria_label="Amount",
                cls=f"{_FIELD_CLS} flex-1",
            ),
            unit,
            cls="flex items-center gap-2",
        ),
        P(hint, " For a cooked dish, weigh it with To plate.", cls="text-xs text-gray-600"),
        cls="flex flex-col gap-1",
    )


def RecipeAddForm(recipe, groups: list[tuple], intake_event_id: str, plate_id: str):
    """`groups` are the `(plate, portions)` of the recipe, without empty plates."""
    several_plates = len(groups) > 1
    per_serving = 1 / recipe.servings if recipe.servings else 1
    sections = []
    for plate, portions in groups:
        if several_plates:
            sections.append(
                P(
                    plate.name or derive_plate_name([portion.source.name for portion in portions]),
                    cls="web_section_label",
                )
            )
        sections.extend(_ingredient_fields(portion, portion.amount * per_serving) for portion in portions)
    sections.insert(
        0,
        Div(
            P("Preparation", cls="web_section_label"),
            GuideHelpButton("recipe_preparation", "preparation"),
            cls="flex items-center gap-1.5",
        ),
    )
    return Form(
        P(f"Add {recipe.name}", cls="text-lg font-semibold break-words"),
        P(f"It goes in as {len(groups)} new plates.", cls="text-xs text-gray-600") if several_plates else "",
        Input(type="hidden", name="intake_event_id", value=intake_event_id),
        Input(type="hidden", name="plate_id", value="" if several_plates else plate_id),
        _amount_fields(recipe, groups),
        Div(*sections, cls="flex flex-col gap-2"),
        _to_plate_fields(),
        Div(id="recipe_add_error", cls="text-sm text-red-700"),
        Div(
            Button(
                "Cancel",
                type="button",
                cls="web_button px-4 py-2 text-sm rounded-xl",
                onclick=close_modal_js(RECIPE_ADD_MODAL_ID),
            ),
            Button(
                "Add to meal",
                type="submit",
                cls="web_button px-4 py-2 text-sm rounded-xl bg-black text-white border-black",
            ),
            cls="grid grid-cols-2 gap-2",
        ),
        # Or the same servings into a new container (measurement §4.8.5).
        Div(
            *[
                Button(
                    f"Save to {STORAGE_LABELS[location].lower()}",
                    type="button",
                    cls="web_button px-4 py-2 text-sm rounded-xl",
                    hx_post=f"/food/fridge/store_recipe/{recipe.id}",
                    hx_vals=json.dumps({"location": location.value}),
                    hx_include="closest form",
                    hx_target="#recipe_add_error",
                    hx_swap="innerHTML",
                    hx_push_url="false",
                    data_skip_page_loading="true",
                    **{"hx-disabled-elt": "this"},
                )
                for location in StorageLocation
            ],
            cls="grid grid-cols-2 gap-2",
        ),
        hx_post=f"/add_recipe/{recipe.id}",
        hx_target="#recipe_add_error",
        hx_swap="innerHTML",
        hx_push_url="false",
        hx_disabled_elt="find button[type=submit]",
        data_skip_page_loading="true",
        cls="flex flex-col gap-3",
    )
