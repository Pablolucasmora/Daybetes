"""Glucose of the sensor and the pen (code_conventions.md §11.2.17 and its HTMX
contract, frontend_conventions.md §9.24): the import of the LibreView CSV and of
the watch file (§11.2.18), the card of a day, the answer to "Real dose?" and the
hour of a change of time zone.

A write answers an empty body with `glucoseImported`: static/js/glucose_chart.js
gives the notice and repaints every card with `data-glucose-refresh`."""

import json
import logging
from datetime import date, datetime

from fasthtml.common import *
from starlette.datastructures import UploadFile

from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.components.glucose_chart import glucose_card
from DayBetes_food.components.modal import ModalFormError
from DayBetes_food.components.ui import render_fragment
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries.glucose import answer_pen_injection
from DayBetes_food.domain.constants import PathId
from DayBetes_food.domain.glucose import GLUCOSE_IMPORT_MAX_BYTES
from DayBetes_food.domain.health import HEALTH_IMPORT_MAX_BYTES, is_health_file
from DayBetes_food.errors import AuthenticationError, AuthorizationError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.services.glucose import import_libreview, load_glucose_day
from DayBetes_food.services.health import correct_zone_change, import_health
from DayBetes_food.services.meal_doses import join_day_doses
from DayBetes_food.services.meal_guess import learn_meal_rule
from DayBetes_food.time_utils import current_timezone, local_now

logger = logging.getLogger(__name__)

_NOT_HTMX = "This action only works from the app."
_NO_SESSION = "Your session has expired."
_PLACES = ("home", "history")


def _guard(request: Request):
    if request.headers.get("HX-Request") != "true":
        return None, app_error_response(request, AuthorizationError, _NOT_HTMX)
    user_id = get_current_user_id()
    if not user_id:
        return None, app_error_response(request, AuthenticationError, _NO_SESSION)
    return int(user_id), None


def _changed(notice: str | None = None, modal: str | None = None) -> HTMLResponse:
    return HTMLResponse("", headers={"HX-Trigger": json.dumps({"glucoseImported": {"notice": notice, "modal": modal}})})


def _count(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def _health_notice(summary) -> str:
    notice = "Imported " + " · ".join(
        [_count(summary.workouts, "new workout", "new workouts"), _count(summary.nights, "new night", "new nights")]
    )
    if summary.weights:
        notice += f" · {_count(summary.weights, 'new weight', 'new weights')}"
    if summary.moved:
        notice += f". {_count(summary.moved, 'glucose reading', 'glucose readings')} moved to the time of your trips"
    if summary.skipped:
        notice += f". {_count(summary.skipped, 'row', 'rows')} skipped"
    return notice


def _notice(summary) -> str:
    parts = [_count(summary.readings, "new reading", "new readings")]
    if summary.pen_records:
        parts.append(_count(summary.pen_records, "pen record", "pen records"))
    return "Imported " + " · ".join(parts)


def _learn(connection, user_id: int) -> bool:
    """Calibrate the rule of the probable meals with the new data (study §4.6).
    The import is already stored: a failure here must not say that it failed."""
    try:
        return learn_meal_rule(connection, user_id, local_now().date(), current_timezone()) is not None
    except Exception:
        logger.exception("Could not calibrate the meal rule")
        return False


def setup_glucose_routes(rt):
    @rt("/glucose/import")
    def post(request: Request, file: UploadFile | None = None):
        user_id, refused = _guard(request)
        if refused:
            return refused
        if not isinstance(file, UploadFile) or not file.filename:
            return app_error_response(request, ValidationError, "Choose the LibreView CSV or the watch file.")
        raw = file.file.read(GLUCOSE_IMPORT_MAX_BYTES + 1)
        if len(raw) > GLUCOSE_IMPORT_MAX_BYTES:
            return app_error_response(request, ValidationError, "That file is too big for one export.")
        try:
            if is_health_file(raw):
                if len(raw) > HEALTH_IMPORT_MAX_BYTES:
                    raise ValidationError("That file is too big for one export.")
                with get_connection() as connection:
                    return _changed(_health_notice(import_health(connection, user_id, raw)))
            with get_connection() as connection:
                summary = import_libreview(connection, user_id, raw, current_timezone().key)
                learned = _learn(connection, user_id)
        except ValidationError as error:
            return app_error_response(request, ValidationError, str(error))
        return _changed(_notice(summary) + (". Meal guesses adjusted to you" if learned else ""))

    @rt("/glucose/card")
    def get(request: Request, day: str = "", place: str = "home"):
        user_id, refused = _guard(request)
        if refused:
            return refused
        now_local = local_now()
        try:
            open_day = date.fromisoformat(day) if day else now_local.date()
        except ValueError:
            return app_error_response(request, ValidationError, "Choose a valid day.")
        if place not in _PLACES:
            return app_error_response(request, ValidationError, "Unknown place.")
        with get_connection() as connection:
            glucose_day = load_glucose_day(connection, user_id, min(open_day, now_local.date()), current_timezone())
            glucose_day = join_day_doses(connection, user_id, glucose_day)
        return render_fragment(glucose_card(glucose_day, now_local, place=place))

    @rt("/glucose/pen/{injection_id}/answer")
    def post(request: Request, injection_id: PathId, real: str = ""):
        user_id, refused = _guard(request)
        if refused:
            return refused
        if real not in ("yes", "no"):
            return app_error_response(request, ValidationError, "Answer yes or no.")
        with get_connection() as connection:
            found = answer_pen_injection(connection, user_id, injection_id, real == "yes")
        if not found:
            return app_error_response(request, NotFoundError, "That pen dose no longer needs an answer.")
        return _changed()

    @rt("/glucose/timezone/{change_id}")
    def post(request: Request, change_id: PathId, day: str = "", time: str = ""):
        user_id, refused = _guard(request)
        if refused:
            return refused
        try:
            local = datetime.strptime(f"{day.strip()} {time.strip()}", "%Y-%m-%d %H:%M")
        except ValueError:
            return render_fragment(ModalFormError("Choose a valid date and time."))
        try:
            with get_connection() as connection:
                correct_zone_change(connection, user_id, change_id, local)
        except ValidationError as error:
            return render_fragment(ModalFormError(str(error)))
        except NotFoundError as error:
            return app_error_response(request, NotFoundError, str(error))
        # The hour the old time had dropped comes back with the next CSV (§14.6).
        return _changed("Time zone corrected. Import the LibreView file again to fill any gap", f"timezone_fix_{change_id}")
