"""The probable meals of a day without logged meals (code_conventions.md §11.2.19
and its HTMX contract, frontend_conventions.md §9.26).

A write answers an empty body with `glucoseImported`, which repaints the open
day or the cards of the home page (static/js/glucose_chart.js)."""

from datetime import date, datetime

from starlette.requests import Request

from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.components.history.meal_guess import HOW_MODAL_ID, OTHER_TIME_MODAL_ID, MealGuessReminder
from DayBetes_food.components.ui import render_fragment
from DayBetes_food.database.connection import get_connection
from DayBetes_food.domain.constants import PathId
from DayBetes_food.errors import AuthenticationError, AuthorizationError, ConflictError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.routes.glucose_routes import _changed
from DayBetes_food.services.meal_guess import (
    add_missed_meal,
    answer_guess,
    day_to_confirm,
    go_back_to_previous_rule,
    mark_day,
    undo_answer,
)
from DayBetes_food.time_utils import current_timezone, local_today

_YES_NO = {"yes": True, "no": False}


def _parse_past_day(raw: str) -> date:
    try:
        day = date.fromisoformat(raw.strip())
    except ValueError as error:
        raise ValidationError("Choose a valid day.") from error
    if day >= local_today():
        raise ValidationError("Only past days are confirmed.")
    return day


def _parse_dose(raw: str) -> datetime:
    try:
        dose_at = datetime.fromisoformat(raw.strip())
    except ValueError as error:
        raise ValidationError("That dose is not valid.") from error
    if dose_at.tzinfo is None:
        raise ValidationError("That dose is not valid.")
    return dose_at


def _parse_yes_no(raw: str) -> bool:
    if raw not in _YES_NO:
        raise ValidationError("Answer yes or no.")
    return _YES_NO[raw]


def _write(request: Request, action, modal: str | None = None):
    """Run `action(connection, user_id)` in one transaction and answer with the
    notice it returns, or with its error through the visible channel. `modal`: the
    pop-up it was sent from, closed when it goes well."""
    if request.headers.get("HX-Request") != "true":
        return app_error_response(request, AuthorizationError, "This action only works from the app.")
    user_id = get_current_user_id()
    if not user_id:
        return app_error_response(request, AuthenticationError, "Your session has expired.")
    try:
        with get_connection() as connection:
            with connection.transaction():
                notice = action(connection, int(user_id))
    except ValidationError as error:
        # As in the Rough tab: the insulin of a meal comes from a pen (measurement §8.2).
        message = "Open a rapid pen first." if error.fields.get("insulin_pen_id") else str(error)
        return app_error_response(request, ValidationError, message)
    except (NotFoundError, ConflictError) as error:
        return app_error_response(request, type(error), str(error))
    return _changed(notice, modal)


def setup_meal_guess_routes(rt):
    @rt("/history/guess/reminder")
    def get(request: Request):
        """The line of the home page, asked for again after an import (the
        page draws it with itself)."""
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(request, AuthenticationError, "Your session has expired.")
        with get_connection() as connection:
            day = day_to_confirm(connection, int(user_id), local_today(), current_timezone())
        return render_fragment(MealGuessReminder(day))

    @rt("/history/guess/answer")
    def post(request: Request, day: str = "", dose: str = "", meal: str = ""):
        def action(connection, user_id):
            answer_guess(
                connection, user_id, _parse_past_day(day), _parse_dose(dose), _parse_yes_no(meal), current_timezone()
            )

        return _write(request, action)

    @rt("/history/guess/missed")
    def post(request: Request, day: str = "", time: str = ""):
        def action(connection, user_id):
            try:
                at = datetime.strptime(time.strip(), "%H:%M").time()
            except ValueError as error:
                raise ValidationError("Choose a valid time.") from error
            placed = add_missed_meal(connection, user_id, _parse_past_day(day), at, current_timezone())
            if placed.time().replace(second=0, microsecond=0) != at:
                return f"Meal added at {placed:%H:%M}, the time of its dose"
            return f"Meal added at {placed:%H:%M}"

        return _write(request, action, OTHER_TIME_MODAL_ID)

    @rt("/history/guess/{answer_id}/undo")
    def post(request: Request, answer_id: PathId):
        return _write(request, lambda connection, user_id: undo_answer(connection, user_id, answer_id))

    @rt("/history/guess/day")
    def post(request: Request, day: str = "", odd: str = "", skip: str = ""):
        # `odd` stays for marks made before 2026-12-13: the card no longer asks it,
        # the morning check-in does (frontend §9.26).
        def action(connection, user_id):
            if not odd and not skip:
                raise ValidationError("Nothing to change.")
            mark_day(
                connection,
                user_id,
                _parse_past_day(day),
                odd=_parse_yes_no(odd) if odd else None,
                skipped=_parse_yes_no(skip) if skip else None,
            )
            if skip == "yes":
                return "Day skipped"
            return "Asking again" if skip == "no" else None

        return _write(request, action)

    @rt("/history/guess/rule/{version_id}/undo")
    def post(request: Request, version_id: PathId):
        def action(connection, user_id):
            go_back_to_previous_rule(connection, user_id, version_id)
            return "Back to the previous limits"

        return _write(request, action, HOW_MODAL_ID)
