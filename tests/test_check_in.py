"""The morning check-in's day question (study_conventions.md §2.2 O,
frontend_conventions.md §9.22, decision of the user of 2026-12-13)."""

from datetime import date, datetime

import pytest
from fasthtml.common import to_xml

from DayBetes_food.components.alarm_clock import AlarmClockModal
from DayBetes_food.domain.check_in import (
    CarriedAsk,
    CarriedPeriod,
    CheckInContext,
    NightWake,
    PeriodEnd,
    day_was_unusual,
    finger_check_due,
    parse_period_answers,
    rank_keys,
)
from DayBetes_food.domain.constants import IllnessTrend, IllnessType
from DayBetes_food.errors import ValidationError

TODAY = date(2026, 12, 13)
MORNING = datetime(2026, 12, 13, 8, 12)


class _Form(dict):
    """A form as Starlette gives it: one value per name, or several."""

    def get(self, name, default=None):
        value = super().get(name, default)
        return value[0] if isinstance(value, list) else value

    def getlist(self, name):
        value = super().get(name, [])
        return value if isinstance(value, list) else [value]


def _answers(form, carried=(), trend=None):
    form = _Form(form)
    return parse_period_answers(form.get, form.getlist, carried, TODAY, trend)


def test_what_a_carried_period_asks_depends_on_its_end():
    assert CarriedPeriod(1, "illness", date(2026, 12, 10), None).ask(TODAY) is CarriedAsk.ILLNESS
    assert CarriedPeriod(2, "exams", date(2026, 12, 10), None).ask(TODAY) is CarriedAsk.OPEN
    assert CarriedPeriod(3, "travel", date(2026, 12, 10), date(2026, 12, 16)).ask(TODAY) is CarriedAsk.GOES_ON
    assert CarriedPeriod(4, "travel", date(2026, 12, 10), date(2026, 12, 13)).ask(TODAY) is CarriedAsk.GOES_ON
    assert CarriedPeriod(5, "travel", date(2026, 12, 10), date(2026, 12, 12)).ask(TODAY) is CarriedAsk.ENDED


def test_a_trip_counts_its_days():
    trip = CarriedPeriod(3, "travel", date(2026, 12, 10), date(2026, 12, 16))
    assert (trip.day_number(TODAY), trip.length()) == (4, 7)


def test_over_closes_an_illness_the_day_before():
    ill = CarriedPeriod(7, "illness", date(2026, 12, 10), None)
    assert _answers({}, [ill], IllnessTrend.OVER).ends == (PeriodEnd(7, date(2026, 12, 12)),)
    assert _answers({}, [ill], IllnessTrend.WORSE).empty


def test_the_last_day_of_a_trip_can_be_stretched():
    trip = CarriedPeriod(3, "travel", date(2026, 12, 10), date(2026, 12, 12))
    assert _answers({"carry_3": "yes"}, [trip]).empty
    assert _answers({"carry_3": "plus1"}, [trip]).ends == (PeriodEnd(3, TODAY),)
    later = _answers({"carry_3": "later", "until_3": "2026-12-15"}, [trip])
    assert later.ends == (PeriodEnd(3, date(2026, 12, 15)),)
    with pytest.raises(ValidationError):
        _answers({"carry_3": "later"}, [trip])
    with pytest.raises(ValidationError):
        _answers({"carry_3": "later", "until_3": "2026-12-12"}, [trip])


def test_a_form_only_moves_the_periods_that_were_carried():
    trip = CarriedPeriod(3, "travel", date(2026, 12, 10), date(2026, 12, 16))
    answers = _answers({"until_3": "2026-12-18", "until_99": "2026-12-20", "carry_98": "over"}, [trip])
    assert answers.ends == (PeriodEnd(3, date(2026, 12, 18)),)


def test_a_new_day_context_starts_yesterday_once_and_not_twice():
    answers = _answers(
        {
            "period_kind": ["illness", "travel", "travel", "exams"],
            "period_until": ["", "2026-12-20", "", ""],
            "illness_type": "gastrointestinal",
        },
        [CarriedPeriod(1, "exams", date(2026, 12, 1), None)],
    )
    kinds = [(p.kind, p.until, p.illness_type) for p in answers.new]
    assert kinds == [("illness", None, IllnessType.GASTROINTESTINAL), ("travel", date(2026, 12, 20), None)]


def test_misaligned_day_fields_are_refused():
    with pytest.raises(ValidationError):
        _answers({"period_kind": ["travel"], "period_until": []})


def test_anything_marked_or_carried_makes_the_day_unusual():
    nothing = _answers({})
    assert not day_was_unusual((), nothing, None)
    assert day_was_unusual((), nothing, ("night_out",))
    assert day_was_unusual([CarriedPeriod(1, "exams", date(2026, 12, 1), None)], nothing, None)


