"""The weight pop-up (frontend_conventions.md §9.20, decisions of the user of
2026-12-03): a drawn bathroom scale instead of a card. A square glass in the
web's materials with a slim steel electrode bar above it; its display shines
through the glass, in the glucometer's seven-segment digits (lit segments
only): the time and date on top, the weight below. Its keys are touch icons in
the glass: ☰ (bottom left) unfolds the last weights between the bar and the
scale, ✓ (bottom right) saves. At the bottom, between them, the DayBetes logo
as the brand, and `DELETE` beside it while a weight is being corrected.

A weight of the list is corrected on the scale itself: the server sends the
scale back with it loaded (GET /log/weight/{id}/scale), in place of the one
open, and closing the pop-up brings the new one back
(static/js/scale.js). This module only draws; the ids and the URLs follow
components/study_log.py.
"""

import json
from datetime import datetime

from fasthtml.common import *

from DayBetes_food.components.glucometer import (
    BRAND_LOGO,
    DIGIT_SEGMENTS,
    HISTORY_ICON,
    SAVE_ICON,
    lcd_colon,
    lcd_date_text,
    lcd_digits,
    lcd_time_text,
    lcd_zone,
)
from DayBetes_food.components.modal import MODAL_LAYER_CLS, close_modal_js, open_modal_js
from DayBetes_food.time_utils import to_local

SCALE_URL = "/log/weight/scale"
SCALE_HISTORY_URL = "/log/weight/history"
# Whole kilos the display holds, and one decimal.
WHOLE_SLOTS = 3


def scale_value_text(weight_kg: float | None) -> str:
    """The weight as the display shows it: one decimal (`72.4`), or empty."""
    return f"{weight_kg:.1f}" if weight_kg is not None else ""


def _display(value: str, at: datetime, editing: bool):
    whole, _, decimal = value.partition(".")
    return Div(
        Div(
            lcd_zone(
                *lcd_digits(lcd_time_text(at)[:2], 2, "lcd_small"),
                lcd_colon(),
                *lcd_digits(lcd_time_text(at)[2:], 2, "lcd_small"),
                native=Input(
                    type="time",
                    name="measured_hour",
                    value=at.strftime("%H:%M"),
                    aria_label="Time",
                    data_lcd_hour="true",
                    cls="lcd_native",
                ),
                cls="lcd_time",
            ),
            Span("EDIT", cls="scale_badge") if editing else None,
            lcd_zone(
                *lcd_digits(lcd_date_text(at), 5, "lcd_small"),
                native=Input(
                    type="date",
                    name="measured_date",
                    value=at.strftime("%Y-%m-%d"),
                    aria_label="Date",
                    data_lcd_day="true",
                    cls="lcd_native",
                ),
                cls="lcd_date",
            ),
            cls="flex items-center justify-between",
        ),
        Label(
            Span(*lcd_digits(whole or "---", WHOLE_SLOTS, "scale_big"), cls="scale_whole flex"),
            Span(cls="scale_point", aria_hidden="true"),
            Span(*lcd_digits(decimal[:1] or "-", 1, "scale_big"), cls="scale_decimal flex"),
            Span("kg", cls="scale_unit"),
            Input(
                type="text",
                inputmode="decimal",
                autocomplete="off",
                maxlength="5",
                name="weight_kg",
                value=value,
                aria_label="Weight (kg)",
                data_scale_input="true",
                cls="meter_input",
            ),
            cls="scale_value",
        ),
        data_lcd="true",
        cls="scale_display",
    )


def ScaleLayer(modal_id: str, now_local: datetime, *, post_url: str, values=None, delete_modal_id=None, shown=False):
    """The layer of the pop-up with the scale in it. `shown`: sent to replace
    the one open (a weight of the list to correct), so it is already visible."""
    at = to_local(values.measured_at) if values else now_local
    value = scale_value_text(values.weight_kg) if values else ""
    editing = delete_modal_id is not None
    error_id = f"{modal_id}_error"
    brand = Div(
        Img(src=BRAND_LOGO, alt="DayBetes", cls="meter_brand_logo"),
        Button(
            "DELETE",
            type="button",
            aria_label="Delete weight",
            cls="meter_brand_delete",
            onclick=close_modal_js(modal_id) + open_modal_js(delete_modal_id),
        )
        if editing
        else None,
        cls="scale_brand",
    )
    scale = Div(
        _display(value, at, editing),
        Button(
            NotStr(HISTORY_ICON),
            type="button",
            aria_label="Last weights",
            data_scale_history="true",
            cls="scale_pad scale_pad_left",
            hx_get=SCALE_HISTORY_URL,
            hx_target=f"#{modal_id}_list",
            hx_swap="innerHTML",
        ),
        brand,
        Button(
            NotStr(SAVE_ICON),
            type="button",
            aria_label="Save weight",
            data_scale_save="true",
            cls="scale_pad scale_pad_right",
            hx_post=post_url,
            hx_include="closest form",
            hx_target=f"#{error_id}",
            hx_swap="innerHTML",
            hx_disabled_elt="this",
        ),
        cls="scale_body",
    )
    return Div(
        Form(
            Div(Span(cls="scale_rail_steel"), cls="scale_rail", aria_hidden="true"),
            # The last weights unfold here, between the bar and the scale.
            Div(
                Div(Div(id=f"{modal_id}_list", cls="scale_list"), cls="min-h-0 overflow-hidden"),
                data_scale_drawer="true",
                inert=True,
                cls="scale_drawer",
            ),
            scale,
            Input(type="hidden", name="note", value=(values.note or "") if values else ""),
            Div(id=error_id, cls="meter_error w-full"),
            onclick="event.stopPropagation()",
            onsubmit="return false;",
            tabindex="-1",
            autofocus=True,
            data_scale="true",
            data_lcd_digits=json.dumps(DIGIT_SEGMENTS),
            cls="scale_sheet",
        ),
        id=modal_id,
        onclick=close_modal_js(modal_id),
        data_scale_layer="true",
        cls=MODAL_LAYER_CLS.replace("opacity-0", "opacity-100") if shown else MODAL_LAYER_CLS,
    )


def ScaleModal(modal_id: str, now_local: datetime, *, post_url: str, values=None, delete_modal_id=None):
    """The scale as a pop-up: a new weight, or `values` to correct it. A new
    one keeps a place for the confirmation of deleting a weight of its list
    (`data-scale-delete-slot`) and comes back new when it closes."""
    editing = delete_modal_id is not None
    dialog = Dialog(
        ScaleLayer(modal_id, now_local, post_url=post_url, values=values, delete_modal_id=delete_modal_id),
        cls="db_modal",
        data_scale_modal="true",
        data_scale_restore=None if editing else SCALE_URL,
    )
    # Beside the dialog, not in it: the confirmation is a pop-up of its own.
    return dialog if editing else Div(dialog, Div(id=f"{modal_id}_delete_slot"))


def scale_history(rows):
    """The last weights, the latest first; one opens on the scale to correct it."""
    if not rows:
        return P("No weights yet.", cls="scale_list_empty")
    return [
        Button(
            Span(to_local(row.values.measured_at).strftime("%a %d %b · %H:%M"), cls="scale_list_when"),
            Span(f"{row.values.weight_kg:.1f} kg", cls="scale_list_kg"),
            type="button",
            cls="scale_list_row",
            hx_get=f"/log/weight/{row.id}/scale",
            hx_target="closest [data-scale-layer]",
            # The list folds first; the scale with the weight comes after.
            hx_swap="outerHTML swap:320ms",
            data_scale_pick="true",
        )
        for row in rows
    ]
