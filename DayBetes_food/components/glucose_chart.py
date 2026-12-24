"""The glucose chart of a day (frontend_conventions.md §9.24): the Home card,
the `Glucose` tab of the History and the day list with everything logged.

The SVG is drawn here; static/js/glucose_chart.js draws the line in, gives the
scrub tooltip, uploads the export and repaints the card. Reference mockup:
plan/bocetos/grafica_glucosa_v3.html (the clean chart of 2026-12-12)."""

import dataclasses
import json
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from fasthtml.common import *

from DayBetes_food.components.fitness import duration, icon_svg, kind_icon, workout_row, workout_title
from DayBetes_food.components.modal import ModalLayer, close_modal_js, modal_confirm_button, modal_secondary_button, open_modal_js
from DayBetes_food.components.record_edit import injection_edit_url, log_edit_url, record_open_attrs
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


# What was taken for sport or for a low (§9.24): not a meal of the day.
# Small takes (user decision of 2026-12-18): a dot on the strip, so the lane is
# left to the main meals and the insulin. Colour of the dot and word of its focus.
_STRIP_TAKES = {
    MealType.EXERCISE: ("#fff", "var(--color-sport-deep)", "Gel"),
    MealType.RESCUE: ("var(--color-warning)", "var(--color-warning)", "Rescue"),
    MealType.SNACK: ("var(--color-macro-carbs)", "var(--color-macro-carbs)", "Snack"),
    MealType.DRINK: ("#fff", _INK, "Drink"),
}
_GROUP_HOURS = 2  # eaten within 2 h of a meal goes in its pill (plan/causas.md §8)
_GAP_LABEL_HOURS = 2.5  # a gap this long says "no data"
_STRIP_Y, _STRIP_H = 15, 5
_PILL_H = 15
_DROP_MERGE_PX = 8
_ROOM = 3  # px between two pills
_DOT_R = 3.5


@dataclass(frozen=True)
class _Focus:
    """What a tap on one thing of the chart shows (§9.24, focus on tap): its
    stretch in hours, the hours of its doses and the lines of the panel."""

    key: str
    a: float
    b: float
    title: str
    lines: tuple[str, ...] = ()
    doses: tuple[float, ...] = ()


@dataclass(frozen=True)
class _Day:
    """What the focus texts read: the line and the historic readings, in hours."""

    glucose_day: object
    points: list[tuple[float, int]]
    historic: list[tuple[float, int]]

    def h(self, at: datetime) -> float:
        return _hours(self.glucose_day, at)

    def at(self, hours: float) -> int | None:
        value = _value_at(self.points, hours)
        return None if value is None else round(value)

    def inside(self, a: float, b: float) -> list[tuple[float, int]]:
        return [p for p in self.historic if a <= p[0] <= b]


def _hhmm(hours: float) -> str:
    minutes = round(hours * 60)
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


def _gap_words(minutes: float) -> str:
    total = round(abs(minutes))
    if total < 60:
        return f"{total} min"
    return f"{total // 60} h" + (f" {total % 60} min" if total % 60 else "")


def _units(doses) -> str:
    if any(d.units is None for d in doses):
        return "?"
    return f"{sum(d.units for d in doses):g}U"


def _change(day: _Day, a: float, b: float, tail: str = "") -> str | None:
    """`Glucose 150 → 112` between two hours, with what is known."""
    v0, v1 = day.at(a), day.at(b)
    if v0 is None and v1 is None:
        return None
    if v1 is None:
        return f"Glucose {v0} at the start"
    if v0 is None:
        return f"Glucose {v1}{tail}"
    return f"Glucose {v0} → {v1}{tail}"


def _lowest(day: _Day, a: float, b: float) -> str | None:
    """The lowest of a stretch, its two ends included, so it never reads under
    the start; not said when it is the start or the end."""
    ends = [(t, day.at(t)) for t in (a, b)]
    points = day.inside(a, b) + [(t, v) for t, v in ends if v is not None]
    if not points:
        return None
    t, v = min(points, key=lambda p: p[1])
    if any(v == end for _, end in ends):
        return None
    return f"Lowest {v} at {_hhmm(t)}"


def _meal_focus(day: _Day, group, doses) -> _Focus:
    a = day.h(group[0].start)
    end = max(day.h(m.end) for m in group)
    b = min(end, 24)
    title = group[0].title + (f" + {len(group) - 1} more" if len(group) > 1 else "") + f" · {_hhmm(a)}"
    lines = []
    if len(group) > 1:
        lines.append(" · ".join(f"{m.start:%H:%M} {m.title}" + (f" {m.carbs:.0f}g" if m.carbs is not None else "")
                                for m in group))
    elif group[0].carbs is not None:
        lines.append(f"{group[0].carbs:.0f}g carbs")
    titles = {m.id: m.title for m in group}
    for dose in sorted(doses, key=lambda d: d.at):
        role = "correction" if dose.meal.is_correction else "late" if dose.meal.is_late else "bolus"
        minutes = dose.meal.minutes
        where = "at the meal" if minutes == 0 else f"{_gap_words(minutes)} {'before' if minutes < 0 else 'after'}"
        if len(group) > 1:
            where += f" {titles[dose.meal.meal_id]}"
        lines.append(f"{dose.at:%H:%M} · {_units([dose])} {role} · {where}")
    pieces = []
    start = day.at(a)
    if start is not None:
        pieces.append(f"Start {start}")
    inside = day.inside(a, b)
    if inside:
        t, v = max(inside, key=lambda p: p[1])
        pieces.append(f"peak {v} at {_hhmm(t)}, {_gap_words((t - a) * 60)} after")
    last = day.at(b)
    if last is not None:
        pieces.append(f"{last} at {_hhmm(b)}")
    lines.append(" · ".join(pieces) if pieces else "No sensor data in this stretch")
    return _Focus("", a, b, title, tuple(lines), tuple(day.h(d.at) for d in doses))


