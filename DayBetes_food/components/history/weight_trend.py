"""The weight in the history (frontend_conventions.md §9.14 and §9.20, decision of
the user of 2026-12-03): a row between the day's header and its macros, on
every day, with the weight of that day (read off the line when it was not
weighed) and a small grey line, that opens a pop-up
with the chart over 7, 30 or 90 days, or since the first weight.

The charts are drawn here, so the ranges switch with radio buttons and
CSS (input.css, `.weight_chart`), with no request and no script.
"""

from datetime import date, timedelta

from fasthtml.common import *

from DayBetes_food.components.modal import ModalLayer, open_modal_js

WEIGHT_MODAL_ID = "history_weight_modal"
WEIGHT_RANGES = (7, 30, 90)
ALL_RANGE = "all"
_DEFAULT_RANGE = 30
_SPARK_DAYS = 30
_W, _H, _PAD = 280.0, 110.0, 10.0


def daily_weights(rows) -> list[tuple[date, float]]:
    """One weight per local day (the latest of it), the oldest first. `rows`
    are WEIGHT study logs, the latest first, with their local day in `day`. The
    ones written in the app come before the imported ones, so they win their day."""
    by_day: dict[date, float] = {}
    for day, kg in rows:
        by_day.setdefault(day, kg)
    return sorted(by_day.items())


def _window(points, day: date, days: int):
    first = day - timedelta(days=days - 1)
    return [(d, kg) for d, kg in points if first <= d <= day]


def _coords(points, day: date, days: int, width: float, height: float, pad: float):
    """Points placed by date over the range (not evenly), so gaps show."""
    first = day - timedelta(days=days - 1)
    low = min(kg for _, kg in points) - 0.3
    high = max(kg for _, kg in points) + 0.3
    span_days = max(days - 1, 1)
    return [
        (
            pad + (d - first).days / span_days * (width - 2 * pad),
            pad + (high - kg) / (high - low) * (height - 2 * pad),
        )
        for d, kg in points
    ]


def _smooth(coords) -> str:
    """A curve through the points (Catmull-Rom as cubic Béziers)."""
    path = f"M{coords[0][0]:.1f},{coords[0][1]:.1f}"
    for i in range(len(coords) - 1):
        p0 = coords[i - 1] if i > 0 else coords[i]
        p1, p2 = coords[i], coords[i + 1]
        p3 = coords[i + 2] if i + 2 < len(coords) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        path += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return path


def _delta_text(points) -> str:
    if len(points) < 2:
        return ""
    change = points[-1][1] - points[0][1]
    sign = "+" if change > 0 else "−" if change < 0 else "±"
    return f"{sign}{abs(change):.1f} kg"


def _sparkline(points, day: date):
    shown = _window(points, day, _SPARK_DAYS)
    if len(shown) < 2:
        return None
    line = _smooth(_coords(shown, day, _SPARK_DAYS, 72, 20, 2))
    return NotStr(
        f'<svg viewBox="0 0 72 20" class="weight_spark" aria-hidden="true">'
        f'<path d="{line}" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>'
    )


def weight_on(points, day: date):
    """The weight of `day`: (kg, True) if weighed that day; otherwise (kg,
    False), read off the line: between the weights around it, or the nearest
    one at the ends. None without any weight."""
    before = [p for p in points if p[0] <= day]
    after = [p for p in points if p[0] > day]
    if before and before[-1][0] == day:
        return before[-1][1], True
    if before and after:
        (d0, kg0), (d1, kg1) = before[-1], after[0]
        return kg0 + (kg1 - kg0) * (day - d0).days / (d1 - d0).days, False
    if before or after:
        return (before[-1] if before else after[0])[1], False
    return None


def WeightRow(points, day: date):
    """The row of the day view, on every day: the weight of that day, `≈`
    when it is read off the line, `—` without any weight."""
    known = [p for p in points if p[0] <= day]
    value = weight_on(points, day)
    if value is None:
        text, label = "—", "no weights yet"
    else:
        kg, exact = value
        text = f"{kg:.1f} kg" if exact else f"≈ {kg:.1f} kg"
        label = f"{kg:.1f} kg" if exact else f"about {kg:.1f} kg"
    spark = _sparkline(known, day)
    return Button(
        Span("Weight", cls="web_section_label"),
        Span(text, cls="text-sm font-semibold text-ink tabular-nums"),
        spark,
        Span("›", cls="text-muted" if spark else "ml-auto text-muted", aria_hidden="true"),
        type="button",
        aria_label=f"Weight trend, {label}",
        cls="weight_row web_container",
        onclick=open_modal_js(WEIGHT_MODAL_ID),
    )


