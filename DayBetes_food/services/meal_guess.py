"""The probable meals of a day without logged meals: what is asked, the answers
and the rule learned from them (study_conventions.md §4.6, code_conventions.md
§11.2.19, frontend_conventions.md §9.26). The route owns the connection; the
rule and its calibration are in domain/meal_guess.py."""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from DayBetes_food.database.queries import list_consumed_intake_events_between
from DayBetes_food.database.queries.health import lock_user
from DayBetes_food.database.queries.intake_event import archive_intake_event, create_rough_intake_event
from DayBetes_food.database.queries.meal_guess import (
    GuessDay,
    RuleVersion,
    StoredAnswer,
    create_meal_rule_version,
    delete_meal_guess_answer,
    get_free_rapid_injection,
    get_meal_guess_answer,
    link_injection_to_meal,
    list_meal_guess_answers,
    list_meal_guess_days,
    list_meal_rule_versions,
    revert_meal_rule_version,
    save_meal_guess_answer,
    set_meal_guess_day,
)
from DayBetes_food.database.queries.study_log import list_unusual_days
from DayBetes_food.domain import meal_guess as rules
from DayBetes_food.domain.constants import InsulinType, MealGuessAnswer, MealType
from DayBetes_food.domain.glucose import PEN_MATCH_TOLERANCE
from DayBetes_food.domain.intake_event import RoughMealCreate
from DayBetes_food.domain.meal_guess import (
    DEFAULT_RULE,
    NOT_A_DAY_MEAL,
    Calibration,
    DaySkip,
    MealRule,
    PossibleTime,
    RapidDose,
    TeachingDay,
    calibrate,
    glucose_at,
    near,
    possible_times,
    probable_meals,
)
from DayBetes_food.domain.zones import ZoneTimeline
from DayBetes_food.errors import ConflictError, NotFoundError
from DayBetes_food.services.glucose import (
    DayInjection,
    ReadingsWindow,
    day_bounds,
    historic_points,
    load_injections,
    load_meals,
    readings_between,
)
from DayBetes_food.services.health import rebuild_pen_injections, user_timeline
from DayBetes_food.services.intake_event import log_rough_meal, meal_type_for_time
from DayBetes_food.time_utils import utc_now

_DAY = timedelta(days=1)


@dataclass(frozen=True)
class GuessItem:
    """A row of the card: a dose asked about, or an answer already given."""

    at: datetime  # local
    dose_at: datetime | None
    units: float | None
    glucose: int | None = None
    answer: MealGuessAnswer | None = None  # None: still open
    answer_id: int | None = None
    event_id: int | None = None
    can_undo: bool = False
    meal_type: MealType | None = None  # its meal's, else the one of the user's slots


@dataclass(frozen=True)
class OpenGuesses:
    """What joining the doses to their meals needs to know (services/meal_doses.py)."""

    open_times: frozenset[datetime]  # probable meals not answered
    confirmed_ids: frozenset[int]  # the meals made from an answer
    glucose: dict[datetime, int | None]  # of each dose


@dataclass(frozen=True)
class GuessCard:
    day: date
    items: list[GuessItem]
    is_odd: bool
    rule: MealRule
    learned: RuleVersion | None  # None: still the general limits
    other_times: list[PossibleTime]  # local; to add a meal with one tap, not asked about
    skipped: bool = False  # the user said not to ask: only "Ask again" is drawn

    @property
    def open_items(self) -> list[GuessItem]:
        return [item for item in self.items if item.answer is None]


# --- The rule in use --------------------------------------------------------------


def _current_version(versions: list[RuleVersion]) -> RuleVersion | None:
    return next((version for version in versions if version.reverted_at is None), None)


def _rule_of(version: RuleVersion | None) -> MealRule:
    return version.rule if version else DEFAULT_RULE


# --- What is asked ----------------------------------------------------------------


def _rapid(injections: list[DayInjection]) -> list[DayInjection]:
    return [i for i in injections if i.insulin_type is InsulinType.RAPID and not i.awaiting]