def _taken_focus(day: _Day, meal, label: str) -> _Focus:
    """A rescue or a gel: its carbs and the glucose then and 30 min later."""
    a = day.h(meal.start)
    lines = [f"{meal.title}" + (f" · {meal.carbs:.0f}g" if meal.carbs is not None else "")]
    change = _change(day, a, a + 0.5, " after 30 min")
    if change:
        lines.append(change)
    return _Focus("", a, min(a + 1, 24), f"{label} · {_hhmm(a)}", tuple(lines))


def _dose_focus(day: _Day, injection) -> _Focus:
    a = day.h(injection.at)
    units = _units([injection])
    if injection.insulin_type is InsulinType.BASAL:
        return _Focus("", a, a, f"Basal {units} · {_hhmm(a)}", (), (a,))
    if injection.in_cart:
        lines = ["For a meal in the cart"]
    else:
        lines = ["Logged as a correction" if injection.is_logged_correction else "No meal near"]
    v0, v2 = day.at(a), day.at(a + 2)
    if v0 is not None or v2 is not None:
        lines.append(" · ".join(x for x in (f"Glucose {v0} at the dose" if v0 is not None else None,
                                            f"{v2} 2 h later" if v2 is not None else None) if x))
    return _Focus("", a, min(a + 3, 24), f"Rapid {units} · {_hhmm(a)}", tuple(lines), (a,))


def _span_focus(day: _Day, title: str, start: datetime, end: datetime, extra: list[str]) -> _Focus:
    a, b = day.h(start), day.h(end)
    lines = [duration((end - start).total_seconds() / 60)] if not extra else []
    lines += extra
    for line in (_change(day, a, b), _lowest(day, a, b)):
        if line:
            lines.append(line)
    return _Focus("", a, b, f"{title} · {start:%H:%M}–{end:%H:%M}", tuple(lines))


def _sleep_focus(day: _Day, sleep) -> _Focus:
    a, b = day.h(sleep.start), day.h(sleep.end)
    lines = [duration((sleep.end - sleep.start).total_seconds() / 60)]
    inside = day.inside(a, b)
    if inside:
        in_range = round(100 * sum(GLUCOSE_LOW <= v <= GLUCOSE_HIGH for _, v in inside) / len(inside))
        low, high = min(inside, key=lambda p: p[1]), max(inside, key=lambda p: p[1])
        lines.append(f"In range {in_range}% · lowest {low[1]} at {_hhmm(low[0])} · highest {high[1]} at {_hhmm(high[0])}")
    else:
        lines.append("No sensor data in this stretch")
    return _Focus("", a, b, f"Sleep · {sleep.start:%H:%M}–{sleep.end:%H:%M}", tuple(lines))


def _workout_lines(workout) -> list[str]:
    first = duration(workout.minutes)
    if workout.distance_m:
        first += f" · {workout.distance_m / 1000:.1f} km" if workout.distance_m >= 1000 else f" · {workout.distance_m} m"
    lines = [first]
    if workout.gels:
        lines.append(f"{workout.gels} gel" + ("s" if workout.gels > 1 else ""))
    return lines


def _target(key: str | None, inner: str) -> str:
    """A thing that can be focused: its group carries the key and fades with
    the rest when something else is focused."""
    if key is None:
        return inner
    return f'<g class="glucose_target" data-focus="{key}">{inner}</g>'


