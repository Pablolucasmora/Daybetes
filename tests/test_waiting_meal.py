"""A new meal from an injection waits in the cart with that injection (frontend
§9.9), and the bolt asks before filling it in (§9.6). No database: the queries
are faked."""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from DayBetes_food.domain.constants import InjectionZone, InsulinType, IntakeEventState, MealType
from DayBetes_food.domain.insulin import InsulinInjectionCreate
from DayBetes_food.domain.intake_event import SEPARATE_MEAL_VALUE, RoughMealCreate, carries_injection
from DayBetes_food.errors import ConflictError, ValidationError

AT = datetime(2026, 6, 1, 12, 5, tzinfo=timezone.utc)


def _meal(event_id=5, **fields):
    values = dict(
        id=event_id, name=None, meal_type=MealType.LUNCH, meal_time=AT, state=IntakeEventState.PLANNED,
        insulin_dose=True, insulin_units=6.0, injection_zone=None,
    )
    return SimpleNamespace(**{**values, **fields})


def test_only_a_meal_with_details_of_its_injection_waits():
    assert carries_injection(_meal())
    assert carries_injection(_meal(insulin_units=None, injection_zone=next(iter(InjectionZone))))
    # Only the box ticked, as every new meal has it: nobody said there was a dose.
    assert not carries_injection(_meal(insulin_units=None, injection_zone=None))
    assert not carries_injection(_meal(insulin_dose=False))


def test_the_new_meal_takes_the_injection_as_its_bolus_and_saves_none(monkeypatch, app_config):
    from DayBetes_food.services import meal_doses as service

    saved = {}
    monkeypatch.setattr(service, "meal_type_for_time", lambda c, u, local: saved.update(local=local) or MealType.LUNCH)
    monkeypatch.setattr(service, "starting_eating_out", lambda *a: False)
    monkeypatch.setattr(service, "create_intake_event", lambda c, meal, commit: saved.update(meal=meal, commit=commit) or 5)
    monkeypatch.setattr(service, "update_intake_event", lambda c, **k: saved.update(insulin=k["data"].insulin_dose))
    monkeypatch.setattr(service, "set_event_insulin_pen", lambda c, u, e, pen, commit: saved.update(pen=pen))
    monkeypatch.setattr(service, "set_event_insulin_units", lambda c, u, e, units, commit: saved.update(units=units))
    monkeypatch.setattr(service, "set_injection_zone", lambda c, u, e, zone, commit: saved.update(zone=zone))
    monkeypatch.setattr(service, "create_insulin_injection", lambda *a, **k: pytest.fail("saved twice"))
    zone = next(iter(InjectionZone))
    payload = InsulinInjectionCreate(
        1, InsulinType.RAPID, AT, "Europe/Madrid", insulin_pen_id=3, units=6.0, injection_zone=zone
    )
    assert service.plan_meal_with_injection(None, payload) == 5
    assert saved["meal"].state is IntakeEventState.PLANNED and saved["meal"].meal_time == AT
    assert saved["local"].hour == 14 and saved["commit"] is False
    assert (saved["insulin"], saved["pen"], saved["units"], saved["zone"]) == (True, 3, 6.0, zone)


def test_the_bolt_never_chooses_a_waiting_meal_by_itself(monkeypatch, app_config):
    from DayBetes_food.services import intake_event as service

    monkeypatch.setattr(service, "list_waiting_meals", lambda *a: [_meal(5)])
    for raw in ("", "9", "x"):
        with pytest.raises(ValidationError):
            service.chosen_waiting_meal(None, 1, raw)
    assert service.chosen_waiting_meal(None, 1, SEPARATE_MEAL_VALUE) is None
    assert service.chosen_waiting_meal(None, 1, "5") == 5
    monkeypatch.setattr(service, "list_waiting_meals", lambda *a: [])
    assert service.chosen_waiting_meal(None, 1, "") is None


