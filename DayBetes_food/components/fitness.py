"""Sport, sleep and body (frontend_conventions.md §9.25): the `Fitness` tab of the
History, the row of a workout and its detail. Reference sketch:
plan/bocetos/fitness.html. It renders what services/fitness.py read."""

import json
from datetime import datetime, timedelta

from fasthtml.common import *

from DayBetes_food.components.modal import (
    ConfirmActionModal,
    ModalLayer,
    close_modal_js,
    modal_confirm_button,
    modal_secondary_button,
    open_modal_js,
)
from DayBetes_food.components.navigation import back_js
from DayBetes_food.domain.constants import MealType, StopAnswer, WorkoutKind, WorkoutOrigin
from DayBetes_food.domain.glucose import CGM_GAP_MINUTES, GLUCOSE_HIGH, GLUCOSE_LOW
from DayBetes_food.domain.health import EFFORT_RANGE, WORKOUT_NAME_MAX_LENGTH, WORKOUT_MINUTES_RANGE
from DayBetes_food.domain.study_log import NOTE_MAX_LENGTH

_INK = "var(--color-ink)"
_PILL_CLS = "rounded-full px-2 py-0.5 text-[11px] bg-control border border-line whitespace-nowrap tabular-nums"
_ROW_CLS = "food_entry w-full! px-3 py-2.5 flex items-center gap-2"
_CARD_CLS = "web_container w-full p-4 flex flex-col gap-2"
_SUB_CLS = "text-xs text-muted"
_FIELD_CLS = "web_input border border-line rounded-lg px-2 py-1 text-base w-full min-w-0"
_CHIP_CLS = "web_button px-4 py-2 text-sm"
SLEEP_WORDS = ("Very bad", "Bad", "OK", "Good", "Very good")  # the scale of the check-in (§9.18)

