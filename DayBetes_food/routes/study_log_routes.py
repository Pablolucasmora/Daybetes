"""Study logs (code_conventions.md §11.2.15 and its HTMX contract in §9.5,
frontend_conventions.md §9.18, study_conventions.md §6.3).

Every write answers a form error inside its pop-up (200 + message), and on
success an empty body with `studyLogChanged`: static/js/study_log.js closes the
pop-up, gives the notice and repaints the list (or the menu)."""

import json
from dataclasses import fields as dataclass_fields, replace
from datetime import datetime, timedelta, timezone

from fasthtml.common import *

from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.components.study_log import (
    KIND_TITLES,
    delete_modal_id,
    edit_modal_id,
    edit_modals,
    form_error,
    glucometer_log_body,
    glucometer_log_page,
    new_modal_id,
    scale_edit,
    scale_new,
    study_log_body,
    study_log_page,
)
from DayBetes_food.components.scale import scale_history
from DayBetes_food.components.ui import render_fragment, render_page
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries import (
    create_study_log,
    delete_study_log,
    get_current_sensor,
    get_daily_log,
    get_study_log,
    list_medication_names,
    list_open_periods,
    list_study_logs,
    update_study_log,
)
from DayBetes_food.domain.constants import PathId, StudyLogKind
from DayBetes_food.domain.study_log import (
    parse_context_event,
    parse_daily_log,
    parse_glucometer,
    parse_medication,
    parse_period,
    parse_sensor_change,
    parse_study_note,
    parse_weight,
)
from DayBetes_food.errors import AuthenticationError, AuthorizationError, ConflictError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.time_utils import current_timezone, local_naive_to_utc_aware, local_now

_NOT_HTMX = "This action only works from the app."
_NO_SESSION = "Your session has expired."
_GONE = "That log no longer exists."
# Days of logs the page shows (frontend §9.18).
STUDY_LOG_PAGE_DAYS = 7
# Weights the scale's list shows (frontend §9.20).
SCALE_HISTORY_COUNT = 10


def _parse_kind(raw: str) -> StudyLogKind | None:
    try:
        return StudyLogKind(raw)
    except ValueError:
        return None


def _parse(kind: StudyLogKind, form, now_local: datetime):
    """The values of a log from its form, with its instants in UTC (§10.4)."""
    get = form.get
    if kind is StudyLogKind.GLUCOMETER:
        values = parse_glucometer(
            get("glucose_mg_dl"), get("reason"), get("measured_hour"), get("measured_date"), get("note"), now_local=now_local
        )
    elif kind is StudyLogKind.DAILY:
        values = parse_daily_log(
            get("log_date"), get("sleep_quality"), get("stress"), get("mood"), get("symptoms"), get("note"),
            today=now_local.date(),
        )
    elif kind is StudyLogKind.CONTEXT:
        values = parse_context_event(
            get("kind"), get("start_hour"), get("start_date"), get("end_hour"), get("end_date"), get("stress"),
            get("note"), now_local=now_local,
        )
    elif kind is StudyLogKind.PERIOD:
        values = parse_period(get("kind"), get("started_on"), get("ended_on"), get("illness_type"), get("fever"), get("note"))
    elif kind is StudyLogKind.MEDICATION:
        values = parse_medication(
            get("name"), get("route"), get("taken_hour"), get("taken_date"), get("dose"), get("note"), now_local=now_local
        )
    elif kind is StudyLogKind.WEIGHT:
        values = parse_weight(get("weight_kg"), get("measured_hour"), get("measured_date"), get("note"), now_local=now_local)
    elif kind is StudyLogKind.SENSOR:
        values = parse_sensor_change(get("arm"), get("changed_hour"), get("changed_date"), get("note"), now_local=now_local)
    else:
        values = parse_study_note(get("body"), get("noted_hour"), get("noted_date"), now_local=now_local)
    # Typed times are local; the columns are TIMESTAMPTZ.
    return replace(
        values,
        **{
            field.name: local_naive_to_utc_aware(getattr(values, field.name))
            for field in dataclass_fields(values)
            if isinstance(getattr(values, field.name), datetime)
        },
    )


def _changed(modal_id: str, notice: str | None = None) -> HTMLResponse:
    """Success of a write. A correction or a deletion gives no notice: the undo
    bar already says what was done (`undo_middleware`, frontend §9.17)."""
    return HTMLResponse("", headers={"HX-Trigger": json.dumps({"studyLogChanged": {"modal": modal_id, "notice": notice}})})


def _guard(request: Request):
    """The common checks of an HTMX write: (user_id, None) or (None, response)."""
    if request.headers.get("HX-Request") != "true":
        return None, app_error_response(request, AuthorizationError, _NOT_HTMX)
    user_id = get_current_user_id()
    if not user_id:
        return None, app_error_response(request, AuthenticationError, _NO_SESSION)
    return int(user_id), None


def _page_window(now_local: datetime):
    """The instants of the days the pages show: from the first one's start to
    the end of today."""
    since = local_naive_to_utc_aware(datetime.combine(now_local.date() - timedelta(days=STUDY_LOG_PAGE_DAYS - 1), datetime.min.time()))
    until = local_naive_to_utc_aware(datetime.combine(now_local.date() + timedelta(days=1), datetime.min.time()))
    return since, until


def _page_data(connection, user_id: int):
    now_local = local_now()
    since, until = _page_window(now_local)
    return dict(
        rows=list_study_logs(connection, user_id, since, until),
        open_periods=list_open_periods(connection, user_id, now_local.date()),
        now_local=now_local,
        medication_names=list_medication_names(connection, user_id),
        today_daily=get_daily_log(connection, user_id, now_local.date()),
        current_sensor=get_current_sensor(connection, user_id),
    )


