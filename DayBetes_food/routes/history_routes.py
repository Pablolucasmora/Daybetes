"""The history page (frontend_conventions.md §9.14): a day of eaten meals, its
calendar, and the detail of one meal."""

from datetime import date, datetime, timedelta, timezone

from starlette.requests import Request

from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.components.cart.cart_components import CartCard
from DayBetes_food.components.food.rescue import RoughForm
from DayBetes_food.components.glucose_chart import DoseLine
from DayBetes_food.components.history.history_page import (
    ROUGH_DELETE_MODAL_ID,
    day_url,
    event_title,
    history_rough_page,
    CalendarMonth,
    MacroCard,
    history_meal_page,
    history_page,
    history_without_user,
)
from DayBetes_food.components.modal import open_modal_js
from DayBetes_food.components.ui import render_fragment, render_page
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries import (
    get_logging_prefs,
    archive_intake_event,
    update_rough_intake_event,
    get_history_chart,
    get_intake_event,
    list_insulin_injections_for_event,
    list_intake_plates,
    list_study_logs,
    list_portions_by_event,
    set_history_chart,
)
from DayBetes_food.database.queries.health import list_imported_weight_ids
from DayBetes_food.components.history.weight_trend import WEIGHT_RANGES, daily_weights
from DayBetes_food.domain.constants import HistoryChart, IntakeEventState, PathId, StudyLogKind
from DayBetes_food.domain.intake_event import RoughMealCreate
from DayBetes_food.routes.food.helpers import _rough_error, parse_rough_form
from DayBetes_food.routes.navigation import hx_location
from DayBetes_food.services.eaten_meal import EATEN_MEAL_COOKIE
from DayBetes_food.services.intake_event import meal_type_for_time
from DayBetes_food.time_utils import current_timezone, local_now, to_local
from starlette.responses import HTMLResponse
from DayBetes_food.domain.history import event_day, shift_month
from DayBetes_food.errors import AuthenticationError, AuthorizationError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.services.fitness import load_fitness_day
from DayBetes_food.services.glucose import load_glucose_day, load_readings_window
from DayBetes_food.services.history import load_history_day, load_month_days
from DayBetes_food.services.meal_doses import join_day_doses, load_meal_doses
from DayBetes_food.services.meal_guess import load_guess_card
from DayBetes_food.services.intake_event import cart_preparation_to_confirm
from DayBetes_food.time_utils import local_naive_to_utc_aware, local_today


def parse_history_day(raw: str | None, today: date) -> date:
    """The `day` of the URL; today when absent. A day after today opens today."""
    if not raw:
        return today
    try:
        day = date.fromisoformat(raw)
    except ValueError as error:
        raise ValidationError("That day is not a valid date.") from error
    return min(day, today)


def parse_history_month(raw: str, today: date) -> tuple[int, int]:
    """The `month` (`YYYY-MM`) of the calendar; never after the current one."""
    try:
        first = date.fromisoformat(f"{raw}-01")
    except ValueError as error:
        raise ValidationError("That month is not valid.") from error
    return min((first.year, first.month), (today.year, today.month))


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    next_year, next_month = shift_month(year, month, 1)
    return date(year, month, 1), date(next_year, next_month, 1) - timedelta(days=1)


def _weights_up_to(connection, user_id: int, day: date):
    """The weights up to `day` and of the 90 days after it (to read the weight
    of an unweighed day off the line), one per local day (§9.14): the one written
    in the app before the one of Apple Health (measurement §14.5)."""
    since = datetime(1970, 1, 1, tzinfo=timezone.utc)
    until = local_naive_to_utc_aware(datetime.combine(day + timedelta(days=max(WEIGHT_RANGES) + 1), datetime.min.time()))
    rows = list_study_logs(connection, user_id, since, until, kinds=(StudyLogKind.WEIGHT,))
    imported = list_imported_weight_ids(connection, user_id)
    rows.sort(key=lambda row: row.id in imported)  # stable: each group stays the latest first
    return daily_weights((to_local(row.values.measured_at).date(), row.values.weight_kg) for row in rows)