KIND_LABELS = {
    WorkoutKind.RUNNING: "Run",
    WorkoutKind.WALKING: "Walk",
    WorkoutKind.HIKING: "Hike",
    WorkoutKind.CYCLING: "Ride",
    WorkoutKind.SWIMMING: "Swim",
    WorkoutKind.STRENGTH: "Strength",
    WorkoutKind.HIIT: "HIIT",
    WorkoutKind.TENNIS: "Tennis",
    WorkoutKind.PADEL: "Padel",
    WorkoutKind.TABLE_TENNIS: "Table tennis",
    WorkoutKind.RACKET: "Other racket sport",
    WorkoutKind.FOOTBALL: "Football",
    WorkoutKind.BASKETBALL: "Basketball",
    WorkoutKind.VOLLEYBALL: "Volleyball",
    WorkoutKind.TEAM_SPORT: "Other team sport",
    WorkoutKind.MIND_BODY: "Yoga or pilates",
    WorkoutKind.DANCE: "Dance",
    WorkoutKind.DIVING: "Dive",
    WorkoutKind.CHORES: "Around the house",
    WorkoutKind.OTHER: "Other",
}
_KIND_PLURALS = {
    WorkoutKind.RUNNING: "runs",
    WorkoutKind.WALKING: "walks",
    WorkoutKind.HIKING: "hikes",
    WorkoutKind.CYCLING: "rides",
    WorkoutKind.SWIMMING: "swims",
    WorkoutKind.STRENGTH: "strength workouts",
    WorkoutKind.DIVING: "dives",
}
_ICON_PATHS = {
    "run": "M9.6 2.6a1.3 1.3 0 1 0 .01 0M4 6.2l2.6-1.4 2.2 1-1.9 3.2 2.3 1.7-.5 3.2M6.9 9l-1.2 2.4H2.8M8.8 5.8l1.4 1.9 2.4.2",
    "walk": "M8.4 2.3a1.3 1.3 0 1 0 .01 0M8 5.2 6.8 9l2.2 2 .8 3M6.8 9 5 14M8 5.2 5.4 6.6 5 9M8.2 5.6l1.5 2.2 1.9.5",
    "gym": "M1.5 8h13M4 4.5v7M2.4 6v4M12 4.5v7M13.6 6v4",
    "moon": "M12.8 9.6A5.4 5.4 0 0 1 6.4 3.2a5.4 5.4 0 1 0 6.4 6.4Z",
    "active": "M1.5 8.6h2.7L6 4l3.2 8 1.9-3.4h3.4",
    "hike": "M1.5 13 6 5l2.6 4.3L10.3 7l4.2 6ZM12 2.2a1.3 1.3 0 1 0 .01 0",
    "bike": "M3.9 8.2a2.6 2.6 0 1 0 .01 0M12.1 8.2a2.6 2.6 0 1 0 .01 0M3.9 10.8 6 6h4.2l1.9 4.8M6 6l2 4.8 2.2-4.8-.6-2h1.6M4.9 4.4h2",
    "swim": "M1.5 11.4c1.1 0 1.1 1 2.2 1s1.1-1 2.1-1 1.1 1 2.2 1 1.1-1 2.1-1 1.1 1 2.2 1 1.1-1 2.2-1M12.4 5a1.4 1.4 0 1 0 .01 0M2.8 9.4l4.6-3.3 2.8 3.1M7.4 6.1 5.4 3.8 8 3",
    "dive": "M2 5h8.4v3.2a2 2 0 0 1-2 2c-1.1 0-1.3-1.3-2.2-1.3S5.1 10.2 4 10.2a2 2 0 0 1-2-2ZM13.6 1.8v8.6a3 3 0 0 1-3 3H8.8",
    "bolt": "M9 1.8 3.8 9h3.6l-.8 5.2 5.6-7.4H8.5Z",
    "tennis": "M8 2a6 6 0 1 0 .01 0M4 3.6a6 6 0 0 1 0 8.8M12 3.6a6 6 0 0 0 0 8.8",
    "racket": "M10 1.8a4.1 4.1 0 1 0 .01 0M7.1 8.8 2.4 13.6M7.3 4.2l4.6 4.4M9.4 2l4.5 4.4M12.7 3.2 8.2 7.8",
    "padel": "M9.6 1.8a4.4 4.4 0 1 0 .01 0M6.4 9.2l-4 4.4M8 5h.01M11.2 5h.01M9.6 6.2h.01M8 7.6h.01M11.2 7.6h.01",
    "table_tennis": "M6.8 2a4.6 4.6 0 1 0 .01 0M3 9.4h7.8M8.6 10.6l3 3.4M13.4 3a1.1 1.1 0 1 0 .01 0",
    "football": "M8 2a6 6 0 1 0 .01 0M8 5.5l2.4 1.8-.9 2.8h-3l-.9-2.8ZM8 5.5V2M10.4 7.3l3.4-1.1M9.5 10.1l2 2.8M6.5 10.1l-2 2.8M5.6 7.3 2.2 6.2",
    "basketball": "M8 2a6 6 0 1 0 .01 0M2 8h12M8 2v12M4 3.6a6 6 0 0 1 0 8.8M12 3.6a6 6 0 0 0 0 8.8",
    "volleyball": "M8 2a6 6 0 1 0 .01 0M8 8c-.4-2.4.4-4.6 2.2-5.6M8 8c2.3-.9 4.5-.5 6 1M8 8c-1.9 1.5-4.2 1.9-5.6 1.4M5.3 8.6C4.6 6.4 5 4 6.2 2.3M9.5 5.3c2-.3 3.5.2 4.2 1.2M10.5 8c-.2 2.2-1.6 4.4-3.4 5.8",
    "team": "M5.2 3a1.5 1.5 0 1 0 .01 0M10.8 3a1.5 1.5 0 1 0 .01 0M2.2 12.8V10.6a3 3 0 0 1 5.8-1 3 3 0 0 1 5.8 1v2.2",
    "yoga": "M8 1.8a1.4 1.4 0 1 0 .01 0M8 5.8v4M8 6.2 4.2 9.4M8 6.2l3.8 3.2M8 9.8c-2.2 0-5.6 1.4-5.6 3.2h11.2c0-1.8-3.4-3.2-5.6-3.2Z",
    "music": "M6 11.8V3.6l7-1.5v8.2M4.3 10.2a1.7 1.7 0 1 0 .01 0M11.3 8.6a1.7 1.7 0 1 0 .01 0",
    "home": "M2.2 7.6 8 2.6l5.8 5M3.8 6.6v6.6h8.4V6.6M6.6 13.2V9.6h2.8v3.6",
}
_KIND_ICONS = {
    WorkoutKind.RUNNING: "run",
    WorkoutKind.WALKING: "walk",
    WorkoutKind.HIKING: "hike",
    WorkoutKind.CYCLING: "bike",
    WorkoutKind.SWIMMING: "swim",
    WorkoutKind.DIVING: "dive",
    WorkoutKind.STRENGTH: "gym",
    WorkoutKind.HIIT: "bolt",
    WorkoutKind.TENNIS: "tennis",
    WorkoutKind.PADEL: "padel",
    WorkoutKind.TABLE_TENNIS: "table_tennis",
    WorkoutKind.RACKET: "racket",
    WorkoutKind.FOOTBALL: "football",
    WorkoutKind.BASKETBALL: "basketball",
    WorkoutKind.VOLLEYBALL: "volleyball",
    WorkoutKind.TEAM_SPORT: "team",
    WorkoutKind.MIND_BODY: "yoga",
    WorkoutKind.DANCE: "music",
    WorkoutKind.CHORES: "home",
}


def kind_icon(kind: WorkoutKind) -> str:
    return _KIND_ICONS.get(kind, "active")


def icon_svg(name: str, *, size: int = 16, colour: str = "var(--color-sport-deep)", at: tuple[float, float] | None = None) -> str:
    """One icon; `at` places it inside another SVG."""
    place = f'x="{at[0]:.1f}" y="{at[1]:.1f}" ' if at else ""
    return (
        f'<svg {place}viewBox="0 0 16 16" width="{size}" height="{size}" fill="none" stroke="{colour}" stroke-width="1.5" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{_ICON_PATHS[name]}"/></svg>'
    )


def signed(value: int) -> str:
    return f"−{-value}" if value < 0 else f"+{value}" if value > 0 else "0"


def duration(minutes: float) -> str:
    total = round(minutes)
    return f"{total} min" if total < 60 else f"{total // 60}h {total % 60:02d}"


def _distance(metres: int) -> tuple[str, str]:
    return (f"{metres / 1000:.1f}", "km") if metres >= 1000 else (f"{metres:,}", "m")


def workout_title(workout) -> str:
    return workout.name or KIND_LABELS[workout.kind]


# --- Rows (the day list and the tab) ----------------------------------------------


def _time(at: datetime):
    return Span(at.strftime("%H:%M"), cls="w-10 shrink-0 text-xs text-muted tabular-nums")