def _readings_data(connection, user_id: int):
    now_local = local_now()
    since, until = _page_window(now_local)
    return dict(rows=list_study_logs(connection, user_id, since, until, kinds=(StudyLogKind.GLUCOMETER,)), now_local=now_local)


def setup_study_log_routes(rt):
    @rt("/log")
    def get(req):
        user_id = get_current_user_id()
        if not user_id:
            return HTMLResponse(status_code=401)
        with get_connection() as connection:
            data = _page_data(connection, int(user_id))
        return render_page(req, study_log_page(**data, days=STUDY_LOG_PAGE_DAYS), show_cart=False)

    # The glucometer's readings page (frontend §9.19). Declared before the
    # routes with {kind}, so these paths are never read as a kind.
    @rt("/log/glucometer")
    def get(req):
        user_id = get_current_user_id()
        if not user_id:
            return HTMLResponse(status_code=401)
        with get_connection() as connection:
            data = _readings_data(connection, int(user_id))
        return render_page(req, glucometer_log_page(**data, days=STUDY_LOG_PAGE_DAYS), show_cart=False)

    @rt("/log/glucometer/list")
    def get(request: Request):
        user_id, refused = _guard(request)
        if refused:
            return refused
        with get_connection() as connection:
            return render_fragment(glucometer_log_body(**_readings_data(connection, user_id)))

    # The scale (frontend §9.20): its list, a weight loaded to correct it,
    # and the new scale again. Before the routes with {kind}.
    @rt("/log/weight/history")
    def get(request: Request):
        user_id, refused = _guard(request)
        if refused:
            return refused
        _, until = _page_window(local_now())
        with get_connection() as connection:
            rows = list_study_logs(connection, user_id, datetime(1970, 1, 1, tzinfo=timezone.utc), until, kinds=(StudyLogKind.WEIGHT,))
        return render_fragment(tuple(scale_history(rows[:SCALE_HISTORY_COUNT])) if rows else scale_history(rows))

    @rt("/log/weight/scale")
    def get(request: Request):
        user_id, refused = _guard(request)
        if refused:
            return refused
        return render_fragment(scale_new(local_now()))

    @rt("/log/weight/{log_id}/scale")
    def get(request: Request, log_id: PathId):
        user_id, refused = _guard(request)
        if refused:
            return refused
        with get_connection() as connection:
            row = get_study_log(connection, user_id, StudyLogKind.WEIGHT, log_id)
        if row is None:
            return app_error_response(request, NotFoundError, _GONE)
        return render_fragment(scale_edit(row, local_now()))

    @rt("/log/list")
    def get(request: Request):
        user_id, refused = _guard(request)
        if refused:
            return refused
        with get_connection() as connection:
            return render_fragment(study_log_body(**_page_data(connection, user_id)))

    @rt("/log/{kind}/{log_id}/edit")
    def get(request: Request, kind: str, log_id: PathId):
        user_id, refused = _guard(request)
        if refused:
            return refused
        parsed_kind = _parse_kind(kind)
        if parsed_kind is None:
            return app_error_response(request, NotFoundError, _GONE)
        with get_connection() as connection:
            row = get_study_log(connection, user_id, parsed_kind, log_id)
            if row is None:
                return app_error_response(request, NotFoundError, _GONE)
            names = list_medication_names(connection, user_id) if parsed_kind is StudyLogKind.MEDICATION else ()
        return render_fragment(edit_modals(row, local_now(), names))

    @rt("/log/{kind}")
    async def post(request: Request, kind: str):
        user_id, refused = _guard(request)
        if refused:
            return refused
        parsed_kind = _parse_kind(kind)
        if parsed_kind is None:
            return app_error_response(request, NotFoundError, "Unknown log.")
        try:
            values = _parse(parsed_kind, await request.form(), local_now())
        except ValidationError as error:
            return render_fragment(form_error(str(error)))
        with get_connection() as connection:
            create_study_log(connection, user_id, parsed_kind, values, current_timezone().key)
        return _changed(new_modal_id(parsed_kind), f"{KIND_TITLES[parsed_kind]} logged")

    @rt("/log/{kind}/{log_id}/update")
    async def post(request: Request, kind: str, log_id: PathId):
        user_id, refused = _guard(request)
        if refused:
            return refused
        parsed_kind = _parse_kind(kind)
        if parsed_kind is None:
            return app_error_response(request, NotFoundError, _GONE)
        try:
            values = _parse(parsed_kind, await request.form(), local_now())
        except ValidationError as error:
            return render_fragment(form_error(str(error)))
        with get_connection() as connection:
            try:
                update_study_log(connection, user_id, parsed_kind, log_id, values)
            except ConflictError as error:
                return render_fragment(form_error(str(error)))
            except NotFoundError:
                return app_error_response(request, NotFoundError, _GONE)
        return _changed(edit_modal_id(parsed_kind, log_id))

    @rt("/log/{kind}/{log_id}/delete")
    def post(request: Request, kind: str, log_id: PathId):
        user_id, refused = _guard(request)
        if refused:
            return refused
        parsed_kind = _parse_kind(kind)
        if parsed_kind is None:
            return app_error_response(request, NotFoundError, _GONE)
        with get_connection() as connection:
            if not delete_study_log(connection, user_id, parsed_kind, log_id):
                return app_error_response(request, NotFoundError, _GONE)
        return _changed(delete_modal_id(parsed_kind, log_id))