def test_a_meal_filled_in_meanwhile_is_not_waiting(monkeypatch, app_config):
    from DayBetes_food.services import intake_event as service

    monkeypatch.setattr(service, "get_planned_intake_event", lambda c, u, e, lock: e)
    monkeypatch.setattr(service, "get_intake_event", lambda *a: _meal())
    monkeypatch.setattr(service, "list_portions_by_event", lambda *a: [])
    assert service.lock_waiting_meal(None, 1, 5).id == 5
    monkeypatch.setattr(service, "list_portions_by_event", lambda *a: ["a food"])
    with pytest.raises(ConflictError):
        service.lock_waiting_meal(None, 1, 5)


def test_a_rough_waiting_meal_is_confirmed_before_its_injection(monkeypatch, app_config):
    from DayBetes_food.services import intake_event as service

    steps = []
    monkeypatch.setattr(service, "lock_waiting_meal", lambda *a: steps.append("lock"))
    monkeypatch.setattr(service, "confirm_as_rough_intake_event", lambda *a, commit: steps.append("confirm"))
    monkeypatch.setattr(service, "create_injection_for_event", lambda *a, **k: steps.append("injection"))
    service.log_waiting_meal_as_rough(None, 5, RoughMealCreate(1, AT, MealType.LUNCH, 40.0, None, None, False))
    assert steps == ["lock", "confirm", "injection"]


@pytest.mark.parametrize("keep", [True, False])
def test_deleting_the_meal_keeps_its_injection_only_if_asked(monkeypatch, app_config, keep):
    from DayBetes_food.services import intake_event as service

    steps = []
    monkeypatch.setattr(service, "get_planned_intake_event", lambda *a, **k: 5)
    monkeypatch.setattr(service, "list_portions_by_event", lambda *a: [])
    monkeypatch.setattr(service, "return_to_fridge", lambda *a: None)
    monkeypatch.setattr(service, "create_injection_for_event", lambda *a, **k: steps.append("injection"))
    monkeypatch.setattr(service, "delete_intake_event", lambda *a, **k: steps.append("delete"))
    service.delete_planned_event(None, 1, 5, keep_injection=keep)
    assert steps == (["injection", "delete"] if keep else ["delete"])


def test_the_question_comes_unanswered_and_names_where_it_goes(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.rescue import RescueBody, WaitingMealQuestion

    html = to_xml(RescueBody("2026-06-01", "14:20", [], waiting=[_meal()]))
    # One in each form: hidden on Rescue, shown on Rough, whose button waits.
    assert html.count("data-waiting-question") == 2 and "checked" not in html.split("data-waiting-question")[1].split("</form>")[0].replace("peer-checked", "")
    assert "Add to Lunch · " in html and "6 U" in html and "Separate meal" in html
    assert WaitingMealQuestion([]) is None
    plain = to_xml(RescueBody("2026-06-01", "14:20", []))
    assert "data-waiting-question" not in plain


def test_deleting_a_meal_with_injection_asks_what_to_do_with_it(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.cart.cart_components import DeleteMealModal

    html = to_xml(DeleteMealModal(_meal()))
    assert "injection of 6 U" in html and "Keep injection" in html and "Delete both" in html
    html = to_xml(DeleteMealModal(_meal(insulin_units=None, injection_zone=None)))
    assert "Keep injection" not in html and "Are you sure" in html


def test_undoing_the_deletion_takes_away_the_injection_it_kept(monkeypatch, app_config):
    from DayBetes_food.services import undo as service

    deleted = []
    monkeypatch.setattr(service, "_execute_query", lambda c, query, params, commit: deleted.append((query, params)))
    # A meal that had no injections is not a reason to delete any.
    none_before = {"table": "insulin_injections", "column": "intake_event_id", "values": [5], "rows": []}
    service._restore(None, [none_before])
    assert deleted == []
    service._restore(None, [none_before, service.created_injection(9)])
    assert len(deleted) == 1
    assert deleted[0][0].startswith("DELETE FROM insulin_injections") and deleted[0][1] == {"values": [9]}
