"""The morning check-in pop-up (frontend_conventions.md §9.22, decisions of the
user of 2026-12-03): a drawn twin-bell alarm clock instead of a card, in the
web's light materials, like the glucometer and the scale. Its face holds a
small display on top (the time, and the morning the check-in is for, which
opens the date picker) and, below, a mixing desk: one fader for each 0-4
answer (sleep, stress, mood), the switch of the symptoms, NOTE, and ✓.

A fader of a new check-in starts untouched, in the middle and dimmed, with no
answer: it only counts once it is moved, so a morning in a hurry does not save
a "2" nobody chose. A tap on the knob of an answered fader, without
moving it, takes its answer away again (one moved by mistake). The answers live in hidden inputs (`data-clock-answer`);
static/js/alarm_clock.js moves them with the faders and rings the clock when
it opens. The ids and the URLs follow components/study_log.py.
"""

import json
from datetime import datetime

from fasthtml.common import *

from DayBetes_food.components.settings.my_day_settings import MORNING_CHECK_IN_URL

from DayBetes_food.components.glucometer import (
    BRAND_LOGO,
    SAVE_ICON,
    lcd_colon,
    lcd_date_text,
    lcd_digits,
    lcd_time_text,
    lcd_zone,
    DIGIT_SEGMENTS,
)
from DayBetes_food.components.modal import MODAL_LAYER_CLS, close_modal_js, open_modal_js
from DayBetes_food.domain.study_log import NOTE_MAX_LENGTH

# (field, label on the desk, word of each step 0-4)
FADERS = (
    ("sleep_quality", "SLEEP", ("Very bad", "Bad", "OK", "Good", "Very good")),
    ("stress", "STRESS", ("None", "Low", "Some", "High", "Very high")),
    ("mood", "MOOD", ("Very low", "Low", "OK", "Good", "Very good")),
)
_UNTOUCHED = 2


def _fader(name: str, label: str, words: tuple, current: int | None):
    """A vertical fader (a real range input) and the answer it sets."""
    touched = current is not None
    return Div(
        Span(label, cls="clock_fader_label"),
        Label(
            Span(cls="clock_fader_slot", aria_hidden="true"),
            Span(*[Span(cls="clock_fader_tick") for _ in range(5)], cls="clock_fader_ticks", aria_hidden="true"),
            Input(
                type="range",
                min="0",
                max="4",
                step="1",
                value=str(current if touched else _UNTOUCHED),
                aria_label=label.capitalize(),
                data_clock_fader=name,
                cls="clock_fader_input",
            ),
            cls="clock_fader_track",
        ),
        Span(words[current] if touched else "—", cls="clock_fader_word", data_clock_word=name),
        Input(type="hidden", name=name, value=str(current) if touched else "", data_clock_answer=name),
        data_words=json.dumps(words),
        data_touched="true" if touched else None,
        cls="clock_fader",
    )


def _display(at: datetime, log_date, editing: bool):
    return Div(
        lcd_zone(
            *lcd_digits(lcd_time_text(at)[:2], 2, "lcd_small"),
            lcd_colon(),
            *lcd_digits(lcd_time_text(at)[2:], 2, "lcd_small"),
            native=Span(),
            cls="lcd_time clock_time",
        ),
        Span("EDIT", cls="scale_badge") if editing else None,
        lcd_zone(
            *lcd_digits(lcd_date_text(datetime.combine(log_date, at.time())), 5, "lcd_small"),
            native=Input(
                type="date",
                name="log_date",
                value=log_date.isoformat(),
                aria_label="Morning of",
                data_lcd_day="true",
                cls="lcd_native",
            ),
            cls="lcd_date",
        ),
        data_lcd="true",
        cls="clock_display",
    )


