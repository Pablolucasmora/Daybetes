"""The history page (frontend_conventions.md §9.14): the day with its arrows and
calendar, the bars of its macros against the average, `More`, and its meals in
time bands. It renders what services/history.py read (code_conventions.md §1.4)."""

import json
from datetime import date, timedelta

from fasthtml.common import *
from fasthtml.svg import Circle, Svg, Text

from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.components.navigation import back_js
from DayBetes_food.components.history.meal_guess import MealGuessCard, MealGuessModals
from DayBetes_food.components.history.weight_trend import WeightModal, WeightRow
from DayBetes_food.components.modal import ModalLayer, close_modal_js, modal_secondary_button, open_modal_js
from DayBetes_food.components.meal_types import MEAL_TYPE_LABELS
from DayBetes_food.components.preparation import pill_cls
from DayBetes_food.components.record_edit import HISTORY_RECORDS_ATTR, RecordModalSlot
from DayBetes_food.domain.constants import HistoryChart, MealType
from DayBetes_food.domain.history import (
    BAR_NUTRIENTS,
    bar_widths,
    energy_shares,
    event_local_time,
    is_flagged_meal_type,
    month_weeks,
    nutrient_totals,
    shift_month,
)
from DayBetes_food.domain.intake_plate import derive_plate_name, plate_label
from DayBetes_food.components.fitness import fitness_panel
from DayBetes_food.components.glucose_chart import DoseLine, day_list, glucose_card, history_tabs

HISTORY_PATH = "/history"
HISTORY_DAY_ID = "history_day"
CALENDAR_MODAL_ID = "history_calendar_modal"
CALENDAR_BODY_ID = "history_calendar_body"
MACRO_CARD_ID = "history_macro_card"

_BAR_LABELS = {"carbs": "Carbs", "proteins": "Protein", "fats": "Fats"}
_BAR_COLOR = {"carbs": "bg-macro-carbs", "proteins": "bg-macro-proteins", "fats": "bg-macro-fats"}
_STROKE_VAR = {key: f"var(--color-macro-{key})" for key in ("carbs", "proteins", "fats")}
_CHART_LABELS = {HistoryChart.BARS: "Bars", HistoryChart.RING: "Ring", HistoryChart.STACKED: "Stacked"}
_ROUND_BUTTON_CLS = (
    "w-9 h-9 rounded-full flex items-center justify-center text-lg bg-surface/70 border border-line "
    "cursor-pointer transition active:scale-95"
)
_PILL_CLS = "rounded-full px-2 py-0.5 text-[11px] bg-control border border-line whitespace-nowrap tabular-nums"


def day_url(day: date) -> str:
    return f"{HISTORY_PATH}?day={day.isoformat()}"


def day_title(day: date, today: date) -> str:
    if day == today:
        return "Today"
    if day == today - timedelta(days=1):
        return "Yesterday"
    return f"{day:%a} {day.day} {day:%b}" + ("" if day.year == today.year else f" {day.year}")


def grams(value: float | None, unit: str = "g") -> str:
    """A day's amount, `—` when not known (frontend §6)."""
    if value is None:
        return "—"
    shown = f"{value:.1f}" if abs(value) < 10 and unit != "kcal" else f"{value:,.0f}"
    return f"{shown} {unit}"


def event_title(event) -> str | None:
    """The name of a meal that does not depend on its foods, if it has one."""
    if event.name:
        return event.name
    if event.meal_type and not is_flagged_meal_type(event.meal_type):
        return MEAL_TYPE_LABELS.get(event.meal_type.value, event.meal_type.value)
    return "Rough meal" if event.is_rough else None


def meal_name(meal) -> str:
    """Its own name; else its meal type; else, for a rescue, exercise or a meal
    without type, the name derived from its foods (§9.14)."""
    return event_title(meal.event) or derive_plate_name([p.source.name or "" for p in meal.portions])


def rough_carbs_text(event) -> str:
    """Carbs pill of a meal without detail: the rough guess, never summed (§9.14)."""
    if event.rough_carbs is None:
        return "≈ ?"
    return f"≈ {grams(event.rough_carbs)}"


