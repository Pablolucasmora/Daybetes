"""The morning check-in pop-up (frontend_conventions.md §9.22, decisions of the
user of 2026-12-03 and 2026-12-13): a drawn twin-bell alarm clock instead of a
card, in the web's light materials, like the glucometer and the scale.

Its face holds, from top to bottom:
- the display: the time, the morning the check-in is for (it opens the date
  picker), and a second line with why WOKE came on and, on the finger-check
  days, a blinking drop;
- the mixing desk: SLEEP and STRESS faders and the LOGGED knob, with WHY? under
  it when not everything got logged;
- the day row: the WOKE switch and the day question, which asks about what
  stayed open (study §2.2 O) or, with nothing open, `A USUAL DAY YESTERDAY?`;
- WHAT WAS DIFFERENT?, unfolded by NO… or +: the day contexts (periods) and the
  hour contexts, each with its own follow-up question, and MORE + for the rest
  and for one's own words;
- FINGER CHECK, NOTE and ✓.

Nothing untouched has an answer: a fader waits in the middle, dimmed; the knob
waits off. The answers live in hidden inputs; static/js/alarm_clock.js moves
them with the controls, unfolds the drawers and rings the clock when it opens.
A drawer is a grid that goes from 0fr to 1fr, with its padding on a child, so a
closed one takes no room. The ids and the URLs follow components/study_log.py.
"""

import json
from datetime import date, datetime, timedelta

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
from DayBetes_food.domain.check_in import (
    DAY_KINDS_WITH_END,
    HOUR_KEYS,
    MAIN_KEYS,
    STRESS_KEY,
    STRESS_KINDS,
    CarriedAsk,
    CheckInContext,
    hour_key,
)
from DayBetes_food.domain.constants import (
    ContextEventKind,
    IllnessTrend,
    IllnessType,
    LoggedShare,
    NotLoggedReason,
    PeriodKind,
)
from DayBetes_food.domain.study_log import LOG_KIND_MAX_LENGTH, NOTE_MAX_LENGTH

# (field, label on the desk, word of each step 0-4)
FADERS = (
    ("sleep_quality", "SLEEP", ("Very bad", "Bad", "OK", "Good", "Very good")),
    ("stress", "STRESS", ("None", "Low", "Some", "High", "Very high")),
)
_UNTOUCHED = 2

# What the keys say: short, in capitals, like a clock's.
DAY_LABELS = {
    PeriodKind.ILLNESS.value: "ILL",
    PeriodKind.TRAVEL.value: "TRIP",
    PeriodKind.HOLIDAYS.value: "HOLIDAY",
    PeriodKind.EXAMS.value: "EXAM SEASON",
    PeriodKind.ROUTINE_CHANGE.value: "NEW ROUTINE",
    PeriodKind.TREATMENT_CHANGE.value: "NEW TREATMENT",
    PeriodKind.OTHER.value: "OTHER",
}
HOUR_LABELS = {
    STRESS_KEY: "STRESS",
    ContextEventKind.NIGHT_OUT.value: "PARTY",
    ContextEventKind.RELAXATION.value: "RELAX",
}
STRESS_LABELS = (
    (ContextEventKind.EXAM.value, "EXAM"),
    (ContextEventKind.INTERVIEW.value, "INTERVIEW"),
    (ContextEventKind.PRESENTATION.value, "TALK"),
    (ContextEventKind.COMPETITION.value, "MATCH"),
    (ContextEventKind.OTHER_STRESS.value, "OTHER"),
)
ILLNESS_LABELS = (
    (IllnessType.RESPIRATORY.value, "THROAT · NOSE"),
    (IllnessType.GASTROINTESTINAL.value, "STOMACH"),
    (IllnessType.LOCAL_INFECTION.value, "SKIN · TOOTH"),
    (IllnessType.OTHER.value, "OTHER"),
)
TREND_LABELS = (
    (IllnessTrend.SAME.value, "SAME"),
    (IllnessTrend.BETTER.value, "BETTER"),
    (IllnessTrend.WORSE.value, "WORSE"),
    (IllnessTrend.OVER.value, "OVER"),
)
LOGGED_LABELS = (
    (LoggedShare.ALL.value, "ALL"),
    (LoggedShare.MOST.value, "MOST"),
    (LoggedShare.SOME.value, "SOME"),
    (LoggedShare.NONE.value, "NONE"),
)
REASON_LABELS = (
    (NotLoggedReason.AWAY.value, "AWAY"),
    (NotLoggedReason.NO_TIME.value, "NO TIME"),
    (NotLoggedReason.TIRED.value, "TIRED"),
    (NotLoggedReason.NOT_IN_MOOD.value, "NOT IN THE MOOD"),
)

