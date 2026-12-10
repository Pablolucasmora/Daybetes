"""The glucose chart of a day (frontend_conventions.md §9.24): the Home card,
the `Glucose` tab of the History and the day list with everything logged.

The SVG is drawn here; static/js/glucose_chart.js draws the line in, gives the
scrub tooltip, uploads the export and repaints the card. Reference mockup:
plan/bocetos/grafica_glucosa.html (C2 and P3)."""

import json
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from fasthtml.common import *

from DayBetes_food.components.fitness import icon_svg, kind_icon, workout_row
from DayBetes_food.components.modal import ModalLayer, close_modal_js, modal_confirm_button, modal_secondary_button, open_modal_js
from DayBetes_food.domain.constants import CgmReadingKind, InsulinType, MealType, StudyLogKind
from DayBetes_food.domain.glucose import (
    CGM_GAP_MINUTES,
    GLUCOSE_HIGH,
    GLUCOSE_LOW,
    GLUCOSE_VERY_HIGH,
    GLUCOSE_VERY_LOW,
    glucose_level,
)
from DayBetes_food.domain.history import BAND_AFTERNOON, BAND_MORNING, BAND_NIGHT, time_band

GLUCOSE_CARD_ID = "glucose_card"
HISTORY_TABS_ATTR = "data-history-tab"

_BAND_LABELS = {BAND_MORNING: "Morning", BAND_AFTERNOON: "Afternoon", BAND_NIGHT: "Night"}
_PILL_CLS = "rounded-full px-2 py-0.5 text-[11px] bg-control border border-line whitespace-nowrap tabular-nums"
_INK = "var(--color-ink)"
_DROP = "M0,-7 C3.6,-2.6 5,0.2 5,2.6 A5,5 0 1 1 -5,2.6 C-5,0.2 -3.6,-2.6 0,-7Z"
_DOWNLOAD_ICON = (
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.7" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M8 2.5v8M4.8 7.5 8 10.7l3.2-3.2M2.8 10.5v2.2h10.4v-2.2"/></svg>'
)
_SYRINGE_ICON = (
    '<svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.5" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11.5 1.8l2.7 2.7M12.8 3.2 5.2 '
    '10.8 3.4 11l.2-1.8 7.6-7.6M6.6 6.6l1.4 1.4M8.4 4.8l1.4 1.4M3.4 11 1.8 12.6"/></svg>'
)
_DROP_ICON = f'<svg viewBox="-7 -8 14 16" width="15" height="15" aria-hidden="true"><path d="{_DROP}" fill="var(--color-blood)"/></svg>'
_SENSOR_ICON = (
    '<svg viewBox="-8 -8 16 16" width="15" height="15" aria-hidden="true"><circle r="6.5" fill="#fff" '
    'stroke="var(--color-ink)" stroke-opacity=".55" stroke-width="1.4"/><circle r="2.3" fill="var(--color-ink)" '
    'fill-opacity=".55"/></svg>'
)


@dataclass(frozen=True)
class _Frame:
    w: float
    h: float
    pad_l: float = 6
    pad_r: float = 30
    pad_t: float = 22
    pad_b: float = 18
    lanes: float = 56
    y_min: float = 40
    y_max: float = 260

    @property
    def plot_b(self) -> float:
        return self.h - self.pad_b - self.lanes

    def x(self, hours: float) -> float:
        return self.pad_l + hours / 24 * (self.w - self.pad_l - self.pad_r)

    def y(self, value: float) -> float:
        clamped = min(max(value, self.y_min), self.y_max)
        return self.pad_t + (1 - (clamped - self.y_min) / (self.y_max - self.y_min)) * (self.plot_b - self.pad_t)


def _hours(glucose_day, at: datetime) -> float:
    return min(max((at - glucose_day.start).total_seconds() / 3600, 0.0), 24.0)


def _f(value: float) -> str:
    return f"{value:.1f}"


def _line_points(glucose_day) -> list[tuple[float, int]]:
    """Historic readings, then the scans after the last of them (to reach now)."""
    historic = [r for r in glucose_day.readings if r.kind is CgmReadingKind.HISTORIC]
    last = historic[-1].at if historic else None
    tail = [r for r in glucose_day.readings if r.kind is CgmReadingKind.SCAN and (last is None or r.at > last)]
    return [(_hours(glucose_day, r.at), r.value) for r in historic + tail]


def _segments(points: list[tuple[float, int]]) -> list[list[tuple[float, int]]]:
    gap = CGM_GAP_MINUTES / 60
    segments: list[list[tuple[float, int]]] = []
    for point in points:
        if segments and point[0] - segments[-1][-1][0] <= gap:
            segments[-1].append(point)
        else:
            segments.append([point])
    return segments


