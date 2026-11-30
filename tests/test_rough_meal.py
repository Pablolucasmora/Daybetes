"""The meal without detail (study_conventions.md §6.3, frontend_conventions.md
§9.6 and §9.14): its payload, its tri-state flags, its form and its history
row. No database: the queries are faked."""

import os
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from DayBetes_food.domain.constants import MealType
from DayBetes_food.domain.intake_event import ROUGH_CARBS_MAX_G, RoughMealCreate
from DayBetes_food.errors import ValidationError


@pytest.fixture
def app_config(monkeypatch):
    """routes/ and services/ read the configuration on import: placeholders
    where it is missing (CI), never a connection."""
    if not os.getenv("DATABASE_URL"):
        monkeypatch.setenv("DATABASE_URL", "postgresql://unused@localhost/unused")
        monkeypatch.setenv("DB_INIT_ON_STARTUP", "false")
    for name in ("AUTH_TOKEN_PEPPER", "PASSWORD_PEPPER"):
        if not os.getenv(name):
            monkeypatch.setenv(name, "unused-in-this-test")


def _payload(**fields):
    values = dict(
        user_id=1,
        meal_time=datetime(2026, 11, 28, 17, 0, tzinfo=timezone.utc),
        meal_type=MealType.AFTERNOON_SNACK,
        rough_carbs=40.0,
        rough_high_fat=None,
        rough_high_protein=None,
        insulin=False,
    )
    values.update(fields)
    return RoughMealCreate(**values)


def test_unknown_carbs_are_allowed_and_zero_is_a_value():
    assert _payload(rough_carbs=None).rough_carbs is None
    assert _payload(rough_carbs=0.0).rough_carbs == 0.0


@pytest.mark.parametrize("carbs", [-1.0, ROUGH_CARBS_MAX_G + 1, float("nan")])
def test_carbs_out_of_range_are_rejected(carbs):
    with pytest.raises(ValidationError):
        _payload(rough_carbs=carbs)


def test_a_tri_state_flag_keeps_not_given_apart_from_no(app_config):
    from DayBetes_food.routes.food.helpers import _parse_optional_flag

    assert _parse_optional_flag("") is None
    assert _parse_optional_flag(None) is None
    assert _parse_optional_flag("true") is True
    assert _parse_optional_flag("false") is False
    with pytest.raises(ValidationError):
        _parse_optional_flag("maybe")


def test_the_rough_meal_reuses_the_default_rapid_pen_and_creates_its_injection(app_config, monkeypatch):
    """Insulin goes through the automatic injection of any meal (measurement §8.2)."""
    from DayBetes_food.services import intake_event as service

    calls = []
    monkeypatch.setattr(service, "create_rough_intake_event", lambda conn, payload, commit: calls.append(("create", payload.insulin)) or 7)
    monkeypatch.setattr(
        service,
        "create_injection_for_event",
        lambda conn, user_id, intake_event_id, commit: calls.append(("injection", intake_event_id)),
    )
    assert service.log_rough_meal(object(), _payload(insulin=True)) == 7
    assert calls == [("create", True), ("injection", 7)]


def test_the_pop_up_opens_on_the_rough_tab_with_the_rescue_form_behind(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.rescue import RescueBody

    html = to_xml(RescueBody("2026-11-28", "17:00", [], rough=True))
    assert 'id="rough_form"' in html
    assert 'id="rescue_form"' in html
    assert 'class="flex flex-col gap-3 hidden" id="rescue_form"' in html or 'id="rescue_form" class="flex flex-col gap-3 hidden"' in html
    # Both flags start as "not given", never as "no": the "—" radio is the checked one.
    assert html.count('value="" checked') == 2
    # The ruler only writes the field: it has no name, so it is never sent.
    assert 'id="rough_carbs_range"' in html
    assert 'name="rough_carbs_range"' not in html


def _rough_meal(carbs):
    event = SimpleNamespace(
        id=3,
        name=None,
        meal_type=None,
        is_rough=True,
        rough_carbs=carbs,
        meal_time=datetime(2026, 11, 28, 2, 0, tzinfo=timezone.utc),
        timezone_at_event="Europe/Madrid",
    )
    return SimpleNamespace(event=event, plates=[], portions=[], totals={"carbs": None})


def test_a_rough_meal_in_the_history_shows_its_guess_and_opens_its_detail(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.history.history_page import MealRow, meal_name, rough_carbs_text

    meal = _rough_meal(40.0)
    assert meal_name(meal) == "Rough meal"
    assert rough_carbs_text(meal.event) == "≈ 40 g"
    assert rough_carbs_text(_rough_meal(None).event) == "≈ ?"
    html = to_xml(MealRow(meal))
    assert "Rough" in html
    # Its row opens its own detail, to correct it (frontend §9.14, 2026-11-30).
    assert 'hx-get="/history/event/' in html
