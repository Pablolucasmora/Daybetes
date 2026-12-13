"""The card of a day without logged meals and the line of the home page
(frontend_conventions.md §9.26). They render what services/meal_guess.py read
(code_conventions.md §1.4)."""

import json
from datetime import date, timezone

from fasthtml.common import *
from fasthtml.svg import Path as SvgPath, Svg

from DayBetes_food.components.meal_types import MEAL_TYPE_LABELS
from DayBetes_food.components.modal import (
    ModalLayer,
    close_modal_js,
    modal_confirm_button,
    modal_icon_button,
    open_modal_js,
)
from DayBetes_food.domain.constants import MealGuessAnswer
from DayBetes_food.domain.glucose import GLUCOSE_HIGH
from DayBetes_food.domain.meal_guess import DaySkip
from DayBetes_food.time_utils import to_local

GUESS_PATH = "/history/guess"
REMINDER_ID = "meal_guess_reminder"

OTHER_TIME_MODAL_ID = "meal_guess_other_time"
HOW_MODAL_ID = "meal_guess_how"

# Actions written as text, like `How sure? ›` of the cart (§9.5).
_TEXT_BUTTON_CLS = (
    "min-h-11 bg-transparent border-0 p-0 text-xs font-semibold text-ink underline decoration-line underline-offset-4 "
    "cursor-pointer whitespace-nowrap"
)
# Yes and No weigh the same: same size, same colour (§9.26).
_ANSWER_BUTTON_CLS = (
    "h-11 w-11 shrink-0 rounded-full border border-line bg-surface text-ink cursor-pointer "
    "grid place-items-center hover:bg-control transition-colors"
)
_ROW_CLS = "flex items-center gap-3 min-h-16 py-2 border-b border-line-soft last:border-b-0"
_TIME_CLS = "w-14 shrink-0 text-xl font-extrabold tabular-nums leading-none"


def _icon(path: str):
    return Svg(
        SvgPath(d=path),
        viewBox="0 0 20 20",
        fill="none",
        stroke="currentColor",
        stroke_width="2",
        stroke_linecap="round",
        stroke_linejoin="round",
        aria_hidden="true",
        cls="w-5 h-5",
    )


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


def _meal_label(item) -> str:
    return MEAL_TYPE_LABELS.get(item.meal_type.value, item.meal_type.value) if item.meal_type else "Meal"


def _row_text(title: str, detail: str, title_cls: str = "text-gray-900"):
    return Div(
        P(title, cls=f"text-sm font-semibold truncate {title_cls}"),
        P(detail, cls="text-xs text-muted tabular-nums") if detail else None,
        cls="flex-1 min-w-0",
    )


def _open_row(item, day: date):
    when = f"{item.at:%H:%M}"
    values = {"day": day.isoformat(), "dose": item.dose_at.astimezone(timezone.utc).isoformat()}
    return Li(
        Span(when, cls=f"{_TIME_CLS} text-ink"),
        _row_text(f"{_meal_label(item)}?", _dose_text(item)),
        Button(
            _icon("M5.5 5.5l9 9M14.5 5.5l-9 9"),
            aria_label=f"No, I did not eat around {when}",
            title="No",
            cls=_ANSWER_BUTTON_CLS,
            **_post("/answer", meal="no", **values),
        ),
        Button(
            _icon("M4 10.5l4 4 8-9"),
            aria_label=f"Yes, I ate around {when}",
            title="Yes",
            cls=_ANSWER_BUTTON_CLS,
            **_post("/answer", meal="yes", **values),
        ),
        cls=_ROW_CLS,
    )


