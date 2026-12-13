"""Which meal each rapid dose belongs to (study_conventions.md §4.7) and how the
day list and the card of the probable meals show it. Invented data."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from DayBetes_food.domain.constants import InsulinType, MealGuessAnswer, MealType
from DayBetes_food.domain.meal_doses import MealDose, likely_meal, meal_of_dose
from DayBetes_food.domain.meal_guess import DEFAULT_RULE

DAY = datetime(2026, 6, 1, tzinfo=timezone.utc)
MADRID = ZoneInfo("Europe/Madrid")


def at(hour: int, minute: int = 0) -> datetime:
    return DAY + timedelta(hours=hour, minutes=minute)


LUNCH, SNACK = (1, at(14)), (2, at(16))


@pytest.mark.parametrize(
    "dose_at, glucose, meal_id, is_late, is_correction",
    [
        (at(13, 45), 120, 1, False, False),  # before it
        (at(15), 220, 1, False, False),  # 60 min after: still its bolus, also high
        (at(15, 1), 120, 2, False, False),  # 59 min before the next one
        (at(18), 140, 2, True, False),  # of the last meal, not of the first
        (at(18), 141, 2, True, True),
        (at(18), None, 2, True, False),  # without a reading it is not called a correction
        (at(22), 150, 2, True, True),  # 6 h
    ],
)
def test_the_first_rule_that_fits_gives_the_meal(dose_at, glucose, meal_id, is_late, is_correction):
    found = meal_of_dose(dose_at, glucose, [LUNCH, SNACK])
    assert (found.meal_id, found.is_late, found.is_correction) == (meal_id, is_late, is_correction)


def test_a_dose_far_from_every_meal_has_none():
    assert meal_of_dose(at(22, 1), 120, [LUNCH, SNACK]) is None
    assert meal_of_dose(at(12, 59), 120, [LUNCH, SNACK]) is None


def test_the_meal_it_was_logged_with_wins():
    assert meal_of_dose(at(16), 120, [LUNCH, SNACK], linked_id=1).meal_id == 1
    # The user said which meal it was for, so it is not called a correction.
    assert not meal_of_dose(at(18), 250, [LUNCH, SNACK], linked_id=1).is_correction
    # A link to a meal that is not there any more does not count.
    assert meal_of_dose(at(16), 120, [LUNCH, SNACK], linked_id=9).meal_id == 2


@pytest.mark.parametrize("dose_at, proposed", [(at(13), 1), (at(15, 1), 2), (at(17), 2), (at(17, 1), None), (at(12, 59), None)])
def test_only_a_meal_within_the_hour_is_proposed(dose_at, proposed):
    assert likely_meal(dose_at, [LUNCH, SNACK]) == proposed


def _injection(hour, minute=0, **fields):
    from DayBetes_food.services.glucose import DayInjection

    values = dict(
        at=at(hour, minute), insulin_type=InsulinType.RAPID, units=2.0, from_pen=True, app_id=None, pen_id=1,
        doubtful=False, awaiting=False,
    )
    return DayInjection(**{**values, **fields})


def _joined(monkeypatch, injections, meals, open_times=(), confirmed=(), glucose=None, in_cart=()):
    from DayBetes_food.services import meal_doses as service
    from DayBetes_food.services.meal_guess import OpenGuesses

    events = [SimpleNamespace(id=i, meal_time=when, meal_type=kind) for i, when, kind in meals]
    monkeypatch.setattr(service, "list_consumed_intake_events_between", lambda *a: events)
    monkeypatch.setattr(service, "list_planned_intake_events", lambda *a: [SimpleNamespace(id=i) for i in in_cart])
    monkeypatch.setattr(
        service, "load_open_guesses", lambda *a: OpenGuesses(frozenset(open_times), frozenset(confirmed), glucose or {})
    )
    return [i.meal.meal_id if i.meal else None for i in service._join(None, 1, injections, timezone.utc)]


def test_on_an_unlogged_day_a_probable_meal_keeps_its_doses(monkeypatch):
    doses = [_injection(9), _injection(11), _injection(13), _injection(14)]
    breakfast = [(1, at(9), MealType.BREAKFAST)]
    # 13:00 is probably another meal, so neither it nor the one after are of the breakfast.
    assert _joined(monkeypatch, doses, breakfast, open_times=[at(13)], confirmed=[1]) == [1, 1, None, None]
    assert _joined(monkeypatch, doses, breakfast, confirmed=[1]) == [1, 1, 1, 1]


def test_on_a_logged_day_the_probable_meals_do_not_count(monkeypatch):
    meals = [(1, at(9), MealType.BREAKFAST), (2, at(20), MealType.DINNER)]
    assert _joined(monkeypatch, [_injection(13)], meals, open_times=[at(13)]) == [1]


def test_a_rescue_basal_and_an_unanswered_check_join_nothing(monkeypatch):
    assert _joined(monkeypatch, [_injection(9)], [(1, at(9), MealType.RESCUE)]) == [None]
    others = [_injection(9, insulin_type=InsulinType.BASAL), _injection(9, awaiting=True)]
    assert _joined(monkeypatch, others, [(1, at(9), MealType.BREAKFAST)]) == [None, None]


def test_a_dose_logged_without_a_meal_is_a_correction(monkeypatch, app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.glucose_chart import _injection_row

    meals = [(1, at(9), MealType.BREAKFAST)]
    logged = _injection(9, app_id=3)
    assert _joined(monkeypatch, [logged], meals) == [None]
    assert "correction" in to_xml(_injection_row(logged))
    # Not asked: one only in the pen, or of a meal deleted later, follows the rule.
    assert _joined(monkeypatch, [_injection(9), _injection(9, app_id=3, event_id=8)], meals) == [1, 1]
    assert "correction" not in to_xml(_injection_row(_injection(9, app_id=3, insulin_type=InsulinType.BASAL)))


def test_a_dose_for_a_meal_in_the_cart_is_not_joined_by_time(monkeypatch, app_config):
    """Frontend §9.9, decision of the user of 2026-12-14."""
    from fasthtml.common import to_xml

    from DayBetes_food.components.glucose_chart import _injection_row
    from DayBetes_food.services import meal_doses as service

    meals = [(1, at(9), MealType.BREAKFAST)]
    dessert = _injection(9, 30, app_id=3, event_id=8)
    assert _joined(monkeypatch, [dessert], meals, in_cart=[8]) == [None]
    joined = service._join(None, 1, [dessert], timezone.utc)[0]
    assert joined.in_cart and "for a meal in the cart" in to_xml(_injection_row(joined))
    # Also on a day with no meal eaten yet.
    assert _joined(monkeypatch, [dessert], [], in_cart=[8]) == [None]
    assert service._join(None, 1, [dessert], timezone.utc)[0].in_cart
    # Once the meal is deleted from the cart, the dose has no meal: a correction.
    assert "correction" in to_xml(_injection_row(_injection(9, app_id=3, event_id=None)))


def _event(event_id, when, kind=MealType.LUNCH, user_state="consumed", deleted_at=None):
    from DayBetes_food.domain.constants import IntakeEventState

    return SimpleNamespace(
        id=event_id, meal_time=when, meal_type=kind, name=None, state=IntakeEventState(user_state), deleted_at=deleted_at
    )


def test_the_meals_to_choose_keep_the_one_it_has(monkeypatch):
    from DayBetes_food.services import meal_doses as service

    near = [_event(1, at(14)), _event(2, at(15), MealType.RESCUE)]
    monkeypatch.setattr(service, "list_consumed_intake_events_between", lambda *a: near)
    monkeypatch.setattr(service, "list_planned_intake_events", lambda *a: [])
    monkeypatch.setattr(service, "get_intake_event", lambda c, u, event_id: _event(event_id, at(1)))
    meals, proposed = service.meals_for_dose(None, 1, at(14, 30), MADRID)
    assert [m.id for m in meals] == [1] and proposed == 1
    assert [m.id for m in service.meals_for_dose(None, 1, at(14, 30), MADRID, keep_id=9)[0]] == [1, 9]


def test_only_an_eaten_or_cart_meal_of_the_user_can_be_chosen(monkeypatch):
    from DayBetes_food.errors import ValidationError
    from DayBetes_food.services import meal_doses as service

    for found in (None, _event(1, at(14), deleted_at=at(15))):
        monkeypatch.setattr(service, "get_intake_event", lambda *a: found)
        with pytest.raises(ValidationError):
            service.check_dose_meal(None, 1, 1)
    monkeypatch.setattr(service, "get_intake_event", lambda *a: _event(1, at(14), user_state="planned"))
    service.check_dose_meal(None, 1, 1)


def test_the_meals_in_the_cart_are_offered_whatever_their_time(monkeypatch, app_config):
    """Frontend §9.9, decision of the user of 2026-12-14."""
    from fasthtml.common import to_xml

    from DayBetes_food.components.injection_meal import InjectionMealSelect
    from DayBetes_food.services import meal_doses as service

    eaten = [_event(1, at(13))]
    cart = [_event(5, at(14, 20), user_state="planned"), _event(6, at(20), MealType.DINNER, user_state="planned")]
    monkeypatch.setattr(service, "list_consumed_intake_events_between", lambda *a: eaten)
    monkeypatch.setattr(service, "list_planned_intake_events", lambda *a: cart)
    meals, proposed = service.meals_for_dose(None, 1, at(14), MADRID)
    # The latest first; the dinner at 20:00 is listed though it is far.
    assert [m.id for m in meals] == [6, 5, 1] and proposed == 5
    html = to_xml(InjectionMealSelect("m", meals, proposed, meals[0].at.date(), is_chosen=False))
    assert "Lunch · in cart" in html and "Dinner · in cart" in html


def test_the_list_of_meals_ends_with_the_correction(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.injection_meal import InjectionMealSelect
    from DayBetes_food.services.meal_doses import MealChoice

    html = to_xml(InjectionMealSelect("m", [MealChoice(4, at(14), "Lunch")], None, DAY.date(), is_chosen=True))
    assert "14:00 · Lunch" in html and html.index("Lunch") < html.index("No meal · correction")
    assert 'value="" selected' in html


def test_a_new_meal_is_only_offered_when_logging(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.injection_meal import InjectionMealSelect

    assert "New meal" not in to_xml(InjectionMealSelect("m", [], None, DAY.date(), is_chosen=True))
    html = to_xml(InjectionMealSelect("m", [], None, DAY.date(), is_chosen=True, can_create=True, is_new=True))
    assert 'value="new" selected' in html and 'value="" selected' not in html


def test_an_injection_creates_its_meal_once_and_at_its_time(monkeypatch, app_config):
    from DayBetes_food.domain.insulin import InsulinInjectionCreate
    from DayBetes_food.services import meal_doses as service

    saved = {}
    monkeypatch.setattr(service, "meal_type_for_time", lambda c, u, local: saved.update(local=local) or MealType.LUNCH)
    monkeypatch.setattr(service, "create_rough_intake_event", lambda c, meal, commit: saved.update(meal=meal) or 7)
    monkeypatch.setattr(service, "create_insulin_injection", lambda c, dose, commit: saved.update(dose=dose))
    payload = InsulinInjectionCreate(1, InsulinType.RAPID, at(12), "Europe/Madrid", insulin_pen_id=1)
    assert service.log_injection_with_new_meal(None, payload) == 7
    assert saved["dose"].intake_event_id == 7 and saved["local"].hour == 14
    assert saved["meal"].meal_time == at(12) and saved["meal"].insulin and saved["meal"].rough_carbs is None


def test_only_a_meal_without_detail_offers_rough_carbs_in_food(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.food_list import EatenMealBar

    event = SimpleNamespace(id=7, name=None, meal_type=MealType.LUNCH, meal_time=at(12), is_rough=True)
    assert "Only rough carbs" in to_xml(EatenMealBar(event))
    event.is_rough = False
    assert "Only rough carbs" not in to_xml(EatenMealBar(event))


def test_the_day_list_draws_the_doses_inside_their_meal_and_still_counts_them(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.glucose_chart import DoseLine, day_list

    meal = SimpleNamespace(event=SimpleNamespace(id=1))
    own = _injection(11, 18, meal=MealDose(1, 138, True, True))
    loose = _injection(12)
    day = SimpleNamespace(injections=[own, loose], workouts=[], glucometer=[], sensors=[], readings=[])
    day = _FillMissing(day)
    html = to_xml(day_list([meal], day, at(12), lambda m, doses: DoseLine(doses[0]), lambda m: at(9)))
    assert "2 h 18 after · correction" in html
    assert "1 meal" in html and "2 doses" in html
    assert html.count("pen only") == 1


class _FillMissing:
    """A day with only what the test gives; everything else of it is empty."""

    def __init__(self, given):
        self._given = given

    def __getattr__(self, name):
        return getattr(self._given, name, [])


def _card(*items):
    from DayBetes_food.services.meal_guess import GuessCard

    return GuessCard(date(2026, 6, 1), list(items), False, DEFAULT_RULE, None, [])


def test_the_card_names_the_probable_meal_and_opens_a_confirmed_one(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.history.meal_guess import MealGuessCard, MealGuessModals
    from DayBetes_food.services.meal_guess import GuessItem

    asked = GuessItem(at(9), at(9), 4.0, 151, meal_type=MealType.BREAKFAST)
    html = to_xml(MealGuessCard(_card(asked)))
    assert "Breakfast?" in html and "4 U · 151 mg/dL" in html
    assert 'aria-label="Yes, I ate around 09:00"' in html and 'aria-label="No, I did not eat around 09:00"' in html

    yes = next(answer for answer in MealGuessAnswer if answer is not MealGuessAnswer.NOT_MEAL)
    confirmed = replace(asked, answer=yes, answer_id=5, event_id=7, can_undo=True)
    html = to_xml(MealGuessCard(_card(confirmed)))
    assert "Meals confirmed" in html and 'hx-get="/history/event/7"' in html and "Add detail" in html
    assert MealGuessModals(None) is None


def test_a_skipped_day_leaves_a_line_to_ask_again_and_no_unusual_day(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.history.meal_guess import MealGuessCard
    from DayBetes_food.services.meal_guess import GuessItem

    asked = GuessItem(at(9), at(9), 4.0, 151, meal_type=MealType.BREAKFAST)
    html = to_xml(MealGuessCard(_card(asked))).replace("&quot;", '"')
    assert "Skip day" in html and "Unusual day" not in html
    skipped = replace(_card(), skipped=True)
    assert not skipped.open_items
    html = to_xml(MealGuessCard(skipped)).replace("&quot;", '"')
    assert "Ask again" in html and '"skip": "no"' in html and "Breakfast?" not in html


def test_every_past_day_can_be_skipped(app_config):
    """Skip day also with everything answered and on a day without a card (§9.26)."""
    from fasthtml.common import to_xml

    from DayBetes_food.components.history.meal_guess import MealGuessCard, MealGuessModals
    from DayBetes_food.domain.meal_guess import DaySkip
    from DayBetes_food.services.meal_guess import GuessItem

    yes = next(answer for answer in MealGuessAnswer if answer is not MealGuessAnswer.NOT_MEAL)
    answered = GuessItem(at(9), at(9), 4.0, 151, meal_type=MealType.BREAKFAST, answer=yes, answer_id=5, event_id=7)
    html = to_xml(MealGuessCard(_card(answered))).replace("&quot;", '"')
    assert "Meals confirmed" in html and "Skip day" in html and "How?" in html

    bare = DaySkip(date(2026, 6, 1), skipped=False)
    html = to_xml(MealGuessCard(bare)).replace("&quot;", '"')
    assert "Skip day" in html and '"skip": "yes"' in html and "2026-06-01" in html
    assert MealGuessModals(bare) is None
    html = to_xml(MealGuessCard(DaySkip(date(2026, 6, 1), skipped=True))).replace("&quot;", '"')
    assert "Ask again" in html and '"skip": "no"' in html


def test_a_meal_without_food_shows_its_guess_instead_of_zero_carbs(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.cart.cart_components import RoughSummary

    assert "≈ 40" in to_xml(RoughSummary(SimpleNamespace(id=7, rough_carbs=40.0)))
    html = to_xml(RoughSummary(SimpleNamespace(id=7, rough_carbs=None)))
    assert "≈ ?" in html and "/food?eaten_meal=7" in html


def test_the_rough_form_of_the_history_has_the_meal_and_its_doses(app_config):
    from fasthtml.common import to_xml

    from DayBetes_food.components.food.rescue import RoughForm

    html = to_xml(RoughForm("2026-06-01", "09:00", hidden=False, event_id=7, title="Breakfast", doses=["One dose"]))
    assert "Breakfast" in html and "One dose" in html and 'hx-post="/history/rough/7"' in html
    assert 'name="meal_date"' in html and 'name="meal_hour"' in html and 'name="insulin"' not in html
    # The pop-up keeps its insulin checkbox.
    assert 'name="insulin"' in to_xml(RoughForm("2026-06-01", "09:00"))
