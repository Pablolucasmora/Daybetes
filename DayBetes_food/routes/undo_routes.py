"""Undo (frontend_conventions.md §9.17, code_conventions.md §11.2.14).

`undo_middleware` wraps the changes that can be undone: before the route it
reads the rows the change can touch; after a successful answer, if they
changed, it keeps them as the user's undo and tells the page with the
`undoAvailable` event. `/undo/{id}` puts them back."""

import json
import re
from dataclasses import dataclass

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import HTMLResponse

from DayBetes_food.components.meal_types import MEAL_TYPE_LABELS
from DayBetes_food.components.study_log import KIND_TITLES
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries import (
    get_catalog_item,
    get_insulin_injection,
    get_intake_event,
    get_intake_plate,
    get_manual_intake,
    get_portion_detail,
    get_study_log,
    study_log_table,
)
from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.domain.constants import IntakeEventState, PathId, PortionDestination, StudyLogKind
from DayBetes_food.errors import AuthenticationError, AuthorizationError, ConflictError, NotFoundError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.services.undo import (
    UNDO_GONE_MESSAGE,
    created_injection,
    food_scopes,
    injection_scopes,
    meal_scopes,
    same_state,
    save_undo,
    snapshot,
    study_log_scopes,
    undo,
)

_CART = re.compile(r"^/cart/(portion|plate|event)/(\d+)/([a-z_/]+)$")
_ROUGH = re.compile(r"^/history/rough/(\d+)(/delete)?$")
_INJECTION = re.compile(r"^/settings/injections/(\d+)/(delete|update)$")
_FOOD_ARCHIVE = re.compile(r"^/food/archive/(catalog|manual_intake)/(\d+)$")
_STUDY_LOG = re.compile(r"^/log/([a-z_]+)/(\d+)/(update|delete)$")
# Cart actions that are not a change of the meal's data: nothing to undo.
_NOT_A_CHANGE = {"confirm", "restore", "recipe", "change/options"}
# In a planned meal only deleting is undone; its edits are corrected in the cart.
_PLANNED_DELETES = {"delete", "group/delete"}


@dataclass(frozen=True)
class _Plan:
    label: str
    scopes: list


def _meal_label(event) -> str:
    if event.name:
        return event.name
    if event.meal_type:
        return MEAL_TYPE_LABELS.get(event.meal_type.value, event.meal_type.value)
    return "meal"


def _cart_plan(connection, user_id: int, kind: str, entity_id: int, action: str) -> _Plan | None:
    if action in _NOT_A_CHANGE:
        return None
    name = None
    if kind == "portion":
        try:
            portion = get_portion_detail(connection, user_id, entity_id)
        except NotFoundError:
            return None
        if portion.destination is not PortionDestination.INTAKE_EVENT:
            return None
        event_id = portion.destination_id
        name = portion.recipe_group if action == "group/delete" else portion.source.name
    elif kind == "plate":
        try:
            event_id = get_intake_plate(connection, user_id, entity_id).intake_event_id
        except NotFoundError:
            return None
    else:
        event_id = entity_id
    event = get_intake_event(connection, user_id, event_id)
    if event is None:
        return None
    deleting = action in _PLANNED_DELETES or (kind == "event" and action == "archive")
    if event.state is IntakeEventState.PLANNED and not deleting:
        return None
    if deleting:
        what = name or ("plate" if kind == "plate" else _meal_label(event))
        label = f"Deleted {what}"
    else:
        label = f"Changed {_meal_label(event)}"
    return _Plan(label, meal_scopes(connection, user_id, event_id))


