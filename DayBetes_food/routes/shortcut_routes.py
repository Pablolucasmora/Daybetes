"""Routes of the iPhone shortcut (code_conventions.md §5.2.1). The middleware has
already checked the token and set the user; these answer JSON, never HTML."""

import json
import logging

from starlette.requests import Request
from starlette.responses import JSONResponse

from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.database.connection import get_connection
from DayBetes_food.domain.shortcut import food_key, parse_shortcut_list, parse_shortcut_log, shortcut_menu
from DayBetes_food.domain.tag import SYSTEM_TAG_MEAL_TYPE
from DayBetes_food.errors import AppError, MalformedRequestError, NotFoundError
from DayBetes_food.http_errors import error_json_body, request_id
from DayBetes_food.services.shortcut import log_shortcut_tap, shortcut_foods
from DayBetes_food.time_utils import utc_now

logger = logging.getLogger(__name__)


def _error(request: Request, error: AppError) -> JSONResponse:
    """The §6 format, with the reason the shortcut can show."""
    rid = request_id(request)
    body = error_json_body(error, rid)
    body["error"]["message"] = str(error)
    return JSONResponse(body, status_code=error.status_code, headers={"X-Request-ID": rid})


def setup_shortcut_routes(rt):
    @rt("/shortcut/foods")
    def get(request: Request):
        """The foods of a list: `foods` with their keys, and `menu`, name -> key,
        which is what the shortcut shows."""
        try:
            tag = parse_shortcut_list(request.query_params.get("list"))
        except AppError as error:
            return _error(request, error)
        user_id = int(get_current_user_id())
        with get_connection() as connection:
            rows = shortcut_foods(connection, user_id, tag)
        foods = [{"key": food_key(row["entry_type"], row["entry_id"]), "name": row["name"]} for row in rows]
        return JSONResponse({"foods": foods, "menu": shortcut_menu(rows)})

    @rt("/shortcut/log")
    async def post(request: Request):
        """Log one tap: 201 with what was logged, or 200 if that tap was already in."""
        try:
            payload = json.loads(await request.body() or b"null")
        except ValueError:
            return _error(request, MalformedRequestError("The body is not valid JSON."))
        user_id = int(get_current_user_id())
        try:
            log = parse_shortcut_log(payload, utc_now())
            with get_connection() as connection:
                event_id, created, name = log_shortcut_tap(connection, user_id, log)
        except NotFoundError:
            return _error(request, NotFoundError("That food is not available. Update the shortcut's list."))
        except AppError as error:
            return _error(request, error)
        logger.info(
            "shortcut log user=%s token=%s list=%s created=%s",
            user_id,
            getattr(request.state, "shortcut_token_id", None),
            log.tag.value,
            created,
        )
        meal_type = SYSTEM_TAG_MEAL_TYPE[log.tag].value
        return JSONResponse(
            {"name": name, "meal_type": meal_type, "meal_id": event_id}, status_code=201 if created else 200
        )
