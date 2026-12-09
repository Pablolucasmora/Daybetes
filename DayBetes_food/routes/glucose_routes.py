"""Glucose of the sensor and the pen (code_conventions.md §11.2.17 and its HTMX
contract, frontend_conventions.md §9.24): the LibreView import, the card of a
day and the answer to "Real dose?".

A write answers an empty body with `glucoseImported`: static/js/glucose_chart.js
gives the notice and repaints every card with `data-glucose-refresh`."""

import json
from datetime import date

from fasthtml.common import *
from starlette.datastructures import UploadFile

from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.components.glucose_chart import glucose_card
from DayBetes_food.components.ui import render_fragment
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries.glucose import answer_pen_injection
from DayBetes_food.domain.constants import PathId
from DayBetes_food.domain.glucose import GLUCOSE_IMPORT_MAX_BYTES
from DayBetes_food.errors import AuthenticationError, AuthorizationError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.services.glucose import import_libreview, load_glucose_day
from DayBetes_food.time_utils import current_timezone, local_now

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


def _changed(notice: str | None = None) -> HTMLResponse:
    return HTMLResponse("", headers={"HX-Trigger": json.dumps({"glucoseImported": {"notice": notice}})})


def _notice(summary) -> str:
    def count(n: int, one: str, many: str) -> str:
        return f"{n:,} {one if n == 1 else many}"

    parts = [count(summary.readings, "new reading", "new readings")]
    if summary.pen_records:
        parts.append(count(summary.pen_records, "pen record", "pen records"))
    return "Imported " + " · ".join(parts)


def setup_glucose_routes(rt):
    @rt("/glucose/import")
    def post(request: Request, file: UploadFile | None = None):
        user_id, refused = _guard(request)
        if refused:
            return refused
        if not isinstance(file, UploadFile) or not file.filename:
            return app_error_response(request, ValidationError, "Choose the CSV exported from LibreView.")
        raw = file.file.read(GLUCOSE_IMPORT_MAX_BYTES + 1)
        if len(raw) > GLUCOSE_IMPORT_MAX_BYTES:
            return app_error_response(request, ValidationError, "That file is too big for one export.")
        try:
            with get_connection() as connection:
                summary = import_libreview(connection, user_id, raw, current_timezone().key)
        except ValidationError as error:
            return app_error_response(request, ValidationError, str(error))
        return _changed(_notice(summary))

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