def _path(frame: _Frame, segments) -> str:
    """One path with a subpath per segment (Catmull-Rom as Bézier), so the line
    is drawn in one go across the gaps (frontend §10)."""
    parts = []
    for seg in segments:
        for i, (t, v) in enumerate(seg):
            X, Y = frame.x(t), frame.y(v)
            if i == 0:
                parts.append(f"M{_f(X)},{_f(Y)}")
                if len(seg) == 1:
                    parts.append(f"L{_f(X + 0.1)},{_f(Y)}")
                continue
            p0, p1, p3 = seg[max(i - 2, 0)], seg[i - 1], seg[min(i + 1, len(seg) - 1)]
            c1x = frame.x(p1[0]) + (X - frame.x(p0[0])) / 6
            c1y = frame.y(p1[1]) + (Y - frame.y(p0[1])) / 6
            c2x = X - (frame.x(p3[0]) - frame.x(p1[0])) / 6
            c2y = Y - (frame.y(p3[1]) - frame.y(p1[1])) / 6
            parts.append(f"C{_f(c1x)},{_f(c1y)} {_f(c2x)},{_f(c2y)} {_f(X)},{_f(Y)}")
    return "".join(parts)


def _value_at(points: list[tuple[float, int]], hours: float) -> float | None:
    """Linear value of the line at `hours`, or None in a gap."""
    gap = CGM_GAP_MINUTES / 60
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        if t0 <= hours <= t1:
            if t1 - t0 > gap:
                return None
            return v0 + (v1 - v0) * ((hours - t0) / (t1 - t0) if t1 > t0 else 0)
    if points and abs(points[-1][0] - hours) <= gap / 2:
        return points[-1][1]
    if points and abs(points[0][0] - hours) <= gap / 2:
        return points[0][1]
    return None


# Colours of a value out of range (§9.24), darker with severity.
_LEVEL_FILL = {
    "very_low": "var(--color-glucose-very-low)",
    "low": "var(--color-glucose-low)",
    "high": "var(--color-glucose-high)",
    "very_high": "var(--color-glucose-very-high)",
}
_LEVEL_TEXT = {
    "very_low": "text-glucose-very-low",
    "low": "text-glucose-low",
    "high": "text-glucose-high",
    "very_high": "text-glucose-very-high",
}
_LEVEL_PILL = {
    "very_low": "text-glucose-very-low border-glucose-very-low/40",
    "low": "text-glucose-low border-glucose-low/40",
    "high": "text-glucose-high border-glucose-high/40",
    "very_high": "text-glucose-very-high border-glucose-very-high/40",
}


# What was taken for sport or for a low, in the lane of the meals (§9.24).
_FUEL_FILL = {MealType.EXERCISE: "var(--color-sport)", MealType.RESCUE: "var(--color-warning)"}
_SLEEP_SHADE = "rgb(140 196 224 / .2)"
_WORKOUT_SHADE = "rgb(95 158 120 / .26)"
_STRETCH_SHADE = "rgb(95 158 120 / .11)"


def _shades(frame: _Frame, glucose_day) -> list[str]:
    """Sleep and sport behind the line, with a small icon above (§9.24)."""
    spans = [(x.start, x.end, _SLEEP_SHADE, "moon", "var(--color-sleep-deep)") for x in glucose_day.sleep]
    spans += [(x.start, x.end, _STRETCH_SHADE, None, None) for x in glucose_day.stretches]
    spans += [(x.start, x.end, _WORKOUT_SHADE, kind_icon(x.kind), "var(--color-sport-deep)") for x in glucose_day.workouts]
    parts = []
    # A new sensor has its own mark and words up there.
    taken = [
        (frame.x(_hours(glucose_day, m.at)) - 8, frame.x(_hours(glucose_day, m.at)) + (125 if frame.h > 200 else 8))
        for m in glucose_day.marks
        if m.kind == StudyLogKind.SENSOR.value
    ]
    for start, end, fill, icon, colour in spans:
        a, b = frame.x(_hours(glucose_day, start)), frame.x(_hours(glucose_day, end))
        if b <= a:
            continue
        parts.append(f'<rect x="{_f(a)}" y="{_f(frame.pad_t - 4)}" width="{_f(b - a)}" '
                     f'height="{_f(frame.plot_b - frame.pad_t + 4)}" rx="{min(5, (b - a) / 2):.1f}" fill="{fill}"/>')
        left = min(max((a + b) / 2 - 6, frame.pad_l), frame.w - frame.pad_r - 12)
        if icon is None or any(left < end_x and left + 12 > start_x for start_x, end_x in taken):
            continue
        taken.append((left, left + 12))
        parts.append(f'<g class="glucose_marker">{icon_svg(icon, size=12, colour=colour, at=(left, 4))}</g>')
    return parts