def _load_doses(
    connection, user_id: int, start: datetime, end: datetime, zone: ZoneInfo, window: ReadingsWindow | None = None
) -> tuple[list[RapidDose], list[tuple[datetime, int]]]:
    """The rapid doses with their glucose, the earliest first, and the line of
    the sensor. Both empty without any dose."""
    injections = _rapid(load_injections(connection, user_id, start, end, zone))
    if not injections:
        return [], []
    points = historic_points(readings_between(connection, user_id, start - rules.READING_MAX_AGE, end, window))
    return [RapidDose(i.at, i.units or 0.0, glucose_at(points, i.at)) for i in injections], points


def _asked_days(today: date) -> list[date]:
    """Yesterday first. Not today: it may still be logged."""
    return [today - _DAY * back for back in range(1, rules.GUESS_WINDOW_DAYS + 1)]


def _cards(
    connection, user_id: int, days: list[date], fallback: ZoneInfo, window: ReadingsWindow | None = None
) -> list[GuessCard]:
    """The card of each of those days that has one, in their order."""
    timeline = user_timeline(connection, user_id, fallback.key)
    zones = {day: ZoneInfo(timeline.zone_of_day(day)) for day in days}
    bounds = {day: day_bounds(day, zones[day]) for day in days}
    start, end = min(b[0] for b in bounds.values()), max(b[1] for b in bounds.values())
    # A day before: the rule looks back to the previous dose. A bit after: a rise
    # that starts at the end of the day is seen in the next one.
    doses, points = _load_doses(connection, user_id, start - _DAY, end + rules.RISE_WINDOW, fallback, window)
    if not doses:
        return []
    marks = list_meal_guess_days(connection, user_id, min(days), max(days))
    answers = list_meal_guess_answers(connection, user_id, start, end)
    from_card = {a.event_id for a in answers if a.event_id is not None}
    # A rescue or a drink is not a meal of the day, but it explains a rise.
    eaten = list_consumed_intake_events_between(connection, user_id, start - _DAY, end)
    events = [e for e in eaten if e.meal_time >= start and e.meal_type not in NOT_A_DAY_MEAL]
    version = _current_version(list_meal_rule_versions(connection, user_id))
    rule = _rule_of(version)
    guesses = probable_meals(doses, rule)
    glucose = {dose.at: dose.glucose for dose in doses}

    cards = []
    for day in days:
        mark = marks.get(day, GuessDay())
        first, last = bounds[day]
        logged = [e for e in events if first <= e.meal_time < last and e.id not in from_card]
        if len(logged) > rules.UNLOGGED_MAX_MEALS:
            continue
        if mark.is_skipped:
            cards.append(GuessCard(day, [], mark.is_odd, rule, version, [], skipped=True))
            continue
        given = [a for a in answers if first <= (a.dose_at or a.meal_time) < last]
        items = [_answered_item(a, zones[day], glucose) for a in given]
        items += [
            GuessItem(dose.at.astimezone(zones[day]), dose.at, dose.units or None, dose.glucose)
            for dose in _open_guesses(guesses, first, last, given, [e.meal_time for e in events])
        ]
        if items:
            items.sort(key=lambda item: item.at)
            others = _other_times(doses, points, first, last, guesses, given, [e.meal_time for e in eaten], zones[day])
            cards.append(GuessCard(day, items, mark.is_odd, rule, version, others))
    return cards


def _other_times(
    doses, points, start: datetime, end: datetime, guesses: list[RapidDose], given: list[StoredAnswer], eaten, zone: ZoneInfo
) -> list[PossibleTime]:
    """The times of the day offered to add a meal the rule did not propose. The
    probable meals of the evening before count too: they explain a night rise."""
    answered = {a.dose_at for a in given}
    meals = [g.at for g in guesses if g.at not in answered]
    meals += [a.meal_time or a.dose_at for a in given if a.answer is not MealGuessAnswer.NOT_MEAL]
    found = possible_times(doses, points, meals + eaten, answered)
    return [replace(time, at=time.at.astimezone(zone)) for time in found if start <= time.at < end]


def _open_guesses(guesses, start: datetime, end: datetime, given: list[StoredAnswer], meal_times) -> list[RapidDose]:
    answered = {a.dose_at for a in given}
    return [g for g in guesses if start <= g.at < end and g.at not in answered and not near(g.at, meal_times)]