def _strip(frame: _Frame, day: _Day, focuses: list[_Focus] | None, top: float) -> list[str]:
    """The thin strip above the curve: sleep and sport as stretches with a small
    icon above, a gel, a rescue, a snack or a drink as a dot and a new sensor as
    a disc (§9.24). With
    `focuses`, each one is tappable on a strip of about 24 px."""
    glucose_day = day.glucose_day
    width = frame.w - frame.pad_l - frame.pad_r
    mid = _STRIP_Y + _STRIP_H / 2
    parts = [f'<rect x="{frame.pad_l:g}" y="{_STRIP_Y}" width="{_f(width)}" height="{_STRIP_H}" rx="{_STRIP_H / 2:g}" '
             f'fill="{_INK}" fill-opacity=".05"/>']
    spans = [(x.start, x.end, "var(--color-ice-deep)", ".85", "moon", "var(--color-sleep-deep)",
              lambda x=x: _sleep_focus(day, x)) for x in glucose_day.sleep]
    spans += [(x.start, x.end, "var(--color-sport)", ".35", None, None,
               lambda x=x: _span_focus(day, "Active", x.start, x.end, [])) for x in glucose_day.stretches]
    spans += [(x.start, x.end, "var(--color-sport)", ".9", kind_icon(x.kind), "var(--color-sport-deep)",
               lambda x=x: _span_focus(day, workout_title(x), x.start, x.end, _workout_lines(x)))
              for x in glucose_day.workouts]
    taken: list[tuple[float, float]] = []
    for start, end, colour, opacity, icon, icon_colour, make in spans:
        a, b = frame.x(day.h(start)), frame.x(day.h(end))
        if b <= a:
            continue
        key = None
        if focuses is not None:
            key = f"s{len(focuses)}"
            focuses.append(dataclasses.replace(make(), key=key))
        inner = (f'<rect class="glucose_marker" x="{_f(a)}" y="{_STRIP_Y}" width="{_f(max(b - a, _STRIP_H))}" '
                 f'height="{_STRIP_H}" rx="{_STRIP_H / 2:g}" fill="{colour}" fill-opacity="{opacity}"/>')
        left = min(max((a + b) / 2 - 5.5, frame.pad_l), frame.w - frame.pad_r - 11)
        if icon is not None and not any(left < e and left + 11 > s for s, e in taken):
            taken.append((left, left + 11))
            inner += f'<g class="glucose_marker">{icon_svg(icon, size=11, colour=icon_colour, at=(left, 1))}</g>'
        if key is not None:
            hit = max(b - a, 14)
            inner += (f'<rect x="{_f((a + b) / 2 - hit / 2)}" y="0" width="{_f(hit)}" height="{_f(top)}" '
                      'fill="transparent"/>')
        parts.append(_target(key, inner))
    for meal in glucose_day.meals:
        if meal.meal_type in _STRIP_TAKES:
            fill, stroke, word = _STRIP_TAKES[meal.meal_type]
            x = frame.x(day.h(meal.start))
            # A gel during a workout is told by the workout: it is the one tapped.
            during = meal.meal_type is MealType.EXERCISE and any(
                w.start <= meal.start <= w.end for w in glucose_day.workouts
            )
            key = None
            if focuses is not None and not during:
                key = f"s{len(focuses)}"
                focuses.append(dataclasses.replace(_taken_focus(day, meal, word), key=key))
            inner = (f'<circle class="glucose_marker" cx="{_f(x)}" cy="{mid:g}" r="2.6" fill="{fill}" '
                     f'stroke="{stroke}" stroke-width="1.3"/>')
            if key is not None:
                inner += f'<circle cx="{_f(x)}" cy="{mid:g}" r="9" fill="transparent"/>'
            parts.append(_target(key, inner))
    for mark in glucose_day.marks:
        if mark.kind == StudyLogKind.SENSOR.value:
            parts.append(f'<g class="glucose_marker" transform="translate({_f(frame.x(day.h(mark.at)))},{mid:g})">'
                         f'<circle r="4.6" fill="#fff" stroke="{_INK}" stroke-opacity=".5" stroke-width="1.2"/>'
                         f'<circle r="1.6" fill="{_INK}" fill-opacity=".5"/></g>')
    return parts


@dataclass(frozen=True)
class _Pill:
    """One item of the lane: parts of (text, fill, ink), left to right."""

    hours: float
    parts: tuple[tuple[str, str, str], ...]
    insulin: bool  # carries rapid insulin (the ink dot of the short form)
    focus: _Focus
    hollow: bool = False  # basal: white with an ink border


def _lane_items(day: _Day) -> list[_Pill]:
    """Meals with the rapid doses joined to them (study §4.7), what was eaten in
    the 2 h after a meal in its same pill, rapid doses with no meal (or of a
    take drawn on the strip) and basal doses."""
    glucose_day = day.glucose_day
    drawn = [i for i in glucose_day.injections if not i.awaiting]
    rapid = [i for i in drawn if i.insulin_type is InsulinType.RAPID]
    by_meal: dict[int, list] = {}
    loose = []
    for injection in rapid:
        if injection.meal is not None:
            by_meal.setdefault(injection.meal.meal_id, []).append(injection)
        else:
            loose.append(injection)
    day_meals = sorted((m for m in glucose_day.meals if m.meal_type not in _STRIP_TAKES), key=lambda m: m.start)
    groups: list[list] = []
    for meal in day_meals:
        if groups and (meal.start - groups[-1][0].start).total_seconds() <= _GROUP_HOURS * 3600:
            groups[-1].append(meal)
        else:
            groups.append([meal])
    # A dose of a take drawn on the strip goes on the lane by itself.
    known = {m.id for m in day_meals}
    loose += [i for meal_id, doses in by_meal.items() if meal_id not in known for i in doses]
    items = []
    for group in groups:
        carbs = [m.carbs for m in group if m.carbs is not None]
        doses = [i for m in group for i in by_meal.get(m.id, [])]
        parts = [(f"{sum(carbs):.0f}g" if carbs else "meal", "var(--color-macro-carbs)", _INK)]
        if doses:
            parts.append((_units(doses), _INK, "#fff"))
        items.append(_Pill(day.h(group[0].start), tuple(parts), bool(doses), _meal_focus(day, group, doses)))
    for injection in loose:
        items.append(_Pill(day.h(injection.at), ((_units([injection]), _INK, "#fff"),), True, _dose_focus(day, injection)))
    for injection in drawn:
        if injection.insulin_type is InsulinType.BASAL:
            items.append(_Pill(day.h(injection.at), ((_units([injection]), "#fff", _INK),), False,
                               _dose_focus(day, injection), hollow=True))
    return sorted(items, key=lambda item: item.hours)


