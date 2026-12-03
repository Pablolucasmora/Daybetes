"""The glucometer pop-up (frontend_conventions.md §9.19, decisions of the user of
2026-12-03): a drawn meter instead of a card. Its LCD holds the whole reading:
the time and date on top, the value in seven-segment digits, and below the
reason, the note (which unfolds inside it) and the unit. Under it one split
key: ☰ opens the readings page and ✓ saves. At the bottom, the "brand" of the
meter: the DayBetes logo in black and white, and `DELETE` beside it when a
reading is being corrected. Laid out unlike any real meter, in the web's
materials: a pearl shell with the page's washes and glass highlights, a sunk
face, ink bezel and key (decision of 2026-12-03).
A test strip slides into the meter when it opens and, on saving, takes the blood
on its tip and slides out.

This module only draws the meter; the ids of the pop-up and where it posts come
from components/study_log.py. The LCD is rendered already lit, so it reads
right before any script; static/js/glucometer.js repaints it from the same
digit map (`data-lcd-digits`), which only lives here, and runs the strip.
"""

import json
from datetime import datetime

from fasthtml.common import *

from DayBetes_food.components.modal import MODAL_LAYER_CLS, close_modal_js, open_modal_js
from DayBetes_food.domain.constants import GlucometerReason
from DayBetes_food.domain.study_log import NOTE_MAX_LENGTH
from DayBetes_food.time_utils import to_local

VALUE_SLOTS = 3
READINGS_URL = "/log/glucometer"
BRAND_LOGO = "/images/ui/Logo_DayBetes.webp"

# Which segments each character lights (a top, b top right, c bottom right,
# d bottom, e bottom left, f top left, g middle).
DIGIT_SEGMENTS = {
    "0": "abcdef",
    "1": "bc",
    "2": "abdeg",
    "3": "abcdg",
    "4": "bcfg",
    "5": "acdfg",
    "6": "acdefg",
    "7": "abc",
    "8": "abcdefg",
    "9": "abcdfg",
    "-": "g",
    " ": "",
}
# What the LCD says for each reason: short, in capitals, like a meter.
LCD_REASONS = (
    ("", "WHY?"),
    (GlucometerReason.MORNING.value, "MORNING"),
    (GlucometerReason.LOW.value, "CHECK LOW"),
    (GlucometerReason.HIGH.value, "CHECK HIGH"),
    (GlucometerReason.OTHER.value, "OTHER"),
)

# Geometry of one digit: a 56 x 100 box, segments 10 thick, a small gap
# between them. Each segment is a hexagon with pointed ends.
_W, _H, _T, _GAP = 56, 100, 10, 1.4


def _horizontal(y: float) -> str:
    x1, x2, h = _T / 2 + _GAP, _W - _T / 2 - _GAP, _T / 2
    return f"{x1},{y} {x1 + h},{y - h} {x2 - h},{y - h} {x2},{y} {x2 - h},{y + h} {x1 + h},{y + h}"


def _vertical(x: float, y1: float, y2: float) -> str:
    h = _T / 2
    return f"{x},{y1} {x + h},{y1 + h} {x + h},{y2 - h} {x},{y2} {x - h},{y2 - h} {x - h},{y1 + h}"


_SEGMENT_POINTS = {
    "a": _horizontal(_T / 2),
    "b": _vertical(_W - _T / 2, _T / 2 + _GAP, _H / 2 - _GAP),
    "c": _vertical(_W - _T / 2, _H / 2 + _GAP, _H - _T / 2 - _GAP),
    "d": _horizontal(_H - _T / 2),
    "e": _vertical(_T / 2, _H / 2 + _GAP, _H - _T / 2 - _GAP),
    "f": _vertical(_T / 2, _T / 2 + _GAP, _H / 2 - _GAP),
    "g": _horizontal(_H / 2),
}