def workout_row(workout):
    """A workout of the day; it opens its detail. The change of glucose has no
    colour: going down is neither good nor bad."""
    details = [" ".join(_distance(workout.distance_m))] if workout.distance_m else [duration(workout.minutes)]
    if workout.gels:
        details.append(f"{workout.gels} gel{'s' if workout.gels != 1 else ''}")
    if workout.ended_about is not None:
        details = [f"finished at {workout.ended_about:%H:%M}?"]
    elif workout.stopped_minutes is not None:
        details = [f"stopped for {duration(workout.stopped_minutes)}?"]
    title = workout_title(workout)
    return Button(
        _time(workout.start),
        Span(NotStr(icon_svg(kind_icon(workout.kind))), cls="w-[18px] shrink-0 grid place-items-center"),
        Span(
            Span(title, cls="truncate"),
            Small(" · ".join(details), cls="text-muted text-[11.5px] whitespace-nowrap"),
            cls="flex-1 min-w-0 flex items-center gap-1.5 text-sm text-gray-900 text-left",
        ),
        Span(signed(workout.change), cls=_PILL_CLS, title="Change of glucose, mg/dL") if workout.change is not None else None,
        Span("›", cls="text-muted", aria_hidden="true"),
        type="button",
        aria_label=f"Open {title} at {workout.start:%H:%M}",
        cls=f"{_ROW_CLS} cursor-pointer transition active:scale-[0.99]",
        hx_get=f"/history/workout/{workout.id}",
        hx_target="#main_content",
        hx_push_url="true",
        **{"hx-on:click": "window.scrollTo({ top: 0, behavior: 'auto' });"},
    )


def _stretch_row(stretch, modal_id: str):
    return Button(
        _time(stretch.start),
        Span(
            NotStr(icon_svg("active", colour="var(--color-sport)")), cls="w-[18px] shrink-0 grid place-items-center"
        ),
        Span(
            Span("Active"),
            Small(f"{duration(stretch.minutes)} · what was it?", cls="text-muted text-[11.5px] truncate"),
            cls="flex-1 min-w-0 flex items-center gap-1.5 text-sm text-gray-900 text-left",
        ),
        Span("›", cls="text-muted", aria_hidden="true"),
        type="button",
        aria_label=f"Say what you did at {stretch.start:%H:%M}",
        cls=f"{_ROW_CLS} cursor-pointer transition active:scale-[0.99]",
        onclick=open_modal_js(modal_id),
    )


# --- The pop-up to name a stretch or add a workout -----------------------------------


def _field(label: str, control_id: str, control, cls: str = ""):
    return Div(Label(label, fr=control_id, cls="text-xs text-gray-600"), control, cls=f"flex flex-col gap-1 min-w-0 {cls}")


def workout_modal_id(key: str) -> str:
    return f"workout_form_{key}"


def WorkoutModal(key: str, *, origin: WorkoutOrigin, start: datetime, minutes: int | None):
    """`key` tells the pop-ups of a page apart: `new`, or the hour of a stretch."""
    modal_id, error_id = workout_modal_id(key), f"workout_form_error_{key}"
    ids = lambda name: f"workout_{key}_{name}"  # noqa: E731
    naming = origin is WorkoutOrigin.NAMED
    return ModalLayer(
        Form(
            P("What was it?" if naming else "Add a workout", id=ids("title"), cls="text-lg font-semibold"),
            Input(type="hidden", name="entry", value=origin.value),
            Input(type="hidden", name="form", value=key),
            _field(
                "Kind",
                ids("kind"),
                Select(
                    Option("Choose one", value="", selected=True),
                    *[Option(label, value=kind.value) for kind, label in KIND_LABELS.items()],
                    id=ids("kind"),
                    name="kind",
                    required=True,
                    cls=_FIELD_CLS,
                ),
            ),
            _field(
                "Name (optional)",
                ids("name"),
                Input(id=ids("name"), type="text", name="name", maxlength=str(WORKOUT_NAME_MAX_LENGTH), autocomplete="off", cls=_FIELD_CLS),
            ),
            Div(
                _field("Date", ids("day"), Input(id=ids("day"), type="date", name="day", value=f"{start:%Y-%m-%d}", required=True, cls=_FIELD_CLS)),
                _field("Start", ids("time"), Input(id=ids("time"), type="time", name="time", value=f"{start:%H:%M}", required=True, cls=_FIELD_CLS)),
                _field(
                    "Minutes",
                    ids("minutes"),
                    Input(
                        id=ids("minutes"), type="text", inputmode="numeric", name="minutes", value=str(minutes or ""),
                        required=True, maxlength=str(len(f"{WORKOUT_MINUTES_RANGE.maximum:g}")), autocomplete="off", cls=_FIELD_CLS,
                    ),
                ),
                _field(
                    "Effort, 1 to 10 (optional)",
                    ids("effort"),
                    Select(
                        Option("–", value="", selected=True),
                        *[Option(str(n), value=str(n)) for n in range(int(EFFORT_RANGE.minimum), int(EFFORT_RANGE.maximum) + 1)],
                        id=ids("effort"),
                        name="effort",
                        cls=_FIELD_CLS,
                    ),
                ),
                cls="grid grid-cols-2 gap-3",
            ),
            Div(id=error_id, aria_live="polite"),
            Div(
                modal_secondary_button("Cancel", onclick=close_modal_js(modal_id)),
                modal_confirm_button("Save", submit=True),
                cls="flex items-center gap-2 justify-end",
            ),
            hx_post="/fitness/workout",
            hx_target=f"#{error_id}",
            hx_swap="innerHTML",
            hx_disabled_elt="find button[type='submit']",
            aria_labelledby=ids("title"),
            data_skip_page_loading="true",
            cls="flex flex-col gap-3",
        ),
        modal_id=modal_id,
    )


