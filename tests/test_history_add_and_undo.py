"""Adding to an eaten meal, correcting a meal without detail and undoing the
last change (frontend_conventions.md §9.14 and §9.17, code_conventions.md
§11.2.14, study_conventions.md §6.3). No database: the queries are faked."""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from DayBetes_food.domain.constants import IntakeEventState, MealType
from DayBetes_food.errors import NotFoundError, ValidationError


def _event(state=IntakeEventState.CONSUMED, **fields):
    base = dict(
        id=765, state=state, name=None, meal_type=MealType.LUNCH,
        meal_time=datetime(2026, 11, 28, 13, 0, tzinfo=timezone.utc), is_rough=False,
    )
    return SimpleNamespace(**{**base, **fields})


def test_only_an_explicit_eaten_meal_is_a_past_meal(monkeypatch):
    from DayBetes_food.services import eaten_meal

    monkeypatch.setattr(eaten_meal, "get_intake_event", lambda c, u, event_id: _event(id=event_id))
    monkeypatch.setattr(eaten_meal, "resolve_target_event", lambda c, u, event_id: (event_id or 900, event_id is None))
    # The history mode's selector says so.
    assert eaten_meal.resolve_add_target(None, 7, "", "765") == (765, False, True)
    # The usual selector never reaches an eaten meal: it goes the planned way.
    assert eaten_meal.resolve_add_target(None, 7, "765", "") == (765, False, False)
    assert eaten_meal.resolve_add_target(None, 7, "", "") == (900, True, False)


def test_a_planned_or_missing_meal_is_not_in_the_history(monkeypatch):
    from DayBetes_food.services import eaten_meal

    monkeypatch.setattr(eaten_meal, "get_intake_event", lambda c, u, event_id: _event(state=IntakeEventState.PLANNED))
    with pytest.raises(NotFoundError):
        eaten_meal.resolve_add_target(None, 7, "", "765")
    monkeypatch.setattr(eaten_meal, "get_intake_event", lambda c, u, event_id: None)
    assert eaten_meal.eaten_meal_from_cookie(None, 7, "765") is None
    assert eaten_meal.eaten_meal_from_cookie(None, 7, "x") is None


def test_adding_to_an_eaten_meal_details_it_and_recomputes_it(monkeypatch):
    from DayBetes_food.services import eaten_meal

    calls = []
    monkeypatch.setattr(eaten_meal, "detail_rough_intake_event", lambda c, u, e: calls.append(("detail", e)))
    monkeypatch.setattr(eaten_meal, "resync_consumed_snapshot", lambda c, u, e: calls.append(("resync", e)))
    eaten_meal.after_eaten_add(None, 7, 765)
    assert calls == [("detail", 765), ("resync", 765)]


def test_a_past_meal_sends_nothing_to_the_fridge():
    from DayBetes_food.services.eaten_meal import reject_leftovers_in_eaten_meal

    reject_leftovers_in_eaten_meal(True, False)
    reject_leftovers_in_eaten_meal(False, True)
    with pytest.raises(ValidationError):
        reject_leftovers_in_eaten_meal(True, True)


