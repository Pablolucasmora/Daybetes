"""The welcome of a new account (frontend_conventions.md §9.28, code_conventions.md
§11.2.23). The menu sends there whoever has not closed it; answering or skipping
closes it and goes to the menu."""

from fasthtml.common import *

from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.components.modal import ModalFormError
from DayBetes_food.components.ui import render_fragment, render_page
from DayBetes_food.components.welcome import WelcomePage
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries import save_welcome
from DayBetes_food.domain.onboarding import WelcomeAnswers, parse_welcome_answers
from DayBetes_food.errors import AuthenticationError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.routes.navigation import hx_location

_NO_SESSION = "Your session has expired."


def _close(req: Request, answers):
    if req.headers.get("HX-Request") != "true":
        return HTMLResponse(status_code=403)
    user_id = get_current_user_id()
    if not user_id:
        return app_error_response(req, AuthenticationError, _NO_SESSION)
    with get_connection() as connection:
        save_welcome(connection, int(user_id), answers)
    # The cart button and the menu follow the mode just chosen (frontend §9.27).
    return HTMLResponse("", headers={**hx_location("/menu"), "HX-Trigger": "loggingModeChanged"})


def setup_welcome_routes(rt):
    @rt("/welcome")
    def get(req: Request):
        user = getattr(req.state, "user", None) or {}
        return render_page(req, WelcomePage(user.get("username")), show_cart=False)

    @rt("/welcome")
    def post(req: Request, level: str = "", insulin_method: str = "", food_review: str = ""):
        """The answers, each one optional (a save form: an unknown value is `200`
        and its message in the form, code_conventions.md §9.5)."""
        try:
            answers = parse_welcome_answers(level, insulin_method, food_review)
        except ValidationError as error:
            return render_fragment(ModalFormError(str(error)))
        return _close(req, answers)

    @rt("/welcome/skip")
    def post(req: Request):
        """Skipping: every answer empty (§9.28)."""
        return _close(req, WelcomeAnswers())