def test_keys_follow_use_and_keep_their_order_when_tied():
    defaults = ("illness", "travel", "holidays")
    assert rank_keys(defaults, {}) == defaults
    assert rank_keys(defaults, {"holidays": 3, "piano": 1}) == ("holidays", "piano", "illness", "travel")
    assert rank_keys(defaults, {"zumba": 0, "piano": 0}) == ("illness", "travel", "holidays", "piano", "zumba")


@pytest.mark.parametrize(
    ("day", "done", "due"), [(1, False, True), (2, False, True), (3, False, False), (14, False, True), (5, True, False), (None, False, False)]
)
def test_the_finger_check_is_due_on_its_sensor_days(day, done, due):
    assert finger_check_due(day, done) is due


def _context(**changes):
    base = dict(
        log_date=TODAY,
        carried=(),
        day_keys=("illness", "travel", "holidays", "exams", "routine_change", "treatment_change"),
        hour_keys=("stress", "night_out", "relaxation"),
        logged_moments=(),
        wake=None,
        finger_check=False,
    )
    base.update(changes)
    return CheckInContext(**base)


def _clock(context=None, **kwargs) -> str:
    return to_xml(
        AlarmClockModal(
            "clock", MORNING, post_url="/log/daily", error_id="e", context=context, finger_check_modal_id="meter", **kwargs
        )
    )


def test_with_nothing_open_the_clock_asks_for_a_usual_day():
    html = _clock(_context())
    assert "A USUAL DAY YESTERDAY?" in html
    assert 'name="usual_day"' in html
    assert "FINGER CHECK" not in html


def test_an_open_illness_asks_how_it_went_instead():
    html = _clock(_context(carried=(CarriedPeriod(7, "illness", date(2026, 12, 11), None),)))
    assert "A USUAL DAY YESTERDAY?" not in html
    assert "STILL ILL?" in html and "DAY 3" in html
    assert 'name="illness_trend"' in html and "WORSE" in html
    # Already going on: ILL is not offered as a new day context.
    assert 'data-clock-kind="illness"' not in html


def test_the_morning_after_a_trip_asks_if_it_ended():
    html = _clock(_context(carried=(CarriedPeriod(3, "travel", date(2026, 12, 8), date(2026, 12, 12)),)))
    assert "TRIP ENDED YESTERDAY?" in html
    assert "+1 DAY" in html and 'name="until_3"' in html


def test_the_night_dose_and_the_finger_check_show_on_the_clock():
    wake = NightWake(datetime(2026, 12, 13, 3, 10), 1.0)
    html = _clock(_context(wake=wake, finger_check=True))
    assert "WOKE 03:10 · 1U" in html
    assert 'name="woke" value="yes"' in html
    assert 'data-clock-finger="meter"' in html


def test_a_rescue_at_night_also_lights_woke():
    wake = NightWake(datetime(2026, 12, 13, 4, 5), None, rescue=True)
    html = _clock(_context(wake=wake))
    assert "WOKE 04:05 · RESCUE" in html and 'name="woke" value="yes"' in html


def _chip(html, kind):
    return html[html.index(f'data-clock-kind="{kind}"') :][:160]


def test_each_row_shows_three_keys_and_the_rest_wait_for_the_search_field():
    html = _clock(_context())
    assert 'data-clock-search="true"' in html and "MORE +" not in html
    for shown in ("illness", "travel", "holidays", "stress", "night_out", "relaxation"):
        assert "data-clock-spare" not in _chip(html, shown)
    for spare in ("exams", "routine_change", "treatment_change"):
        assert 'data-clock-spare="true"' in _chip(html, spare)
    assert "data-clock-own-until" in html


def test_an_hour_context_already_lit_outside_the_rows_goes_under_the_field():
    html = _clock(_context(hour_keys=("stress", "night_out", "relaxation", "concert"), logged_moments=("concert",)))
    under = html[html.index("clock_chips clock_picked") :]
    assert 'data-clock-kind="concert"' in under[: under.index("</div>")]


def test_an_hour_context_logged_yesterday_comes_lit_and_is_not_sent_again():
    html = _clock(_context(logged_moments=("exam",)))
    stress = html[html.index('data-clock-kind="stress"') :]
    stress = stress[: stress.index("</span>")]
    assert 'aria-pressed="true"' in stress and 'name="moments"' not in stress


def test_a_correction_has_no_day_contexts_nor_finger_check():
    html = _clock(_context(finger_check=True), delete_modal_id="del")
    assert 'name="period_kind"' not in html
    assert "FINGER CHECK" not in html
    assert 'name="moments"' in html