def _day_swap_attrs(day: date) -> dict:
    """Changing the day is a change of view (frontend §5): only the day is
    swapped and the URL replaced, without a new history entry."""
    return {
        "hx_get": day_url(day),
        "hx_target": f"#{HISTORY_DAY_ID}",
        "hx_select": f"#{HISTORY_DAY_ID}",
        "hx_swap": "outerHTML",
        "hx_replace_url": "true",
    }


def DayHeader(history_day, today: date):
    day = history_day.day
    meals = len(history_day.meals)
    calories = history_day.totals.get("calories")
    summary = f"{meals} meal{'s' if meals != 1 else ''}" + (f" · {grams(calories, 'kcal')}" if meals and calories is not None else "")
    can_go_on = day < today
    return Div(
        Button("‹", type="button", aria_label="Previous day", cls=_ROUND_BUTTON_CLS, **_day_swap_attrs(day - timedelta(days=1))),
        Button(
            Span(day_title(day, today), " ", Span("⌄", cls="text-muted text-sm"), cls="text-lg font-bold text-gray-900"),
            Span(summary, cls="text-xs text-muted tabular-nums"),
            type="button",
            aria_label=f"Choose a day, now {day:%A %d %B %Y}",
            cls="flex flex-col items-center px-3 py-1 rounded-2xl cursor-pointer transition hover:bg-control/60 active:scale-95",
            onclick=open_modal_js(CALENDAR_MODAL_ID),
        ),
        Button(
            "›",
            type="button",
            aria_label="Next day",
            disabled=not can_go_on,
            cls=_ROUND_BUTTON_CLS + (" opacity-30 pointer-events-none" if not can_go_on else ""),
            **(_day_swap_attrs(day + timedelta(days=1)) if can_go_on else {}),
        ),
        cls="w-full flex items-center justify-between px-1",
    )


def _bar(key: str, history_day):
    value = history_day.totals.get(key)
    average = history_day.averages.get(key) if history_day.averages else None
    share = energy_shares(history_day.totals).get(key)
    width, mark = bar_widths(value, average)
    return Div(
        Div(
            Span(_BAR_LABELS[key], cls="text-sm text-gray-800"),
            Span(
                Span(grams(value), cls="font-semibold"),
                Span(f" {share * 100:.0f} %" if share is not None else "", cls="text-muted text-xs"),
                cls="text-sm tabular-nums",
            ),
            cls="flex items-baseline justify-between",
        ),
        Div(
            Div(cls=f"h-full rounded-full {_BAR_COLOR[key]}", style=f"width:{width * 100:.1f}%"),
            Div(
                cls="absolute -top-1 w-0.5 h-4 rounded-full bg-ink",
                style=f"left:{mark * 100:.1f}%",
                title=f"Your average: {grams(average)}",
            )
            if mark is not None
            else None,
            role="img",
            aria_label=f"{_BAR_LABELS[key]}: {grams(value)}" + (f", average {grams(average)}" if average is not None else ""),
            cls="relative h-2 mt-1 rounded-full bg-line-soft",
        ),
    )


def _more_row(label: str, value: str):
    return Div(
        Span(label, cls="text-gray-700"),
        Span(value, cls="tabular-nums text-gray-900"),
        cls="flex justify-between py-1 border-b border-line-soft last:border-b-0 text-sm",
    )


def _more_group(title: str, *rows):
    return Div(P(title, cls="web_section_label mt-2 mb-0.5"), *rows)


def MorePanel(history_day):
    totals = history_day.totals
    insulin = history_day.insulin
    rapid = "—" if insulin.rapid_count == 0 else (
        f"{grams(insulin.rapid_units, 'U')} · {insulin.rapid_count} bolus{'es' if insulin.rapid_count != 1 else ''}"
        if insulin.rapid_units is not None
        else f"{insulin.rapid_count} bolus{'es' if insulin.rapid_count != 1 else ''}"
    )
    rescues = "—" if history_day.rescue_count == 0 else (
        f"{history_day.rescue_count}" + (f" · {grams(history_day.rescue_carbs)} carbs" if history_day.rescue_carbs is not None else "")
    )
    weighed = "—" if history_day.weighed_share is None else f"{history_day.weighed_share * 100:.0f} %"
    return Details(
        Summary(
            Span("More", cls="text-xs font-medium text-muted"),
            Span("⌄", cls="text-muted text-xs transition-transform group-open:rotate-180"),
            cls="flex items-center gap-1 cursor-pointer list-none select-none py-1",
        ),
        _more_group(
            "Nutrients",
            _more_row("Sugars", grams(totals.get("sugars"))),
            _more_row("Saturated", grams(totals.get("saturated"))),
            _more_row("Fiber", grams(totals.get("fiber"))),
            _more_row("Caffeine", grams(totals.get("caffeine"), "mg")),
            _more_row("Alcohol", grams(totals.get("alcohol"))),
        ),
        _more_group(
            "Insulin",
            _more_row("Rapid", rapid),
            _more_row("Basal", grams(insulin.basal_units, "U")),
        ),
        _more_group(
            "Log",
            _more_row("Rescues", rescues),
            _more_row("Weighed on a scale", weighed),
        ),
        cls="group border-t border-line-soft pt-1",
    )


