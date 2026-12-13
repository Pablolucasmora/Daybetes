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
    sensor_history,
    CONTEXT_LABELS,
    PERIOD_LABELS,
    kind_value,
    study_log_body,
    study_log_page,
)
from DayBetes_food.components.applicator import SensorBrands, sensor_brand_chips, sensor_brands_for
from DayBetes_food.components.scale import scale_history
from DayBetes_food.components.ui import render_fragment, render_page
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries import (
    create_sensor_brand,
    create_study_log,
    delete_sensor_brand,
    get_sensor_brand,
    list_sensor_brands,
    delete_study_log,
    get_current_sensor,
    get_daily_log,
    get_study_log,
    list_log_suggestions,
    list_open_periods,
    list_study_logs,
    update_study_log,
)
from DayBetes_food.database.queries.study_log import list_carried_periods
from DayBetes_food.domain.check_in import parse_period_answers
from DayBetes_food.domain.constants import PathId, StudyLogKind
from DayBetes_food.domain.study_log import (
    parse_context_event,
    parse_daily_log,
    parse_glucometer,
    parse_medication,
    parse_period,
    parse_sensor_brand,
    parse_sensor_change,
    parse_study_note,
    parse_weight,
)
from DayBetes_food.errors import AuthenticationError, AuthorizationError, ConflictError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.services.check_in import load_check_in_context, save_check_in
from DayBetes_food.time_utils import current_timezone, local_naive_to_utc_aware, local_now

_NOT_HTMX = "This action only works from the app."
_NO_SESSION = "Your session has expired."
_GONE = "That log no longer exists."
# Days of logs the page shows (frontend §9.18).
STUDY_LOG_PAGE_DAYS = 7
# Weights the scale's list shows (frontend §9.20).
SCALE_HISTORY_COUNT = 10
# Sensor changes the menu's sensor row lists (frontend §9.23).
SENSOR_HISTORY_COUNT = 20
# The page's list leaves out what the History already shows (frontend §9.18, 2026-12-09).
_PAGE_KINDS = tuple(
    kind for kind in StudyLogKind if kind not in (StudyLogKind.GLUCOMETER, StudyLogKind.SENSOR, StudyLogKind.WEIGHT)
)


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
            get("log_date"), get("sleep_quality"), get("stress"), get("woke"), get("usual_day"),
            [kind_value(CONTEXT_LABELS, raw) for raw in form.getlist("moments")],
            get("illness_trend"), get("logged"), get("not_logged_reason"), get("note"),
            today=now_local.date(),
        )
    elif kind is StudyLogKind.CONTEXT:
        values = parse_context_event(
            kind_value(CONTEXT_LABELS, get("kind")), get("start_hour"), get("start_date"), get("end_hour"), get("end_date"), get("stress"),
            get("note"), now_local=now_local,
        )
    elif kind is StudyLogKind.PERIOD:
        values = parse_period(kind_value(PERIOD_LABELS, get("kind")), get("started_on"), get("ended_on"), get("illness_type"), get("fever"), get("note"))
    elif kind is StudyLogKind.MEDICATION:
        values = parse_medication(
            get("name"), get("route"), get("taken_hour"), get("taken_date"), get("dose"), get("note"), now_local=now_local
        )
    elif kind is StudyLogKind.WEIGHT:
        values = parse_weight(get("weight_kg"), get("measured_hour"), get("measured_date"), get("note"), now_local=now_local)
    elif kind is StudyLogKind.SENSOR:
        values = parse_sensor_change(
            get("arm"), get("changed_hour"), get("changed_date"), get("note"), now_local=now_local, brand=get("sensor_brand_id")
        )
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
        rows=list_study_logs(connection, user_id, since, until, kinds=_PAGE_KINDS),
        open_periods=list_open_periods(connection, user_id, now_local.date()),
        now_local=now_local,
        suggestions=list_log_suggestions(connection, user_id),
        today_daily=get_daily_log(connection, user_id, now_local.date()),
        # What the clock asks about this morning (study §2.2 O).
        check_in=load_check_in_context(connection, user_id, now_local),
        current_sensor=get_current_sensor(connection, user_id),
        # The applicator's pop-up opens with them (frontend §9.21).
        sensor_brands=list_sensor_brands(connection, user_id),
    )


def _readings_data(connection, user_id: int):
    now_local = local_now()
    since, until = _page_window(now_local)
    return dict(rows=list_study_logs(connection, user_id, since, until, kinds=(StudyLogKind.GLUCOMETER,)), now_local=now_local)


def _chosen_brand(form) -> int | None:
    raw = form.get("sensor_brand_id") or ""
    return int(raw) if raw.isdigit() else None