def _answered_item(stored: StoredAnswer, zone: ZoneInfo, glucose: dict) -> GuessItem:
    return GuessItem(
        at=(stored.meal_time or stored.dose_at).astimezone(zone),
        dose_at=stored.dose_at,
        units=stored.units,
        glucose=glucose.get(stored.dose_at),
        answer=stored.answer,
        answer_id=stored.id,
        event_id=stored.event_id,
        # What the user wrote in a meal is only deleted from its own page.
        can_undo=not stored.has_detail,
        meal_type=stored.meal_type,
    )


def load_guess_card(
    connection, user_id: int, day: date, today: date, zone: ZoneInfo, window: ReadingsWindow | None = None
) -> GuessCard | DaySkip | None:
    """The card of a day; a past day it does not ask about gets only its Skip
    day (`DaySkip`), and today or a future day nothing."""
    if day >= today:
        return None
    card = next(iter(_cards(connection, user_id, [day], zone, window)), None) if day in _asked_days(today) else None
    if card is None:
        mark = list_meal_guess_days(connection, user_id, day, day).get(day, GuessDay())
        return DaySkip(day, mark.is_skipped)
    items = [item if item.meal_type else replace(item, meal_type=meal_type_for_time(connection, user_id, item.at.time()))
             for item in card.items]
    return replace(card, items=items)


def load_open_guesses(
    connection, user_id: int, start: datetime, end: datetime, zone: ZoneInfo, window: ReadingsWindow | None = None
) -> OpenGuesses:
    """The probable meals still open in whole days, `[start, end)`. The first day
    only serves to look back (domain/meal_guess.probable_meals)."""
    doses, _ = _load_doses(connection, user_id, start, end, zone, window)
    answers = list_meal_guess_answers(connection, user_id, start, end)
    answered = {a.dose_at for a in answers}
    rule = _rule_of(_current_version(list_meal_rule_versions(connection, user_id)))
    return OpenGuesses(
        open_times=frozenset(dose.at for dose in probable_meals(doses, rule) if dose.at not in answered),
        confirmed_ids=frozenset(a.event_id for a in answers if a.event_id is not None),
        glucose={dose.at: dose.glucose for dose in doses},
    )


def day_to_confirm(connection, user_id: int, today: date, zone: ZoneInfo) -> date | None:
    """The latest day with something to answer, for the line of the home page."""
    return next((card.day for card in _cards(connection, user_id, _asked_days(today), zone) if card.open_items), None)


# --- The answers ------------------------------------------------------------------


def _day_frame(connection, user_id: int, day: date, fallback: ZoneInfo):
    """(zone, its injections, its doses) of a day."""
    zone = ZoneInfo(user_timeline(connection, user_id, fallback.key).zone_of_day(day))
    start, end = day_bounds(day, zone)
    injections = _rapid(load_injections(connection, user_id, start, end, zone))
    return zone, injections, _load_doses(connection, user_id, start, end, zone)[0]


def _create_meal(connection, user_id: int, at: datetime, zone: ZoneInfo, injection: DayInjection | None) -> int:
    """A meal without detail at `at`, with the insulin of its dose: the app
    injection of that dose if there is a free one, or a new one that the pen
    record then matches (study §4.5)."""
    payload = RoughMealCreate(
        user_id=user_id,
        meal_time=at,
        meal_type=meal_type_for_time(connection, user_id, at.astimezone(zone).time()),
        rough_carbs=None,
        rough_high_fat=None,
        rough_high_protein=None,
        insulin=injection is not None,
        timezone_at_event=zone.key,
    )
    if injection is None or injection.app_id is None:
        return log_rough_meal(connection, payload)
    if not get_free_rapid_injection(connection, user_id, injection.app_id):
        raise ConflictError("That dose already belongs to a meal.")
    event_id = create_rough_intake_event(connection, payload, commit=False)
    link_injection_to_meal(connection, user_id, injection.app_id, event_id)
    return event_id


def _find_answer(connection, user_id: int, dose_at: datetime) -> StoredAnswer | None:
    return next(iter(list_meal_guess_answers(connection, user_id, dose_at, dose_at + timedelta(microseconds=1))), None)