DROP_ICON = (
    '<svg viewBox="0 0 12 16" class="clock_drop" aria-hidden="true">'
    '<path d="M6 1C6 1 1 7.2 1 10.4a5 5 0 0 0 10 0C11 7.2 6 1 6 1Z"/></svg>'
)


def _label(labels: dict, kind: str) -> str:
    return labels.get(kind, kind.upper())


def _dm(day: date) -> str:
    return f"{day.day:02d}-{day.month:02d}"


def _key(text, *, pressed: bool = False, cls: str = "clock_btn", **attrs):
    return Button(text, type="button", aria_pressed="true" if pressed else "false", cls=cls, **attrs)


def _choice(name: str, current: str | None, options, *, cls: str = "clock_seg", extra=None, **attrs):
    """Keys of which one or none is pressed; the answer is a hidden input. A
    pressed key tapped again leaves no answer."""
    return Div(
        Input(type="hidden", name=name, value=current or "", data_clock_value="true"),
        *[_key(text, pressed=value == current, data_value=value, cls="clock_btn clock_chip") for value, text in options],
        extra,
        data_clock_single="true",
        cls=cls,
        **attrs,
    )


def _drawer(name: str, *children, open: bool = False, box: bool = False):
    """A part that unfolds under what asked for it. Closed it takes no room:
    the padding is on the child, never on the grid item."""
    inner = Div(*children, cls="clock_box") if box else Div(*children, cls="clock_drawer_body")
    return Div(
        Div(inner, cls="clock_drawer_in"),
        data_clock_drawer=name,
        data_open="true" if open else None,
        inert=None if open else True,
        cls="clock_drawer",
    )


def _stepper(*, name: str, value: date | None, min_day: date, **attrs):
    """A date in a small display with − and +, one day each, and NOT SURE."""
    return Div(
        Input(type="hidden", name=name, value=value.isoformat() if value else "", data_clock_date_value="true"),
        Div(
            _key("−", aria_label="One day less", data_step="-1", cls="clock_btn clock_step"),
            Span(_dm(value) if value else "-- --", cls="clock_minilcd", data_clock_date_read="true"),
            _key("+", aria_label="One day more", data_step="1", cls="clock_btn clock_step"),
            _key("NOT SURE", pressed=value is None, data_unsure="true", cls="clock_btn clock_chip"),
            cls="clock_stepper_row",
        ),
        Span("", cls="clock_hint", data_clock_date_hint="true"),
        data_clock_date="true",
        data_min=min_day.isoformat(),
        cls="clock_stepper",
        **attrs,
    )


# --- The day row --------------------------------------------------------------------


def _plus():
    return _key("+", aria_label="Something else was different", data_clock_open="other", cls="clock_btn")