def _check_brand(connection, user_id: int, values) -> None:
    """A sensor change can only use a brand of its user (the FK checks it at
    commit; this gives the message in the pop-up)."""
    brand_id = getattr(values, "sensor_brand_id", None)
    if brand_id is not None and get_sensor_brand(connection, user_id, brand_id) is None:
        raise ValidationError("That sensor brand no longer exists.", fields={"sensor_brand_id": "not_found"})


def _save_check_in(connection, user_id: int, values, form) -> None:
    """A new check-in with the periods its day question starts or moves (§2.2 O)."""
    carried = list_carried_periods(connection, user_id, values.log_date)
    answers = parse_period_answers(
        form.get,
        lambda name: [kind_value(PERIOD_LABELS, raw) if name == "period_kind" else raw for raw in form.getlist(name)],
        carried,
        values.log_date,
        values.illness_trend,
    )
    save_check_in(connection, user_id, values, answers, current_timezone().key)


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

    # The sensor brands of the applicator (frontend §9.23, code §11.2.16).
    # Each answers the chips again. Before the routes with {kind}.
    @rt("/log/sensor/history")
    def get(request: Request):
        user_id, refused = _guard(request)
        if refused:
            return refused
        _, until = _page_window(local_now())
        with get_connection() as connection:
            rows = list_study_logs(connection, user_id, datetime(1970, 1, 1, tzinfo=timezone.utc), until, kinds=(StudyLogKind.SENSOR,))
            rows = rows[:SENSOR_HISTORY_COUNT]
            brands = {}
            for row in rows:
                brand_id = row.values.sensor_brand_id
                if brand_id and brand_id not in brands:
                    brands[brand_id] = get_sensor_brand(connection, user_id, brand_id)
        return render_fragment(sensor_history(rows, brands))

    @rt("/log/sensor/brands")
    def get(request: Request, selected: str = "current"):
        user_id, refused = _guard(request)
        if refused:
            return refused
        with get_connection() as connection:
            brands = list_sensor_brands(connection, user_id)
            if selected == "current":
                chosen = sensor_brands_for(brands, get_current_sensor(connection, user_id)).new_id
            else:
                chosen = int(selected) if selected.isdigit() else None
        return render_fragment(sensor_brand_chips(brands, chosen))

    @rt("/log/sensor/brands")
    async def post(request: Request):
        user_id, refused = _guard(request)
        if refused:
            return refused
        form = await request.form()
        chosen = _chosen_brand(form)
        error = None
        with get_connection() as connection:
            try:
                name, days = parse_sensor_brand(form.get("brand_name"), form.get("brand_days"))
                chosen = create_sensor_brand(connection, user_id, name, days)
            except (ValidationError, ConflictError) as failure:
                error = str(failure)
            brands = list_sensor_brands(connection, user_id)
        return render_fragment(sensor_brand_chips(brands, chosen, managing=error is not None, error=error))

    @rt("/log/sensor/brands/{brand_id}/delete")
    async def post(request: Request, brand_id: PathId):
        user_id, refused = _guard(request)
        if refused:
            return refused
        chosen = _chosen_brand(await request.form())
        with get_connection() as connection:
            try:
                delete_sensor_brand(connection, user_id, brand_id)
            except NotFoundError:
                pass
            brands = list_sensor_brands(connection, user_id)
        if chosen == brand_id:
            chosen = None
        return render_fragment(sensor_brand_chips(brands, chosen, managing=True))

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
            names = list_log_suggestions(connection, user_id)
            # A sensor's pop-up opens with its brands, the one it has chosen.
            brands = (
                SensorBrands(tuple(list_sensor_brands(connection, user_id)), None)
                if parsed_kind is StudyLogKind.SENSOR
                else None
            )
        return render_fragment(edit_modals(row, local_now(), names, brands))

    @rt("/log/{kind}")
    async def post(request: Request, kind: str):
        user_id, refused = _guard(request)
        if refused:
            return refused
        parsed_kind = _parse_kind(kind)
        if parsed_kind is None:
            return app_error_response(request, NotFoundError, "Unknown log.")
        form = await request.form()
        try:
            values = _parse(parsed_kind, form, local_now())
        except ValidationError as error:
            return render_fragment(form_error(str(error)))
        with get_connection() as connection:
            try:
                _check_brand(connection, user_id, values)
                if parsed_kind is StudyLogKind.DAILY:
                    _save_check_in(connection, user_id, values, form)
                else:
                    create_study_log(connection, user_id, parsed_kind, values, current_timezone().key)
            except ValidationError as error:
                return render_fragment(form_error(str(error)))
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
                _check_brand(connection, user_id, values)
                update_study_log(connection, user_id, parsed_kind, log_id, values)
            except ValidationError as error:
                return render_fragment(form_error(str(error)))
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