def answer_guess(connection, user_id: int, day: date, dose_at: datetime, is_meal: bool, zone: ZoneInfo) -> None:
    """Store whether that dose was a meal; a yes creates the meal. Repeating an
    answer changes nothing. Caller-owned transaction.

    Raises:
        NotFoundError: there is no such dose that day.
        ConflictError: it already has another answer, or its dose a meal.
        ValidationError: a meal with insulin and no open rapid pen.
    """
    lock_user(connection, user_id)
    answer = MealGuessAnswer.MEAL if is_meal else MealGuessAnswer.NOT_MEAL
    previous = _find_answer(connection, user_id, dose_at)
    if previous is not None:
        if (previous.answer is MealGuessAnswer.NOT_MEAL) == (not is_meal):
            return
        raise ConflictError("That dose already has an answer. Undo it first.")
    day_zone, injections, doses = _day_frame(connection, user_id, day, zone)
    index = next((i for i, dose in enumerate(doses) if dose.at == dose_at), None)
    if index is None:
        raise NotFoundError("That dose is no longer there.")
    event_id = _create_meal(connection, user_id, dose_at, day_zone, injections[index]) if is_meal else None
    rule = _rule_of(_current_version(list_meal_rule_versions(connection, user_id)))
    save_meal_guess_answer(connection, user_id, answer, doses[index], event_id, rule, day_zone.key)
    if is_meal:
        rebuild_pen_injections(connection, user_id)


def add_missed_meal(connection, user_id: int, day: date, at: time, zone: ZoneInfo) -> datetime:
    """A meal the app had not seen. With a dose PEN_MATCH_TOLERANCE or less away
    it takes its time, as any meal with insulin (measurement §9.3). Returns its
    local time. Caller-owned transaction; raises as `answer_guess`."""
    lock_user(connection, user_id)
    day_zone, injections, doses = _day_frame(connection, user_id, day, zone)
    wanted = datetime.combine(day, at, tzinfo=day_zone)
    start, end = day_bounds(day, day_zone)
    given = list_meal_guess_answers(connection, user_id, start, end)
    meals = {a.dose_at or a.meal_time for a in given if a.answer is not MealGuessAnswer.NOT_MEAL}
    close = [(abs(dose.at - wanted), i) for i, dose in enumerate(doses) if abs(dose.at - wanted) <= PEN_MATCH_TOLERANCE]
    dose = injection = None
    if close:
        index = min(close)[1]
        dose, injection = doses[index], injections[index]
    moment = dose.at if dose else wanted
    if moment in meals:  # sent twice, or that dose is already a meal
        return moment.astimezone(day_zone)
    event_id = _create_meal(connection, user_id, moment, day_zone, injection)
    rule = _rule_of(_current_version(list_meal_rule_versions(connection, user_id)))
    save_meal_guess_answer(connection, user_id, MealGuessAnswer.MISSED, dose, event_id, rule, day_zone.key)
    if dose is not None:
        rebuild_pen_injections(connection, user_id)
    return moment.astimezone(day_zone)


def undo_answer(connection, user_id: int, answer_id: int) -> None:
    """Take an answer back, with the meal it created. Its injection stays: the
    dose was real. Caller-owned transaction."""
    lock_user(connection, user_id)
    stored = get_meal_guess_answer(connection, user_id, answer_id)
    if stored is None:
        raise NotFoundError("That answer is no longer there.")
    if stored.event_id is not None:
        if stored.has_detail:
            raise ConflictError("That meal has details now. Delete it from its own page.")
        archive_intake_event(connection, user_id, stored.event_id, commit=False)
    delete_meal_guess_answer(connection, user_id, answer_id)


def mark_day(connection, user_id: int, day: date, *, odd: bool | None = None, skipped: bool | None = None) -> None:
    """Change one of the marks of a day. Caller-owned transaction."""
    lock_user(connection, user_id)
    mark = list_meal_guess_days(connection, user_id, day, day).get(day, GuessDay())
    if odd is not None:
        mark = replace(mark, is_odd=odd)
    if skipped is not None:
        mark = replace(mark, is_skipped=skipped)
    set_meal_guess_day(connection, user_id, day, mark)


