"""The card of a day without logged meals and the line of the home page
(frontend_conventions.md §9.26). They render what services/meal_guess.py read
(code_conventions.md §1.4)."""

import json
from datetime import date, timezone

from fasthtml.common import *

from DayBetes_food.domain.constants import MealGuessAnswer
from DayBetes_food.domain.glucose import GLUCOSE_HIGH
from DayBetes_food.time_utils import to_local

GUESS_PATH = "/history/guess"
REMINDER_ID = "meal_guess_reminder"

_TEXT_BUTTON_CLS = "min-h-11 px-2 text-xs font-semibold text-gray-700 underline cursor-pointer"
_ANSWER_BUTTON_CLS = "web_button min-h-11 min-w-10 px-3 text-sm font-medium"
_SMALL_BUTTON_CLS = "web_button min-h-11 px-3 text-xs"


def _post(path: str, **values) -> dict:
    """The answer is an empty body: `glucoseImported` repaints the day (§11.2.19)."""
    return {
        "type": "button",
        "hx_post": f"{GUESS_PATH}{path}",
        "hx_vals": json.dumps(values),
        "hx_swap": "none",
        "hx_disabled_elt": "this",
        "data_skip_page_loading": "true",
    }


def _dose_text(item) -> str:
    parts = [f"{item.units:g} U"] if item.units else []
    if item.glucose is not None:
        parts.append(f"{item.glucose} mg/dL")
    return " · ".join(parts)


def _open_row(item, day: date):
    when = f"{item.at:%H:%M}"
    values = {"day": day.isoformat(), "dose": item.dose_at.astimezone(timezone.utc).isoformat()}
    return Div(
        Span(when, cls="w-11 shrink-0 text-sm font-medium text-gray-900 tabular-nums"),
        Span(_dose_text(item), cls="flex-1 min-w-0 text-xs text-muted tabular-nums"),
        Button("Yes", aria_label=f"Yes, I ate around {when}", cls=_ANSWER_BUTTON_CLS, **_post("/answer", meal="yes", **values)),
        Button("No", aria_label=f"No, I did not eat around {when}", cls=_ANSWER_BUTTON_CLS, **_post("/answer", meal="no", **values)),
        cls="flex items-center gap-2",
    )


def _answered_row(item):
    when = f"{item.at:%H:%M}"
    is_meal = item.answer is not MealGuessAnswer.NOT_MEAL
    detail = undo = None
    if is_meal:
        detail = Button(
            "Add detail ›" if item.can_undo else "Open ›",
            type="button",
            aria_label=f"Open the meal at {when}",
            cls=_TEXT_BUTTON_CLS,
            hx_get=f"/history/event/{item.event_id}",
            hx_target="#main_content",
            hx_push_url="true",
        )
    if item.can_undo:
        undo = Button("Undo", aria_label=f"Undo the answer at {when}", cls=_TEXT_BUTTON_CLS, **_post(f"/{item.answer_id}/undo"))
    return Div(
        Span(when, cls="w-11 shrink-0 text-sm text-muted tabular-nums"),
        Span("Meal" if is_meal else "Not a meal", cls="flex-1 min-w-0 text-sm text-gray-700"),
        detail,
        undo,
        cls="flex items-center gap-1 min-h-11",
    )


def _time_button(time, day: date):
    """Adds the meal at that time, the same as writing it below."""
    when = f"{time.at:%H:%M}"
    reason = f"{time.units:g} U" if time.units else "glucose rose"
    return Button(
        Span(when, cls="font-medium text-gray-900"),
        Span(f" · {reason}", cls="text-muted"),
        aria_label=f"Add a meal at {when}, {reason}",
        cls=f"{_SMALL_BUTTON_CLS} tabular-nums",
        **_post("/missed", day=day.isoformat(), time=when),
    )


