"""The home's drawn blocks (frontend_conventions.md §9.2): the shelf of what is
logged on its own, the glucometer beside the glucose, and the kit, a zipped hard case
with a hole for each pen and device of every day. The drawings are static/images/home;
each device looks like its pop-up."""

from fasthtml.common import *

from DayBetes_food.components.food.rescue import ROUGH_TAB, SNACK_TAB, rescue_open_attrs
from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.components.insulin_pen import INSULIN_TYPE_LABELS, open_pen_modal_js, pen_remaining_text
from DayBetes_food.components.modal import open_modal_js
from DayBetes_food.components.pen_art import PenDrawing
from DayBetes_food.components.study_log import SensorKitButton, new_modal_id
from DayBetes_food.domain.constants import InsulinType, StudyLogKind, SystemTag

# Kept in memory, to open at once: a low cannot wait (§12). The others are asked for
# on the tap, so a visit to the home stays at two reads.
_KEPT_FORMS = ("", ROUGH_TAB)


def _drawing(name: str, cls: str = ""):
    return Img(src=asset_busted(f"/images/home/{name}.svg"), alt="", draggable="false", cls=cls)


def Shelf():
    """What is logged at once, without the cart: each opens the quick log pop-up on
    its own tab (§9.6)."""
    items = (
        ("rescue", "Rescue", ""),
        ("exercise", "Exercise", SystemTag.EXERCISE.value),
        ("snack", "Snack", SNACK_TAB),
        ("drink", "Drink", SystemTag.DRINKS.value),
        ("rough", "Rough meal", ROUGH_TAB),
    )
    return Div(
        *[
            Button(_drawing(drawing), Span(label), type="button", cls="shelf_item",
                   **rescue_open_attrs(kind, preload=kind in _KEPT_FORMS))
            for drawing, label, kind in items
        ],
        cls="shelf",
    )


def GlucoseStrip(glucose_card):
    """The glucose of now and, beside it, the glucometer: a finger prick is what the
    home has to be quickest at (§9.2)."""
    return Div(
        glucose_card,
        Button(
            _drawing("meter"),
            Span("Check"),
            type="button",
            aria_label="Log a glucometer reading",
            cls="glucose_strip_meter",
            onclick=open_modal_js(new_modal_id(StudyLogKind.GLUCOMETER)),
        ),
        cls="web_container glucose_strip",
    )


def _pen_slot(pen, modal_id: str, *, done_today: bool):
    name = INSULIN_TYPE_LABELS[pen.insulin_type]
    return Button(
        PenDrawing(pen),
        Span(
            Span(name + (" ✓" if done_today else "")),
            Span(pen_remaining_text(pen), cls="kit_hint"),
            cls="kit_pen_caption",
        ),
        type="button",
        aria_label=f"Log injection with {pen.brand_name}, {pen_remaining_text(pen)}",
        cls="kit_hole kit_pen",
        onclick=f"dbOpenInjection('{modal_id}','{pen.id}')",
    )


def _tool(drawing: str, label: str, hint: str, onclick: str):
    return Button(
        Span(_drawing(drawing, "kit_tool_img"), cls="kit_hole kit_tool_hole"),
        Span(label, cls="kit_tool_name"),
        Span(hint, cls="kit_hint"),
        type="button",
        cls="kit_tool",
        onclick=onclick,
    )


def Kit(pens, injection_modal_id: str, now_local, *, basal_done: bool, current_sensor=None, morning_check_in: bool, check_in_done: bool, **attrs):
    """`pens`: the usual one of each insulin type (measurement §8.4), each a way into
    `Log injection` with itself chosen. `basal_done`: the basal of the insulin day is
    logged, so its pen has a tick."""
    tools = [
        SensorKitButton(current_sensor, now_local),
        _tool("scale", "Weight", "in kg", open_modal_js(new_modal_id(StudyLogKind.WEIGHT))),
    ]
    if morning_check_in:
        tools.append(
            _tool(
                "clock",
                "Check-in" + (" ✓" if check_in_done else ""),
                "done" if check_in_done else "morning",
                open_modal_js(new_modal_id(StudyLogKind.DAILY)),
            )
        )
    slots = [
        _pen_slot(pen, injection_modal_id, done_today=basal_done and pen.insulin_type is InsulinType.BASAL) for pen in pens
    ] or [
        Button("+ New pen", type="button", cls="kit_hole kit_no_pen", onclick=open_pen_modal_js())
    ]
    return Section(
        # The zip runs round the whole case, whatever its height.
        NotStr(
            '<svg class="kit_zip" aria-hidden="true"><rect class="kit_zip_tape" width="100%" height="100%" rx="26"/>'
            '<rect class="kit_zip_teeth" width="100%" height="100%" rx="26"/></svg>'
        ),
        Span(cls="kit_pull", aria_hidden="true"),
        Div(*slots, Div(*tools, cls="kit_tools", style=f"--tools:{len(tools)}"), cls="kit_foam"),
        aria_label="Your kit",
        data_menu_study="true",
        cls="kit",
        **attrs,
    )
