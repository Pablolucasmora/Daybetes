"""Every record of the History opens its own edit pop-up (frontend_conventions.md
§9.14, decision of the user of 2026-12-13)."""

import re
from datetime import datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fasthtml.common import to_xml

from DayBetes_food.components.glucose_chart import DoseLine, _injection_row, _mark_row
from DayBetes_food.components.record_edit import RECORD_SLOT_ID, RecordModalSlot
from DayBetes_food.components.settings.settings_main import _injection_edit_modal, injection_edit_modals
from DayBetes_food.domain.constants import InjectionZone, InsulinType, StudyLogKind
from DayBetes_food.domain.meal_doses import MealDose
from DayBetes_food.services.glucose import DayInjection, DayMark

ZONE = ZoneInfo("Europe/Madrid")
AT = datetime(2026, 12, 12, 14, 5, tzinfo=ZONE)


def _dose(app_id, *, pen_id=None, kind=InsulinType.RAPID, meal_id=None, awaiting=False):
    meal = MealDose(meal_id, 10, False, False) if meal_id is not None else None
    return DayInjection(AT, kind, 4.0, pen_id is not None, app_id, pen_id, False, awaiting, meal=meal)


def _hx_get(markup: str) -> list[str]:
    return re.findall(r'hx-get="([^"]+)"', markup)


def test_an_injection_logged_in_the_app_opens_its_edit_pop_up():
    markup = to_xml(_injection_row(_dose(41, kind=InsulinType.BASAL)))
    assert _hx_get(markup) == ["/settings/injections/41/edit"]
    assert f'hx-target="#{RECORD_SLOT_ID}"' in markup


def test_an_injection_only_in_the_pen_has_nothing_to_open():
    assert _hx_get(to_xml(_injection_row(_dose(None, pen_id=7)))) == []


def test_one_waiting_for_its_answer_keeps_yes_and_no_and_opens_nothing():
    markup = to_xml(_injection_row(_dose(None, pen_id=7, awaiting=True)))
    assert _hx_get(markup) == []
    assert "Real dose?" in markup


def test_a_dose_under_its_meal_opens_its_injection():
    assert _hx_get(to_xml(DoseLine(_dose(52, meal_id=3)))) == ["/settings/injections/52/edit"]
    assert _hx_get(to_xml(DoseLine(_dose(None, pen_id=8, meal_id=3)))) == []


def test_a_reading_and_a_sensor_change_open_their_device():
    reading = DayMark(StudyLogKind.GLUCOMETER.value, 9, AT, value=104)
    sensor = DayMark(StudyLogKind.SENSOR.value, 12, AT)
    assert _hx_get(to_xml(_mark_row(reading))) == ["/log/glucometer/9/edit"]
    assert _hx_get(to_xml(_mark_row(sensor))) == ["/log/sensor/12/edit"]


def test_a_rough_meal_and_its_doses_open_each_their_own():
    from DayBetes_food.components.history.history_page import RoughMealRow

    event = SimpleNamespace(
        id=5, is_rough=True, meal_time=datetime(2026, 12, 12, 13, 0, tzinfo=timezone.utc),
        timezone_at_event="Europe/Madrid", rough_carbs=40.0, name=None, meal_type=None,
    )
    meal = SimpleNamespace(event=event, plates=[], totals={})
    markup = to_xml(RoughMealRow(meal, [_dose(60, meal_id=5)]))
    # Neither opener sits inside the other, so a tap on a dose opens only it.
    assert sorted(_hx_get(markup)) == ["/history/event/5", "/settings/injections/60/edit"]
    assert markup.index("/history/event/5") < markup.index("</div>") < markup.index("/settings/injections/60/edit")


def _injection():
    return SimpleNamespace(
        id=77, shot_time=datetime(2026, 12, 12, 13, 0, tzinfo=timezone.utc), injection_zone=list(InjectionZone)[0],
        units=3.0, insulin_type=InsulinType.RAPID, insulin_pen_id=None, intake_event_id=None,
    )


def test_the_history_pop_up_of_an_injection_can_delete_it():
    markup = to_xml(injection_edit_modals(_injection(), [], {}))
    assert 'id="settings_injection_edit_77"' in markup
    assert 'id="settings_injection_delete_77"' in markup
    assert "settings_injection_delete_77" in markup.split('id="settings_injection_delete_77"')[0]
    assert 'hx-post="/settings/injections/77/delete"' in markup


def test_the_settings_pop_up_keeps_delete_in_its_row():
    markup = to_xml(_injection_edit_modal(_injection(), [], {}))
    assert "settings_injection_delete_77" not in markup


def test_the_slot_opens_only_on_its_own_swap_once_settled():
    markup = to_xml(RecordModalSlot())
    assert f'id="{RECORD_SLOT_ID}"' in markup
    assert "event.target!==this" in markup
    # Opened on after-swap, the same pop-up asked for a second time got its
    # `opacity-0` back on settling: open, invisible and taking every tap.
    assert "hx-on::after-settle" in markup
    assert "after-swap" not in markup


def test_the_log_pages_open_their_pop_up_once_settled():
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "DayBetes_food" / "components" / "study_log.py"
    text = source.read_text()
    assert '"hx-on::after-swap"' not in text
    assert text.count('"hx-on::after-settle"') == 3