# --- The tab ---------------------------------------------------------------------


def _usual_bar(measure) -> object | None:
    """The user's usual range with the mark of this value."""
    if measure.usual is None:
        return None
    low, high = measure.usual.low, measure.usual.high
    room = max((high - low) * 0.8, 1)
    start, end = min(low - room, measure.value), max(high + room, measure.value)
    place = lambda v: (v - start) / (end - start) * 96 + 2  # noqa: E731
    return Div(
        Span(cls="absolute top-0 h-2 rounded-full bg-sport-soft", style=f"left:{place(low):.1f}%;width:{place(high) - place(low):.1f}%"),
        Span(cls="absolute -top-[3px] w-1 h-3.5 rounded-full bg-ink -translate-x-1/2", style=f"left:{place(measure.value):.1f}%"),
        cls="relative h-2 rounded-full bg-line-soft my-1.5",
        aria_hidden="true",
    )


def _usual_words(measure, show) -> str:
    if measure.usual is None:
        return "Not enough days yet to know your usual."
    place = {"below": "Below", "in": "In", "above": "Above"}[measure.usual.place(measure.value)]
    return f"{place} your usual {show(measure.usual.low)} – {show(measure.usual.high)}."


def _hm(minutes: float) -> str:
    total = round(minutes)
    return f"{total // 60}h {total % 60:02d}"


def _head(title: str, right: str | None = None):
    return Div(
        P(title, cls="web_section_label"),
        Span(right, cls=f"{_SUB_CLS} tabular-nums") if right else None,
        cls="flex items-center justify-between gap-2",
    )


def _night(fitness_day):
    night = fitness_day.night
    naps = [P(f"Nap · {duration(nap.asleep_minutes)}", cls=_SUB_CLS) for nap in fitness_day.naps]
    said = f"You said: {SLEEP_WORDS[fitness_day.said]}" if fitness_day.said is not None else None
    if night is None:
        return (_head("Last night", said), P("The watch recorded no sleep.", cls=_SUB_CLS), *naps)
    glucose = f" Glucose: {night.glucose[0]}–{night.glucose[1]}." if night.glucose else ""
    return (
        _head("Last night", f"{night.start:%H:%M} – {night.end:%H:%M}"),
        Div(
            Span(
                Span(_hm(night.asleep.value), cls="text-[26px] font-extrabold tracking-tight tabular-nums leading-none"),
                Span(" asleep", cls="text-xs text-muted font-semibold"),
            ),
            Span(said, cls=_SUB_CLS) if said else None,
            cls="flex items-end justify-between gap-2",
        ),
        _usual_bar(night.asleep),
        P(_usual_words(night.asleep, _hm) + glucose, cls=_SUB_CLS),
        *naps,
    )


def _line(label: str, value: str, extra: str | None = None):
    return Div(
        Span(label, cls="text-gray-700"),
        Span(B(value, cls="tabular-nums text-gray-900"), Span(f" {extra}", cls=f"{_SUB_CLS} tabular-nums") if extra else None, cls="text-right"),
        cls="flex items-baseline justify-between gap-3 py-1.5 border-b border-line-soft last:border-b-0 text-sm",
    )


def _body(fitness_day):
    rows = []
    for label, measure, unit in (
        ("Heart rate, asleep", fitness_day.sleep_bpm, "bpm"),
        ("Heart variability, asleep", fitness_day.night_hrv, "ms"),
    ):
        if measure is None:
            continue
        extra = f"usual {measure.usual.low:.0f}–{measure.usual.high:.0f}" if measure.usual else None
        rows.append(_line(label, f"{measure.value:.0f} {unit}", extra))
    if not rows:
        return None
    return Div(_head("Your body last night"), Div(*rows), cls=_CARD_CLS)


_MOVE_FILL = {"still": "rgb(43 38 34 / .12)", "active": "var(--color-sport-soft)", "workout": "var(--color-sport)"}


def _movement(fitness_day):
    bars = fitness_day.half_hours
    if all(bar.mets is None for bar in bars):
        return None
    top = 10.0  # METs of a steady run; above it the bar is full
    parts = ['<svg viewBox="0 0 316 66" width="100%" role="img" aria-label="Movement through the day, by half hours">']
    for index, bar in enumerate(bars):
        if bar.mets is None:
            continue
        height = max(min(bar.mets, top) * 4.6, 1.5)
        parts.append(
            f'<rect x="{index * 6.58 + 1:.1f}" y="{50 - height:.1f}" width="4.8" height="{height:.1f}" rx="2" fill="{_MOVE_FILL[bar.kind]}"/>'
        )
    for hour in (0, 6, 12, 18, 24):
        x = min(max(hour / 24 * 316, 6), 310)
        parts.append(f'<text class="glucose_axis" x="{x:.1f}" y="63" text-anchor="middle">{hour % 24:02d}</text>')
    parts.append("</svg>")
    active = f"{duration(fitness_day.active_minutes)} active, not training" if fitness_day.active_minutes else None
    return Div(
        _head("Movement", active),
        NotStr("".join(parts)),
        P(f"{fitness_day.steps:,} steps", cls=f"{_SUB_CLS} tabular-nums") if fitness_day.steps is not None else None,
        cls=_CARD_CLS,
    )