def AlarmClockModal(modal_id: str, now_local: datetime, *, post_url: str, error_id: str, values=None, delete_modal_id=None):
    """The clock as a pop-up: a new check-in, `values` to fill it (today's,
    done already), or, with `delete_modal_id`, one to correct."""
    editing = delete_modal_id is not None
    log_date = values.log_date if values else now_local.date()
    symptoms = values.symptoms if values else False
    note = values.note if values else None
    faders = [_fader(name, label, words, getattr(values, name) if values else None) for name, label, words in FADERS]
    brand = Div(
        Img(src=BRAND_LOGO, alt="DayBetes", cls="meter_brand_logo"),
        Button(
            "DELETE",
            type="button",
            aria_label="Delete check-in",
            cls="meter_brand_delete",
            onclick=close_modal_js(modal_id) + open_modal_js(delete_modal_id),
        )
        if editing
        else None,
        cls="clock_brand",
    )
    face = Div(
        _display(now_local, log_date, editing),
        Div(*faders, cls="clock_desk"),
        # The note unfolds over the keys, inside the face.
        Div(
            Div(
                Textarea(
                    note or "",
                    name="note",
                    rows="2",
                    maxlength=str(NOTE_MAX_LENGTH),
                    placeholder="Anything about last night or yesterday",
                    aria_label="Note",
                    cls="clock_note_field",
                ),
                cls="min-h-0 overflow-hidden",
            ),
            data_clock_note="true",
            data_open="true" if note else None,
            inert=None if note else True,
            cls="clock_note",
        ),
        Div(
            Label(
                Input(
                    type="checkbox",
                    checked=symptoms,
                    aria_label="Any symptom of illness yesterday",
                    data_clock_symptoms="true",
                    cls="clock_switch_input",
                ),
                Span(Span(cls="clock_switch_knob"), cls="clock_switch", aria_hidden="true"),
                Span("SYMPTOMS", cls="clock_key_label"),
                cls="clock_switch_label",
            ),
            Input(type="hidden", name="symptoms", value="yes" if symptoms else "no", data_clock_symptoms_answer="true"),
            Button(
                "NOTE ·" if note else "NOTE +",
                type="button",
                aria_label="Note",
                data_clock_note_toggle="true",
                cls="clock_key_label clock_note_toggle",
            ),
            Button(
                NotStr(SAVE_ICON),
                type="button",
                aria_label="Save check-in",
                cls="clock_save",
                hx_post=post_url,
                hx_include="closest form",
                hx_target=f"#{error_id}",
                hx_swap="innerHTML",
                hx_disabled_elt="this",
            ),
            cls="clock_keys",
        ),
        brand,
        cls="clock_face",
    )
    clock = Div(
        Span(cls="clock_handle", aria_hidden="true"),
        Span(Span(cls="clock_bell_cap"), cls="clock_bell clock_bell_left", aria_hidden="true"),
        Span(Span(cls="clock_bell_cap"), cls="clock_bell clock_bell_right", aria_hidden="true"),
        Div(face, cls="clock_body"),
        Span(cls="clock_leg clock_leg_left", aria_hidden="true"),
        Span(cls="clock_leg clock_leg_right", aria_hidden="true"),
        data_clock="true",
        data_lcd_digits=json.dumps(DIGIT_SEGMENTS),
        cls="clock",
    )
    return Dialog(
        Div(
            Form(
                clock,
                Div(id=error_id, cls="meter_error w-full"),
                # Turns the morning check-in off from where it is asked; Settings
                # turns it back on (frontend_conventions.md §9.18).
                None
                if editing
                else Button(
                    "Don't ask me again",
                    type="button",
                    cls="clock_opt_out",
                    hx_post=MORNING_CHECK_IN_URL,
                    hx_vals=json.dumps({"enabled": "false", "modal": modal_id}),
                    hx_target=f"#{error_id}",
                    hx_swap="innerHTML",
                    hx_disabled_elt="this",
                ),
                onclick="event.stopPropagation()",
                onsubmit="return false;",
                tabindex="-1",
                autofocus=True,
                cls="clock_sheet",
            ),
            id=modal_id,
            onclick=close_modal_js(modal_id),
            cls=MODAL_LAYER_CLS,
        ),
        cls="db_modal",
        data_clock_modal="true",
    )