def test_the_meal_selector_of_the_history_mode_names_its_field_apart(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_list import MealSelector

    html = to_xml(MealSelector([_event()]))
    assert 'name="eaten_event_id"' in html and "Adding to" in html and "Lunch · 28 Nov" in html
    assert "New Meal" not in html
    planned = to_xml(MealSelector([_event(state=IntakeEventState.PLANNED)]))
    assert 'name="intake_event_id"' in planned and "Adding to" not in planned


def test_the_rough_form_of_the_history_is_filled_in_without_insulin(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.rescue import RoughForm

    html = to_xml(RoughForm("2026-11-28", "13:00", hidden=False, carbs=40, high_fat=True, event_id=765))
    assert 'hx-post="/history/rough/765"' in html and 'value="40"' in html
    assert 'name="insulin"' not in html and ">Save<" in html
    assert 'name="insulin"' in to_xml(RoughForm("2026-11-28", "13:00"))


def test_the_bolt_of_the_history_mode_adds_to_that_meal(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.rescue import RescueBody
    from DayBetes_food.routes.food.adding import _eaten_target

    rough = _event(is_rough=True, rough_carbs=40, rough_high_fat=None, rough_high_protein=None)
    html = to_xml(RescueBody("2026-12-10", "20:00", [], target=_eaten_target(rough, "12")))
    assert "Lunch · 28 Nov" in html and "Add to meal" in html
    assert 'name="eaten_event_id" value="765"' in html and 'name="plate_id" value="12"' in html
    # The meal has its own type and time; its guess is corrected, not logged again.
    assert 'name="meal_type"' not in html and 'name="insulin"' not in html
    assert 'hx-post="/history/rough/765"' in html and "/food/rescue/rough" not in html
    # A meal with foods has no guess to correct.
    detailed = to_xml(RescueBody("2026-12-10", "20:00", [], target=_eaten_target(_event(), "")))
    assert 'data-rescue-tab="rough"' not in detailed and "rough_form" not in detailed
    # Anywhere else it still logs a meal of its own.
    alone = to_xml(RescueBody("2026-12-10", "20:00", []))
    assert 'name="meal_type"' in alone and "eaten_event_id" not in alone and "/food/rescue/rough" in alone


def test_the_rough_form_is_parsed_once_for_both_places():
    from DayBetes_food.routes.food.helpers import parse_rough_form

    rough = parse_rough_form({"rough_carbs": "45", "rough_high_fat": "true", "meal_hour": "13:30", "meal_date": "2026-11-28"})
    assert (rough.carbs, rough.high_fat, rough.high_protein, rough.insulin) == (45.0, True, None, False)
    for bad in ({"rough_carbs": "2000", "meal_hour": "13:30", "meal_date": "2026-11-28"},
                {"rough_carbs": "40", "meal_hour": "", "meal_date": "2026-11-28"}):
        with pytest.raises(ValidationError):
            parse_rough_form(bad)


def test_undo_scopes_are_a_closed_list():
    from DayBetes_food.services.undo import Scope, food_scopes

    Scope("portion_detail", "intake_event_id", (1,))
    with pytest.raises(ValueError):
        Scope("users", "id", (1,))
    assert [(s.table, s.column) for s in food_scopes("catalog", 3)] == [("catalog", "id"), ("user_favorites", "catalog_id")]


def test_a_change_that_changed_nothing_is_not_undone():
    from DayBetes_food.services.undo import same_state

    before = [{"table": "portion_detail", "column": "intake_event_id", "values": [1],
               "rows": [{"id": 5, "amount": 60, "updated_at": "a"}]}]
    rewritten = [{**before[0], "rows": [{"id": 5, "amount": 60, "updated_at": "b"}]}]
    changed = [{**before[0], "rows": [{"id": 5, "amount": 90, "updated_at": "b"}]}]
    assert same_state(before, rewritten)
    assert not same_state(before, changed)


def test_undo_is_asked_only_for_changes_that_can_be_undone():
    from types import SimpleNamespace as NS

    from DayBetes_food.routes.undo_routes import _is_candidate

    def request(path, method="POST"):
        return NS(method=method, url=NS(path=path))

    for path in ("/cart/portion/3/delete", "/cart/plate/4/delete", "/cart/event/5/meal_hour",
                 "/history/rough/6", "/history/rough/6/delete", "/settings/injections/7/update",
                 "/food/archive/catalog/8"):
        assert _is_candidate(request(path)), path
    for path in ("/food/log/catalog/1", "/history", "/settings/injections"):
        assert not _is_candidate(request(path)), path
    assert not _is_candidate(request("/cart/portion/3/delete", "GET"))