def _text_w(text: str) -> float:
    return len(text) * 5.5 + 9


def _pill_svg(px: float, lane: float, parts, uid: str, n: int, *, dot: bool = False, hollow: bool = False) -> str:
    """A pill of one or two parts, cut round by its own clip; `dot`: the ink dot
    that says a short pill carries insulin; `hollow`: an ink border (basal)."""
    width = sum(_text_w(p[0]) for p in parts)
    top = lane - _PILL_H / 2
    clip = f"{uid}p{n}"
    s = [f'<g class="glucose_marker glucose_dose"><clipPath id="{clip}"><rect x="{_f(px)}" y="{_f(top)}" '
         f'width="{_f(width)}" height="{_PILL_H}" rx="{_PILL_H / 2:g}"/></clipPath><g clip-path="url(#{clip})">']
    x = px
    for text, fill, ink in parts:
        w = _text_w(text)
        s.append(f'<rect x="{_f(x)}" y="{_f(top)}" width="{_f(w + 0.5)}" height="{_PILL_H}" fill="{fill}"/>'
                 f'<text x="{_f(x + w / 2)}" y="{_f(lane + 3.3)}" text-anchor="middle" font-size="9.5" font-weight="700" '
                 f'fill="{ink}">{text}</text>')
        x += w
    s.append("</g>")
    if hollow:
        s.append(f'<rect x="{_f(px + 0.6)}" y="{_f(top + 0.6)}" width="{_f(width - 1.2)}" height="{_PILL_H - 1.2:g}" '
                 f'rx="{(_PILL_H - 1.2) / 2:g}" fill="none" stroke="{_INK}" stroke-width="1.2"/>')
    if dot:
        s.append(f'<circle cx="{_f(x + 4)}" cy="{_f(lane)}" r="2.4" fill="{_INK}"/>')
    s.append("</g>")
    return "".join(s)


def _lane(frame: _Frame, items: list[_Pill], lane: float, uid: str, *, focus: bool) -> list[str]:
    """The one row under the curve. A pill that would step on another keeps
    only its carbs (and an ink dot for insulin), then becomes a dot, moved
    just enough to keep the gap; none leaves the card (§9.24). The basal goes
    last, in the room the others leave: it explains no moment of the curve."""
    left_edge, right_edge = frame.pad_l, frame.w - frame.pad_r
    taken: list[tuple[float, float]] = []

    def free(x0: float, x1: float) -> bool:
        return all(x1 + _ROOM <= a or x0 >= b + _ROOM for a, b in taken)

    def dot_at(cx: float) -> float:
        # The nearest free place, looking right then left, never off the card.
        for step in range(0, 120, 2):
            for x in (cx + step, cx - step):
                x = min(max(x, left_edge + _DOT_R), right_edge - _DOT_R)
                if free(x - _DOT_R, x + _DOT_R):
                    return x
        return min(max(cx, left_edge + _DOT_R), right_edge - _DOT_R)

    order = [n for n, item in enumerate(items) if not item.hollow] + [n for n, item in enumerate(items) if item.hollow]
    drawn: dict[int, str] = {}
    for n in order:
        item = items[n]
        key = item.focus.key if focus else None
        cx = frame.x(item.hours)
        short = (item.parts[0],)
        for form, dot in ((item.parts, False), (short, item.insulin and len(item.parts) > 1)):
            width = sum(_text_w(p[0]) for p in form) + (7 if dot else 0)
            px = min(max(cx - width / 2, left_edge), right_edge - width)
            if free(px, px + width):
                taken.append((px, px + width))
                drawn[n] = _target(key, _pill_svg(px, lane, form, uid, n, dot=dot, hollow=item.hollow))
                break
        else:
            x = dot_at(cx)
            taken.append((x - _DOT_R, x + _DOT_R))
            look = f'fill="#fff" stroke="{_INK}" stroke-width="1.2"' if item.hollow else f'fill="{item.parts[0][1]}"'
            inner = f'<circle class="glucose_marker glucose_dose" cx="{_f(x)}" cy="{_f(lane)}" r="{_DOT_R}" {look}/>'
            if key is not None:
                inner += f'<circle cx="{_f(x)}" cy="{_f(lane)}" r="8" fill="transparent"/>'
            drawn[n] = _target(key, inner)
    return [drawn[n] for n in sorted(drawn)]