def _average(history_day, key: str) -> float | None:
    return history_day.averages.get(key) if history_day.averages else None


def _avg_text(value: float | None, unit: str = "g") -> str:
    return "" if value is None else f"avg {grams(value, unit)}"


def _ring(history_day):
    """The share of energy of each macro around the day's kcal."""
    shares = energy_shares(history_day.totals)
    arcs = []
    start = 0.0
    for key in BAR_NUTRIENTS:
        share = shares.get(key)
        if not share:
            continue
        arcs.append(
            Circle(
                cx="21", cy="21", r="16", fill="none", stroke_width="6", pathLength="100",
                stroke_dasharray=f"{share * 100:.2f} 100", stroke_dashoffset=f"{-start * 100:.2f}",
                transform="rotate(-90 21 21)", stroke=_STROKE_VAR[key],
            )
        )
        start += share
    calories = history_day.totals.get("calories")
    summary = ", ".join(
        f"{_BAR_LABELS[key]} {shares[key] * 100:.0f} %" for key in BAR_NUTRIENTS if shares.get(key) is not None
    )
    rows = [
        Div(
            Span(Span(cls=f"inline-block w-2 h-2 rounded-full mr-1.5 {_BAR_COLOR[key]}"), _BAR_LABELS[key], cls="text-sm text-gray-800"),
            Div(
                Span(grams(history_day.totals.get(key)), cls="text-sm font-semibold tabular-nums"),
                Span(
                    f" {shares[key] * 100:.0f} %" if shares.get(key) is not None else "",
                    cls="text-xs text-muted tabular-nums",
                ),
                P(_avg_text(_average(history_day, key)), cls="text-[11px] text-muted tabular-nums text-right"),
                cls="text-right",
            ),
            cls="flex items-start justify-between gap-2",
        )
        for key in BAR_NUTRIENTS
    ]
    return Div(
        Svg(
            Circle(cx="21", cy="21", r="16", fill="none", stroke_width="6", stroke="var(--color-line-soft)"),
            *arcs,
            Text(grams(calories, "kcal").replace(" kcal", ""), x="21", y="21.5", text_anchor="middle", font_size="7", font_weight="600", fill="var(--color-ink)"),
            Text("kcal", x="21", y="27.5", text_anchor="middle", font_size="4", fill="var(--color-muted)"),
            viewBox="0 0 42 42",
            # Sized and coloured by its own attributes: it never depends on a
            # stylesheet loaded before these classes existed.
            width="112",
            height="112",
            role="img",
            aria_label=f"Share of energy: {summary}" if summary else "No energy logged",
            cls="w-28 h-28 shrink-0",
        ),
        Div(*rows, cls="flex-1 min-w-0 flex flex-col gap-2"),
        cls="flex items-center gap-4",
    )


def _stacked(history_day):
    """The day's kcal, one bar split by the share of energy, and the grams."""
    shares = energy_shares(history_day.totals)
    calories = history_day.totals.get("calories")
    segments = [
        Div(cls=_BAR_COLOR[key], style=f"width:{shares[key] * 100:.1f}%")
        for key in BAR_NUTRIENTS
        if shares.get(key)
    ]
    return Div(
        Div(
            Span(grams(calories, "kcal"), cls="text-xl font-bold text-gray-900 tabular-nums"),
            Span(_avg_text(_average(history_day, "calories"), "kcal"), cls="text-xs text-muted tabular-nums"),
            cls="flex items-baseline justify-between",
        ),
        Div(
            *segments,
            role="img",
            aria_label="Share of energy: "
            + ", ".join(f"{_BAR_LABELS[k]} {shares[k] * 100:.0f} %" for k in BAR_NUTRIENTS if shares.get(k) is not None),
            cls="flex h-3 rounded-full overflow-hidden bg-line-soft",
        ),
        Div(
            *[
                Div(
                    Span(Span(cls=f"inline-block w-2 h-2 rounded-full mr-1 {_BAR_COLOR[key]}"), _BAR_LABELS[key], cls="text-xs text-gray-700"),
                    Span(grams(history_day.totals.get(key)), cls="text-sm font-semibold tabular-nums"),
                    Span(_avg_text(_average(history_day, key)), cls="text-[11px] text-muted tabular-nums"),
                    cls="flex flex-col",
                )
                for key in BAR_NUTRIENTS
            ],
            cls="grid grid-cols-3 gap-2",
        ),
        cls="flex flex-col gap-2.5",
    )


