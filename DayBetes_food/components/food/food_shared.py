"""Presentation pieces shared by the Food components (foods.py, food_actions.py,
fridge.py), kept apart so that none of them has to import another just for these
(code_conventions.md §3.6: labels live in components)."""

from fasthtml.common import Div, Input, Label, Option, Select

from DayBetes_food.domain.constants import AmountInputUnit, AmountMethod, ServingMethod, StorageLocation
from DayBetes_food.domain.guide import AMOUNT_METHOD_LABELS, MACROS_SOURCE_LABELS

# The look of every field of the forms: a comfortable touch height and text-sm
# (frontend_conventions.md §2, §8). FORM_FIELD_CLS adds the full width.
_FIELD_LOOK_CLS = "web_input rounded-lg border border-line px-3 py-2 text-sm"
FORM_FIELD_CLS = f"{_FIELD_LOOK_CLS} w-full"
# The same look for a field that sits next to its label and keeps its own width.
INLINE_FIELD_CLS = f"{_FIELD_LOOK_CLS} w-auto min-w-0"

# Where a food can be saved instead of a meal (frontend_conventions.md §9.4).
STORAGE_LABELS = {StorageLocation.FRIDGE: "Fridge", StorageLocation.FREEZER: "Freezer"}

# U1 and U2 (study_conventions.md §6.3), in the food forms, the food page and the cart.
# What a food's serving is (study §6.3): the same words as its U2 value.
SERVING_METHOD_LABELS = {method: AMOUNT_METHOD_LABELS[AmountMethod(method.value)] for method in ServingMethod}
# Empty option of a U1/U2 selector of a portion: "not given", a state of its own.
NOT_GIVEN_LABEL = "- Not given"


def amount_unit_option(label: str, unit: AmountInputUnit, factor: float | None = None, selected: bool = False):
    """A unit of an amount with its grams in `data-factor`, so changing the unit
    rewrites the number (static/js/amount_unit.js). `factor` is for the units
    without a constant one: a serving, or 1 % of a total. Presentation only: the
    server converts by itself (code §7.13)."""
    grams = unit.grams_factor if factor is None else factor
    return Option(label, value=unit.value, selected=selected, data_factor=f"{grams:.9g}" if grams else None)


def AmountUnitField(input_id: str, value: str, unit_options: list):
    """An amount and its unit on one row, inside a pop-up: the amount takes the
    room, so what is typed shows, and the unit only what its text needs."""
    return Div(
        Label("Amount", cls="text-xs text-gray-700", **{"for": input_id}),
        Div(
            Input(
                type="text",
                id=input_id,
                name="amount_value",
                value=value,
                inputmode="decimal",
                onclick="this.select()",
                cls=f"{_FIELD_LOOK_CLS} flex-1 min-w-0",
            ),
            Select(
                *unit_options,
                name="amount_unit",
                aria_label="Unit",
                data_amount_convert="true",
                cls=f"{_FIELD_LOOK_CLS} shrink-0 max-w-[55%]",
            ),
            data_amount_row="true",
            cls="flex items-center gap-2",
        ),
        cls="flex flex-col gap-1",
    )