def _drops(frame: _Frame, day: _Day, focuses: list[_Focus] | None) -> tuple[list[str], list]:
    """Glucometer readings: a small white drop with the colour of its value, no
    number; two closer than 8 px are drawn as one, and focus together (§9.24).
    Returns the SVG and, for the tap, `[key, x, y]` of each drop."""
    groups: list[tuple[float, float, list]] = []
    for mark in day.glucose_day.marks:
        if mark.kind != StudyLogKind.GLUCOMETER.value or mark.value is None:
            continue
        x, y = frame.x(day.h(mark.at)), frame.y(mark.value)
        near = next((g for g in groups if abs(x - g[0]) < _DROP_MERGE_PX and abs(y - g[1]) < _DROP_MERGE_PX), None)
        if near is not None:
            near[2].append(mark)
        else:
            groups.append((x, y, [mark]))
    parts, taps = [], []
    for x, y, marks in groups:
        colour = _LEVEL_FILL.get(glucose_level(marks[0].value), _INK)
        key = None
        if focuses is not None:
            key = f"d{len(focuses)}"
            hours = [day.h(m.at) for m in marks]
            lines = []
            for mark, h in zip(marks, hours):
                sensor = day.at(h)
                lines.append(f"{mark.at:%H:%M} · {mark.value} mg/dL · sensor {'—' if sensor is None else sensor}")
            focuses.append(_Focus(key, max(min(hours) - 0.25, 0), min(max(hours) + 0.25, 24),
                                  f"Glucometer · {marks[0].at:%H:%M}", tuple(lines)))
            taps.append([key, round(x, 1), round(y, 1)])
        parts.append(_target(key, f'<g class="glucose_marker" transform="translate({_f(x)},{_f(y - 1)}) scale(.72)">'
                                  f'<path d="{_DROP}" fill="#fff" stroke="{colour}" stroke-width="2"/></g>'))
    return parts, taps


def _focus_layers(frame: _Frame, day: _Day, focuses: list[_Focus], lane: float) -> list[str]:
    """What each focus adds over the curve, hidden until tapped: the scans of
    its stretch, a thin line from each dose to the curve and a dot without
    number at its peak. The band and the marked curve are one each, moved by
    the script to the stretch (static/js/glucose_chart.js)."""
    scans = [(day.h(r.at), r.value) for r in day.glucose_day.readings if r.kind is CgmReadingKind.SCAN]
    parts = []
    for focus in focuses:
        s = [f'<g class="glucose_focus" data-focus-layer="{focus.key}" style="display:none">']
        for t, v in scans:
            if focus.a <= t <= focus.b:
                s.append(f'<circle cx="{_f(frame.x(t))}" cy="{_f(frame.y(v))}" r="1.8" fill="{_INK}" fill-opacity=".55"/>')
        for t in focus.doses:
            value = day.at(t)
            top = frame.y(value) if value is not None else frame.pad_t
            x = frame.x(t)
            s.append(f'<line x1="{_f(x)}" x2="{_f(x)}" y1="{_f(lane - _PILL_H / 2 - 1)}" y2="{_f(top)}" '
                     f'stroke="{_INK}" stroke-opacity=".45" stroke-width="1"/>')
            if value is not None:
                s.append(f'<circle cx="{_f(x)}" cy="{_f(top)}" r="2.2" fill="{_INK}"/>')
        inside = day.inside(focus.a, focus.b) if focus.b > focus.a else []
        if inside:
            t, v = max(inside, key=lambda p: p[1])
            colour = _LEVEL_FILL.get(glucose_level(v), _INK)
            s.append(f'<circle cx="{_f(frame.x(t))}" cy="{_f(frame.y(v))}" r="3" fill="{colour}" stroke="#fff" '
                     'stroke-width="1.5"/>')
        s.append("</g>")
        parts.append("".join(s))
    return parts


