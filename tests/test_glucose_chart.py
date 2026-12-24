"""The clean glucose chart (frontend_conventions.md §9.24, 2026-12-12)."""

import dataclasses
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fasthtml.common import to_xml

from DayBetes_food.components.glucose_chart import _Day, _Frame, _lane, _lane_items, glucose_card, glucose_svg
from DayBetes_food.domain.constants import CgmReadingKind, InsulinType, MealType, SleepKind, StudyLogKind, WorkoutKind
from DayBetes_food.domain.meal_doses import MealDose
from DayBetes_food.services.glucose import DayInjection, DayMark, DayMeal, DayReading, DaySleep, DayWorkout, GlucoseDay

ZONE = ZoneInfo("Europe/Madrid")
START = datetime(2026, 12, 12, tzinfo=ZONE)


def at(hours: float) -> datetime:
    return START + timedelta(minutes=round(hours * 60))


def readings(start: float, end: float, value=lambda h: 130):
    out, h = [], start
    while h <= end + 1e-9:
        out.append(DayReading(at(h), value(h), CgmReadingKind.HISTORIC))
        h += 0.25
    return out


def meal(meal_id: int, hours: float, carbs: float, meal_type=MealType.LUNCH) -> DayMeal:
    return DayMeal(meal_id, at(hours), at(hours + 2), "Lunch", None, carbs, meal_type)


def dose(hours: float, units, kind=InsulinType.RAPID, meal_id: int | None = None) -> DayInjection:
    joined = MealDose(meal_id, 0, False, False) if meal_id is not None else None
    return DayInjection(at(hours), kind, units, True, None, None, False, False, meal=joined)


def day(*, reads=(), meals=(), injections=(), marks=()) -> GlucoseDay:
    reads = list(reads)
    return GlucoseDay(
        day=START.date(), zone="Europe/Madrid", start=START, readings=reads, last=reads[-1] if reads else None,
        arrow=None, level=None, stats=None, injections=list(injections), meals=list(meals), marks=list(marks),
        has_any_reading=bool(reads),
    )


def svg(glucose_day, tall=True):
    return glucose_svg(glucose_day, tall=tall, scrub=tall, uid="t")


def texts(markup: str) -> list[str]:
    return re.findall(r">([^<>]+)</text>", markup)


def test_a_meal_pill_carries_the_sum_of_its_doses():
    markup, _ = svg(day(reads=readings(11, 15), meals=[meal(1, 12, 32)],
                        injections=[dose(11.8, 3, meal_id=1), dose(13.5, 2, meal_id=1)]))
    assert "32g" in texts(markup) and "5U" in texts(markup)
    assert "3U" not in texts(markup)


def test_what_is_eaten_within_two_hours_shares_the_pill():
    markup, _ = svg(day(meals=[meal(1, 12, 30), meal(2, 13.5, 20)]))
    assert "50g" in texts(markup)
    assert "30g" not in texts(markup)


def test_rescues_snacks_drinks_and_gels_are_dots_on_the_strip():
    markup, _ = svg(day(meals=[
        meal(1, 12, 30),
        meal(2, 16, 15, MealType.RESCUE),
        meal(3, 18, 25, MealType.EXERCISE),
        meal(4, 12.5, 12, MealType.SNACK),
        meal(5, 20, 8, MealType.DRINK),
    ]))
    # Only the main meal keeps a pill; the snack is not folded into it either.
    assert "30g" in texts(markup)
    assert not {"15g", "25g", "12g", "42g", "8g"} & set(texts(markup))
    assert 'fill="var(--color-warning)" stroke="var(--color-warning)"' in markup
    assert 'fill="var(--color-macro-carbs)" stroke="var(--color-macro-carbs)"' in markup


def test_a_dose_of_a_snack_keeps_its_own_pill():
    markup, _ = svg(day(meals=[meal(4, 16, 20, MealType.SNACK)], injections=[dose(16, 2, meal_id=4)]))
    assert "2U" in texts(markup)