def _answered_row(item):
    when = f"{item.at:%H:%M}"
    undo = (
        Button("Undo", aria_label=f"Undo the answer at {when}", cls=_TEXT_BUTTON_CLS, **_post(f"/{item.answer_id}/undo"))
        if item.can_undo
        else None
    )
    if item.answer is MealGuessAnswer.NOT_MEAL:
        return Li(
            Span(when, cls=f"{_TIME_CLS} text-muted"), _row_text("Not a meal", "", "text-muted"), undo, cls=_ROW_CLS
        )
    action = "Add detail ›" if item.can_undo else "Open ›"
    return Li(
        Button(
            Span(when, cls=f"{_TIME_CLS} text-ink"),
            _row_text(_meal_label(item), action),
            type="button",
            aria_label=f"{action.removesuffix(' ›')}: {_meal_label(item)} at {when}",
            cls="flex-1 min-w-0 min-h-11 flex items-center gap-3 text-left bg-transparent border-0 p-0 cursor-pointer",
            hx_get=f"/history/event/{item.event_id}",
            hx_target="#main_content",
            hx_push_url="true",
        ),
        undo,
        cls=_ROW_CLS,
    )


def _modal_head(title: str, modal_id: str):
    return Div(
        P(title, cls="text-lg font-semibold"),
        modal_icon_button("×", aria_label="Close", onclick=close_modal_js(modal_id)),
        cls="flex items-start justify-between gap-2",
    )


def _time_row(time, day: date):
    """Adds the meal at that time, the same as writing it below."""
    when = f"{time.at:%H:%M}"
    reason = f"{time.units:g} U" if time.units else "glucose rose"
    return Li(
        Button(
            Span(when, cls=f"{_TIME_CLS} text-ink"),
            Span(reason, cls="flex-1 text-sm text-muted"),
            Span("Add", cls="text-xs font-semibold text-ink underline decoration-line underline-offset-4"),
            aria_label=f"Add a meal at {when}, {reason}",
            cls="w-full min-h-12 flex items-center gap-3 text-left bg-transparent border-0 p-0 cursor-pointer",
            **_post("/missed", day=day.isoformat(), time=when),
        ),
        cls="border-b border-line-soft last:border-b-0",
    )


def _other_time_modal(card):
    return ModalLayer(
        _modal_head("Another time", OTHER_TIME_MODAL_ID),
        Ul(*[_time_row(time, card.day) for time in card.other_times], cls="flex flex-col border-t-2 border-ink")
        if card.other_times
        else None,
        Form(
            Input(type="hidden", name="day", value=card.day.isoformat()),
            Input(
                type="time",
                name="time",
                required=True,
                aria_label="Time of the meal",
                cls="web_input border border-line rounded-xl px-3 py-2 text-base flex-1 min-w-0 min-h-11",
            ),
            modal_confirm_button("Add meal", submit=True, cls="min-h-11"),
            hx_post=f"{GUESS_PATH}/missed",
            hx_swap="none",
            hx_disabled_elt="find button[type='submit']",
            data_skip_page_loading="true",
            cls="flex items-center gap-2",
        ),
        modal_id=OTHER_TIME_MODAL_ID,
        card_cls="gap-3 max-h-[85vh] overflow-y-auto",
    )


def _hours(minutes: int) -> str:
    return f"{minutes / 60:g} h"


def _how_modal(card):
    rule, learned = card.rule, card.learned

    def limit(value: str, text: str):
        return Div(
            Dt(value, cls="w-20 shrink-0 text-xl font-extrabold text-ink tabular-nums leading-tight"),
            Dd(text, cls="flex-1 text-sm text-gray-700"),
            cls="flex items-baseline gap-3 py-2.5 border-b border-line-soft last:border-b-0",
        )

    if learned is None:
        origin = P(
            "These are the starting limits. They change when your meals and answers show that others guess better.",
            cls="text-xs text-muted",
        )
    else:
        origin = Div(
            Span(f"Adjusted to you on {to_local(learned.created_at):%-d %b}.", cls="flex-1"),
            Button("Go back", cls=_TEXT_BUTTON_CLS, **_post(f"/rule/{learned.id}/undo")),
            cls="flex items-center gap-2 text-xs text-muted",
        )
    return ModalLayer(
        _modal_head("How it guesses", HOW_MODAL_ID),
        P("A rapid dose is probably a meal with either of these:", cls="text-sm text-gray-700"),
        Dl(
            limit(_hours(rule.gap_minutes), f"without any dose before it, and glucose up to {GLUCOSE_HIGH}"),
            limit(
                f"{rule.min_units:g} U",
                f"or more, glucose up to {rule.max_glucose}, and at least {_hours(rule.separation_minutes)} after the meal before",
            ),
            cls="flex flex-col border-t-2 border-ink",
        ),
        origin,
        modal_id=HOW_MODAL_ID,
        card_cls="gap-3 max-h-[85vh] overflow-y-auto",
    )