def glucose_svg(glucose_day, *, tall: bool, scrub: bool, uid: str, now_hours: float | None = None) -> tuple[str, dict]:
    """The SVG and the data the script needs (static/js/glucose_chart.js): the
    scrub and, with `scrub` (the History), the focus on tap with the lines of
    its panel in `panels`. `now_hours` is kept for the callers: the last point
    marks the now (§9.24)."""
    points = _line_points(glucose_day)
    historic = [(_hours(glucose_day, r.at), r.value) for r in glucose_day.readings if r.kind is CgmReadingKind.HISTORIC]
    day = _Day(glucose_day, points, historic)
    peak = max((v for _, v in points), default=0)
    frame = _Frame(w=345, h=236 if tall else 182, pad_t=26, lanes=28, y_max=min(max(220, peak + 20), 400))
    pb, pt = frame.plot_b, frame.pad_t
    lane = pb + 17
    scrub_top = pt - 4  # above it, the strip is tapped and not read
    width = frame.w - frame.pad_l - frame.pad_r
    focuses: list[_Focus] | None = [] if scrub else None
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
        f'<pattern id="{uid}h" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<line x1="0" y1="0" x2="0" y2="5" stroke="{_INK}" stroke-opacity=".07" stroke-width="2"/></pattern>',
        f'<clipPath id="{uid}c"><rect x="{frame.pad_l:g}" y="0" width="{_f(width)}" height="{frame.h:g}"/></clipPath>',
    ]
    if scrub:
        s.append(f'<clipPath id="{uid}f"><rect class="glucose_focus_clip" x="0" y="0" width="0" height="{frame.h:g}"/></clipPath>')
    s += [
        "</defs>",
        # The range band and its two limits.
        f'<rect x="{frame.pad_l:g}" y="{_f(frame.y(GLUCOSE_HIGH))}" width="{_f(width)}" '
        f'height="{_f(frame.y(GLUCOSE_LOW) - frame.y(GLUCOSE_HIGH))}" rx="6" fill="rgb(190 224 198 / .38)"/>',
    ]
    for g in (GLUCOSE_LOW, GLUCOSE_HIGH):
        s.append(
            f'<line x1="{frame.pad_l:g}" x2="{_f(frame.w - frame.pad_r)}" y1="{_f(frame.y(g))}" y2="{_f(frame.y(g))}" '
            f'stroke="{_INK}" stroke-opacity=".12" stroke-dasharray="3 4"/>'
            f'<text class="glucose_axis" x="{_f(frame.w - frame.pad_r + 5)}" y="{_f(frame.y(g) + 3)}">{g}</text>'
        )
    s += _strip(frame, day, focuses, scrub_top)
    s.append(f'<g clip-path="url(#{uid}c)">')
    if scrub:
        s.append(f'<rect class="glucose_focus_band" x="0" y="{_f(pt - 2)}" width="0" height="{_f(pb - pt + 2)}" '
                 f'fill="{_INK}" fill-opacity=".06" style="display:none"/>')

    warmups = []
    for mark in glucose_day.marks:
        if mark.kind != StudyLogKind.SENSOR.value:
            continue
        a, b = _hours(glucose_day, mark.at), _hours(glucose_day, mark.warmup_end)
        warmups.append([round(a, 4), round(b, 4)])
        s.append(f'<rect x="{_f(frame.x(a))}" y="{_f(pt - 2)}" width="{_f(max(frame.x(b) - frame.x(a), 0))}" '
                 f'height="{_f(pb - pt + 2)}" fill="url(#{uid}h)"/>')
    segments = _segments(points)
    for before, after in zip(segments, segments[1:]):
        a, b = before[-1][0], after[0][0]
        if b - a >= _GAP_LABEL_HOURS:
            s.append(f'<text class="glucose_axis" x="{_f(frame.x((a + b) / 2))}" y="{_f(frame.y(125) + 3)}" '
                     'text-anchor="middle">no data</text>')
    if points:
        d = _path(frame, segments)
        s.append(f'<path d="{d}" class="glucose_line" stroke="url(#{uid}r)"/>')
        if scrub:
            # The focused stretch of the curve, at full colour over the faded line.
            s.append(f'<path d="{d}" class="glucose_focus_line" stroke="url(#{uid}r)" fill="none" stroke-width="2.6" '
                     f'stroke-linecap="round" stroke-linejoin="round" clip-path="url(#{uid}f)" style="display:none"/>')
    s.append("</g>")
    drops, taps = _drops(frame, day, focuses)
    s += drops

    s.append(f'<line x1="{frame.pad_l:g}" x2="{_f(frame.w - frame.pad_r)}" y1="{_f(pb + 4)}" y2="{_f(pb + 4)}" '
             f'stroke="{_INK}" stroke-opacity=".08"/>')
    items = _lane_items(day)
    if focuses is not None:
        items = [dataclasses.replace(item, focus=dataclasses.replace(item.focus, key=f"p{n}"))
                 for n, item in enumerate(items)]
        focuses += [item.focus for item in items]
    s += _lane(frame, items, lane, uid, focus=scrub)
    if focuses:
        s += _focus_layers(frame, day, focuses, lane)
    if glucose_day.last is not None and points:
        t, v = points[-1]
        colour = _LEVEL_FILL.get(glucose_level(v), _INK)
        s.append(f'<circle class="glucose_marker" cx="{_f(frame.x(t))}" cy="{_f(frame.y(v))}" r="4" fill="{colour}" '
                 'stroke="#fff" stroke-width="2"/>')
    for hour in range(0, 25, 6):
        s.append(f'<text class="glucose_axis" x="{_f(frame.x(hour))}" y="{_f(frame.h - 4)}" text-anchor="middle">'
                 f'{hour % 24:02d}</text>')
    if scrub and points:
        s.append(f'<g class="glucose_tip" style="display:none;pointer-events:none"><line class="glucose_tip_line" '
                 f'y1="{_f(pt - 6)}" y2="{_f(pb)}" stroke="{_INK}" stroke-opacity=".35"/><circle class="glucose_tip_dot" '
                 f'r="4.5" fill="#fff" stroke="{_INK}" stroke-width="2"/><rect class="glucose_tip_bg" height="20" rx="10" '
                 f'y="{_f(pt - 22)}"/><text class="glucose_tip_text" y="{_f(pt - 8)}" text-anchor="middle"></text></g>'
                 f'<rect class="glucose_scrub" x="{frame.pad_l:g}" y="{_f(scrub_top)}" width="{_f(width)}" '
                 f'height="{_f(pb - scrub_top)}" fill="transparent"/>')
    s.append("</svg>")
    drawn = [i for i in glucose_day.injections if not i.awaiting]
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
        "meters": [
            [round(_hours(glucose_day, m.at), 4), m.value]
            for m in glucose_day.marks
            if m.kind == StudyLogKind.GLUCOMETER.value and m.value is not None
        ],
    }
    if focuses:
        data["focus"] = {f.key: [round(f.a, 4), round(f.b, 4)] for f in focuses}
        data["drops"] = taps
        data["panels"] = [[f.key, f.title, list(f.lines)] for f in focuses]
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