def test_a_dose_without_meal_and_the_basal_have_their_own_pills():
    markup, data = svg(day(injections=[dose(9, 2), dose(11.4, 16, InsulinType.BASAL)]))
    assert "2U" in texts(markup) and "16U" in texts(markup)
    assert 'fill="none" stroke="var(--color-ink)" stroke-width="1.2"' in markup  # the basal is hollow
    assert ["basal"] == [d[2] for d in data["doses"] if d[1] == "16U"]


def test_a_crowded_lane_never_overlaps_nor_leaves_the_card():
    meals = [meal(i, 0.5 + i * 2.2, 40 + i) for i in range(11)]
    injections = [dose(0.5 + i * 2.2, 4, meal_id=i) for i in range(11)]
    frame = _Frame(w=345, h=236, pad_t=26, lanes=28)
    items = _lane_items(_Day(day(meals=meals, injections=injections), [], []))
    parts = "".join(_lane(frame, items, 200, "t", focus=False))
    pills = sorted((float(x), float(w)) for x, w in re.findall(r'<clipPath id="tp\d+"><rect x="([\d.]+)" y="[\d.]+" width="([\d.]+)"', parts))
    assert pills
    for x, w in pills:
        assert frame.pad_l <= x and x + w <= frame.w - frame.pad_r
    for (x0, w0), (x1, _) in zip(pills, pills[1:]):
        assert x1 >= x0 + w0
    assert len(pills) + parts.count("<circle") >= 11  # short forms keep an ink dot, dots stand for the rest


def test_glucometer_readings_have_no_number_and_close_ones_are_one_drop():
    marks = [DayMark(StudyLogKind.GLUCOMETER.value, i, at(3 + i / 12), value=v) for i, v in enumerate((110, 112, 111))]
    markup, data = svg(day(reads=readings(0, 6), marks=marks))
    assert markup.count("scale(.72)") == 1
    assert not {"110", "111", "112"} & set(texts(markup))
    assert [m[1] for m in data["meters"]] == [110, 112, 111]


def test_no_value_is_written_on_the_curve():
    shape = lambda h: 100 if abs(h - 9) < 0.01 else 183 if abs(h - 15) < 0.01 else 130  # noqa: E731
    markup, _ = svg(day(reads=readings(6, 20, shape)))
    assert not [t for t in texts(markup) if "183" in t or "100" in t]


def test_a_long_gap_says_no_data_and_scans_are_not_drawn():
    reads = readings(0, 3) + [DayReading(at(4), 190, CgmReadingKind.SCAN)] + readings(8, 12)
    markup, _ = svg(day(reads=sorted(reads, key=lambda r: r.at)))
    assert "no data" in texts(markup)
    assert 'r="1.5"' not in markup
    short, _ = svg(day(reads=readings(0, 3) + readings(4, 8)))
    assert "no data" not in texts(short)


def test_the_home_has_the_last_value_and_a_small_curve_that_opens_the_history():
    glucose_day = day(reads=readings(8, 12), meals=[meal(1, 9, 30)], injections=[dose(11.42, 16, InsulinType.BASAL)])
    home = to_xml(glucose_card(glucose_day, at(13), place="home"))
    assert "12:00 · 1 h ago" in home
    assert 'hx-get="/history"' in home
    # The detail is in the History: no pills, no focus, no import.
    assert "glucose_mini" in home and "30g" not in home and "16U" not in home
    assert "data-focus" not in home and "/glucose/import" not in home


def test_the_small_curve_is_cut_at_the_gaps_and_not_drawn_without_readings():
    home = lambda reads: to_xml(glucose_card(day(reads=reads), at(13), place="home"))  # noqa: E731
    line = lambda html: re.search(r'<path d="(M[^"]*)" stroke="url', html).group(1)  # noqa: E731
    assert line(home(readings(8, 12))).count("M") == 1
    assert line(home(readings(1, 4) + readings(9, 12))).count("M") == 2
    assert "glucose_mini" not in home([])