def _plan(connection, user_id: int, path: str) -> _Plan | None:
    """What a POST can change and how the bar names it; None when it is not a
    change that is undone (§9.17)."""
    if match := _CART.match(path):
        return _cart_plan(connection, user_id, match.group(1), int(match.group(2)), match.group(3))
    if match := _ROUGH.match(path):
        event = get_intake_event(connection, user_id, int(match.group(1)))
        if event is None:
            return None
        label = "Deleted rough meal" if match.group(2) else f"Changed {_meal_label(event)}"
        return _Plan(label, meal_scopes(connection, user_id, event.id))
    if match := _INJECTION.match(path):
        injection_id = int(match.group(1))
        if get_insulin_injection(connection, user_id, injection_id) is None:
            return None
        label = "Deleted injection" if match.group(2) == "delete" else "Changed injection"
        return _Plan(label, injection_scopes(injection_id))
    if match := _FOOD_ARCHIVE.match(path):
        table, entry_id = match.group(1), int(match.group(2))
        reader = get_catalog_item if table == "catalog" else get_manual_intake
        item = reader(connection, user_id, entry_id)
        if item is None:
            return None
        return _Plan(f"Archived {item.name}", food_scopes(table, entry_id))
    if match := _STUDY_LOG.match(path):
        try:
            kind = StudyLogKind(match.group(1))
        except ValueError:
            return None
        log_id = int(match.group(2))
        if get_study_log(connection, user_id, kind, log_id) is None:
            return None
        verb = "Deleted" if match.group(3) == "delete" else "Changed"
        noun = "glucometer reading" if kind is StudyLogKind.GLUCOMETER else KIND_TITLES[kind].lower()
        return _Plan(f"{verb} {noun}", study_log_scopes(study_log_table(kind), log_id))
    return None


def _before(user_id: int, path: str):
    with get_connection() as connection:
        plan = _plan(connection, user_id, path)
        if plan is None:
            return None
        return plan, snapshot(connection, user_id, plan.scopes)


def _after(user_id: int, plan: _Plan, before: list, created_injection_id: int | None = None) -> int | None:
    with get_connection() as connection:
        with connection.transaction():
            if same_state(before, snapshot(connection, user_id, plan.scopes)):
                return None
            created = [created_injection(created_injection_id)] if created_injection_id else []
            return save_undo(connection, user_id, plan.label, before + created)


def _is_candidate(request: Request) -> bool:
    path = request.url.path
    return request.method == "POST" and (
        bool(
            _CART.match(path)
            or _ROUGH.match(path)
            or _INJECTION.match(path)
            or _FOOD_ARCHIVE.match(path)
            or _STUDY_LOG.match(path)
        )
    )


async def undo_middleware(request: Request, call_next):
    user = getattr(request.state, "user", None)
    if not user or not _is_candidate(request):
        return await call_next(request)
    user_id = int(user["id"])
    prepared = await run_in_threadpool(_before, user_id, request.url.path)
    response = await call_next(request)
    if prepared is None or response.status_code >= 400:
        return response
    plan, before = prepared
    undo_id = await run_in_threadpool(
        _after, user_id, plan, before, getattr(request.state, "undo_created_injection_id", None)
    )
    if undo_id is None:
        return response
    triggers = {}
    raw = response.headers.get("HX-Trigger")
    if raw:
        try:
            triggers = json.loads(raw)
        except ValueError:
            triggers = {name.strip(): True for name in raw.split(",")}
    # An answer that goes to another page carries the bar there, once (§9.17).
    carry = "HX-Location" in response.headers or "HX-Redirect" in response.headers
    triggers["undoAvailable"] = {"id": undo_id, "label": plan.label, "carry": carry}
    response.headers["HX-Trigger"] = json.dumps(triggers)
    return response


def setup_undo_routes(rt):
    @rt("/undo/{undo_id}")
    def post(request: Request, undo_id: PathId):
        """Put back the user's last change and reload the page (§9.17)."""
        if request.headers.get("HX-Request") != "true":
            return app_error_response(request, AuthorizationError, "This action can only be done from the page.")
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(request, AuthenticationError, "Your session has expired.")
        with get_connection() as connection:
            try:
                undo(connection, int(user_id), undo_id)
            except (NotFoundError, ConflictError) as error:
                return app_error_response(request, type(error), UNDO_GONE_MESSAGE)
        return HTMLResponse("", headers={"HX-Refresh": "true"})