def _no_reading(glucose_day):
    text = "No sensor data yet" if not glucose_day.has_any_reading else "No sensor data this day"
    return Div(P(text, cls="text-xs text-muted"), cls="glucose_now")


def _last_reading(glucose_day, *, big: bool):
    colour = _LEVEL_TEXT.get(glucose_day.level, "text-ink")
    return (
        Span(str(glucose_day.last.value), cls=f"glucose_value {colour} {'text-[42px]' if big else 'text-[34px]'}"),
        Span(glucose_day.arrow or "", cls="text-[22px] font-bold leading-none", aria_label="trend"),
    )


def _reading_time(glucose_day, now_local: datetime) -> str:
    last = glucose_day.last
    when = last.at.strftime("%H:%M")
    if last.at.date() == now_local.date():
        when += " · " + _ago((now_local - last.at).total_seconds() / 60)
    return when


def _now_block(glucose_day, now_local: datetime):
    if glucose_day.last is None:
        return _no_reading(glucose_day)
    return Div(
        Div(
            *_last_reading(glucose_day, big=False),
            Span("mg/dL", cls="text-xs text-muted font-semibold mb-[3px]"),
            cls="flex items-end gap-1.5",
        ),
        P(_reading_time(glucose_day, now_local), cls="text-[11px] text-muted mt-[3px] tabular-nums"),
        cls="glucose_now",
    )


# The least the small curve spans: just after midnight, a few points do not fill it.
_MINI_MIN_HOURS = 3


def _mini_svg(glucose_day, uid: str, now_hours: float | None) -> str:
    """The curve of the home: the day up to now, with the range behind and its last
    point; no hours, no meals and nothing to tap (§9.24). It stretches to its box."""
    span = max(now_hours, _MINI_MIN_HOURS) if now_hours is not None else 24
    points = [(min(h, span) / span * 24, v) for h, v in _line_points(glucose_day)]
    if not points:
        return ""
    # The gaps are told in hours of the day, before the stretch.
    segments, rest = [], points
    for segment in _segments(_line_points(glucose_day)):
        segments.append(rest[: len(segment)])
        rest = rest[len(segment):]
    peak = max(v for _, v in points)
    frame = _Frame(w=120, h=54, pad_l=1, pad_r=5, pad_t=4, pad_b=4, lanes=0, y_max=min(max(220, peak + 20), 400))
    top, bottom = frame.y(GLUCOSE_HIGH), frame.y(GLUCOSE_LOW)
    stop = lambda g: (frame.y(g) - frame.pad_t) / (frame.plot_b - frame.pad_t)  # noqa: E731
    t, v = points[-1]
    return (
        '<svg class="glucose_mini" viewBox="0 0 120 54" preserveAspectRatio="none" aria-hidden="true"><defs>'
        f'<linearGradient id="{uid}m" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="{frame.pad_t:g}" y2="{frame.plot_b:g}">'
        f'<stop offset="{stop(GLUCOSE_HIGH + 1):.3f}" stop-color="var(--color-glucose-high)"/>'
        f'<stop offset="{stop(GLUCOSE_HIGH - 1):.3f}" stop-color="{_INK}"/>'
        f'<stop offset="{stop(GLUCOSE_LOW + 1):.3f}" stop-color="{_INK}"/>'
        f'<stop offset="{stop(GLUCOSE_LOW - 1):.3f}" stop-color="var(--color-glucose-low)"/></linearGradient></defs>'
        f'<rect y="{_f(top)}" width="120" height="{_f(bottom - top)}" fill="rgb(190 224 198 / .45)"/>'
        f'<path d="{_path(frame, segments)}" stroke="url(#{uid}m)" stroke-width="2.2"/>'
        # A dot of no length: round whatever the stretch.
        f'<path d="M{_f(frame.x(t))},{_f(frame.y(v))}h.01" stroke="{_LEVEL_FILL.get(glucose_level(v), _INK)}" stroke-width="8"/>'
        "</svg>"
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
        hx_push_url="false",
        cls="glucose_import",
        onclick="event.stopPropagation()",
        data_glucose_import="true",
    )