def glucose_svg(glucose_day, *, tall: bool, scrub: bool, uid: str, now_hours: float | None = None) -> tuple[str, dict]:
    """The SVG and the data the scrub needs (static/js/glucose_chart.js)."""
    points = _line_points(glucose_day)
    peak = max((v for _, v in points), default=0)
    frame = _Frame(w=345, h=250 if tall else 200, y_max=min(max(260, peak + 20), 400))
    pb, pt = frame.plot_b, frame.pad_t
    width = frame.w - frame.pad_l - frame.pad_r
    stop = lambda g: (frame.y(g) - pt) / (pb - pt)  # noqa: E731
    s = [
        f'<svg class="glucose_chart" viewBox="0 0 {frame.w:g} {frame.h:g}" role="img" aria-label="Glucose of the day">',
        "<defs>",
        f'<linearGradient id="{uid}r" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="{_f(pt)}" y2="{_f(pb)}">'
        f'<stop offset="{stop(GLUCOSE_VERY_HIGH + 1):.3f}" stop-color="var(--color-glucose-very-high)"/>'
        f'<stop offset="{stop(GLUCOSE_VERY_HIGH - 1):.3f}" stop-color="var(--color-glucose-high)"/>'
        f'<stop offset="{stop(GLUCOSE_HIGH + 1):.3f}" stop-color="var(--color-glucose-high)"/>'
        f'<stop offset="{stop(GLUCOSE_HIGH - 1):.3f}" stop-color="{_INK}"/>'
        f'<stop offset="{stop(GLUCOSE_LOW + 1):.3f}" stop-color="{_INK}"/>'
        f'<stop offset="{stop(GLUCOSE_LOW - 1):.3f}" stop-color="var(--color-glucose-low)"/>'
        f'<stop offset="{stop(GLUCOSE_VERY_LOW + 1):.3f}" stop-color="var(--color-glucose-low)"/>'
        f'<stop offset="{stop(GLUCOSE_VERY_LOW - 1):.3f}" stop-color="var(--color-glucose-very-low)"/></linearGradient>',
        f'<linearGradient id="{uid}e" x1="0" x2="1"><stop offset="0" stop-color="var(--color-macro-carbs)" stop-opacity=".3"/>'
        f'<stop offset=".6" stop-color="var(--color-macro-carbs)" stop-opacity=".22"/>'
        f'<stop offset="1" stop-color="var(--color-macro-carbs)" stop-opacity="0"/></linearGradient>',
        f'<linearGradient id="{uid}el" x1="0" x2="1"><stop offset="0" stop-color="var(--color-macro-carbs)" stop-opacity=".8"/>'
        f'<stop offset=".55" stop-color="var(--color-macro-carbs)" stop-opacity=".6"/>'
        f'<stop offset="1" stop-color="var(--color-macro-carbs)" stop-opacity="0"/></linearGradient>',
        f'<pattern id="{uid}h" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<line x1="0" y1="0" x2="0" y2="5" stroke="{_INK}" stroke-opacity=".09" stroke-width="2"/></pattern>',
        f'<clipPath id="{uid}c"><rect x="{frame.pad_l:g}" y="0" width="{_f(width)}" height="{frame.h:g}"/></clipPath>',
        "</defs>",
        # The range band and its two limits.
        f'<rect x="{frame.pad_l:g}" y="{_f(frame.y(GLUCOSE_HIGH))}" width="{_f(width)}" '
        f'height="{_f(frame.y(GLUCOSE_LOW) - frame.y(GLUCOSE_HIGH))}" rx="6" fill="rgb(190 224 198 / .38)"/>',
    ]
    s += _shades(frame, glucose_day)
    for g in (GLUCOSE_LOW, GLUCOSE_HIGH):
        s.append(
            f'<line x1="{frame.pad_l:g}" x2="{_f(frame.w - frame.pad_r)}" y1="{_f(frame.y(g))}" y2="{_f(frame.y(g))}" '
            f'stroke="{_INK}" stroke-opacity=".12" stroke-dasharray="3 4"/>'
            f'<text class="glucose_axis" x="{_f(frame.w - frame.pad_r + 5)}" y="{_f(frame.y(g) + 3)}">{g}</text>'
        )
    if now_hours is not None and now_hours < 24:
        s.append(
            f'<rect x="{_f(frame.x(now_hours))}" y="{_f(pt - 4)}" width="{_f(frame.w - frame.pad_r - frame.x(now_hours))}" '
            f'height="{_f(pb - pt + 4)}" fill="#fff" fill-opacity=".35"/>'
        )
    s.append(f'<g clip-path="url(#{uid}c)">')

    sensors = [m for m in glucose_day.marks if m.kind == StudyLogKind.SENSOR.value]
    warmups = []
    for mark in sensors:
        a, b = _hours(glucose_day, mark.at), _hours(glucose_day, mark.warmup_end)
        warmups.append([round(a, 4), round(b, 4)])
        s.append(f'<rect x="{_f(frame.x(a))}" y="{_f(pt - 4)}" width="{_f(max(frame.x(b) - frame.x(a), 0))}" '
                 f'height="{_f(pb - pt + 4)}" fill="url(#{uid}h)"/>')
        s.append(f'<line x1="{_f(frame.x(a))}" x2="{_f(frame.x(a))}" y1="{_f(pt - 6)}" y2="{_f(pb)}" stroke="{_INK}" '
                 'stroke-opacity=".28" stroke-dasharray="1 3" stroke-linecap="round"/>')

    # Meal windows: a real end is solid; an estimated end fades out (measurement §14.4).
    for meal in glucose_day.meals:
        if meal.meal_type in _FUEL_FILL:
            continue
        a, b = _hours(glucose_day, meal.start), _hours(glucose_day, meal.end)
        fill = "rgb(232 167 127 / .28)" if not meal.estimated_end else f"url(#{uid}e)"
        s.append(f'<rect class="glucose_marker" x="{_f(frame.x(a))}" y="{_f(pt - 6)}" '
                 f'width="{_f(max(frame.x(b) - frame.x(a), 3))}" height="{_f(pb - pt + 6)}" rx="3" fill="{fill}"/>')

    # Insulin: rapid a little above basal (two rows), a line up to the curve.
    lane_meal, lane_rapid, lane_basal = pb + 13, pb + 31, pb + 47
    drawn = [i for i in glucose_day.injections if not i.awaiting]
    for injection in drawn:
        t = _hours(glucose_day, injection.at)
        value = _value_at(points, t)
        top = frame.y(value) + 3 if value is not None else pt
        basal = injection.insulin_type is InsulinType.BASAL
        lane = lane_basal if basal else lane_rapid
        dash = ' stroke-dasharray="2 3"' if basal or not injection.from_pen or value is None else ""
        s.append(f'<line class="glucose_marker glucose_dose_line" x1="{_f(frame.x(t))}" x2="{_f(frame.x(t))}" '
                 f'y1="{_f(lane - 8)}" '
                 f'y2="{_f(top)}" stroke="{_INK}" stroke-opacity="{".3" if basal else ".42"}" stroke-width="1"{dash}/>')

    if points:
        s.append(f'<path d="{_path(frame, _segments(points))}" class="glucose_line" stroke="url(#{uid}r)"/>')
        last_historic = max((r.at for r in glucose_day.readings if r.kind is CgmReadingKind.HISTORIC), default=None)
        for reading in glucose_day.readings:
            if reading.kind is CgmReadingKind.SCAN and (last_historic is None or reading.at <= last_historic):
                s.append(f'<circle class="glucose_marker" cx="{_f(frame.x(_hours(glucose_day, reading.at)))}" '
                         f'cy="{_f(frame.y(reading.value))}" r="1.5" fill="{_INK}" fill-opacity=".38"/>')
        for injection in drawn:
            t = _hours(glucose_day, injection.at)
            value = _value_at(points, t)
            if value is not None:
                s.append(f'<circle class="glucose_marker glucose_dose_touch" cx="{_f(frame.x(t))}" '
                         f'cy="{_f(frame.y(value))}" r="2.6" '
                         f'fill="#fff" stroke="{_INK}" stroke-width="1.4"/>')
    s.append("</g>")

    for mark in sensors:
        a = _hours(glucose_day, mark.at)
        label = (f'<text x="10" y="3.5" font-size="9.5" font-weight="600" fill="var(--color-muted)">new sensor · warm-up</text>'
                 if tall else "")
        s.append(f'<g class="glucose_marker" transform="translate({_f(frame.x(a))},{_f(pt - 12)})">'
                 f'<circle r="6.5" fill="#fff" stroke="{_INK}" stroke-opacity=".55" stroke-width="1.4"/>'
                 f'<circle r="2.3" fill="{_INK}" fill-opacity=".55"/>{label}</g>')
    for mark in glucose_day.marks:
        if mark.kind != StudyLogKind.GLUCOMETER.value:
            continue
        label = (f'<text x="8" y="2" font-size="10" font-weight="700" fill="var(--color-blood)">{mark.value}</text>'
                 if tall else "")
        s.append(f'<g class="glucose_marker" transform="translate({_f(frame.x(_hours(glucose_day, mark.at)))},'
                 f'{_f(frame.y(mark.value) - 2)})"><path d="{_DROP}" fill="var(--color-blood)" stroke="#fff" '
                 f'stroke-width="1.4"/>{label}</g>')

    # Lanes: meals, then rapid, then basal.
    for meal in glucose_day.meals:
        a, b = _hours(glucose_day, meal.start), _hours(glucose_day, meal.end)
        w = max(frame.x(b) - frame.x(a), 6)
        colour = "var(--color-macro-carbs)" if not meal.estimated_end else f"url(#{uid}el)"
        opacity = ' fill-opacity=".75"' if not meal.estimated_end else ""
        carbs = f"{meal.carbs:.0f}g" if meal.carbs is not None else ""
        if meal.meal_type in _FUEL_FILL:
            # A gel or a rescue: its colour says it, without a window or a label.
            w, colour, opacity, carbs = 6, _FUEL_FILL[meal.meal_type], ' fill-opacity=".85"', ""
        s.append(f'<g class="glucose_marker"><rect x="{_f(frame.x(a))}" y="{_f(lane_meal - 4)}" width="{_f(w)}" '
                 f'height="8" rx="4" fill="{colour}"{opacity}/>'
                 f'<text x="{_f(frame.x(a) + w + 3)}" y="{_f(lane_meal + 3.5)}" font-size="9.5" font-weight="600" '
                 f'fill="{_INK}">{carbs}</text></g>')
    for insulin_type, lane in ((InsulinType.RAPID, lane_rapid), (InsulinType.BASAL, lane_basal)):
        in_lane = [i for i in drawn if i.insulin_type is insulin_type]
        centres = [frame.x(_hours(glucose_day, i.at)) for i in in_lane]
        lane_end = -1e9
        for index, injection in enumerate(in_lane):
            label = "?" if injection.units is None else f"{injection.units:g}U"
            basal = insulin_type is InsulinType.BASAL
            pw = len(label) * 6 + 10
            cx = centres[index]
            px = min(max(cx - pw / 2, 0), frame.w - pw)
            crowded = px < lane_end + 3 or any(
                px - 4 <= other <= px + pw + 4 for j, other in enumerate(centres) if j != index
            )
            if crowded:
                # The pill would step on another dose of its lane: a dot, the
                # units in the scrub and in the day list (§9.24).
                s.append(f'<circle class="glucose_marker glucose_dose" cx="{_f(cx)}" cy="{_f(lane)}" r="3" '
                         f'fill="{"#fff" if basal else _INK}" stroke="{_INK}" '
                         f'stroke-opacity="{".45" if basal else "0"}"/>')
                continue
            lane_end = px + pw
            s.append(f'<g transform="translate({_f(px)},{_f(lane)})"><g class="glucose_marker glucose_dose">'
                     f'<rect y="-7" width="{pw}" height="14" rx="7" fill="{"#fff" if basal else _INK}" stroke="{_INK}" '
                     f'stroke-opacity="{".35" if basal else "0"}"/><text x="{pw / 2:g}" y="3.3" text-anchor="middle" '
                     f'font-size="9" font-weight="700" fill="{_INK if basal else "#fff"}">{label}</text></g></g>')

    s.append(f'<line x1="{frame.pad_l:g}" x2="{_f(frame.w - frame.pad_r)}" y1="{_f(pb + 4)}" y2="{_f(pb + 4)}" '
             f'stroke="{_INK}" stroke-opacity=".08"/>')
    if glucose_day.last is not None and points:
        t, v = points[-1]
        colour = _LEVEL_FILL.get(glucose_level(v), _INK)
        s.append(f'<circle class="glucose_marker" cx="{_f(frame.x(t))}" cy="{_f(frame.y(v))}" r="4" fill="{colour}" '
                 'stroke="#fff" stroke-width="2"/>')
    for hour in range(0, 25, 6):
        s.append(f'<text class="glucose_axis" x="{_f(frame.x(hour))}" y="{_f(frame.h - 4)}" text-anchor="middle">'
                 f'{hour % 24:02d}</text>')
    if scrub and points:
        s.append(f'<g class="glucose_tip" style="display:none"><line class="glucose_tip_line" y1="{_f(pt - 6)}" '
                 f'y2="{_f(pb)}" stroke="{_INK}" stroke-opacity=".35"/><circle class="glucose_tip_dot" r="4.5" '
                 f'fill="#fff" stroke="{_INK}" stroke-width="2"/><rect class="glucose_tip_bg" height="20" rx="10" '
                 f'y="{_f(pt - 22)}"/><text class="glucose_tip_text" y="{_f(pt - 8)}" text-anchor="middle"></text></g>'
                 f'<rect class="glucose_scrub" x="{frame.pad_l:g}" y="0" width="{_f(width)}" height="{_f(pb)}" '
                 'fill="transparent"/>')
    s.append("</svg>")
    data = {
        "w": frame.w, "padL": frame.pad_l, "padR": frame.pad_r, "padT": pt, "plotB": pb,
        "yMin": frame.y_min, "yMax": frame.y_max,
        "points": [[round(t, 4), v] for t, v in points],
        "warmups": warmups,
        "gap": CGM_GAP_MINUTES / 60,
        "doses": [
            [round(_hours(glucose_day, i.at), 4), "?" if i.units is None else f"{i.units:g}U",
             "basal" if i.insulin_type is InsulinType.BASAL else "rapid"]
            for i in drawn
        ],
    }
    return "".join(s), data