def _vo2(fitness_day):
    """The trend of a year, one mean a month: the watch is not exact (§14.5)."""
    if fitness_day.vo2_last is None:
        return None
    months = fitness_day.vo2_months
    day, value = fitness_day.vo2_last
    chart = None
    if len(months) > 1:
        values = [v for _, v in months]
        middle, span = (min(values) + max(values)) / 2, max(max(values) - min(values), 4)
        first = months[0][0]
        index = [(m.year - first.year) * 12 + m.month - first.month for m, _ in months]
        x = lambda i: 12 + i / index[-1] * 292  # noqa: E731
        y = lambda v: 28 - (v - middle) / span * 38  # noqa: E731
        line = "".join(f"{'L' if n else 'M'}{x(i):.1f},{y(v):.1f}" for n, (i, v) in enumerate(zip(index, values)))
        chart = NotStr(
            f'<svg viewBox="0 0 316 70" width="100%" role="img" aria-label="VO2 max by month, from {values[0]:.1f} to {values[-1]:.1f}">'
            f'<path d="{line}" fill="none" stroke="var(--color-sport)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<circle cx="{x(index[-1]):.1f}" cy="{y(values[-1]):.1f}" r="4" fill="var(--color-sport)" stroke="#fff" stroke-width="2"/>'
            f'<text class="glucose_axis" x="4" y="67">{first:%b %Y}</text>'
            f'<text class="glucose_axis" x="312" y="67" text-anchor="end">{months[-1][0]:%b %Y}</text></svg>'
        )
    return Div(
        _head("Fitness level · VO2 max", f"{value:.1f} on {day.day} {day:%b}"),
        chart,
        P("The watch is not exact: look at the direction, not the number.", cls=_SUB_CLS),
        cls=_CARD_CLS,
    )


def fitness_panel(fitness_day, glucose_day, now_local: datetime, tabs):
    """Everything of the `Fitness` tab; hidden while another one is open. `tabs`
    is the switch of the day card (components/glucose_chart.py)."""
    if fitness_day.imported or fitness_day.night:
        first = _night(fitness_day)
    elif fitness_day.last_import is None:
        first = (
            _head("Not imported yet"),
            P("Clean the Apple Health export on your computer and add it with Import, in the Glucose tab.", cls=_SUB_CLS),
        )
    else:
        last = fitness_day.last_import
        first = (
            _head("Not imported yet"),
            P(f"The last watch data you imported is from {last.day} {last:%b, %H:%M}.", cls=_SUB_CLS),
        )
    today = glucose_day.day == now_local.date()
    start = now_local - timedelta(hours=1) if today else glucose_day.start + timedelta(hours=12)
    stretches = [(s, f"{s.start:%H%M}") for s in glucose_day.stretches]
    rows = [(w.start, workout_row(w)) for w in glucose_day.workouts]
    rows += [(s.start, _stretch_row(s, workout_modal_id(key))) for s, key in stretches]
    rows.sort(key=lambda row: row[0])
    return Div(
        Div(tabs, *first, cls=_CARD_CLS),
        _body(fitness_day),
        _movement(fitness_day),
        Div(*[row for _, row in rows], cls="w-full flex flex-col gap-2") if rows else None,
        Button("+ Add a workout", type="button", cls=_CHIP_CLS, onclick=open_modal_js(workout_modal_id("new"))),
        _vo2(fitness_day),
        WorkoutModal("new", origin=WorkoutOrigin.MANUAL, start=start, minutes=None),
        *[WorkoutModal(key, origin=WorkoutOrigin.NAMED, start=s.start, minutes=s.minutes) for s, key in stretches],
        cls="w-full flex flex-col items-center gap-4 hidden",
        **{"data-history-panel": "fitness"},
    )


# --- The detail of a workout -------------------------------------------------------


def _curve(points: list[tuple[float, float]], gap_minutes: float, x, y) -> str:
    """A line broken where data is missing."""
    parts, last = [], None
    for t, v in points:
        parts.append(f"{'L' if last is not None and t - last <= gap_minutes else 'M'}{x(t):.1f},{y(v):.1f}")
        last = t
    return "".join(parts)