def setup_history_routes(rt):
    @rt("/history")
    def get(request: Request, day: str = ""):
        user_id = get_current_user_id()
        if not user_id:
            return render_page(request, history_without_user())
        today = local_today()
        try:
            open_day = parse_history_day(day, today)
        except ValidationError as error:
            return app_error_response(request, ValidationError, str(error))
        with get_connection() as connection:
            history_day = load_history_day(connection, int(user_id), open_day)
            days_with_meals = load_month_days(connection, int(user_id), *_month_bounds(open_day.year, open_day.month))
            chart = get_history_chart(connection, int(user_id))
            weights = _weights_up_to(connection, int(user_id), open_day)
            # The sensor is read once for the whole page (code §11.2.17).
            window = load_readings_window(connection, int(user_id), open_day, current_timezone())
            glucose_day = load_glucose_day(connection, int(user_id), open_day, current_timezone(), window)
            fitness_day = load_fitness_day(connection, int(user_id), glucose_day, window)
            glucose_day = join_day_doses(connection, int(user_id), glucose_day, window)
            guess_card = load_guess_card(connection, int(user_id), open_day, today, current_timezone(), window)
        return render_page(
            request,
            history_page(
                history_day, today, days_with_meals, chart, weights, glucose_day, local_now(), fitness_day, guess_card
            ),
        )

    @rt("/history/calendar")
    def get(request: Request, month: str = "", day: str = ""):
        """One month of the calendar pop-up, for its arrows."""
        user_id = get_current_user_id()
        if not user_id:
            return render_page(request, history_without_user())
        today = local_today()
        try:
            year, month_number = parse_history_month(month, today)
            open_day = parse_history_day(day, today)
        except ValidationError as error:
            return app_error_response(request, ValidationError, str(error))
        with get_connection() as connection:
            days_with_meals = load_month_days(connection, int(user_id), *_month_bounds(year, month_number))
        return render_page(request, CalendarMonth(year, month_number, open_day, today, days_with_meals))

    @rt("/history/event/{event_id}")
    def get(request: Request, event_id: PathId, plate: str = "", full: str = ""):
        """An eaten meal, to correct it (§9.14). A planned one lives in the cart.
        One without detail opens on its rough form; with `full`, on the cart's card."""
        user_id = get_current_user_id()
        if not user_id:
            return render_page(request, history_without_user())
        plate_id = int(plate) if plate.isdigit() else None
        with get_connection() as connection:
            event = get_intake_event(connection, int(user_id), event_id)
            if event is None or event.state is not IntakeEventState.CONSUMED:
                return app_error_response(request, NotFoundError, "That meal is not in your history.")
            doses = load_meal_doses(connection, int(user_id), event_id, event.meal_time, current_timezone())
            if event.is_rough and not full:
                # Its own detail: the Rough form filled in (§9.14).
                local = to_local(event.meal_time)
                form = RoughForm(
                    f"{local:%Y-%m-%d}",
                    f"{local:%H:%M}",
                    hidden=False,
                    date_label=f"{local:%a %-d %b}",
                    carbs=event.rough_carbs,
                    high_fat=event.rough_high_fat,
                    high_protein=event.rough_high_protein,
                    event_id=event.id,
                    title=event_title(event),
                    doses=[DoseLine(dose) for dose in doses],
                    on_delete=open_modal_js(ROUGH_DELETE_MODAL_ID),
                )
                return render_page(request, history_rough_page(event, event_day(event), form))
            portions = list_portions_by_event(connection, int(user_id), event_id)
            card = CartCard(
                event,
                portions,
                list_intake_plates(connection, int(user_id), event_id),
                preparation=cart_preparation_to_confirm(connection, int(user_id), portions),
                injections=list_insulin_injections_for_event(connection, int(user_id), event_id),
                doses=doses,
                prefs=get_logging_prefs(connection, int(user_id)),
            )
        return render_page(request, history_meal_page(card, event_day(event), plate_id, event_id, event.is_rough))

    @rt("/history/rough/{event_id}")
    async def post(request: Request, event_id: PathId):
        """Save the corrections of a meal without detail (frontend §9.14)."""
        if request.headers.get("HX-Request") != "true":
            return app_error_response(request, AuthorizationError, "This action can only be done from the history.")
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(request, AuthenticationError, "Your session has expired. Please log in again.")
        try:
            rough = parse_rough_form(await request.form())
        except ValidationError as error:
            return _rough_error(str(error))
        with get_connection() as connection:
            try:
                with connection.transaction():
                    event = get_intake_event(connection, int(user_id), event_id)
                    # At the same time it keeps its type, maybe picked by hand.
                    same_time = event is not None and to_local(event.meal_time).time().replace(second=0, microsecond=0) == rough.local_time
                    update_rough_intake_event(
                        connection,
                        int(user_id),
                        event_id,
                        RoughMealCreate(
                            user_id=int(user_id),
                            meal_time=rough.meal_time,
                            meal_type=event.meal_type
                            if same_time
                            else meal_type_for_time(connection, int(user_id), rough.local_time),
                            rough_carbs=rough.carbs,
                            rough_high_fat=rough.high_fat,
                            rough_high_protein=rough.high_protein,
                            insulin=False,
                        ),
                    commit=False,
                    )
            except NotFoundError:
                return app_error_response(request, NotFoundError, "That meal is not in your history.")
        # Saving the guess ends the history mode of Food, as `Done` does (§9.14).
        response = HTMLResponse("", headers=hx_location(f"/history/event/{event_id}"))
        response.delete_cookie(EATEN_MEAL_COOKIE)
        return response

    @rt("/history/rough/{event_id}/delete")
    def post(request: Request, event_id: PathId):
        """Archive a meal without detail and go back to its day (frontend §9.14)."""
        if request.headers.get("HX-Request") != "true":
            return app_error_response(request, AuthorizationError, "This action can only be done from the history.")
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(request, AuthenticationError, "Your session has expired. Please log in again.")
        with get_connection() as connection:
            event = get_intake_event(connection, int(user_id), event_id)
            if event is None or not event.is_rough:
                return app_error_response(request, NotFoundError, "That meal is not in your history.")
            with connection.transaction():
                archive_intake_event(connection, int(user_id), event_id, commit=False)
        return HTMLResponse("", headers=hx_location(day_url(event_day(event))))

    @rt("/history/chart")
    def post(request: Request, chart: str = "", day: str = ""):
        """Keep the chart the user picked and repaint the open day's card (§9.14)."""
        if request.headers.get("HX-Request") != "true":
            return app_error_response(request, AuthorizationError, "This action can only be done from the history.")
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(request, AuthenticationError, "Your session has expired. Please log in again.")
        today = local_today()
        try:
            picked = HistoryChart(chart)
            open_day = parse_history_day(day, today)
        except ValueError:
            return app_error_response(request, ValidationError, "That chart does not exist.")
        except ValidationError as error:
            return app_error_response(request, ValidationError, str(error))
        with get_connection() as connection:
            set_history_chart(connection, int(user_id), picked)
            history_day = load_history_day(connection, int(user_id), open_day)
        return render_fragment(MacroCard(history_day, picked))