def _ago(minutes: float) -> str:
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes:.0f} min ago"
    hours = minutes / 60
    if hours < 24:
        return f"{hours:.0f} h ago"
    return f"{hours / 24:.0f} d ago"


def _now_block(glucose_day, now_local: datetime, *, big: bool):
    last = glucose_day.last
    if last is None:
        text = "No sensor data yet" if not glucose_day.has_any_reading else "No sensor data this day"
        return Div(P(text, cls="text-xs text-muted"), cls="glucose_now")
    colour = _LEVEL_TEXT.get(glucose_day.level, "text-ink")
    when = last.at.strftime("%H:%M")
    if last.at.date() == now_local.date():
        when += " · " + _ago((now_local - last.at).total_seconds() / 60)
    return Div(
        Div(
            Span(str(last.value), cls=f"glucose_value {colour} {'text-[44px]' if big else 'text-[34px]'}"),
            Span(glucose_day.arrow or "", cls="text-[22px] font-bold leading-none", aria_label="trend"),
            Span("mg/dL", cls="text-xs text-muted font-semibold mb-[3px]"),
            cls="flex items-end gap-1.5",
        ),
        P(when, cls="text-[11px] text-muted mt-[3px] tabular-nums"),
        cls="glucose_now",
    )


def _import_chip():
    """The small `Import` pill (down arrow): choosing a file uploads it (§9.24)."""
    return Form(
        Label(
            NotStr(_DOWNLOAD_ICON),
            Span("Import"),
            Input(type="file", name="file", accept=".csv,text/csv,.gz,.json,application/gzip,application/json", cls="sr-only"),
            title="Import the LibreView CSV or the watch file",
            cls="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold "
            "bg-surface border border-line text-ink cursor-pointer",
        ),
        hx_post="/glucose/import",
        hx_encoding="multipart/form-data",
        hx_trigger="change",
        hx_swap="none",
        hx_push_url="false",  # the home card around it would push /glucose/import
        cls="glucose_import",
        onclick="event.stopPropagation()",
        data_glucose_import="true",
    )