def _missed_form(day: date, other_times):
    return Details(
        Summary("+ I ate at another time", cls="min-h-11 flex items-center text-sm font-medium text-gray-700 cursor-pointer"),
        Div(*[_time_button(time, day) for time in other_times], cls="flex flex-wrap gap-2 pb-2") if other_times else None,
        Form(
            Input(type="hidden", name="day", value=day.isoformat()),
            Input(
                type="time",
                name="time",
                required=True,
                aria_label="Time of the meal",
                cls="web_input border border-line rounded-lg px-2 py-1 text-base flex-1 min-w-0 min-h-11",
            ),
            Button("Add", type="submit", cls=_ANSWER_BUTTON_CLS),
            hx_post=f"{GUESS_PATH}/missed",
            hx_swap="none",
            hx_disabled_elt="find button[type='submit']",
            data_skip_page_loading="true",
            cls="flex items-center gap-2 pb-2",
        ),
        cls="glucose_fold",
    )


def _hours(minutes: int) -> str:
    return f"{minutes / 60:g} h"


def _how(card):
    rule, learned = card.rule, card.learned
    lines = [
        P(
            f"A dose counts as a probable meal after {_hours(rule.gap_minutes)} without any, with glucose up to {GLUCOSE_HIGH}. "
            f"Also one of {rule.min_units:g} U or more with glucose up to {rule.max_glucose}, "
            f"at least {_hours(rule.separation_minutes)} after the meal before."
        )
    ]
    if learned is None:
        lines.append(P("These are the starting limits. They change when your meals and answers show that others guess better."))
    else:
        lines.append(
            Div(
                Span(f"Adjusted to you on {to_local(learned.created_at):%-d %b}.", cls="flex-1"),
                Button("Go back", cls=_TEXT_BUTTON_CLS, **_post(f"/rule/{learned.id}/undo")),
                cls="flex items-center gap-2",
            )
        )
    return Details(
        Summary("How it guesses", cls="min-h-11 flex items-center text-xs text-muted cursor-pointer"),
        Div(*lines, cls="flex flex-col gap-1.5 text-xs text-muted pb-2"),
        cls="glucose_fold",
    )


def MealGuessCard(card):
    """The probable meals of the open day. With everything answered it stays
    folded, to take an answer back."""
    if card is None:
        return None
    waiting = card.open_items
    day = card.day.isoformat()
    rows = [_open_row(item, card.day) if item.answer is None else _answered_row(item) for item in card.items]
    actions = [
        Button(
            "Unusual day",
            aria_pressed="true" if card.is_odd else "false",
            cls=f"{_SMALL_BUTTON_CLS}{' web_button_primary' if card.is_odd else ''}",
            **_post("/day", day=day, odd="no" if card.is_odd else "yes"),
        )
    ]
    if waiting:
        actions.append(Button("Skip this day", cls=_SMALL_BUTTON_CLS, **_post("/day", day=day, skip="yes")))
    body = [
        Div(*rows, cls="flex flex-col gap-1.5"),
        _missed_form(card.day, card.other_times),
        Div(*actions, cls="flex flex-wrap items-center gap-2"),
        _how(card),
    ]
    panel = {"data-history-panel": "glucose macros"}
    if waiting:
        return Div(
            P("Meals to confirm", cls="web_section_label"),
            P("Your doses suggest you ate at these times. Did you?", cls="text-sm text-gray-700"),
            *body,
            cls="web_container w-full p-4 flex flex-col gap-2",
            **panel,
        )
    return Details(
        Summary(
            Span("Meals confirmed", cls="web_section_label flex-1"),
            Span("⌄", cls="glucose_fold_chev text-muted", aria_hidden="true"),
            cls="min-h-11 flex items-center gap-2 cursor-pointer",
        ),
        Div(*body, cls="flex flex-col gap-2"),
        cls="web_container glucose_fold w-full px-4 py-1",
        **panel,
    )


def MealGuessReminder(day: date | None):
    """The line of the home page. Always there, hidden with nothing to answer,
    so an import can repaint it (static/js/glucose_chart.js)."""
    refresh = {"id": REMINDER_ID, "data_glucose_refresh": f"{GUESS_PATH}/reminder"}
    if day is None:
        return Div(cls="hidden", **refresh)
    return Div(
        Button(
            Span("Meals to confirm", cls="text-sm font-semibold text-gray-900"),
            Span("Check ›", cls="text-xs font-semibold text-gray-700"),
            type="button",
            hx_get=f"/history?day={day.isoformat()}",
            hx_target="#main_content",
            hx_push_url="true",
            cls="web_container w-full px-5 py-3 flex items-center justify-between cursor-pointer",
        ),
        **refresh,
    )