# The keys are drawn with the LCD's own segments: ☰ is three of them stacked,
# ✓ two of them at the digits' slant.
HISTORY_ICON = (
    '<svg viewBox="0 0 26 22" aria-hidden="true">'
    '<polygon points="2,3 5,0 21,0 24,3 21,6 5,6"/>'
    '<polygon points="2,11 5,8 21,8 24,11 21,14 5,14"/>'
    '<polygon points="2,19 5,16 21,16 24,19 21,22 5,22"/></svg>'
)
SAVE_ICON = (
    '<svg viewBox="0 0 28 22" aria-hidden="true"><g transform="skewX(-6) translate(2 0)">'
    '<polygon points="1,12 4,9 11,16 11,22 9,22"/>'
    '<polygon points="9,22 11,16 23,1 26,1 27,4 13,22"/></g></svg>'
)


def _digit(char: str, cls: str):
    """One seven-segment digit. Every segment is drawn, but only the lit ones
    show (`.lcd_seg[data-on]`, input.css): no ghost of the unlit ones."""
    lit = DIGIT_SEGMENTS.get(char, "")
    polygons = "".join(
        f'<polygon data-seg="{name}" points="{points}"{" data-on" if name in lit else ""} class="lcd_seg"/>'
        for name, points in _SEGMENT_POINTS.items()
    )
    return NotStr(
        f'<svg viewBox="-3 0 62 100" class="{cls}" data-lcd-slot aria-hidden="true">'
        f'<g transform="skewX(-6) translate(6 0)">{polygons}</g></svg>'
    )


def lcd_digits(text: str, count: int, cls: str):
    """`text` right-aligned in `count` digits, blanks on the left."""
    text = text[-count:].rjust(count)
    return [_digit(char, cls) for char in text]


def lcd_colon():
    return Span(Span(cls="lcd_dot"), Span(cls="lcd_dot"), cls="lcd_colon", aria_hidden="true")


def lcd_time_text(at: datetime) -> str:
    return f"{at.hour:>2}{at.minute:02d}"


def lcd_date_text(at: datetime) -> str:
    """Day-month, the way the user reads a date (`3-12`)."""
    return f"{at.day}-{at.month}"


def lcd_zone(*digits, native, cls: str = ""):
    """A part of the LCD that opens a native picker: the digits drawn, and the
    real input laid over them, transparent, so a tap opens the phone's own."""
    return Label(*digits, native, cls=f"lcd_zone {cls}")


def _lcd(value: str, reason: str, at: datetime, note: str | None, editing: bool):
    reason_text = dict(LCD_REASONS).get(reason, "WHY?")
    time_text = lcd_time_text(at)
    overlay = "lcd_native"
    return Div(
        Div(
            lcd_zone(
                *lcd_digits(time_text[:2], 2, "lcd_small"),
                lcd_colon(),
                *lcd_digits(time_text[2:], 2, "lcd_small"),
                native=Input(
                    type="time",
                    name="measured_hour",
                    value=at.strftime("%H:%M"),
                    aria_label="Time",
                    data_lcd_hour="true",
                    cls=overlay,
                ),
                cls="lcd_time",
            ),
            Span("EDIT", cls="lcd_badge") if editing else None,
            lcd_zone(
                *lcd_digits(lcd_date_text(at), 5, "lcd_small"),
                native=Input(
                    type="date",
                    name="measured_date",
                    value=at.strftime("%Y-%m-%d"),
                    aria_label="Date",
                    data_lcd_day="true",
                    cls=overlay,
                ),
                cls="lcd_date",
            ),
            cls="flex items-center justify-between",
        ),
        lcd_zone(
            *lcd_digits(value or "-" * VALUE_SLOTS, VALUE_SLOTS, "lcd_big"),
            native=Input(
                type="text",
                inputmode="numeric",
                pattern="[0-9]*",
                maxlength=str(VALUE_SLOTS),
                autocomplete="off",
                name="glucose_mg_dl",
                value=value,
                aria_label="Glucose (mg/dL)",
                data_lcd_input="true",
                cls="meter_input",
            ),
            cls="lcd_value",
        ),
        Div(
            Button(
                reason_text,
                type="button",
                aria_label="Why you measured",
                data_lcd_reason="true",
                cls="lcd_text lcd_tap" + ("" if reason else " lcd_dim"),
            ),
            Button(
                "NOTE ·" if note else "NOTE +",
                type="button",
                aria_label="Note",
                data_meter_note_toggle="true",
                cls="lcd_text lcd_tap",
            ),
            Span("mg/dL", cls="lcd_text"),
            cls="flex items-end justify-between",
        ),
        # The note unfolds under NOTE, inside the screen (input.css, .lcd_note).
        Div(
            Div(
                Textarea(
                    note or "",
                    name="note",
                    rows="2",
                    maxlength=str(NOTE_MAX_LENGTH),
                    placeholder="Type a note",
                    aria_label="Note",
                    cls="lcd_note_field",
                ),
                cls="min-h-0 overflow-hidden",
            ),
            data_meter_note="true",
            data_open="true" if note else None,
            inert=None if note else True,
            cls="lcd_note",
        ),
        data_lcd="true",
        cls="meter_lcd",
    )