def _legend(glucose_day):
    def item(colour: str, text: str, border: bool = False):
        return Div(
            Span(cls=f"inline-block w-2.5 h-1.5 rounded-sm mr-1 {colour}{' border border-ink/40' if border else ''}"),
            text,
        )

    items = [item("bg-macro-carbs", "meals"), item("bg-ink", "rapid"), item("bg-white", "basal", border=True)]
    if glucose_day.workouts or glucose_day.stretches:
        items.append(item("bg-sport", "sport"))
    if glucose_day.sleep:
        items.append(item("bg-ice-deep", "sleep"))
    layout = "text-left grid grid-cols-2 gap-x-3" if len(items) > 3 else "text-right flex flex-col"
    return Div(*items, cls=f"text-[11px] text-muted gap-y-0.5 {layout}")


def _stat_tiles(glucose_day):
    stats = glucose_day.stats
    if stats is None:
        return P("Not enough sensor data this day for time in range.", cls="text-xs text-muted")

    def tile(value: str, label: str, colour: str = ""):
        return Div(B(value, cls=f"block text-base tabular-nums {colour}"), Span(label, cls="text-[10px] text-muted"),
                   cls="glucose_tile")

    pct = lambda share: f"{share * 100:.0f}%"  # noqa: E731
    return Div(
        Div(
            tile(pct(stats.in_range), "in range"),
            tile(f"{stats.average:.0f}", "average"),
            tile(pct(stats.below), "below 70", "text-glucose-low"),
            tile(pct(stats.cv), "variability"),
            cls="grid grid-cols-4 gap-1.5",
        ),
        Div(
            Span(style=f"width:{stats.below * 100:.1f}%", cls="bg-danger"),
            Span(style=f"width:{stats.in_range * 100:.1f}%", cls="bg-[#7cb48c]"),
            Span(style=f"width:{stats.above * 100:.1f}%", cls="bg-warning"),
            cls="flex h-[7px] rounded-full overflow-hidden mt-1.5",
            aria_label="Below, in and above range",
        ),
    )