def ChartPicker(chart: HistoryChart, day: date):
    """Three small pills; a touch keeps the chart in the account (§9.14)."""
    return Div(
        *[
            Button(
                label,
                type="button",
                aria_pressed="true" if option is chart else "false",
                cls=pill_cls(option is chart) + " px-2! py-0.5! text-[11px]!",
                hx_post=f"{HISTORY_PATH}/chart",
                hx_vals=json.dumps({"chart": option.value, "day": day.isoformat()}),
                hx_target=f"#{MACRO_CARD_ID}",
                hx_swap="outerHTML",
                data_skip_page_loading="true",
            )
            for option, label in _CHART_LABELS.items()
        ],
        role="group",
        aria_label="Chart",
        cls="flex gap-1",
    )


def MacroCard(history_day, chart: HistoryChart = HistoryChart.BARS, hidden: bool = False):
    """The `Macros` tab of the day card (§9.14); hidden while `Glucose` is the open tab."""
    if history_day.averages:
        legend = (
            ("▍ " if chart is HistoryChart.BARS else "")
            + f"your daily average, last {history_day.average_days} day{'s' if history_day.average_days != 1 else ''} with meals"
        )
    else:
        legend = "No earlier days to average yet"
    if chart is HistoryChart.RING:
        body = [_ring(history_day)]
    elif chart is HistoryChart.STACKED:
        body = [_stacked(history_day)]
    else:
        body = [_bar(key, history_day) for key in BAR_NUTRIENTS]
    return Div(
        history_tabs("macros"),
        Div(ChartPicker(chart, history_day.day), cls="flex justify-end -mr-1"),
        *body,
        P(legend, cls="text-[11px] text-muted"),
        MorePanel(history_day),
        id=MACRO_CARD_ID,
        cls="web_container w-full p-4 flex flex-col gap-2.5" + (" hidden" if hidden else ""),
        **{"data-history-panel": "macros"},
    )


def _meal_open_attrs(event_id: int, plate_id: int | None = None) -> dict:
    url = f"{HISTORY_PATH}/event/{event_id}" + (f"?plate={plate_id}" if plate_id else "")
    return {"hx_get": url, "hx_target": "#main_content", "hx_push_url": "true"}


def _offset_text(minutes: int | None) -> str:
    if minutes is None:
        return ""
    return f"{minutes:+d}"


def _dose_lines(doses):
    """The doses of a meal under its row, after a thin line (§9.14)."""
    if not doses:
        return None
    return Div(*[DoseLine(dose) for dose in doses], cls="ml-12 mt-0.5 pt-1.5 border-t border-line flex flex-col gap-1")


def RoughMealRow(meal, doses=()):
    """A meal without detail (study §6.3): its time, name, the `Rough` pill and
    its rough carbs. It opens its own detail (frontend §9.14)."""
    event = meal.event
    local_time = event_local_time(event)
    return Div(
        Div(
            Span(local_time.strftime("%H:%M"), cls="w-10 shrink-0 text-xs text-muted tabular-nums text-left"),
            Span(
                Span(meal_name(meal), cls="truncate"),
                Span("Rough", cls=f"{_PILL_CLS} text-gray-700"),
                cls="flex-1 min-w-0 flex items-center gap-1.5 text-sm text-gray-900",
            ),
            Span(rough_carbs_text(event), cls=_PILL_CLS),
            Span("›", cls="text-muted", aria_hidden="true"),
            # Its own line opens the meal; each dose under it, its injection.
            role="button",
            aria_label=f"Open {meal_name(meal)}",
            cls="w-full flex items-center gap-2 cursor-pointer",
            **_meal_open_attrs(event.id),
        ),
        _dose_lines(doses),
        cls="food_entry w-full! px-3 py-2.5 flex flex-col gap-1",
    )