def MealGuessModals(card):
    """The pop-ups of the card, outside it (§8)."""
    if card is None or isinstance(card, DaySkip):
        return None
    return Div(_other_time_modal(card), _how_modal(card), cls="contents")


def MealGuessCard(card):
    """The probable meals of the open day. With everything answered it stays
    folded, to take an answer back."""
    if card is None:
        return None
    day = card.day.isoformat()
    if isinstance(card, DaySkip) and not card.skipped:
        # Every past day can be skipped, also one it does not ask about (§9.26).
        return Div(
            Span("Meal guesses", cls="flex-1 text-sm text-muted"),
            Button("Skip day", cls=_TEXT_BUTTON_CLS, **_post("/day", day=day, skip="yes")),
            cls="web_container w-full rounded-3xl px-[18px] py-1 flex items-center gap-3",
            data_history_panel="glucose macros",
        )
    if card.skipped:
        # Where the card was, so a skip is taken back where it was made (§9.26).
        return Div(
            Span("Not asking about this day's meals", cls="flex-1 text-sm text-muted"),
            Button("Ask again", cls=_TEXT_BUTTON_CLS, **_post("/day", day=day, skip="no")),
            cls="web_container w-full rounded-3xl px-[18px] py-1 flex items-center gap-3",
            data_history_panel="glucose macros",
        )
    waiting = card.open_items
    rows = [_open_row(item, card.day) if item.answer is None else _answered_row(item) for item in card.items]
    how = Button(
        "How? ›", type="button", aria_label="How? See how it guesses", cls=_TEXT_BUTTON_CLS, onclick=open_modal_js(HOW_MODAL_ID)
    )
    body = [
        Ul(*rows, cls="flex flex-col border-t-2 border-ink"),
        Div(
            Button("Another time", type="button", cls=_TEXT_BUTTON_CLS, onclick=open_modal_js(OTHER_TIME_MODAL_ID)),
            Button("Skip day", cls=_TEXT_BUTTON_CLS, **_post("/day", day=day, skip="yes")),
            None if waiting else how,
            cls="flex flex-wrap items-center gap-x-5 border-t border-line-soft pt-1",
        ),
    ]
    panel = {"data-history-panel": "glucose macros"}
    if waiting:
        return Section(
            Div(
                Div(
                    H2("Meals to confirm", cls="text-[22px] font-extrabold leading-tight text-ink"),
                    P("Did you eat around these times?", cls="text-sm text-muted"),
                    cls="flex-1 min-w-0 flex flex-col gap-0.5",
                ),
                how,
                cls="flex items-start gap-3",
            ),
            *body,
            cls="web_container w-full rounded-3xl px-[18px] pt-5 pb-2 flex flex-col gap-3",
            **panel,
        )
    return Details(
        Summary(
            Span("Meals confirmed", cls="flex-1 text-sm font-semibold text-gray-900"),
            Span("⌄", cls="glucose_fold_chev text-muted", aria_hidden="true"),
            cls="min-h-11 flex items-center gap-2 cursor-pointer",
        ),
        Div(*body, cls="flex flex-col gap-2 pt-1"),
        cls="web_container glucose_fold w-full rounded-3xl px-[18px] py-1",
        **panel,
    )


def MealGuessReminder(day: date | None):
    """The line of the home page, drawn with it (frontend_conventions.md §9.2).
    Always there, hidden with nothing to answer, so an import can repaint it
    (static/js/glucose_chart.js)."""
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