def _detail_chart(detail) -> str:
    """Glucose and heart rate, one above the other with the same clock: never
    two scales in one chart."""
    origin = detail.start - timedelta(minutes=30)
    minutes = lambda at: (at - origin).total_seconds() / 60  # noqa: E731
    total = minutes(detail.end) + 120
    w, left, right = 345, 6, 30
    has_heart = bool(detail.heart)
    plot_bottom = 216 if has_heart else 134
    x = lambda t: left + t / total * (w - left - right)  # noqa: E731
    values = [v for _, v in detail.glucose]
    g_min, g_max = min([50, *values]), max([190, *[v + 10 for v in values]])
    gy = lambda v: 18 + (1 - (v - g_min) / (g_max - g_min)) * 108  # noqa: E731
    start, end = minutes(detail.start), minutes(detail.end)
    s = [
        f'<svg class="glucose_chart" viewBox="0 0 {w} {plot_bottom + 20}" role="img" aria-label="Glucose and heart rate around the workout">',
        f'<rect x="{x(start):.1f}" y="8" width="{x(end) - x(start):.1f}" height="{plot_bottom - 8}" rx="6" fill="rgb(95 158 120 / .18)"/>',
        *[
            f'<rect x="{x(minutes(a)):.1f}" y="8" width="{x(minutes(b)) - x(minutes(a)):.1f}" height="{plot_bottom - 8}" fill="#fff" fill-opacity=".6"/>'
            for a, b in detail.workout.pauses
        ],
        f'<rect x="{left}" y="{gy(GLUCOSE_HIGH):.1f}" width="{w - left - right}" height="{gy(GLUCOSE_LOW) - gy(GLUCOSE_HIGH):.1f}" rx="6" fill="rgb(190 224 198 / .32)"/>',
    ]
    for g in (GLUCOSE_LOW, GLUCOSE_HIGH):
        s.append(
            f'<line x1="{left}" x2="{w - right}" y1="{gy(g):.1f}" y2="{gy(g):.1f}" stroke="{_INK}" stroke-opacity=".12" stroke-dasharray="3 4"/>'
            f'<text class="glucose_axis" x="{w - right + 5}" y="{gy(g) + 3:.1f}">{g}</text>'
        )
    glucose = [(minutes(at), v) for at, v in detail.glucose]
    s.append(f'<path class="glucose_line" d="{_curve(glucose, CGM_GAP_MINUTES, x, gy)}" stroke="{_INK}"/>')
    if has_heart:
        beats = [b for _, b in detail.heart]
        b_min, b_max = min(beats), max(max(beats), min(beats) + 20)
        hy = lambda v: 152 + (1 - (v - b_min) / (b_max - b_min)) * 58  # noqa: E731
        heart = [(minutes(at), b) for at, b in detail.heart]
        s.append(f'<path class="glucose_line" d="{_curve(heart, 25, x, hy)}" stroke="var(--color-heart)" style="stroke-width:1.8"/>')
        s.append(f'<text class="glucose_axis" x="{left + 2}" y="150">heart rate</text>')
        for b in (b_min, b_max):
            s.append(f'<text class="glucose_axis" x="{w - right + 5}" y="{hy(b) + 3:.1f}">{b}</text>')
    s.append(f'<text class="glucose_axis" x="{left + 2}" y="16">glucose</text>')
    last_label = -1e9
    for meal in [*detail.during, *detail.after]:
        t = minutes(meal.start)
        if t > total:
            continue
        colour = {MealType.EXERCISE: "var(--color-sport-deep)", MealType.RESCUE: "var(--color-warning)"}.get(
            meal.meal_type, "var(--color-macro-carbs)"
        )
        s.append(f'<rect x="{x(t) - 3:.1f}" y="129" width="6" height="6" rx="3" fill="{colour}"/>')
        label = _food_word(meal) + (f" {meal.carbs:.0f}g" if meal.carbs is not None else "")
        width = len(label) * 5.4 + 8
        if x(t) < last_label or x(t) + width > w:
            continue
        last_label = x(t) + width
        s.append(f'<text x="{x(t) + 6:.1f}" y="136" font-size="9.5" font-weight="600" fill="{colour}">{label}</text>')
    for t, value, anchor, dx in ((start, detail.start_value, "end", -7), (end, detail.end_value, "start", 8)):
        if value is not None:
            # Under the point when the line is higher on the side of the words.
            near = [v for at, v in glucose if (at < t if anchor == "end" else at > t)]
            beside = value if not near else near[-1] if anchor == "end" else near[0]
            dy = 17 if beside > value else -7
            s.append(
                f'<circle cx="{x(t):.1f}" cy="{gy(value):.1f}" r="4" fill="#fff" stroke="{_INK}" stroke-width="1.8"/>'
                f'<text x="{x(t) + dx:.1f}" y="{gy(value) + dy:.1f}" text-anchor="{anchor}" font-size="12" font-weight="700" fill="{_INK}">{value}</text>'
            )
    step = 1 if total <= 360 else 2 if total <= 720 else 4
    hour = origin.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    while minutes(hour) <= total:
        if hour.hour % step == 0 and 8 <= x(minutes(hour)) <= w - right:
            s.append(f'<text class="glucose_axis" x="{x(minutes(hour)):.1f}" y="{plot_bottom + 16}" text-anchor="middle">{hour:%H:%M}</text>')
        hour += timedelta(hours=1)
    s.append("</svg>")
    return "".join(s)


def _food_word(meal) -> str:
    return {MealType.EXERCISE: "gel", MealType.RESCUE: "rescue"}.get(meal.meal_type, "food")


def _before(at: datetime, start: datetime) -> str:
    return f"{duration((start - at).total_seconds() / 60)} before"


def _when(at: datetime, start: datetime) -> str:
    if at < start:
        return _before(at, start)
    return f"at minute {round((at - start).total_seconds() / 60)}"


def _acting(detail):
    rows = []
    for dose in detail.rapid:
        units = "?" if dose.units is None else f"{dose.units:g}"
        rows.append(_line("Rapid insulin", f"{units} U · {_when(dose.at, detail.start)}"))
    for meal in detail.during:
        carbs = f"{meal.carbs:.0f} g · " if meal.carbs is not None else ""
        rows.append(_line(_food_word(meal).capitalize(), f"{carbs}{_when(meal.start, detail.start)}"))
    if detail.last_meal is not None:
        rows.append(_line("Last meal", _before(detail.last_meal.start, detail.start)))
    if not rows:
        rows.append(P("Nothing logged: no rapid insulin in the 3 hours before, and no food.", cls=_SUB_CLS))
    return Div(_head("Also acting on your glucose"), Div(*rows), cls=_CARD_CLS)