def GlucometerModal(
    modal_id: str,
    now_local: datetime,
    *,
    post_url: str,
    error_id: str,
    values=None,
    delete_modal_id: str | None = None,
):
    """The meter as a pop-up: a new reading, or `values` to correct it, with
    `Delete` under it. Same dimmed layer as every pop-up, but no card: the meter
    is the pop-up (frontend §8 and §9.19)."""
    at = to_local(values.measured_at) if values else now_local
    value = str(values.glucose_mg_dl) if values else ""
    reason = values.reason.value if values and values.reason else ""
    note = values.note if values else None
    editing = delete_modal_id is not None
    history_link = {
        "hx_get": READINGS_URL,
        "hx_target": "#main_content",
        "hx_swap": "innerHTML",
        "hx_push_url": "true",
        "hx-on:click": close_modal_js(modal_id) + "window.scrollTo({ top: 0, behavior: 'auto' });",
    }
    brand = Div(
        Img(src=BRAND_LOGO, alt="DayBetes", cls="meter_brand_logo"),
        Button(
            "DELETE",
            type="button",
            aria_label="Delete reading",
            cls="meter_brand_delete",
            onclick=close_modal_js(modal_id) + open_modal_js(delete_modal_id),
        )
        if editing
        else None,
        cls="meter_brand",
    )
    meter = Div(
        Div(
            Div(
                _lcd(value, reason, at, note, editing),
                Div(
                    Button(NotStr(HISTORY_ICON), type="button", aria_label="Readings", cls="meter_key", **history_link),
                    Button(
                        NotStr(SAVE_ICON),
                        type="button",
                        aria_label="Save reading",
                        data_meter_save="true",
                        cls="meter_key",
                        hx_post=post_url,
                        hx_include="closest form",
                        hx_target=f"#{error_id}",
                        hx_swap="innerHTML",
                        hx_disabled_elt="this",
                    ),
                    cls="meter_pad",
                ),
                brand,
                cls="meter_face",
            ),
            Span(cls="meter_port", aria_hidden="true"),
            cls="meter_body",
        ),
        Div(
            Span(Span(), Span(), Span(), cls="meter_strip_contacts"),
            Span(Span(cls="meter_blood"), cls="meter_strip_tip"),
            data_meter_strip="true",
            cls="meter_strip",
            aria_hidden="true",
        ),
        Input(type="hidden", name="reason", value=reason, data_lcd_reason_input="true"),
        data_glucometer="true",
        data_lcd_digits=json.dumps(DIGIT_SEGMENTS),
        data_lcd_reasons=json.dumps(LCD_REASONS),
        cls="meter",
    )
    return Dialog(
        Div(
            Form(
                meter,
                Div(id=error_id, cls="meter_error w-full"),
                onclick="event.stopPropagation()",
                onsubmit="return false;",
                # showModal() focuses the first focusable element, and the
                # time's native input would open its picker on a phone.
                tabindex="-1",
                autofocus=True,
                cls="meter_sheet",
            ),
            id=modal_id,
            onclick=close_modal_js(modal_id),
            cls=MODAL_LAYER_CLS,
        ),
        cls="db_modal",
        data_glucometer_modal="true",
        data_meter_new=None if editing else "true",
    )
