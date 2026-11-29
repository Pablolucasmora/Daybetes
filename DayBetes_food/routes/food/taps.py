"""Review of the iPhone shortcut's taps, in the To review list of Food
(frontend_conventions.md §9.16). Inline actions: they answer with the card, or
an empty body when it leaves the list, plus `dbReviewChanged` for the dot."""

import json

from fasthtml.common import *

from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.components.food.shortcut_review import ShortcutTapCard, TapMealOptions, TapReplaceOptions
from DayBetes_food.components.ui import render_fragment
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries import get_intake_event, get_rescue_entries_suggestions, list_shortcut_review
from DayBetes_food.domain.constants import FoodEntryType, PathId
from DayBetes_food.domain.tag import SYSTEM_TAG_MEAL_TYPE
from DayBetes_food.errors import AuthenticationError, AuthorizationError, ConflictError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.services.shortcut import (
    accept_shortcut_tap,
    delete_tap,
    meals_near_tap,
    move_tap_to_meal,
    replace_tap_food,
    set_tap_amount,
)

_GONE = "That tap is no longer to review."
_REVIEW_CHANGED = {"HX-Trigger": json.dumps({"dbReviewChanged": True})}


def _user(request):
    if request.headers.get("HX-Request") != "true":
        raise AuthorizationError("This action only works from the app.")
    user_id = get_current_user_id()
    if not user_id:
        raise AuthenticationError("Your session has expired.")
    return int(user_id)


def _card(connection, user_id: int, event_id: int):
    row = next((row for row in list_shortcut_review(connection, user_id) if int(row["event_id"]) == event_id), None)
    return render_fragment(ShortcutTapCard(row)) if row else HTMLResponse("", headers=_REVIEW_CHANGED)


def setup_taps_routes(rt):
    @rt("/food/tap/{event_id}/accept")
    def post(request: Request, event_id: PathId):
        try:
            user_id = _user(request)
            with get_connection() as connection:
                accept_shortcut_tap(connection, user_id, event_id)
        except (AuthenticationError, AuthorizationError) as error:
            return app_error_response(request, error, str(error))
        except ConflictError:
            return app_error_response(request, ConflictError, _GONE)
        return HTMLResponse("", headers=_REVIEW_CHANGED)

    @rt("/food/tap/{event_id}/amount")
    def post(request: Request, event_id: PathId, amount: str = ""):
        try:
            user_id = _user(request)
            with get_connection() as connection:
                set_tap_amount(connection, user_id, event_id, amount)
                return _card(connection, user_id, event_id)
        except (AuthenticationError, AuthorizationError) as error:
            return app_error_response(request, error, str(error))
        except NotFoundError:
            return app_error_response(request, NotFoundError, _GONE)
        except ValidationError as error:
            return app_error_response(request, ValidationError, str(error))

    @rt("/food/tap/{event_id}/replace/options")
    def get(request: Request, event_id: PathId, q: str = ""):
        """Its own list first (Exercise or Drinks); with a search, any visible food or base recipe."""
        try:
            user_id = _user(request)
        except (AuthenticationError, AuthorizationError) as error:
            return app_error_response(request, error, str(error))
        search = (q or "").strip()[:100]
        with get_connection() as connection:
            event = get_intake_event(connection, user_id, event_id)
            if event is None or not event.needs_review:
                return app_error_response(request, NotFoundError, _GONE)
            tag = next((tag for tag, meal in SYSTEM_TAG_MEAL_TYPE.items() if meal is event.meal_type), None)
            rows = get_rescue_entries_suggestions(connection, user_id, tag, search=search, limit=30) if tag else []
        return render_fragment(TapReplaceOptions(event_id, rows, searching=bool(search)))

    @rt("/food/tap/{event_id}/replace/{entry_type}/{entry_id}")
    def post(request: Request, event_id: PathId, entry_type: str, entry_id: PathId):
        try:
            user_id = _user(request)
            kind = FoodEntryType(entry_type)
            with get_connection() as connection:
                replace_tap_food(connection, user_id, event_id, kind, entry_id)
                return _card(connection, user_id, event_id)
        except (AuthenticationError, AuthorizationError) as error:
            return app_error_response(request, error, str(error))
        except ValueError:
            return app_error_response(request, ValidationError, "Unknown kind of food.")
        except NotFoundError:
            return app_error_response(request, NotFoundError, "That food or tap is no longer available.")
        except ValidationError as error:
            return app_error_response(request, ValidationError, str(error))

    @rt("/food/tap/{event_id}/delete")
    def post(request: Request, event_id: PathId):
        try:
            user_id = _user(request)
            with get_connection() as connection:
                delete_tap(connection, user_id, event_id)
        except (AuthenticationError, AuthorizationError) as error:
            return app_error_response(request, error, str(error))
        except NotFoundError:
            return app_error_response(request, NotFoundError, _GONE)
        return HTMLResponse("", headers=_REVIEW_CHANGED)

    @rt("/food/tap/{event_id}/meals")
    def get(request: Request, event_id: PathId):
        try:
            user_id = _user(request)
            with get_connection() as connection:
                meals = meals_near_tap(connection, user_id, event_id)
        except (AuthenticationError, AuthorizationError) as error:
            return app_error_response(request, error, str(error))
        except NotFoundError:
            return app_error_response(request, NotFoundError, _GONE)
        return render_fragment(TapMealOptions(event_id, meals))

    @rt("/food/tap/{event_id}/move/{meal_id}")
    def post(request: Request, event_id: PathId, meal_id: PathId):
        try:
            user_id = _user(request)
            with get_connection() as connection:
                move_tap_to_meal(connection, user_id, event_id, meal_id)
        except (AuthenticationError, AuthorizationError) as error:
            return app_error_response(request, error, str(error))
        except NotFoundError as error:
            return app_error_response(request, NotFoundError, str(error))
        except ValidationError as error:
            return app_error_response(request, ValidationError, str(error))
        return HTMLResponse("", headers=_REVIEW_CHANGED)