def _zone_note(glucose_day):
    """A day of travel with an estimated hour, and the pop-up to correct it
    (measurement §14.6)."""
    change = glucose_day.zone_change
    if change is None:
        return ()
    modal_id, error_id, name = f"timezone_fix_{change.id}", f"timezone_error_{change.id}", f"timezone_{change.id}"
    zone = ZoneInfo(change.timezone)
    at, first, last = (d.astimezone(zone) for d in (change.changed_at, change.earliest_at, change.latest_at))
    city = change.timezone.split("/")[-1].replace("_", " ")
    field_cls = "web_input border border-line rounded-lg px-2 py-1 text-base w-full min-w-0"

    def field(label: str, kind: str, value: str):
        return Div(
            Label(label, fr=f"{name}_{kind}", cls="text-xs text-gray-600"),
            Input(id=f"{name}_{kind}", type=kind, name="day" if kind == "date" else "time", value=value, required=True, cls=field_cls),
            cls="flex flex-col gap-1 min-w-0",
        )

    return (
        Div(
            Span(f"Time zone changed around {at:%H:%M} ({city}). Times are approximate.", cls="flex-1"),
            Button("Fix", type="button", cls="font-semibold underline cursor-pointer px-2 py-1", onclick=open_modal_js(modal_id)),
            cls="flex items-center gap-2 text-[11px] text-muted",
        ),
        ModalLayer(
            Form(
                P("When did you change time zone?", id=f"{name}_title", cls="text-lg font-semibold"),
                P(
                    f"In {city} time. The watch says it was between {first:%-d %b %H:%M} and {last:%-d %b %H:%M}.",
                    cls="text-sm text-gray-700",
                ),
                Div(field("Date", "date", f"{at:%Y-%m-%d}"), field("Time", "time", f"{at:%H:%M}"), cls="grid grid-cols-2 gap-3"),
                Div(id=error_id, aria_live="polite"),
                Div(
                    modal_secondary_button("Cancel", onclick=close_modal_js(modal_id)),
                    modal_confirm_button("Save", submit=True),
                    cls="flex items-center gap-2 justify-end",
                ),
                hx_post=f"/glucose/timezone/{change.id}",
                hx_target=f"#{error_id}",
                hx_swap="innerHTML",
                hx_disabled_elt="find button[type='submit']",
                aria_labelledby=f"{name}_title",
                data_skip_page_loading="true",
                cls="flex flex-col gap-3",
            ),
            modal_id=modal_id,
        ),
    )