def MealRow(meal, doses=()):
    event = meal.event
    if event.is_rough:
        return RoughMealRow(meal, doses)
    local_time = event_local_time(event)
    flag = None
    if is_flagged_meal_type(event.meal_type):
        rescue = event.meal_type is MealType.RESCUE
        flag = Span(
            MEAL_TYPE_LABELS.get(event.meal_type.value, event.meal_type.value),
            cls=f"{_PILL_CLS} {'text-warning border-warning/30' if rescue else 'text-gray-700'}",
        )
    plates = [entry for entry in meal.plates if entry.portions]
    plate_lines = []
    if len(plates) > 1:
        for entry in plates:
            plate_lines.append(
                Button(
                    Span("›", cls="text-muted"),
                    Span(plate_label(entry.plate, entry.portions), cls="flex-1 min-w-0 truncate text-left"),
                    Span(_offset_text(entry.plate.offset_minutes), cls="tabular-nums w-8 text-right"),
                    Span(grams(_plate_carbs(entry)), cls="tabular-nums w-12 text-right"),
                    type="button",
                    aria_label=f"Open the plate {plate_label(entry.plate, entry.portions)}",
                    cls="w-full flex items-center gap-1.5 pl-11 pr-1 py-0.5 text-[11px] text-muted cursor-pointer",
                    **_meal_open_attrs(event.id, entry.plate.id),
                )
            )
    return Div(
        Button(
            Span(local_time.strftime("%H:%M"), cls="w-10 shrink-0 text-xs text-muted tabular-nums text-left"),
            Span(Span(meal_name(meal), cls="truncate"), flag, cls="flex-1 min-w-0 flex items-center gap-1.5 text-sm text-gray-900"),
            Span(grams(meal.totals.get("carbs")), cls=_PILL_CLS),
            Span("›", cls="text-muted", aria_hidden="true"),
            type="button",
            aria_label=f"Open {meal_name(meal)} at {local_time:%H:%M}",
            cls="w-full flex items-center gap-2 cursor-pointer text-left",
            **_meal_open_attrs(event.id),
        ),
        *plate_lines,
        _dose_lines(doses),
        cls="food_entry w-full! px-3 py-2.5 flex flex-col gap-1 transition active:scale-[0.99]",
    )


def _plate_carbs(entry) -> float | None:
    return nutrient_totals(entry.portions).get("carbs")


def CalendarMonth(year: int, month: int, open_day: date, today: date, days_with_meals: set[date]):
    """One month of the calendar pop-up; its arrows ask for the next one."""
    prev_year, prev_month = shift_month(year, month, -1)
    next_year, next_month = shift_month(year, month, 1)
    can_go_on = (next_year, next_month) <= (today.year, today.month)

    def month_attrs(y: int, m: int) -> dict:
        return {
            "hx_get": f"{HISTORY_PATH}/calendar?month={y:04d}-{m:02d}&day={open_day.isoformat()}",
            "hx_target": f"#{CALENDAR_BODY_ID}",
            "hx_swap": "outerHTML",
            "data_skip_page_loading": "true",
        }

    cells = []
    for week in month_weeks(year, month):
        for day in week:
            if day is None:
                cells.append(Span())
                continue
            future = day > today
            chosen = day == open_day
            dot = Span(cls=f"absolute bottom-1 left-1/2 -translate-x-1/2 w-1 h-1 rounded-full {'bg-white' if chosen else 'bg-ink'}") if day in days_with_meals else None
            if future:
                cells.append(Span(str(day.day), cls="relative py-2 text-gray-300 tabular-nums"))
                continue
            cells.append(
                Button(
                    str(day.day),
                    dot,
                    type="button",
                    aria_label=f"{day:%A %d %B}" + (", has meals" if day in days_with_meals else ""),
                    aria_current="date" if chosen else None,
                    cls=(
                        "relative py-2 rounded-xl tabular-nums cursor-pointer transition active:scale-95 "
                        + ("bg-ink text-white font-semibold" if chosen else "hover:bg-control text-gray-900")
                    ),
                    onclick=close_modal_js(CALENDAR_MODAL_ID),
                    **_day_swap_attrs(day),
                )
            )
    return Div(
        Div(
            Button("‹", type="button", aria_label="Previous month", cls=_ROUND_BUTTON_CLS, **month_attrs(prev_year, prev_month)),
            P(f"{date(year, month, 1):%B %Y}", cls="font-semibold text-gray-900"),
            Button(
                "›",
                type="button",
                aria_label="Next month",
                disabled=not can_go_on,
                cls=_ROUND_BUTTON_CLS + (" opacity-30 pointer-events-none" if not can_go_on else ""),
                **(month_attrs(next_year, next_month) if can_go_on else {}),
            ),
            cls="flex items-center justify-between",
        ),
        Div(*[Span(name, cls="py-1") for name in ("M", "T", "W", "T", "F", "S", "S")], cls="grid grid-cols-7 text-center text-[11px] text-muted"),
        Div(*cells, cls="grid grid-cols-7 gap-1 text-center text-sm"),
        P("• days with meals", cls="text-[11px] text-muted"),
        id=CALENDAR_BODY_ID,
        cls="flex flex-col gap-2",
    )


