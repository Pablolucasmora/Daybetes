"""Labels of the logging mode and field list, and the `More detail` fold
(frontend_conventions.md §9.27). Which field is in which group, and what each
preset ticks, is in domain/logging_fields.py; this module only names them."""

from fasthtml.common import Details, Div, P, Span, Summary

from DayBetes_food.domain.constants import LoggingField, LoggingMode, LoggingPreset
from DayBetes_food.domain.logging_fields import LoggingGroup

MODE_LABELS = {
    LoggingMode.QUICK: ("Quick", "Rough meals and one-tap foods. No cart, nothing else to fill."),
    LoggingMode.MEALS: ("With meals", "Build each meal in the cart, with the fields you choose below."),
}

PRESET_LABELS = {
    LoggingPreset.MINIMUM: "Minimum",
    LoggingPreset.NORMAL: "Normal",
    LoggingPreset.ALL: "All",
    LoggingPreset.CUSTOM: "Custom",
}

GROUP_LABELS = {
    LoggingGroup.WHEN: "When you ate",
    LoggingGroup.MEASURED: "How you measured",
    LoggingGroup.QUALITY: "Data quality",
    LoggingGroup.CONTEXT: "Context",
    LoggingGroup.EXTRA_NUTRITION: "Extra nutrition",
    LoggingGroup.PRODUCT: "Product",
}

# Name and what it covers, as the Settings list shows it.
FIELD_LABELS = {
    LoggingField.END_TIME: ("End time", "When the meal and each plate ended"),
    LoggingField.OFFSET: ("When eaten", "Minutes after the start a plate or food was eaten"),
    LoggingField.PLATES: ("Plates", "More than one plate in a meal"),
    LoggingField.AMOUNT_METHOD: ("Amount from", "Scale, package, by eye…"),
    LoggingField.COOKED_WEIGHT: ("Weighed cooked", "Whether you weighed it cooked"),
    LoggingField.SERVING_METHOD: ("Serving is", "What a food's serving means"),
    LoggingField.MACROS_SOURCE: ("Values from", "Label, table, estimate…"),
    LoggingField.MACROS_CONFIDENCE: ("How sure", "How much you trust a food's values"),
    LoggingField.EATING_OUT: ("Eating out", None),
    LoggingField.PREPARATION: ("Preparation", "Cooking, final state and conservation"),
    LoggingField.RIPENESS: ("Ripeness", "Of a fruit"),
    LoggingField.NOTES: ("Notes", "Of a meal, a dish or a quick add"),
    LoggingField.CAFFEINE_ALCOHOL: ("Caffeine and alcohol", None),
    LoggingField.GLYCEMIC_INDEX: ("Absorption", "Glycemic index of a dish"),
    LoggingField.NUTRISCORE: ("Nutri-Score", None),
    LoggingField.NOVA: ("NOVA", None),
    LoggingField.YUKA: ("Yuka", None),
    LoggingField.COOKING_FACTOR: ("Cooking factor", None),
    LoggingField.BRAND: ("Brand", None),
    LoggingField.ORIGIN: ("Origin", "Where or who made a dish"),
    LoggingField.SUBTYPE: ("Subtype", None),
    LoggingField.BARCODE: ("Barcode", None),
}

ALWAYS_TEXT = "Always: foods, amounts, meal type, time and insulin."


def MoreDetail(
    *content, summary: str = "Fields you usually skip", open_: bool = False, cls: str = "", id=None, fold: bool = True
):
    """`More detail` (frontend §9.27): the hidden fields of one meal or one
    form, for a one-off. Folded; it does not change the list. Nothing to fold,
    nothing drawn. With an `id`, static/js/modal.js keeps it open across a
    swap of the card it is in.

    `fold=False` is the `quick` mode (`LoggingPrefs.folds`): no `More detail`.
    The fields are still in the page, out of sight, so a form still sends them
    and an edit never clears one."""
    content = [piece for piece in content if piece is not None]
    if not content:
        return None
    if not fold:
        return Div(*content, hidden=True, data_more_detail_hidden="true")
    return Details(
        Summary(
            Div(
                P("More detail", cls="web_section_label"),
                P(summary, cls="text-xs text-muted"),
                cls="flex flex-col gap-0.5",
            ),
            Span("›", cls="text-lg leading-none text-gray-500 transition-transform group-open:rotate-90"),
            cls="flex items-center justify-between gap-2 cursor-pointer list-none [&::-webkit-details-marker]:hidden",
        ),
        Div(*content, cls="flex flex-col gap-3 pt-3"),
        open=open_,
        id=id,
        data_more_detail="true",
        cls=f"group {cls}".strip(),
    )