def _similar(detail):
    """One dot per time: filled, nothing else acting; a ring, something was."""
    if len(detail.similar) < 2:
        return None
    kind = detail.workout.kind
    changes = [w.change for w in detail.similar]
    low, high = min(-30, *changes) - 10, max(30, *changes) + 10
    x = lambda n: 8 + (n - low) / (high - low) * 300  # noqa: E731
    s = [
        '<svg viewBox="0 0 316 36" width="100%" role="img" aria-label="Change of glucose each time: '
        + ", ".join(signed(c) for c in changes)
        + '">',
        f'<line x1="{x(0):.1f}" x2="{x(0):.1f}" y1="2" y2="24" stroke="{_INK}" stroke-opacity=".3" stroke-dasharray="2 3"/>',
    ]
    for other in detail.similar:
        this = other.id == detail.workout.id
        ring = f'<circle cx="{x(other.change):.1f}" cy="13" r="8.5" fill="none" stroke="{_INK}" stroke-width="1.2"/>' if this else ""
        fill = 'fill="#fff" stroke="var(--color-sport)" stroke-width="1.6"' if other.mixed else 'fill="var(--color-sport)" fill-opacity=".75"'
        s.append(f'{ring}<circle cx="{x(other.change):.1f}" cy="13" r="{4.2 if other.mixed else 5}" {fill}/>')
    s.append(
        f'<text class="glucose_axis" x="{min(max(x(0), 80), 236):.1f}" y="35" text-anchor="middle">no change</text>'
        '<text class="glucose_axis" x="8" y="35">drops</text><text class="glucose_axis" x="308" y="35" text-anchor="end">rises</text></svg>'
    )
    alone, mixed = (
        ("on its own", "with insulin or food") if kind is WorkoutKind.STRENGTH else ("nothing logged during it", "with a gel or food")
    )
    dot = "inline-block w-2 h-2 rounded-full mr-1 "
    plural = _KIND_PLURALS.get(kind, "times")
    this = f"this one: {signed(detail.change)}" if detail.change is not None else None
    return Div(
        _head(f"Your last {len(changes)} {plural}", this),
        NotStr("".join(s)),
        Div(
            Span(Span(cls=dot + "bg-sport"), alone),
            Span(Span(cls=dot + "bg-white border border-sport"), mixed),
            cls=f"{_SUB_CLS} flex gap-4",
        ),
        cls=_CARD_CLS,
    )


def _tiles(detail):
    workout = detail.workout
    tiles = []
    if workout.distance_m:
        tiles.append(_distance(workout.distance_m))
    tiles.append((f"{workout.active_minutes:.0f}", "minutes"))
    if detail.average_bpm is not None:
        tiles.append((str(detail.average_bpm), "avg bpm"))
    if workout.effort_user is not None:
        tiles.append((str(workout.effort_user), "you said /10"))
    elif workout.effort_watch is not None:
        tiles.append((str(workout.effort_watch), "watch says /10"))
    return Div(
        *[
            Div(B(value, cls="block text-base tabular-nums"), Span(label, cls="text-[10px] text-muted"), cls="glucose_tile flex-1")
            for value, label in tiles
        ],
        cls="w-full flex gap-1.5",
    )


REMOVE_MODAL_ID = "workout_remove_confirm"
END_MODAL_ID = "workout_end_modal"


def _repaint(path: str, **values) -> dict:
    """A button that writes and paints the whole workout again."""
    return {
        "hx_post": path,
        "hx_vals": json.dumps(values),
        "hx_target": "#main_content",
        "hx_swap": "innerHTML",
        "hx_disabled_elt": "this",
        "data_skip_page_loading": "true",
    }


def _stop_question(detail, stop):
    """What the watch suggests; nothing changes until the user answers."""
    zone = detail.start.tzinfo
    start, end = stop.started_at.astimezone(zone), stop.ended_at.astimezone(zone)
    path = f"/fitness/workout/{detail.workout.id}/stop/{stop.id}"
    if stop.is_end:
        title = f"Looks like you finished at {start:%H:%M}"
        text, yes = f"It kept running for {duration(stop.minutes)} more, until {end:%H:%M}.", "Trim"
    else:
        title = f"Looks like you stopped for {duration(stop.minutes)}"
        text, yes = f"From {start:%H:%M} to {end:%H:%M}. As a pause, it does not count in the minutes or the heart rate.", "Mark as a pause"
    return Div(
        P(title, cls="text-sm font-semibold"),
        P(text, cls=f"{_SUB_CLS} tabular-nums"),
        Div(
            modal_secondary_button("Keep as it is", **_repaint(path, answer=StopAnswer.REJECTED.value)),
            modal_confirm_button(yes, **_repaint(path, answer=StopAnswer.ACCEPTED.value)),
            cls="flex flex-wrap items-center justify-end gap-2",
        ),
        cls=_CARD_CLS,
    )


def _corrections(detail):
    """What the user changed, each with its way back."""
    workout, zone = detail.workout, detail.start.tzinfo
    undo = lambda what, attrs: Div(  # noqa: E731
        Span(what, cls="text-gray-700 tabular-nums"),
        Button("Undo", type="button", aria_label=f"Undo: {what}", cls="text-sm font-medium text-muted cursor-pointer py-1 px-2", **attrs),
        cls="flex items-center justify-between gap-3 border-b border-line-soft last:border-b-0 text-sm",
    )
    rows = []
    if workout.is_end_corrected:
        recorded = workout.recorded_end_at.astimezone(zone)
        source = "recorded" if workout.origin is WorkoutOrigin.IMPORTED else "before"
        rows.append(undo(f"Ends at {detail.end:%H:%M} · {source}, {recorded:%H:%M}", _repaint(f"/fitness/workout/{workout.id}/end/undo")))
    for stop in workout.stops:
        if stop.answer is None or (stop.is_end and workout.is_end_corrected) or stop.started_at >= workout.ended_at:
            continue
        span = f"{stop.started_at.astimezone(zone):%H:%M} – {stop.ended_at.astimezone(zone):%H:%M}"
        word = "Pause" if stop.answer is StopAnswer.ACCEPTED else "Kept as it was"
        rows.append(undo(f"{word}: {span}", _repaint(f"/fitness/workout/{workout.id}/stop/{stop.id}", answer="")))
    return Div(_head("Your changes"), Div(*rows), cls=_CARD_CLS) if rows else None


