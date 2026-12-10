"""Workouts (code_conventions.md §11.2.18 and its HTMX contract,
frontend_conventions.md §9.25): the detail of one, the ones the user writes, its
real end and its pauses, the note and hiding or deleting."""

import json
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo

from fasthtml.common import *

from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.components.fitness import workout_modal_id, workout_page
from DayBetes_food.components.history.history_page import day_url, history_without_user
from DayBetes_food.components.modal import ModalFormError
from DayBetes_food.components.ui import render_fragment, render_page
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries.health import create_own_workout, get_workout, remove_workout, set_workout_note
from DayBetes_food.domain.constants import PathId, StopAnswer, parse_enum
from DayBetes_food.domain.health import parse_workout_end, parse_workout_form
from DayBetes_food.domain.study_log import parse_note
from DayBetes_food.errors import AuthenticationError, AuthorizationError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.routes.navigation import hx_location
from DayBetes_food.services.fitness import answer_stop, correct_end, load_workout_detail
from DayBetes_food.services.glucose import day_zone
from DayBetes_food.time_utils import current_timezone, local_now, utc_now

_NOT_HTMX = "This action only works from the app."
_NO_SESSION = "Your session has expired."
_GONE = "That workout is not in your history."


def _guard(request: Request):
    if request.headers.get("HX-Request") != "true":
        return None, app_error_response(request, AuthorizationError, _NOT_HTMX)
    user_id = get_current_user_id()
    if not user_id:
        return None, app_error_response(request, AuthenticationError, _NO_SESSION)
    return int(user_id), None


def _changed(notice: str, modal: str | None = None) -> HTMLResponse:
    return HTMLResponse("", headers={"HX-Trigger": json.dumps({"glucoseImported": {"notice": notice, "modal": modal}})})


def _change(request: Request, workout_id: int, apply, error_fragment: bool = False):
    """Run `apply(connection, user_id, workout)` and paint the workout again."""
    user_id, refused = _guard(request)
    if refused:
        return refused
    with get_connection() as connection:
        workout = get_workout(connection, user_id, workout_id)
        if workout is None:
            return app_error_response(request, NotFoundError, _GONE)
        try:
            apply(connection, user_id, workout)
        except NotFoundError as error:
            return app_error_response(request, NotFoundError, str(error))
        except ValidationError as error:
            if error_fragment:
                return render_fragment(ModalFormError(str(error)))
            return app_error_response(request, ValidationError, str(error))
        detail = load_workout_detail(connection, user_id, get_workout(connection, user_id, workout_id))
    response = render_page(request, workout_page(detail, day_url(detail.start.date())))
    # The form of the end aims at its own error: what went well is the whole page.
    response.headers["HX-Retarget"] = "#main_content"
    response.headers["HX-Reswap"] = "innerHTML"
    return response


def setup_fitness_routes(rt):
    @rt("/history/workout/{workout_id}")
    def get(request: Request, workout_id: PathId):
        user_id = get_current_user_id()
        if not user_id:
            return render_page(request, history_without_user())
        with get_connection() as connection:
            workout = get_workout(connection, int(user_id), workout_id)
            if workout is None:
                return app_error_response(request, NotFoundError, _GONE)
            detail = load_workout_detail(connection, int(user_id), workout)
        return render_page(request, workout_page(detail, day_url(detail.start.date())))

    @rt("/fitness/workout")
    def post(
        request: Request, form: str = "", entry: str = "", kind: str = "", name: str = "", day: str = "", time: str = "",
        minutes: str = "", effort: str = "",
    ):
        # `entry` and not `origin`: FastHTML would read the Origin header instead.
        user_id, refused = _guard(request)
        if refused:
            return refused
        try:
            values = parse_workout_form(entry, kind, name, time, day, minutes, effort, now_local=local_now())
        except ValidationError as error:
            return render_fragment(ModalFormError(str(error)))
        with get_connection() as connection:
            # The hour on the screen is the one of that day's zone (measurement §14.6).
            zone = day_zone(connection, user_id, values.started_at.date(), current_timezone())
            start = values.started_at.replace(tzinfo=zone).astimezone(timezone.utc)
            create_own_workout(connection, user_id, values, start, start + timedelta(minutes=values.minutes), zone.key)
        return _changed("Workout saved", workout_modal_id(form) if form.isalnum() else None)

    @rt("/fitness/workout/{workout_id}/stop/{stop_id}")
    def post(request: Request, workout_id: PathId, stop_id: PathId, answer: str = ""):
        def apply(connection, user_id, workout):
            answer_stop(connection, user_id, workout, stop_id, parse_enum(StopAnswer, answer, field="answer"))

        return _change(request, workout_id, apply)

    @rt("/fitness/workout/{workout_id}/end")
    def post(request: Request, workout_id: PathId, time: str = ""):
        def apply(connection, user_id, workout):
            end = parse_workout_end(time, workout, ZoneInfo(workout.timezone_at_event), now=utc_now())
            correct_end(connection, user_id, workout, end)

        return _change(request, workout_id, apply, error_fragment=True)

    @rt("/fitness/workout/{workout_id}/end/undo")
    def post(request: Request, workout_id: PathId):
        return _change(request, workout_id, lambda connection, user_id, workout: correct_end(connection, user_id, workout, None))

    @rt("/fitness/workout/{workout_id}/note")
    def post(request: Request, workout_id: PathId, note: str = ""):
        user_id, refused = _guard(request)
        if refused:
            return refused
        try:
            text = parse_note(note)
        except ValidationError as error:
            return app_error_response(request, ValidationError, str(error))
        with get_connection() as connection:
            found = set_workout_note(connection, user_id, workout_id, text)
        if not found:
            return app_error_response(request, NotFoundError, _GONE)
        return _changed("Note saved")

    @rt("/fitness/workout/{workout_id}/remove")
    def post(request: Request, workout_id: PathId):
        user_id, refused = _guard(request)
        if refused:
            return refused
        with get_connection() as connection:
            workout = get_workout(connection, user_id, workout_id)
            if workout is None or not remove_workout(connection, user_id, workout):
                return app_error_response(request, NotFoundError, _GONE)
            zone = day_zone(connection, user_id, workout.started_at.date(), current_timezone())
        return HTMLResponse("", headers=hx_location(day_url(workout.started_at.astimezone(zone).date())))
