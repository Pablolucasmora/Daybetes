"""Validation of the study logs (study_conventions.md §6.3, code_conventions.md §11.2.15)."""

from datetime import date, datetime

import pytest

from DayBetes_food.domain.constants import (
    FeverStatus,
    GlucometerReason,
    IllnessType,
    LoggedShare,
    NotLoggedReason,
    PeriodKind,
)
from DayBetes_food.domain.study_log import (
    check_in_due,
    parse_context_event,
    parse_daily_log,
    parse_glucometer,
    parse_medication,
    parse_note,
    parse_period,
    parse_sensor_brand,
    parse_sensor_change,
    parse_weight,
    sensor_timing,
)
from DayBetes_food.errors import ValidationError

NOW = datetime(2026, 12, 2, 12, 0)


def test_a_reading_is_whole_mg_dl_with_its_reason():
    values = parse_glucometer("84", "low", "08:15", "2026-12-02", "", now_local=NOW)
    assert values.glucose_mg_dl == 84
    assert values.reason is GlucometerReason.LOW
    assert values.measured_at == datetime(2026, 12, 2, 8, 15)
    assert values.note is None


@pytest.mark.parametrize("raw", ["", "5", "601", "84.5", "abc"])
def test_a_reading_outside_10_to_600_or_not_whole_is_rejected(raw):
    with pytest.raises(ValidationError):
        parse_glucometer(raw, "", "08:15", "2026-12-02", "", now_local=NOW)


def test_a_time_ahead_of_now_is_rejected():
    with pytest.raises(ValidationError):
        parse_glucometer("100", "", "13:00", "2026-12-02", "", now_local=NOW)


def _daily(log_date="2026-12-02", sleep="", stress="", woke="no", usual="", moments=(), trend="", logged="", reason=""):
    return parse_daily_log(
        log_date, sleep, stress, woke, usual, list(moments), trend, logged, reason, "", today=date(2026, 12, 2)
    )


def test_a_check_in_may_leave_every_answer_empty():
    values = _daily()
    assert (values.sleep_quality, values.stress, values.usual_day, values.logged) == (None, None, None, None)
    assert values.woke_by_diabetes is False and values.moments is None


def test_the_check_in_keeps_what_was_answered():
    values = _daily(sleep="3", stress="1", woke="yes", usual="yes", logged="most", reason="tired")
    assert (values.sleep_quality, values.stress, values.woke_by_diabetes, values.usual_day) == (3, 1, True, True)
    assert values.logged is LoggedShare.MOST and values.not_logged_reason is NotLoggedReason.TIRED
    with pytest.raises(ValidationError):
        _daily(sleep="5")


def test_a_reason_for_not_logging_goes_only_with_something_unlogged():
    assert _daily(logged="all", reason="tired").not_logged_reason is None
    assert _daily(reason="tired").not_logged_reason is None


def test_an_hour_context_makes_yesterday_unusual_and_is_kept_once():
    values = _daily(usual="yes", moments=("night_out", "exam", "night_out", " "))
    assert values.moments == ("night_out", "exam")
    assert values.usual_day is False


def test_a_check_in_cannot_be_for_tomorrow():
    with pytest.raises(ValidationError):
        _daily(log_date="2026-12-03")


def test_illness_fields_are_kept_only_in_an_illness():
    illness = parse_period("illness", "2026-12-01", "", "respiratory", "not_measured", "")
    assert illness.illness_type is IllnessType.RESPIRATORY
    assert illness.fever is FeverStatus.NOT_MEASURED
    assert illness.ended_on is None
    exams = parse_period("exams", "2026-12-01", "2026-12-20", "respiratory", "yes", "")
    assert exams.kind == PeriodKind.EXAMS.value
    assert exams.illness_type is None and exams.fever is None


def test_a_kind_may_be_the_users_own_words():
    from DayBetes_food.components.study_log import CONTEXT_LABELS, PERIOD_LABELS, kind_label, kind_value

    moving = parse_period("  Moving   house ", "2026-12-01", "", "respiratory", "yes", "")
    assert moving.kind == "Moving house"
    assert moving.illness_type is None and moving.fever is None
    assert kind_value(PERIOD_LABELS, "illness ") == "illness"
    assert kind_value(PERIOD_LABELS, "Change of routine") == "routine_change"
    assert kind_value(CONTEXT_LABELS, "Gig") == "Gig"
    assert kind_label(CONTEXT_LABELS, "night_out") == "Night out"
    assert kind_label(CONTEXT_LABELS, "Gig") == "Gig"
    with pytest.raises(ValidationError):
        parse_period("   ", "2026-12-01", "", "", "", "")
    with pytest.raises(ValidationError):
        parse_period("x" * 31, "2026-12-01", "", "", "", "")