def _carried_rows(context: CheckInContext, values):
    """One row for each period that stayed open, and the drawer of its date."""
    rows, drawers = [], []
    log_date = context.log_date
    yesterday = log_date - timedelta(days=1)
    last = len(context.carried) - 1
    for index, period in enumerate(context.carried):
        label = _label(DAY_LABELS, period.kind)
        ask = period.ask(log_date)
        plus = _plus() if index == last else None
        if ask is CarriedAsk.ILLNESS:
            trend = values.illness_trend.value if values and values.illness_trend else None
            rows.append(
                Div(
                    Span(f"STILL {label}? ", Span(f"DAY {period.day_number(log_date)}", cls="clock_tag"), cls="clock_key_label"),
                    _choice("illness_trend", trend, TREND_LABELS, cls="clock_seg clock_seg_tight", extra=plus),
                    cls="clock_dayq",
                )
            )
        elif ask is CarriedAsk.OPEN:
            rows.append(
                Div(
                    Span(f"STILL {label}?", cls="clock_key_label"),
                    _choice(f"carry_{period.id}", None, (("yes", "YES"), ("over", "OVER")), extra=plus),
                    cls="clock_dayq",
                )
            )
        elif ask is CarriedAsk.GOES_ON:
            drawer = f"carry-until-{period.id}"
            rows.append(
                Div(
                    Span("YESTERDAY", cls="clock_key_label"),
                    Div(
                        _key(
                            f"{label} · TO {_dm(period.ended_on)}",
                            pressed=True,
                            aria_label=f"{label.capitalize()} until {_dm(period.ended_on)}: change the end",
                            data_clock_open=drawer,
                            cls="clock_btn clock_lit",
                        ),
                        plus,
                        cls="clock_seg",
                    ),
                    Span(f"Day {period.day_number(log_date)} of {period.length()} · goes on by itself", cls="clock_hint"),
                    cls="clock_dayq",
                )
            )
            drawers.append(
                _drawer(
                    drawer,
                    Span(f"{label} UNTIL", cls="clock_key_label"),
                    _stepper(name=f"until_{period.id}", value=period.ended_on, min_day=yesterday),
                    box=True,
                )
            )
        else:
            drawer = f"carry-until-{period.id}"
            rows.append(
                Div(
                    Span(f"{label} ENDED YESTERDAY?", cls="clock_key_label"),
                    _choice(
                        f"carry_{period.id}",
                        None,
                        (("yes", "YES"), ("plus1", "+1 DAY"), ("later", "LATER…")),
                        extra=plus,
                        data_clock_later=drawer,
                    ),
                    Span(f"It was planned until {_dm(period.ended_on)}", cls="clock_hint"),
                    cls="clock_dayq",
                )
            )
            drawers.append(
                _drawer(
                    drawer,
                    Span(f"{label} UNTIL", cls="clock_key_label"),
                    _stepper(name=f"until_{period.id}", value=None, min_day=log_date),
                    box=True,
                )
            )
    return rows, drawers


def _usual_day_row(values):
    current = None
    if values and values.usual_day is not None:
        current = "yes" if values.usual_day else "no"
    return Div(
        Span("A USUAL DAY YESTERDAY?", cls="clock_key_label"),
        _choice("usual_day", current, (("yes", "YES"), ("no", "NO…")), data_clock_day="true"),
        cls="clock_dayq",
    )


# --- What was different -------------------------------------------------------------


def _day_chip(kind: str, *, can_end: bool, spare: bool = False):
    """A day context: marked, it sends its kind and its end (empty = open).
    A spare one waits hidden until the search field brings it out."""
    return Span(
        _key(_label(DAY_LABELS, kind), cls="clock_btn clock_chip", data_clock_chip="day"),
        Input(type="hidden", name="period_kind", value=kind, disabled=True),
        Input(type="hidden", name="period_until", value="", disabled=True, data_clock_until=kind if can_end else None),
        data_clock_kind=kind,
        data_clock_spare="true" if spare else None,
        cls="hidden" if spare else "contents",
    )


def _hour_chip(key: str, *, marked: str | None, logged: bool, spare: bool = False):
    """An hour context, without hours. `marked` is the kind it was saved as
    (a stress key keeps the stress kind chosen); one already logged with its
    hours yesterday comes lit and sends nothing."""
    pressed = marked is not None or logged
    value = marked or (ContextEventKind.OTHER_STRESS.value if key == STRESS_KEY else key)
    return Span(
        _key(
            _label(HOUR_LABELS, key),
            pressed=pressed,
            cls="clock_btn clock_chip",
            data_clock_chip="hour",
            data_logged="true" if logged else None,
            disabled=logged,
            title="Already logged with its hours" if logged else None,
        ),
        None if logged else Input(type="hidden", name="moments", value=value, disabled=not pressed),
        data_clock_kind=key,
        data_clock_spare="true" if spare else None,
        cls="hidden" if spare else "contents",
    )


def _group(label: str, chips, **attrs):
    return Div(Span(label, cls="clock_key_label clock_group_label"), Div(*chips, cls="clock_chips"), cls="clock_group", **attrs)


def _follow_ups(day_kinds, stress_kind: str | None, log_date: date):
    """The question each key opens under the keys when marked."""
    drawers = []
    if PeriodKind.ILLNESS.value in day_kinds:
        drawers.append(
            _drawer(
                f"day-{PeriodKind.ILLNESS.value}",
                Span("ILL · WHAT KIND? ", Span("OPTIONAL", cls="clock_tag"), cls="clock_key_label"),
                _choice("illness_type", None, ILLNESS_LABELS, cls="clock_chips"),
                box=True,
            )
        )
    for kind in day_kinds:
        if kind in DAY_KINDS_WITH_END:
            drawers.append(
                _drawer(
                    f"day-{kind}",
                    Span(f"{_label(DAY_LABELS, kind)} UNTIL", cls="clock_key_label"),
                    _stepper(name="", value=None, min_day=log_date - timedelta(days=1), data_clock_until_for=kind),
                    box=True,
                )
            )
    drawers.append(
        _drawer(
            f"hour-{STRESS_KEY}",
            Span("STRESS · WHAT? ", Span("OPTIONAL", cls="clock_tag"), cls="clock_key_label"),
            _choice("", stress_kind, STRESS_LABELS, cls="clock_chips", data_clock_stress="true"),
            Span("With its hours, log it when it happens: it tells more.", cls="clock_hint"),
            box=True,
        )
    )
    return drawers