def panels(glucose_day) -> dict[str, tuple[str, list[str]]]:
    _, data = glucose_svg(glucose_day, tall=True, scrub=True, uid="t")
    return {key: (title, lines) for key, title, lines in data["panels"]}


def test_a_meal_focus_tells_its_doses_and_its_glucose():
    shape = lambda h: 178 if abs(h - 12.75) < 0.01 else 140  # noqa: E731
    lunch = meal(1, 12, 32)
    doses = [
        DayInjection(at(11.75), InsulinType.RAPID, 3, True, None, None, False, False, meal=MealDose(1, -15, False, False)),
        DayInjection(at(14.5), InsulinType.RAPID, 1, True, None, None, False, False, meal=MealDose(1, 150, True, True)),
    ]
    markup, data = glucose_svg(day(reads=readings(10, 16, shape), meals=[lunch], injections=doses),
                               tall=True, scrub=True, uid="t")
    (key, title, lines), = [p for p in data["panels"] if p[1].startswith("Lunch")]
    assert title == "Lunch · 12:00"
    assert "11:45 · 3U bolus · 15 min before" in lines
    assert "14:30 · 1U correction · 2 h 30 min after" in lines
    assert "Start 140 · peak 178 at 12:45, 45 min after · 140 at 14:00" in lines
    assert data["focus"][key] == [12.0, 14.0]
    layer = re.search(rf'data-focus-layer="{key}".*?</g>', markup).group(0)
    assert layer.count("<line") == 2  # one line per dose


def test_sleep_workout_glucometer_and_basal_can_be_focused():
    sleep = DaySleep(SleepKind.NIGHT, at(-1), at(7))
    run = DayWorkout(1, WorkoutKind.RUNNING, None, at(18), at(19), 60, 8200, -40, 1)
    marks = [DayMark(StudyLogKind.GLUCOMETER.value, 1, at(3), value=111)]
    glucose_day = dataclasses.replace(
        day(reads=readings(0, 20), marks=marks, injections=[dose(22, 14, InsulinType.BASAL)]), sleep=[sleep], workouts=[run]
    )
    found = {title: lines for title, lines in panels(glucose_day).values()}
    assert found["Sleep · 23:00–07:00"][1].startswith("In range 100%")
    assert found["Run · 18:00–19:00"][0] == "1h 00 · 8.2 km"
    assert found["Glucometer · 03:00"] == ["03:00 · 111 mg/dL · sensor 130"]
    assert "Basal 14U · 22:00" in found


def test_the_history_card_has_a_hidden_panel_per_focus():
    glucose_day = day(reads=readings(8, 12), meals=[meal(1, 9, 30)])
    history = to_xml(glucose_card(glucose_day, at(13), place="history"))
    assert 'data-focus="p0"' in history and 'data-focus-panel="p0"' in history
    assert '"panels"' not in history  # the texts are in the page, not in the data


def test_two_days_in_one_page_never_share_an_id():
    """The History keeps the neighbouring days in the page: a shared clip id
    hid a pill of one day behind the clip of the other."""
    today = day(meals=[meal(1, 12, 30)])
    yesterday = dataclasses.replace(today, day=today.day - timedelta(days=1))
    ids = [set(re.findall(r'id="([^"]+)"', to_xml(glucose_card(d, at(13), place="history")))) for d in (today, yesterday)]
    assert not ids[0] & ids[1] - {"glucose_card"}


def test_the_basal_takes_the_room_the_meals_leave():
    lunch = meal(1, 12.67, 32)
    bolus = dose(12.25, 3, meal_id=1)
    markup, _ = svg(day(meals=[lunch], injections=[dose(11.42, 16, InsulinType.BASAL), bolus]))
    assert "32g" in texts(markup) and "3U" in texts(markup)  # the meal keeps its whole pill