def _focus_panel(panels):
    """Under the History chart, the text of what is focused (§9.24): one block
    per thing that can be tapped, hidden until static/js/glucose_chart.js shows it."""
    if not panels:
        return ()
    blocks = [
        Div(
            P(title, cls="text-[12.5px] font-semibold text-ink"),
            *[P(line, cls="text-[11.5px] text-muted tabular-nums leading-snug") for line in lines],
            data_focus_panel=key,
            hidden=True,
        )
        for key, title, lines in panels
    ]
    return (Div(*blocks, cls="glucose_focus_panel rounded-2xl bg-control px-3 py-2", aria_live="polite", hidden=True),)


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
    """The card of `place`, repainted whole after an import: the chart of the History,
    or its strip on the home, which opens it."""
    is_today = glucose_day.day == now_local.date()
    now_hours = (now_local - glucose_day.start).total_seconds() / 3600 if is_today else None
    # One id per place and day: the History keeps the neighbouring days in the
    # page, and a clip or gradient id shared between two charts paints wrong.
    uid = f"g{place}{glucose_day.day:%Y%m%d}"
    refresh = f"/glucose/card?day={glucose_day.day.isoformat()}&place={place}"
    if place == "home":
        reading = _no_reading(glucose_day) if glucose_day.last is None else Div(
            Div(*_last_reading(glucose_day, big=True), cls="flex items-end gap-1.5"),
            P(_reading_time(glucose_day, now_local), cls="text-[11px] text-muted mt-1 tabular-nums whitespace-nowrap"),
            cls="glucose_now",
        )
        return Div(
            reading,
            NotStr(_mini_svg(glucose_day, uid, now_hours)),
            id=GLUCOSE_CARD_ID,
            role="link",
            tabindex="0",
            aria_label="Open today's history",
            cls="glucose_strip_day",
            hx_get="/history",
            hx_target="#main_content",
            hx_push_url="true",
            hx_trigger="click, keydown[key=='Enter']",
            data_glucose_refresh=refresh,
        )
    svg, data = glucose_svg(glucose_day, tall=True, scrub=True, uid=uid, now_hours=now_hours)
    # The panel texts go into the page, not into the chart's data.
    panels = data.pop("panels", [])
    # A finger on the chart reads it, so it does not turn the page (frontend §13).
    chart = Div(NotStr(svg), cls="glucose_chart_box", data_glucose_chart=json.dumps(data), data_no_swipe="true")
    return Div(
        history_tabs("glucose"),
        Div(_now_block(glucose_day, now_local), _import_chip(), cls="flex items-start justify-between"),
        chart,
        *_focus_panel(panels),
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
    """One dose of a meal, under it (frontend §9.14). One logged in the app
    opens its edit pop-up; one only in the pen has nothing to edit."""
    parts = (
        Span(NotStr(_SYRINGE_ICON), cls="w-[15px] shrink-0 grid place-items-center text-ink"),
        Span(injection.at.strftime("%H:%M"), cls="tabular-nums text-gray-900"),
        Span(" · ".join(part for part in (dose_moment(injection.meal), extra) if part), cls="flex-1 min-w-0 truncate text-muted text-left"),
        Span("?", cls="text-warning", title="The pen records leave it unclear") if injection.doubtful else None,
        Span("? U" if injection.units is None else f"{injection.units:g} U", cls="tabular-nums font-semibold text-gray-900"),
    )
    line_cls = f"w-full flex items-center gap-1.5 text-xs {cls}"
    if injection.app_id is None:
        return Div(*parts, cls=line_cls)
    return Button(
        *parts,
        type="button",
        aria_label=f"Edit the injection at {injection.at:%H:%M}",
        cls=f"{line_cls} cursor-pointer",
        **record_open_attrs(injection_edit_url(injection.app_id)),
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
    elif injection.in_cart:
        source = "for a meal in the cart"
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
    parts = (
        Span(injection.at.strftime("%H:%M"), cls="w-10 shrink-0 text-xs text-muted tabular-nums"),
        Span(NotStr(_SYRINGE_ICON), cls="w-[18px] shrink-0 grid place-items-center text-ink"),
        Span(Span("Basal" if basal else "Rapid"), Small(source, cls="text-muted text-[11.5px] truncate"),
             cls="flex-1 min-w-0 flex items-center gap-1.5 text-sm text-gray-900"),
        *extra,
        Span(units, cls=_PILL_CLS),
    )
    row_cls = "food_entry w-full! px-3 py-2.5 flex items-center gap-2"
    # Only one logged in the app has a form; one only in the pen is read only
    # (one waiting for its answer has its Yes and No).
    if injection.app_id is None:
        return Div(*parts, cls=row_cls)
    return Button(
        *parts,
        Span("›", cls="text-muted", aria_hidden="true"),
        type="button",
        aria_label=f"Edit the {'basal' if basal else 'rapid'} injection at {injection.at:%H:%M}",
        cls=f"{row_cls} cursor-pointer text-left transition active:scale-[0.99]",
        **record_open_attrs(injection_edit_url(injection.app_id)),
    )


def _mark_row(mark):
    if mark.kind == StudyLogKind.GLUCOMETER.value:
        level = glucose_level(mark.value)
        colour = _LEVEL_PILL.get(level, "")
        icon, title, pill = _DROP_ICON, "Glucometer", Span(f"{mark.value} mg/dL", cls=f"{_PILL_CLS} {colour}")
    else:
        icon, title, pill = _SENSOR_ICON, "New sensor", None
    # It opens its own device with it loaded: the glucometer or the applicator.
    return Button(
        Span(mark.at.strftime("%H:%M"), cls="w-10 shrink-0 text-xs text-muted tabular-nums"),
        Span(NotStr(icon), cls="w-[18px] shrink-0 grid place-items-center"),
        Span(title, cls="flex-1 min-w-0 text-sm text-gray-900 text-left"),
        pill,
        Span("›", cls="text-muted", aria_hidden="true"),
        type="button",
        aria_label=f"Edit the {title.lower()} at {mark.at:%H:%M}",
        cls="food_entry w-full! px-3 py-2.5 flex items-center gap-2 cursor-pointer transition active:scale-[0.99]",
        **record_open_attrs(log_edit_url(mark.kind, mark.id)),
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