def _chart(points, day: date, today: date, range_days: int | str):
    whole = range_days == ALL_RANGE
    days = max((day - points[0][0]).days + 1, 2) if whole and points else 7 if whole else range_days
    shown = _window(points, day, days)
    first_day = day - timedelta(days=days - 1)
    if len(shown) < 2:
        body = P("Weigh in on more days to see a line here.", cls="text-sm text-muted text-center py-8")
        delta = ""
    else:
        coords = _coords(shown, day, days, _W, _H, _PAD)
        line = _smooth(coords)
        last = coords[-1]
        area = f"{line} L{last[0]:.1f},{_H} L{coords[0][0]:.1f},{_H} Z"
        low, high = min(kg for _, kg in shown), max(kg for _, kg in shown)
        body = Div(
            NotStr(
                f'<svg viewBox="0 0 {_W:g} {_H:g}" class="weight_svg" aria-hidden="true">'
                f'<defs><linearGradient id="weight_area_{range_days}" x1="0" y1="0" x2="0" y2="1">'
                f'<stop offset="0" stop-color="var(--color-ice-deep)" stop-opacity="0.45"/>'
                f'<stop offset="1" stop-color="var(--color-ice)" stop-opacity="0"/></linearGradient></defs>'
                f'<path d="{area}" fill="url(#weight_area_{range_days})"/>'
                f'<path d="{line}" fill="none" stroke="var(--color-ink)" stroke-width="2" stroke-linecap="round"/>'
                f'<circle cx="{last[0]:.1f}" cy="{last[1]:.1f}" r="7" fill="var(--color-ice-deep)" fill-opacity="0.35"/>'
                f'<circle cx="{last[0]:.1f}" cy="{last[1]:.1f}" r="3.5" fill="white" stroke="var(--color-ink)" stroke-width="2"/>'
                "</svg>"
            ),
            Div(
                Span(f"{first_day:%-d %b %Y}" if whole else f"{first_day:%-d %b}"),
                Span(f"{low:.1f} – {high:.1f} kg"),
                Span("today" if day == today else f"{day:%-d %b}"),
                cls="flex justify-between text-[11px] text-muted tabular-nums",
            ),
            cls="flex flex-col gap-1",
        )
        delta = _delta_text(shown)
    span = f"since {first_day:%-d %b %Y}" if whole else f"in {days} days"
    empty = "All your weights" if whole else f"Last {days} days"
    return Div(
        P(f"{delta} {span}" if delta else empty, cls="text-xs text-muted text-right tabular-nums"),
        body,
        data_range=str(range_days),
        cls="weight_panel",
    )


def WeightModal(points, day: date, today: date):
    """The chart pop-up, with the weights up to `day`."""
    known = [p for p in points if p[0] <= day]
    value = weight_on(points, day)
    pills = Div(
        *[
            Label(
                Input(type="radio", name="weight_range", value=str(choice), checked=choice == _DEFAULT_RANGE, cls="sr-only"),
                Span("All" if choice == ALL_RANGE else f"{choice}D"),
                cls="weight_pill",
            )
            for choice in (*WEIGHT_RANGES, ALL_RANGE)
        ],
        role="radiogroup",
        aria_label="Range",
        cls="weight_pills",
    )
    return ModalLayer(
        Div(
            P("Weight", cls="text-lg font-semibold"),
            P(
                "—" if value is None else f"{'' if value[1] else '≈ '}{value[0]:.1f} kg",
                cls="text-lg font-semibold tabular-nums",
            ),
            cls="flex items-baseline justify-between",
        ),
        Div(*[_chart(known, day, today, choice) for choice in (*WEIGHT_RANGES, ALL_RANGE)], pills, cls="weight_chart flex flex-col gap-3"),
        modal_id=WEIGHT_MODAL_ID,
        card_cls="gap-3",
    )