def _end_modal(detail):
    error_id = "workout_end_error"
    return ModalLayer(
        Form(
            P("When did you finish?", id="workout_end_title", cls="text-lg font-semibold"),
            _field(
                "End time",
                "workout_end_time",
                Input(
                    id="workout_end_time", type="time", name="time", value=f"{detail.end:%H:%M}", required=True,
                    aria_describedby=f"workout_end_hint {error_id}", cls=_FIELD_CLS,
                ),
            ),
            P(f"It started at {detail.start:%H:%M}.", id="workout_end_hint", cls=f"{_SUB_CLS} tabular-nums"),
            Div(id=error_id, aria_live="polite"),
            Div(
                modal_secondary_button("Cancel", onclick=close_modal_js(END_MODAL_ID)),
                modal_confirm_button("Save", submit=True),
                cls="flex items-center gap-2 justify-end",
            ),
            hx_post=f"/fitness/workout/{detail.workout.id}/end",
            hx_target=f"#{error_id}",
            hx_swap="innerHTML",
            hx_disabled_elt="find button[type='submit']",
            aria_labelledby="workout_end_title",
            data_skip_page_loading="true",
            cls="flex flex-col gap-3",
        ),
        modal_id=END_MODAL_ID,
    )


def workout_page(detail, day_url: str):
    """A workout from the inside (§9.25). `day_url` is its day in the History."""
    workout = detail.workout
    own = workout.origin is not WorkoutOrigin.IMPORTED
    kind = KIND_LABELS[workout.kind]
    when = f"{detail.start:%a} {detail.start.day} {detail.start:%b} · {detail.start:%H:%M} – {detail.end:%H:%M}"
    change = (
        Span(signed(detail.change), Span(" mg/dL", cls="text-xs text-muted font-semibold"), cls="text-xl font-extrabold tabular-nums")
        if detail.change is not None
        else None
    )
    return Div(
        Div(
            Button("‹ Back", type="button", cls="text-sm font-medium text-gray-700 cursor-pointer px-1 py-1", onclick=back_js(day_url)),
            P("Workout", cls="web_section_label"),
            cls="w-full px-1 flex items-center justify-between",
        ),
        Div(
            Div(
                H1(workout_title(workout), cls="text-[22px] font-bold leading-tight break-words"),
                P((f"{kind} · " if workout.name else "") + when, cls=f"{_SUB_CLS} tabular-nums"),
                Button(
                    "Change end time", type="button", onclick=open_modal_js(END_MODAL_ID),
                    cls="text-xs font-medium text-gray-700 underline underline-offset-2 cursor-pointer py-1.5",
                ),
                cls="min-w-0",
            ),
            Span(NotStr(icon_svg(kind_icon(workout.kind), size=34)), cls="shrink-0"),
            cls="w-full px-1 flex items-center justify-between gap-3",
        ),
        *[_stop_question(detail, stop) for stop in workout.open_stops],
        Div(
            Div(P("Your glucose", cls="web_section_label"), change, cls="flex items-center justify-between"),
            None if detail.glucose else P("No sensor data around this workout.", cls=_SUB_CLS),
            NotStr(_detail_chart(detail)) if detail.glucose or detail.heart else None,
            cls=_CARD_CLS,
        ),
        _tiles(detail),
        _corrections(detail),
        _acting(detail),
        _similar(detail),
        Form(
            Label("Note", fr="workout_note", cls="web_section_label"),
            Textarea(
                workout.note or "", id="workout_note", name="note", rows="2", maxlength=str(NOTE_MAX_LENGTH),
                placeholder="How it went", cls=f"{_FIELD_CLS} text-sm",
            ),
            Button("Save note", type="submit", cls="web_button px-3 py-1 text-xs self-end"),
            hx_post=f"/fitness/workout/{workout.id}/note",
            hx_swap="none",
            data_skip_page_loading="true",
            cls=_CARD_CLS,
        ),
        Button(
            "Delete this workout" if own else "Hide this workout",
            type="button",
            onclick=open_modal_js(REMOVE_MODAL_ID),
            cls="text-sm font-medium text-muted cursor-pointer py-2",
        ),
        ConfirmActionModal(
            REMOVE_MODAL_ID,
            "Delete this workout?" if own else "Hide this workout?",
            "You cannot undo this." if own else "It leaves the app and stays hidden in the next imports. It stays in Apple Health.",
            modal_confirm_button(
                "Delete" if own else "Hide", danger=own, hx_post=f"/fitness/workout/{workout.id}/remove", hx_swap="none",
                data_skip_page_loading="true",
            ),
        ),
        _end_modal(detail),
        # Asked for again on coming back (frontend §5).
        hx_history="false",
        data_hide_cart="true",
        cls="mx-auto flex flex-col items-center gap-4 md:mt-7 lg:mt-7 mt-2 md:w-md lg:w-md w-[90vw]",
    )
