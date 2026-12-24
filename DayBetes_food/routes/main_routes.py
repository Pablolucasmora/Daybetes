from fasthtml.common import *
from starlette.responses import JSONResponse
import json
from pathlib import Path
from urllib.parse import quote_plus
from DayBetes_food.services.check_in import load_check_in_context
from DayBetes_food.routes.navigation import hx_location
from DayBetes_food.components.app_head import MANIFEST_PATH, app_manifest
from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.components.menu.layout import ReviewDot
from DayBetes_food.components.glucose_chart import glucose_card
from DayBetes_food.components.injection_meal import MEAL_NOT_READ, NEW_MEAL_VALUE
from DayBetes_food.components.history.meal_guess import MealGuessReminder
from DayBetes_food.components.menu.main_menu import main_menu
from DayBetes_food.services.glucose import load_glucose_day
from DayBetes_food.services.meal_doses import check_dose_meal, dose_meal_choice, join_day_doses, log_injection_with_new_meal, plan_meal_with_injection
from DayBetes_food.services.meal_guess import day_to_confirm
from DayBetes_food.components.scanner.scanner_main import scanner_main
from DayBetes_food.components.modal import ModalFormError
from DayBetes_food.components.ui import render_fragment, render_page
from DayBetes_food.database.connection import get_connection
from DayBetes_food.auth.service import get_user_by_id
from DayBetes_food.database.queries import (
    count_needs_review,
    create_insulin_injection,
    get_catalog_item_by_barcode,
    get_current_sensor,
    get_daily_log,
    get_logging_prefs,
    get_morning_check_in,
    get_onboarding,
    get_open_insulin_pen,
    list_insulin_brands,
    list_open_insulin_pens,
    get_injection_default_pen,
    get_usual_pens,
    list_planned_intake_events,
    list_portions_by_event,
    list_sensor_brands,
)
from DayBetes_food.domain.constants import InjectionZone, InsulinType, LoggingMode, parse_enum, parse_optional_id
from DayBetes_food.domain.catalog import parse_barcode
from DayBetes_food.domain.insulin import InsulinInjectionCreate, parse_insulin_units, parse_shot_local
from DayBetes_food.errors import AuthenticationError, AuthorizationError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.domain.insulin_pen import insulin_day_start
from DayBetes_food.time_utils import current_timezone, local_naive_to_utc_aware, local_now