def test_a_period_cannot_end_before_it_starts():
    with pytest.raises(ValidationError):
        parse_period("travel", "2026-12-05", "2026-12-01", "", "", "")


def test_a_context_event_may_end_later_today_but_not_before_it_starts():
    values = parse_context_event("exam", "11:00", "2026-12-02", "13:00", "2026-12-02", "", "", now_local=NOW)
    assert values.stress is None
    with pytest.raises(ValidationError):
        parse_context_event("exam", "11:00", "2026-12-02", "10:00", "2026-12-02", "", "", now_local=NOW)


def test_a_context_event_over_a_day_and_a_half_is_a_period():
    with pytest.raises(ValidationError):
        parse_context_event("night_out", "08:00", "2026-11-30", "23:00", "2026-12-01", "", "", now_local=NOW)


def test_weight_takes_a_comma_and_keeps_two_decimals():
    assert parse_weight("72,456", "08:00", "2026-12-02", "", now_local=NOW).weight_kg == 72.46
    with pytest.raises(ValidationError):
        parse_weight("12", "08:00", "2026-12-02", "", now_local=NOW)


def test_medication_name_and_dose_are_normalized():
    values = parse_medication("  Vitamin   D ", "oral", "08:00", "2026-12-02", " 1000  UI ", "", now_local=NOW)
    assert values.name == "Vitamin D"
    assert values.dose == "1000 UI"
    with pytest.raises(ValidationError):
        parse_medication("Ibuprofen", "", "08:00", "2026-12-02", "", "", now_local=NOW)


def test_a_note_keeps_its_lines_and_has_a_limit():
    assert parse_note(" a\r\nb ") == "a\nb"
    with pytest.raises(ValidationError):
        parse_note("x" * 1001)


# --- Sensor life and the morning check-in (frontend §9.18) -------------------------


def test_sensor_counts_local_days_up_to_fifteen():
    timing = sensor_timing(datetime(2026, 12, 2, 23, 30), datetime(2026, 12, 3, 0, 5))
    assert (timing.days_in, timing.days_left, timing.expired) == (1, 14, False)
    assert timing.ends_at == datetime(2026, 12, 17, 23, 30)


def test_sensor_last_day_and_ended():
    put_on = datetime(2026, 12, 1, 9, 0)
    last_day = sensor_timing(put_on, datetime(2026, 12, 16, 8, 0))
    assert (last_day.days_left, last_day.expired) == (0, False)
    assert sensor_timing(put_on, datetime(2026, 12, 16, 9, 0)).expired


def test_check_in_opens_from_six_while_missing():
    assert not check_in_due(datetime(2026, 12, 3, 5, 59), False)
    assert check_in_due(datetime(2026, 12, 3, 6, 0), False)
    assert not check_in_due(datetime(2026, 12, 3, 9, 0), True)


def test_a_sensor_brand_is_normalized_and_lasts_1_to_30_days():
    assert parse_sensor_brand("  Libre   3 ", "14") == ("Libre 3", 14)
    for name, days in (("", "14"), ("G7", ""), ("G7", "0"), ("G7", "31"), ("G7", "10.5")):
        with pytest.raises(ValidationError):
            parse_sensor_brand(name, days)


def test_a_sensor_change_keeps_its_brand_or_none():
    assert parse_sensor_change("left", "08:00", "2026-12-02", "", now_local=NOW, brand="7").sensor_brand_id == 7
    assert parse_sensor_change("left", "08:00", "2026-12-02", "", now_local=NOW).sensor_brand_id is None
    with pytest.raises(ValidationError):
        parse_sensor_change("left", "08:00", "2026-12-02", "", now_local=NOW, brand="x")


def test_sensor_lasts_the_days_of_its_brand():
    timing = sensor_timing(datetime(2026, 12, 1, 9, 0), NOW, 10)
    assert timing.days_left == 9
    assert timing.ends_at == datetime(2026, 12, 11, 9, 0)