def _different(context: CheckInContext | None, values, log_date: date):
    """WHAT WAS DIFFERENT?: the main keys, a search field for the rest and
    one's own words, and the follow-up questions. Correcting a past check-in, only the
    hour contexts (its periods are edited in Log)."""
    marked = {hour_key(kind): kind for kind in (values.moments or ())} if values else {}
    logged = {hour_key(kind) for kind in (context.logged_moments if context else ())}
    hour_keys = context.hour_keys if context else HOUR_KEYS + tuple(k for k in marked if k not in HOUR_KEYS)
    carried = {period.kind for period in context.carried} if context else set()
    day_keys = tuple(kind for kind in context.day_keys if kind not in carried) if context else ()
    # Each row shows MAIN_KEYS; the rest wait hidden for the search field, and
    # one already lit goes under it, with the ones picked there.
    main_hours, other_hours = list(hour_keys[:MAIN_KEYS]), hour_keys[MAIN_KEYS:]
    lit_hours = [k for k in other_hours if k in marked or k in logged]
    spare_hours = [k for k in other_hours if k not in lit_hours]
    main_days, spare_days = day_keys[:MAIN_KEYS], day_keys[MAIN_KEYS:]

    def hours(keys, spare=False):
        return [_hour_chip(k, marked=marked.get(k), logged=k in logged and k not in marked, spare=spare) for k in keys]

    def days(keys, spare=False):
        return [_day_chip(k, can_end=k in DAY_KINDS_WITH_END, spare=spare) for k in keys]

    stress_kind = marked.get(STRESS_KEY)
    open_now = bool(marked) or (values is not None and values.usual_day is False)
    return _drawer(
        "other",
        Span("WHAT WAS DIFFERENT? ", Span("PICK ANY", cls="clock_tag"), cls="clock_key_label clock_center"),
        Div(
            _group("ALL DAY", days(main_days) + days(spare_days, spare=True), data_clock_group="day") if context else None,
            _group("A FEW HOURS", hours(main_hours) + hours(spare_hours, spare=True), data_clock_group="hour"),
            cls="clock_groups",
        ),
        _search(),
        Div(*hours(lit_hours), data_clock_picked="true", cls="clock_chips clock_picked"),
        *_follow_ups(day_keys, stress_kind if stress_kind in STRESS_KINDS else None, log_date),
        _own_until_template(log_date) if context else None,
        open=open_now,
    )


def _search():
    """Something else: a search field over the keys that are not shown (the
    rest of the list and one's own words), which also adds new words as a
    day or as a few hours. Its list floats over the clock, as in the Food
    forms (frontend §9.1, §9.22); what is picked goes under the field."""
    return Div(
        Input(
            type="text",
            maxlength=str(LOG_KIND_MAX_LENGTH),
            placeholder="Something else…",
            aria_label="Something else that was different",
            autocomplete="off",
            enterkeyhint="done",
            data_clock_search="true",
            cls="clock_input",
        ),
        # The panel's own rule hides what overflows; this list scrolls.
        Div(data_clock_results="true", hidden=True, cls="searchable_suggestions clock_results", style="overflow-y:auto"),
        cls="clock_search",
    )


def _own_until_template(log_date: date):
    """The UNTIL question of a day context written in one's own words, copied
    by static/js/alarm_clock.js for each one added."""
    return Template(
        _drawer(
            "day-",
            Span(" UNTIL", cls="clock_key_label", data_clock_own_label="true"),
            _stepper(name="", value=None, min_day=log_date - timedelta(days=1), data_clock_until_for=""),
            box=True,
        ),
        data_clock_own_until="true",
    )


# --- The display and the desk ---------------------------------------------------------


