from fasthtml.common import Span
from fasthtml.svg import Path, Svg

# The pure amount and metric rules live in domain/ so services can use them
# (code_conventions.md §1); they are re-exported here for the components.
from DayBetes_food.domain.portion_detail import (  # noqa: F401
    calculate_macro_summary_metrics,
    parse_source_macro,
    portion_intake_amount,
    portion_macro_amount,
)

MACRO_KEYS = [
    ("carbs", "Carbs", "carbs_coverage"),
    ("sugars", "Sugars", "sugars_coverage"),
    ("fats", "Fats", "fats_coverage"),
    ("saturated", "Saturated", "saturated_coverage"),
    ("proteins", "Proteins", "proteins_coverage"),
    ("fiber", "Fiber", "fiber_coverage"),
]

CHECKBOX_CLS = """
    peer h-5 w-5 cursor-pointer transition-all appearance-none rounded
    shadow hover:shadow-md border border-slate-300
    checked:bg-slate-800 checked:border-slate-800
"""


def check_icon():
    """White tick drawn over a checked `CHECKBOX_CLS` box (its `peer`). Shared
    by the cart and the Rough tab of the rescue pop-up (frontend §9.6)."""
    return Span(
        Svg(
            Path(
                d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z",
                fill_rule="evenodd",
                clip_rule="evenodd",
            ),
            xmlns="http://www.w3.org/2000/svg",
            cls="h-3.5 w-3.5",
            viewBox="0 0 20 20",
            fill="currentColor",
            stroke="currentColor",
            stroke_width="1",
        ),
        cls="""
            absolute text-white opacity-0 peer-checked:opacity-100
            top-1/2 left-1/2 transform -translate-x-1/2 -translate-y-1/2
            pointer-events-none
        """,
    )


# Move to another plate: an icon beside an ingredient's delete, with the native
# select invisible over it (frontend_conventions.md §7.5, decision of the user of
# 2026-11-29). Shared by the cart and the recipe page.
MOVE_PLATE_SELECT_CLS = "absolute inset-0 h-full w-full cursor-pointer appearance-none opacity-0"


def MovePlateIcon(select):
    """`select` carries its own `aria-label`; the icon is two chevrons, up and down."""
    return Span(
        Svg(
            Path(d="M5 7.5 10 2.5 15 7.5M5 12.5 10 17.5 15 12.5"),
            viewBox="0 0 20 20",
            fill="none",
            stroke="currentColor",
            stroke_width="1.8",
            stroke_linecap="square",
            aria_hidden="true",
            cls="w-4 h-4",
        ),
        select,
        title="Move to another plate",
        cls="relative w-8 h-8 shrink-0 rounded-xl flex items-center justify-center text-ink "
        "hover:bg-control cursor-pointer transition-colors",
    )


def _clamp_01(value) -> float:
    return max(0.0, min(1.0, float(value or 0.0)))


def macro_color(coverage: float, amount_confidence: float, quality_confidence: float) -> str:
    # Blend 3 reliability signals into a single risk score (risk = 1 - metric,
    # measurement §6.2). Higher score -> less trustworthy -> redder color.
    risk_coverage = 1.0 - _clamp_01(coverage)
    risk_amount = 1.0 - _clamp_01(amount_confidence)
    risk_quality = 1.0 - _clamp_01(quality_confidence)
    value = (risk_coverage + risk_amount + risk_quality) / 3.0

    red = int(34 + (239 - 34) * value)
    green = int(197 + (68 - 197) * value)
    blue = int(94 + (68 - 94) * value)
    return f"rgb({red}, {green}, {blue})"


def macro_text_color(coverage: float, amount_confidence: float, quality_confidence: float) -> str:
    risk_coverage = 1.0 - _clamp_01(coverage)
    risk_amount = 1.0 - _clamp_01(amount_confidence)
    risk_quality = 1.0 - _clamp_01(quality_confidence)
    value = (risk_coverage + risk_amount + risk_quality) / 3.0

    red = int(34 + (239 - 34) * value)
    green = int(197 + (68 - 197) * value)
    blue = int(94 + (68 - 94) * value)

    def _to_linear(channel: int) -> float:
        c = channel / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    def _luminance(r: int, g: int, b: int) -> float:
        return 0.2126 * _to_linear(r) + 0.7152 * _to_linear(g) + 0.0722 * _to_linear(b)

    bg_luminance = _luminance(red, green, blue)
    white_contrast = (1.0 + 0.05) / (bg_luminance + 0.05)

    dark_r, dark_g, dark_b = 17, 24, 39  # #111827
    dark_luminance = _luminance(dark_r, dark_g, dark_b)
    dark_contrast = (max(bg_luminance, dark_luminance) + 0.05) / (min(bg_luminance, dark_luminance) + 0.05)

    return "#111827" if dark_contrast >= white_contrast else "white"


def portion_name(portion):
    return portion.source.name or f"Ingredient #{portion.id}"


def unit_amount(portion) -> float | None:
    """The food's serving in grams, or None when it has no serving (H15)."""
    unit_g = portion.source.unit_g
    return float(unit_g) if unit_g is not None else None


def group_portions(portions):
    grouped = {}
    order = []
    for portion in portions:
        # Same key as the unique index of measurement_conventions.md 4.6.4:
        # portions of the same food with a different preparation are separate
        # rows and must be painted separately (frontend_conventions.md 7.8).
        key = (
            portion.origin,
            portion.origin_id,
            portion.cooking,
            portion.conservation,
            portion.final_state,
            portion.is_cooked_weight,
            portion.source_fridge_id,
            portion.ripeness,
            portion.recipe_group,
        )
        if key not in grouped:
            grouped[key] = {
                "origin": portion.origin.value,
                "origin_id": portion.origin_id,
                "portion_ids": [],
                "total_amount_g": 0.0,
                "sample": portion,
            }
            order.append(key)
        grouped[key]["portion_ids"].append(int(portion.id))
        grouped[key]["total_amount_g"] += float(portion.amount or 0.0)
    return [grouped[k] for k in order]


def display_unit(portion) -> str:
    """Display unit of a portion: grams for now.

    Liquids/mashed/gel will show ml in the future (audit/deuda_pendiente.md);
    until then every portion is shown in grams, so the emitted unit is always
    the canonical one and the server converts with the enum.
    """
    return "g"