def history_tabs(active: str):
    """The Glucose / Macros / Fitness switch of the History card (§9.14). Page only."""
    return Div(
        *[
            Button(label, type="button", aria_pressed="true" if key == active else "false",
                   cls="glucose_tab" + (" glucose_tab_on" if key == active else ""), **{HISTORY_TABS_ATTR: key})
            for key, label in (("glucose", "Glucose"), ("macros", "Macros"), ("fitness", "Fitness"))
        ],
        role="group",
        aria_label="Chart",
        cls="glucose_tabs w-full",
    )


def glucose_card(glucose_day, now_local: datetime, *, place: str):
    """The card of `place` (`home` or `history`), repainted whole after an import."""
    is_today = glucose_day.day == now_local.date()
    now_hours = (now_local - glucose_day.start).total_seconds() / 3600 if is_today else None
    tall = place == "history"
    svg, data = glucose_svg(glucose_day, tall=tall, scrub=tall, uid=f"g{place}", now_hours=now_hours)
    refresh = f"/glucose/card?day={glucose_day.day.isoformat()}&place={place}"
    # In the History a finger on the chart reads it, so it does not turn the page (frontend §13).
    swipe = {"data-no-swipe": "true"} if tall else {}
    chart = Div(NotStr(svg), cls="glucose_chart_box", data_glucose_chart=json.dumps(data), **swipe)
    if place == "home":
        return Div(
            Div(P("Glucose", cls="web_section_label"), _import_chip(), cls="flex items-center justify-between"),
            chart,
            Div(_now_block(glucose_day, now_local, big=True), _legend(glucose_day), cls="flex items-end justify-between"),
            id=GLUCOSE_CARD_ID,
            role="link",
            aria_label="Open today's history",
            cls="web_container w-full p-4 flex flex-col gap-2 cursor-pointer glucose_card",
            hx_get="/history",
            hx_target="#main_content",
            hx_push_url="true",
            data_glucose_refresh=refresh,
        )
    return Div(
        history_tabs("glucose"),
        Div(_now_block(glucose_day, now_local, big=False), _import_chip(), cls="flex items-start justify-between"),
        chart,
        *_zone_note(glucose_day),
        _stat_tiles(glucose_day),
        id=GLUCOSE_CARD_ID,
        cls="web_container w-full p-4 flex flex-col gap-2.5 glucose_card",
        data_glucose_refresh=refresh,
        **{"data-history-panel": "glucose"},
    )


# --- The day list (frontend §9.14) -------------------------------------------


@dataclass(frozen=True)
class _Item:
    at: datetime
    kind: str  # meal, injection, workout, glucometer, sensor
    node: object
    doses: int = 0  # of a meal, drawn inside its row


def _gap_text(minutes: int) -> str:
    hours, rest = divmod(abs(minutes), 60)
    return f"{hours} h {rest:02d}" if hours else f"{rest} min"


def dose_moment(meal) -> str:
    """When a dose was for its meal, in words: `with it`, `25 min after`,
    `2 h 18 after · correction`. It describes, it never says what was right."""
    if abs(meal.minutes) < 5:
        return "with the meal"
    text = f"{_gap_text(meal.minutes)} {'before' if meal.minutes < 0 else 'after'}"
    return f"{text} · correction" if meal.is_correction else text


def DoseLine(injection, extra: str = "", cls: str = ""):
    """One dose of a meal, under it (frontend §9.14)."""
    return Div(
        Span(NotStr(_SYRINGE_ICON), cls="w-[15px] shrink-0 grid place-items-center text-ink"),
        Span(injection.at.strftime("%H:%M"), cls="tabular-nums text-gray-900"),
        Span(" · ".join(part for part in (dose_moment(injection.meal), extra) if part), cls="flex-1 min-w-0 truncate text-muted"),
        Span("?", cls="text-warning", title="The pen records leave it unclear") if injection.doubtful else None,
        Span("? U" if injection.units is None else f"{injection.units:g} U", cls="tabular-nums font-semibold text-gray-900"),
        cls=f"w-full flex items-center gap-1.5 text-xs {cls}",
    )