def _display(at: datetime, log_date, editing: bool, context: CheckInContext | None, woke: bool):
    wake = context.wake if context else None
    wake_text = ""
    if wake is not None:
        units = f" · {wake.units:g}U" if wake.units is not None else (" · RESCUE" if wake.rescue else " · FOOD")
        wake_text = f"WOKE {wake.at_local:%H:%M}{units}"
    return Div(
        Div(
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
            cls="clock_display_top",
        ),
        Div(
            Span(wake_text if woke else "", data_clock_wake_line=wake_text, cls="clock_wake_line"),
            Span(NotStr(DROP_ICON), "CHECK", cls="clock_lcd_check", data_clock_lcd_check="true")
            if context and context.finger_check
            else None,
            cls="clock_lcd_row lcd_text",
        ),
        data_lcd="true",
        cls="clock_display",
    )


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


def _knob(current: str | None):
    """LOGGED: a knob that turns to the next answer with each tap; off until then."""
    return Div(
        Span("LOGGED", cls="clock_fader_label"),
        Button(
            *[
                Span(text, cls="clock_knob_mark", style=f"--i:{i}", data_on="true" if value == current else None)
                for i, (value, text) in enumerate(LOGGED_LABELS)
            ],
            Span(Span(cls="clock_knob_pointer"), cls="clock_knob_cap"),
            type="button",
            aria_label="How much of yesterday got logged",
            data_clock_knob="true",
            data_touched="true" if current else None,
            cls="clock_knob",
        ),
        Span(dict(LOGGED_LABELS).get(current, "—"), cls="clock_fader_word", data_clock_knob_word="true"),
        Input(type="hidden", name="logged", value=current or "", data_clock_knob_value="true"),
        data_positions=json.dumps(LOGGED_LABELS),
        cls="clock_knob_wrap",
    )


def AlarmClockModal(
    modal_id: str,
    now_local: datetime,
    *,
    post_url: str,
    error_id: str,
    values=None,
    delete_modal_id=None,
    context: CheckInContext | None = None,
    finger_check_modal_id: str | None = None,
):
    """The clock as a pop-up: a new check-in (with `context`, what the morning
    asks about), `values` to fill it (today's, done already), or, with
    `delete_modal_id`, one to correct: then only its own answers, no periods."""
    editing = delete_modal_id is not None
    if editing:
        context = None
    log_date = values.log_date if values else now_local.date()
    note = values.note if values else None
    woke = values.woke_by_diabetes if values else bool(context and context.wake)
    logged = values.logged.value if values and values.logged else None
    reason = values.not_logged_reason.value if values and values.not_logged_reason else None

    if context and context.carried:
        rows, carry_drawers = _carried_rows(context, values)
    else:
        rows, carry_drawers = [_usual_day_row(values)], []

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
    finger = (
        Button(
            Span(cls="clock_led", aria_hidden="true"),
            NotStr(DROP_ICON),
            Span("FINGER CHECK"),
            type="button",
            aria_label="Finger check before eating",
            data_clock_finger=finger_check_modal_id,
            aria_pressed="false",
            cls="clock_btn clock_finger",
        )
        if context and context.finger_check and finger_check_modal_id
        else None
    )
    face = Div(
        _display(now_local, log_date, editing, context, woke),
        Div(
            *[_fader(name, label, words, getattr(values, name) if values else None) for name, label, words in FADERS],
            _knob(logged),
            cls="clock_desk",
        ),
        _drawer(
            "why",
            Span("WHY? ", Span("OPTIONAL", cls="clock_tag"), cls="clock_key_label"),
            _choice("not_logged_reason", reason, REASON_LABELS, cls="clock_chips"),
            open=logged is not None and logged != LoggedShare.ALL.value,
        ),
        Div(
            Label(
                Input(
                    type="checkbox",
                    checked=woke,
                    aria_label="Woke up in the night for the diabetes",
                    data_clock_woke="true",
                    cls="clock_switch_input",
                ),
                Span(Span(cls="clock_switch_knob"), cls="clock_switch", aria_hidden="true"),
                Span("WOKE", cls="clock_key_label"),
                cls="clock_switch_label clock_woke",
            ),
            Input(type="hidden", name="woke", value="yes" if woke else "no", data_clock_woke_answer="true"),
            Div(*rows, cls="clock_daywrap"),
            cls="clock_keys clock_dayrow",
        ),
        *carry_drawers,
        _different(context, values, log_date),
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
            finger,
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
        data_log_date=log_date.isoformat(),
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