# --- Learning ---------------------------------------------------------------------


def _teaching_days(
    connection, user_id: int, today: date, doses: list[RapidDose], rule: MealRule, timeline: ZoneTimeline, zone: ZoneInfo
) -> list[TeachingDay]:
    """The days whose meals are known: with LOGGED_DAY_MIN_MEALS logged, or with
    their card answered whole. The app never learns from its own guesses."""
    first_day = today - _DAY * rules.CALIBRATION_WINDOW_DAYS
    start, end = day_bounds(first_day, zone)[0] - _DAY, day_bounds(today, zone)[1]
    answers = list_meal_guess_answers(connection, user_id, start, end)
    from_card = {a.event_id for a in answers if a.event_id is not None}
    marks = list_meal_guess_days(connection, user_id, first_day, today)
    # An unusual day: marked on the card before 2026-12-13, or said in the
    # morning check-in after it (study §2.2 O).
    unusual = list_unusual_days(connection, user_id, first_day, today)
    meals = [m for m in load_meals(connection, user_id, start, end, zone) if m.id not in from_card]
    guesses = probable_meals(doses, rule)

    by_day = defaultdict(list)
    for dose in doses:
        by_day[dose.at.astimezone(zone).date()].append(dose)
    result = []
    for back in range(1, rules.CALIBRATION_WINDOW_DAYS + 1):
        day = today - _DAY * back
        mark = marks.get(day, GuessDay())
        if mark.is_skipped or not by_day.get(day):
            continue
        first, last = day_bounds(day, ZoneInfo(timeline.zone_of_day(day)))
        logged = [m for m in meals if first <= m.start < last]
        main = [m for m in logged if m.meal_type not in NOT_A_DAY_MEAL]
        given = [a for a in answers if first <= (a.dose_at or a.meal_time) < last]
        confirmed = [a.dose_at or a.meal_time for a in given if a.answer is not MealGuessAnswer.NOT_MEAL]
        if len(main) < rules.LOGGED_DAY_MIN_MEALS:
            known = [m.start for m in main] + confirmed
            if not given or _open_guesses(guesses, first, last, given, known):
                continue
        teaching = [m for m in main if m.carbs is None or m.carbs >= rules.TEACHING_MEAL_MIN_CARBS]
        result.append(
            TeachingDay(
                day=day,
                start=first,
                end=last,
                meals=tuple([m.start for m in teaching] + confirmed),
                minor=tuple(m.start for m in logged if m not in teaching),
                odd=mark.is_odd or day in unusual,
            )
        )
    return result


def learn_meal_rule(connection, user_id: int, today: date, zone: ZoneInfo) -> Calibration | None:
    """Calibrate the rule with what is known so far and keep the new one only if
    it guesses better (study §4.6). Returns it, or None when nothing changed."""
    if rules.RULE_FROZEN:
        return None
    with connection.transaction():
        lock_user(connection, user_id)
        start = day_bounds(today - _DAY * (rules.CALIBRATION_WINDOW_DAYS + 1), zone)[0]
        doses, _ = _load_doses(connection, user_id, start, day_bounds(today, zone)[0], zone)
        if not doses:
            return None
        versions = list_meal_rule_versions(connection, user_id)
        if any(v.reverted_at and v.reverted_at > utc_now() - rules.CALIBRATION_PAUSE for v in versions):
            return None
        current = _rule_of(_current_version(versions))
        timeline = user_timeline(connection, user_id, zone.key)
        days = _teaching_days(connection, user_id, today, doses, current, timeline, zone)
        found = calibrate(doses, days, current, today, frozenset(v.rule for v in versions if v.reverted_at is not None))
        if found is not None:
            create_meal_rule_version(connection, user_id, found)
        return found


def go_back_to_previous_rule(connection, user_id: int, version_id: int) -> None:
    """Drop a learned rule; the one before it is used again. Caller-owned transaction."""
    lock_user(connection, user_id)
    if not revert_meal_rule_version(connection, user_id, version_id):
        raise NotFoundError("That change was already undone.")