def CalendarModal(history_day, today: date, days_with_meals: set[date]):
    day = history_day.day
    return ModalLayer(
        CalendarMonth(day.year, day.month, day, today, days_with_meals),
        Div(
            modal_secondary_button("Cancel", cls="flex-1", onclick=close_modal_js(CALENDAR_MODAL_ID)),
            Button(
                "Today",
                type="button",
                cls="flex-1 rounded-xl px-4 py-2.5 text-sm font-semibold bg-ink text-white cursor-pointer active:scale-95",
                onclick=close_modal_js(CALENDAR_MODAL_ID),
                **_day_swap_attrs(today),
            ),
            cls="flex gap-2",
        ),
        modal_id=CALENDAR_MODAL_ID,
        card_cls="gap-3",
    )


def HistoryDayView(
    history_day, today: date, days_with_meals: set[date], chart: HistoryChart, weights=(), glucose_day=None, now_local=None,
    fitness_day=None, guess_card=None,
):
    """What changes with the day: swapped whole by the arrows and the calendar.
    `weights`: (local day, kg), the oldest first (components/history/weight_trend.py).
    The day card has three tabs, `Glucose` first (§9.14, §9.24), and the list
    holds everything of the day folded by time band; `Fitness` (§9.25) has its
    own cards instead of the list. Above the list, the probable meals of a day
    without logged ones (§9.26)."""
    return Div(
        DayHeader(history_day, today),
        WeightRow(weights, history_day.day),
        glucose_card(glucose_day, now_local, place="history"),
        MacroCard(history_day, chart, hidden=True),
        fitness_panel(fitness_day, glucose_day, now_local, history_tabs("fitness")),
        MealGuessCard(guess_card),
        day_list(history_day.meals, glucose_day, now_local, MealRow, lambda meal: event_local_time(meal.event)),
        CalendarModal(history_day, today, days_with_meals),
        WeightModal(weights, history_day.day, today),
        MealGuessModals(guess_card),
        id=HISTORY_DAY_ID,
        cls="w-full flex flex-col items-center gap-4",
    )


def history_page(
    history_day, today: date, days_with_meals: set[date], chart: HistoryChart, weights=(), glucose_day=None, now_local=None,
    fitness_day=None, guess_card=None,
):
    return Div(
        HistoryDayView(history_day, today, days_with_meals, chart, weights, glucose_day, now_local, fitness_day, guess_card),
        # Outside the day, so a repaint of the day does not take an open pop-up.
        RecordModalSlot(),
        # Asked for again on coming back, with the day of its URL (frontend §5).
        hx_history="false",
        **HISTORY_RECORDS_ATTR,
        cls="""
            mx-auto
            flex flex-col items-center gap-4
            md:mt-7 lg:mt-7 mt-4
            md:w-md lg:w-md w-[90vw]
        """,
    )


def history_without_user():
    return Div(P("Log in to see your history.", cls="text-sm text-muted"), cls="w-full flex justify-center mt-10")


def AddFoodToEatenMeal(event_id: int):
    """`+ Add food` of an eaten meal: Food in its history mode (frontend §9.14)."""
    return Button(
        "+ Add food",
        type="button",
        hx_get=f"/food?eaten_meal={event_id}",
        hx_target="#main_content",
        hx_push_url="/food",
        cls="web_button w-full",
    )