def _injection_row(injection):
    basal = injection.insulin_type is InsulinType.BASAL
    if injection.from_pen and injection.app_id:
        source = "pen"
    elif injection.from_pen:
        source = "pen only"
    else:
        source = "app"
    if injection.meal is not None:  # of a meal of the evening before
        source = f"for the meal {_gap_text(injection.meal.minutes)} earlier"
    elif injection.is_logged_correction:
        source = "correction"
    units = "?" if injection.units is None else f"{injection.units:g} U"
    extra = []
    if injection.doubtful:
        extra.append(Span("?", cls=f"{_PILL_CLS} text-warning", title="The pen records leave it unclear"))
    if injection.awaiting:
        extra.append(
            Span(
                "Real dose?",
                Button("Yes", type="button", cls="font-semibold underline ml-1", hx_post=f"/glucose/pen/{injection.pen_id}/answer",
                       hx_vals='{"real": "yes"}', hx_swap="none"),
                Button("No", type="button", cls="font-semibold underline ml-1", hx_post=f"/glucose/pen/{injection.pen_id}/answer",
                       hx_vals='{"real": "no"}', hx_swap="none"),
                cls=f"{_PILL_CLS} text-warning",
            )
        )
    return Div(
        Span(injection.at.strftime("%H:%M"), cls="w-10 shrink-0 text-xs text-muted tabular-nums"),
        Span(NotStr(_SYRINGE_ICON), cls="w-[18px] shrink-0 grid place-items-center text-ink"),
        Span(Span("Basal" if basal else "Rapid"), Small(source, cls="text-muted text-[11.5px] truncate"),
             cls="flex-1 min-w-0 flex items-center gap-1.5 text-sm text-gray-900"),
        *extra,
        Span(units, cls=_PILL_CLS),
        cls="food_entry w-full! px-3 py-2.5 flex items-center gap-2",
    )


def _mark_row(mark):
    if mark.kind == StudyLogKind.GLUCOMETER.value:
        level = glucose_level(mark.value)
        colour = _LEVEL_PILL.get(level, "")
        icon, title, pill = _DROP_ICON, "Glucometer", Span(f"{mark.value} mg/dL", cls=f"{_PILL_CLS} {colour}")
    else:
        icon, title, pill = _SENSOR_ICON, "New sensor", None
    return Div(
        Span(mark.at.strftime("%H:%M"), cls="w-10 shrink-0 text-xs text-muted tabular-nums"),
        Span(NotStr(icon), cls="w-[18px] shrink-0 grid place-items-center"),
        Span(title, cls="flex-1 min-w-0 text-sm text-gray-900"),
        pill,
        cls="food_entry w-full! px-3 py-2.5 flex items-center gap-2",
    )


def _summary(items: list[_Item]) -> str:
    def count(n: int, one: str, many: str) -> str | None:
        return f"{n} {one if n == 1 else many}" if n else None

    kinds = [i.kind for i in items]
    parts = [
        count(kinds.count("meal"), "meal", "meals"),
        count(kinds.count("injection") + sum(i.doses for i in items), "dose", "doses"),
        count(kinds.count("workout"), "workout", "workouts"),
        count(kinds.count("glucometer"), "reading", "readings"),
        "sensor" if "sensor" in kinds else None,
    ]
    return " · ".join(p for p in parts if p)


# The list goes with the first two tabs; Fitness has its own cards (§9.14).
_LIST_PANELS = {"data-history-panel": "glucose macros"}


def day_list(meals, glucose_day, now_local: datetime, meal_row, meal_time):
    """Everything of the day in time order, folded by time band; only the band
    of the current hour starts open (§9.14). `meal_row` draws a meal with its
    doses and `meal_time` gives its local time (components/history/history_page.py)."""
    doses = {meal.event.id: [] for meal in meals}
    loose = []
    for injection in glucose_day.injections:
        own = doses.get(injection.meal.meal_id) if injection.meal else None
        (loose if own is None else own).append(injection)
    items = [
        _Item(meal_time(meal), "meal", meal_row(meal, doses[meal.event.id]), len(doses[meal.event.id])) for meal in meals
    ]
    items += [_Item(i.at, "injection", _injection_row(i)) for i in loose]
    items += [_Item(w.start, "workout", workout_row(w)) for w in glucose_day.workouts]
    items += [_Item(m.at, m.kind if m.kind == "sensor" else "glucometer", _mark_row(m)) for m in glucose_day.marks]
    if not items:
        return Div(P("Nothing logged this day", cls="text-sm text-muted text-center py-6"), cls="w-full", **_LIST_PANELS)
    items.sort(key=lambda item: item.at.replace(tzinfo=None))
    runs: list[tuple[str, list[_Item]]] = []
    for item in items:
        band = time_band(item.at)
        if runs and runs[-1][0] == band:
            runs[-1][1].append(item)
        else:
            runs.append((band, [item]))
    current = time_band(now_local)
    # Night comes twice (before 06:00 and after 21:00): open the run of now.
    open_index = None
    for index, (band, run) in enumerate(runs):
        if band != current:
            continue
        if band == BAND_NIGHT and (now_local.hour < 6) != (run[0].at.hour < 6):
            continue
        open_index = index
    blocks = []
    for index, (band, run) in enumerate(runs):
        blocks.append(
            Details(
                Summary(
                    Span(_BAND_LABELS[band], cls="web_section_label"),
                    Span(_summary(run), cls="flex-1 text-xs text-muted truncate"),
                    Span("⌄", cls="glucose_fold_chev text-muted", aria_hidden="true"),
                    cls="glucose_fold_summary flex items-center gap-2 px-1 py-1.5 cursor-pointer",
                ),
                Div(*[item.node for item in run], cls="flex flex-col gap-2 pt-1"),
                open=index == open_index,
                cls="glucose_fold w-full",
            )
        )
    return Div(*blocks, cls="w-full flex flex-col gap-1", **_LIST_PANELS)