def setup_main_routes(rt):
    @rt(MANIFEST_PATH)
    def get():
        """The manifest of the installed app (frontend_conventions.md §11). Public: the
        browser asks for it without cookies."""
        return JSONResponse(
            app_manifest(), media_type="application/manifest+json", headers={"Cache-Control": "public, max-age=86400"}
        )

    @rt("/")
    def get():
        return RedirectResponse(url="/menu")

    @rt("/menu")
    def get(req):
        user_id = get_current_user_id()
        user, latest_event, portions, pens, brands, review_count = None, None, [], [], [], 0
        default_pen_id, usual_pens = None, {}
        today_daily = current_sensor = card = check_in = None
        morning_check_in = True
        logging_mode, cart_meals = None, 0
        injection_meals, sensor_brands = MEAL_NOT_READ, None
        if user_id:
            with get_connection() as connection:
                # A new account answers the welcome first (frontend §9.28).
                onboarding = get_onboarding(connection, int(user_id))
                if not onboarding.welcomed:
                    if req.headers.get("HX-Request") == "true":
                        return HTMLResponse("", headers=hx_location("/welcome"))
                    return RedirectResponse(url="/welcome", status_code=303)
                user = get_user_by_id(connection, int(user_id))
                events = list_planned_intake_events(connection, int(user_id))
                latest_event, cart_meals = events[0] if events else None, len(events)
                if latest_event:
                    portions = list_portions_by_event(connection, int(user_id), latest_event.id)
                pens = list_open_insulin_pens(connection, int(user_id))
                # Basal first thing in the insulin day, else the usual rapid pen (measurement §8.4).
                default_pen_id = get_injection_default_pen(connection, int(user_id), insulin_day_start(local_now()))
                usual_pens = get_usual_pens(connection, int(user_id))
                brands = list_insulin_brands(connection, int(user_id))
                review_count = count_needs_review(connection, int(user_id))
                # The study block shows whether this morning's check-in is done (frontend §9.18).
                today_daily = get_daily_log(connection, int(user_id), local_now().date())
                morning_check_in = get_morning_check_in(connection, int(user_id))
                # What the clock asks about this morning (study §2.2 O).
                check_in = load_check_in_context(connection, int(user_id), local_now()) if morning_check_in else None
                # Quick mode has no cart-based ways in (frontend §9.2, §9.27).
                logging_mode = get_logging_prefs(connection, int(user_id)).mode
                current_sensor = get_current_sensor(connection, int(user_id))
                now_local = local_now()
                # Doses joined to their meals: the chart glues them on (frontend §9.24).
                glucose_day = load_glucose_day(connection, int(user_id), now_local.date(), current_timezone())
                card = glucose_card(join_day_doses(connection, int(user_id), glucose_day), now_local, place="home")
                # Drawn with the page, so it never pops in after it (frontend §9.2):
                # looking over the week takes a few milliseconds.
                guess_day = day_to_confirm(connection, int(user_id), now_local.date(), current_timezone())
                # The pop-ups of the page open full, with no list arriving
                # after them (frontend §9.9, §9.21).
                default_type = next((pen.insulin_type for pen in pens if pen.id == default_pen_id), InsulinType.RAPID)
                injection_meals = dose_meal_choice(
                    connection, int(user_id), now_local, current_timezone(), default_type
                )
                sensor_brands = list_sensor_brands(connection, int(user_id))
        return render_page(
            req,
            main_menu(
                user, latest_event, portions, pens, brands, review_count, default_pen_id=default_pen_id,
                today_daily=today_daily,
                morning_check_in=morning_check_in,
                logging_mode=logging_mode,
                current_sensor=current_sensor,
                glucose_card=card,
                guess_reminder=MealGuessReminder(guess_day) if user_id else None,
                injection_meals=injection_meals,
                sensor_brands=sensor_brands,
                check_in=check_in,
                cart_meals=cart_meals,
                usual_pens=usual_pens,
            ),
        )

    @rt("/menu/review_dot")
    def get(request: Request):
        """The dot of Food in the bottom bar (frontend §9.3): shown while there
        are provisional foods to review. Asked for by the bar on load and on
        `dbReviewChanged`."""
        user_id = get_current_user_id()
        count = 0
        if user_id:
            with get_connection() as connection:
                count = count_needs_review(connection, int(user_id))
        return render_fragment(ReviewDot(count))

    @rt("/menu/injection_log")
    def post(
        request: Request,
        insulin_pen_id: str = "",
        units: str = "",
        zone: str = "",
        shot_hour: str = "",
        shot_date: str = "",
        intake_event_id: str | None = None,
    ):
        """Log an injection from the menu pop-up (frontend_conventions.md §9.9). A form
        error is 200 + message inside the pop-up (code §9.5); on success an empty body
        and `injectionLogged`, which closes it, gives the notice and repaints the menu.

        With `new` as the meal, the injection goes to a new meal of the cart, which
        saves it when it is confirmed, and Food opens to fill it in; in the quick mode,
        to a meal already eaten, in the history mode of Food."""
        if request.headers.get("HX-Request") != "true":
            return app_error_response(request, AuthorizationError, "This action only works from the app.")
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(request, AuthenticationError, "Your session has expired.")
        # The pen is required (measurement §8.4), the zone is optional (decision
        # 2026-09-06), and the dose is optional for rapid and required for basal (§8.1).
        try:
            shot_time = local_naive_to_utc_aware(parse_shot_local(shot_hour, shot_date))
            pen_id = parse_optional_id(insulin_pen_id, "insulin_pen_id")
            if pen_id is None:
                raise ValidationError("Choose the pen.", fields={"insulin_pen_id": "required"})
            injection_zone = parse_enum(InjectionZone, zone, field="zone", normalize=str.lower)
            units_value = parse_insulin_units(units)
            is_new_meal = intake_event_id == NEW_MEAL_VALUE
            event_id = None if is_new_meal else parse_optional_id(intake_event_id, "intake_event_id")
        except ValidationError as error:
            return render_fragment(ModalFormError(str(error)))

        with get_connection() as connection:
            # The type is the one of the pen's brand; the INSERT checks it is an
            # open pen of the user (measurement §8.4).
            pen = get_open_insulin_pen(connection, int(user_id), pen_id)
            if pen is None:
                return app_error_response(request, NotFoundError, "That pen is no longer in use.")
            # The meal it is for, or none: a correction (study §4.7). Only rapid has one.
            try:
                if pen.insulin_type is not InsulinType.RAPID:
                    event_id, is_new_meal = None, False
                elif intake_event_id is None:
                    raise ValidationError("The meals did not load yet. Try again.", fields={"intake_event_id": "required"})
                elif event_id is not None:
                    check_dose_meal(connection, int(user_id), event_id)
            except ValidationError as error:
                return render_fragment(ModalFormError(str(error)))
            payload = InsulinInjectionCreate(
                user_id=int(user_id),
                insulin_type=pen.insulin_type,
                shot_time=shot_time,
                timezone_at_event=current_timezone().key,
                units=units_value,
                injection_zone=injection_zone,
                insulin_pen_id=pen_id,
                intake_event_id=event_id,
            )
            try:
                if is_new_meal:
                    with connection.transaction():
                        to_cart = get_logging_prefs(connection, int(user_id)).mode is not LoggingMode.QUICK
                        add_meal = plan_meal_with_injection if to_cart else log_injection_with_new_meal
                        event_id = add_meal(connection, payload)
                else:
                    create_insulin_injection(connection, payload)
            except ValidationError as error:
                return render_fragment(ModalFormError(str(error)))
            except NotFoundError:
                return app_error_response(request, NotFoundError, "That pen is no longer in use.")
        if is_new_meal:
            # Food opens with that meal chosen in `Add to`, or in its history mode (frontend §9.14).
            return HTMLResponse(
                "",
                headers={
                    "HX-Trigger": json.dumps({"injectionLogged": {"leaves": True, "in_cart": to_cart}}),
                    **hx_location(f"/food?{'cart_meal' if to_cart else 'eaten_meal'}={event_id}"),
                },
            )
        return HTMLResponse("", headers={"HX-Trigger": "injectionLogged"})

    @rt("/scanner")
    def get(req):
        return render_page(req, scanner_main())

    @rt("/data/smart_macros_cases.json")
    def get():
        # Read-only route: the static handler does not serve this .json, and
        # dbSmartMacrosSelfCheck() needs it (plan F5.3). It is only the shared
        # parse cases, no user data.
        path = Path(__file__).resolve().parent.parent / "static" / "data" / "smart_macros_cases.json"
        if not path.is_file():
            return HTMLResponse(status_code=404)
        return JSONResponse(json.loads(path.read_text(encoding="utf-8")))

    @rt("/scanner/resolve")
    def post(request: Request, barcode: str = ""):
        if request.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(request, AuthenticationError, "Your session has expired.")
        try:
            clean = parse_barcode(barcode)
        except ValidationError:
            return app_error_response(
                request, ValidationError, "Invalid barcode: it must contain only digits (8 to 48)."
            )
        if not clean:
            return app_error_response(
                request, ValidationError, "Invalid barcode: it must contain only digits (8 to 48)."
            )
        existing_id = None
        with get_connection() as connection:
            existing = get_catalog_item_by_barcode(connection, int(user_id), clean)
            if existing:
                existing_id = existing.id
        encoded = quote_plus(clean)
        existing_suffix = f"&existing_id={existing_id}" if existing_id else ""
        return HTMLResponse("", headers=hx_location(f"/food/create/catalog/form?barcode={encoded}{existing_suffix}"))