def _history_header(day: date, label: str, back: str | None = None):
    return Div(
        Button(
            "‹ Back",
            type="button",
            cls="tap_area text-sm font-medium text-gray-700 cursor-pointer px-1 py-1",
            onclick=back_js(back or day_url(day)),
        ),
        P(label, cls="web_section_label"),
        cls="w-full px-1 flex items-center justify-between",
    )


ROUGH_DELETE_MODAL_ID = "rough_delete_confirm"


def history_rough_page(event, day: date, form):
    """A meal without detail in the history (frontend §9.14): first its rough
    detail, the form filled in; then the way to the cart's card of the same meal."""
    return Div(
        _history_header(day, "Rough meal"),
        Div(form, cls="web_container w-full rounded-3xl px-[18px] pt-5 pb-[18px]"),
        Button(
            Span(
                Span("Edit the whole meal", cls="block text-sm font-semibold text-gray-900"),
                Span("Foods, amounts and plates, like in the cart", cls="block text-xs text-muted"),
                cls="flex-1 min-w-0 text-left",
            ),
            Span("›", cls="text-lg text-muted", aria_hidden="true"),
            type="button",
            hx_get=f"/history/event/{event.id}?full=1",
            hx_target="#main_content",
            hx_push_url="true",
            cls="web_container w-full rounded-3xl px-[18px] py-3.5 flex items-center gap-3 cursor-pointer",
        ),
        ModalLayer(
            Div(
                P("Delete this rough meal?", cls="text-base font-semibold text-gray-900"),
                P("You can undo it right after.", cls="text-sm text-muted"),
                Div(
                    modal_secondary_button("Cancel", onclick=close_modal_js(ROUGH_DELETE_MODAL_ID), cls="w-full"),
                    Button(
                        "Delete",
                        type="button",
                        hx_post=f"/history/rough/{event.id}/delete",
                        hx_swap="none",
                        data_skip_page_loading="true",
                        cls="web_button w-full text-warning",
                    ),
                    cls="grid grid-cols-2 gap-2",
                ),
                cls="flex flex-col gap-3",
            ),
            modal_id=ROUGH_DELETE_MODAL_ID,
        ),
        Script(
            "(function(){['rough_carbs_input'].forEach(function(id){var e=document.getElementById(id);"
            "if(e) e.dispatchEvent(new Event('input',{bubbles:true}));});"
            "var d=document.getElementById('rough_date_input');"
            "if(d) d.dispatchEvent(new Event('change',{bubbles:true}));})();"
        ),
        RecordModalSlot(),
        data_hide_cart="true",
        **HISTORY_RECORDS_ATTR,
        cls="mx-auto flex flex-col items-center gap-4 md:mt-7 lg:mt-7 mt-2 md:w-md lg:w-md w-[90vw]",
    )


def history_meal_page(card, day: date, plate_id: int | None, event_id: int, is_rough: bool = False):
    """An eaten meal, with the cart's card (frontend_conventions.md §9.14).
    `Back` goes to its day; opened from a plate, it scrolls down to it. `is_rough`:
    it has no food yet, so `Back` goes to its rough detail."""
    return Div(
        _history_header(day, "Eaten meal", f"/history/event/{event_id}" if is_rough else None),
        card,
        None if is_rough else AddFoodToEatenMeal(event_id),
        Script(
            f"(function(){{var b=document.getElementById('plate_block_{plate_id}');"
            "if(b) requestAnimationFrame(function(){ b.scrollIntoView({block:'start'}); });})();"
        )
        if plate_id
        else None,
        Script(src=asset_busted("/js/cart_units.js"), defer="defer"),
        # The unit, `From`, the meal type and the pen written as text (frontend §9.5).
        Script(src=asset_busted("/js/inline_fields.js"), defer="defer"),
        Script(src=asset_busted("/js/cart_offset.js"), defer="defer"),
        RecordModalSlot(),
        data_hide_cart="true",
        **HISTORY_RECORDS_ATTR,
        cls="""
            mx-auto
            flex flex-col items-center gap-4
            md:mt-7 lg:mt-7 mt-2
            md:w-md lg:w-md w-[90vw]
        """,
    )
