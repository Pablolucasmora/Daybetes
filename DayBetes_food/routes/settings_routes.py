import json
from datetime import datetime

from fasthtml.common import *
from DayBetes_food.components.modal import ModalFormError
from DayBetes_food.components.settings.settings_main import (
    settings_main,
    injections_settings_page,
    injection_edit_modals,
    injections_settings_chunk,
    insulin_threshold_block,
    meals_settings_page,
    meal_type_schedule_row,
)
from DayBetes_food.components.food.tags import system_tag_for_label
from DayBetes_food.components.guide import GuideModalBody, GuidePage
from DayBetes_food.domain.guide import guide_topics_for
from DayBetes_food.components.settings.logging_settings import logging_settings_block
from DayBetes_food.components.settings.my_day_settings import MORNING_CHECK_IN_URL, morning_check_in_row
from DayBetes_food.components.settings.onboarding_settings import FOOD_REVIEW_URL, INSULIN_METHOD_URL, onboarding_settings_block
from DayBetes_food.components.settings.splash_settings import splash_food_options, splash_settings_block
from DayBetes_food.components.settings.tags_settings import tag_settings_row, tags_settings_list, tags_settings_page
from DayBetes_food.components.ui import render_page, render_fragment
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries import (
    get_onboarding,
    set_food_review,
    set_insulin_method,
    create_tag,
    delete_tag,
    get_tag,
    list_tags,
    update_tag,
    list_insulin_injections,
    get_injection_shot_time_at_offset,
    update_insulin_injection,
    delete_insulin_injection,
    get_insulin_injection,
    get_insulin_pen,
    list_insulin_pens_by_ids,
    list_open_insulin_pens,
    get_auto_insulin_min_carbs,
    get_logging_prefs,
    get_meal_type_schedule,
    get_rescue_entries_suggestions,
    list_splash_buttons,
    update_splash_button_amount,
    set_logging_prefs,
    set_auto_insulin_min_carbs,
    get_morning_check_in,
    set_morning_check_in,
    upsert_meal_type_window,
    delete_meal_type_window,
)
from DayBetes_food.domain.constants import (
    InjectionZone,
    InsulinType,
    MealType,
    PathId,
    PortionOrigin,
    parse_enum,
    parse_optional_id,
)
from DayBetes_food.domain.insulin import (
    InsulinInjectionUpdate,
    parse_auto_insulin_min_carbs,
    parse_insulin_units,
    parse_shot_local,
)
from DayBetes_food.domain.constants import InsulinMethod, LoggingField, LoggingMode, LoggingPreset
from DayBetes_food.domain.onboarding import parse_yes_no, reviews_new_foods
from DayBetes_food.domain.logging_fields import FIELD_GROUP, LoggingPrefs, prefs_for_preset, prefs_with_field
from DayBetes_food.domain.meal_type_schedule import (
    AUTO_ASSIGNABLE_MEAL_TYPES,
    resolve_meal_type_window,
)
from DayBetes_food.domain.tag import (
    TAG_NAME_TAKEN,
    TagCreate,
    TagUpdate,
    parse_tag_color,
    parse_tag_name,
    tag_color_from_name,
)
from DayBetes_food.errors import AuthenticationError, AuthorizationError, ConflictError, NotFoundError, ValidationError
from DayBetes_food.http_errors import app_error_response
from DayBetes_food.auth.context import get_current_user_id
from DayBetes_food.domain.splash_button import parse_splash_grams
from DayBetes_food.services.meal_doses import check_dose_meal, dose_meal_choice
from DayBetes_food.services.splash_button import SPLASH_GONE, remove_splash_button, save_splash_button
from DayBetes_food.time_utils import current_timezone, local_naive_to_utc_aware


INJECTIONS_PAGE_SIZE = 15
_NOT_HTMX = "This action only works from the app."
_NO_SESSION = "Your session has expired."
_INJECTION_GONE = "That injection no longer exists."


def _injection_updated(modal_id: str) -> HTMLResponse:
    """Empty body and `injectionUpdated`: static/js/insulin_pens.js closes the pop-up
    and repaints the injection log."""
    return HTMLResponse("", headers={"HX-Trigger": json.dumps({"injectionUpdated": {"modal": modal_id}})})


def _injection_meals(connection, user_id: int, rows, pens_by_id) -> dict:
    """The Meal field of each row's edit pop-up, read with the page so the
    pop-up opens with its list (frontend §9.9)."""
    zone = current_timezone()
    choices = {}
    for row in rows:
        pen = pens_by_id.get(row.insulin_pen_id)
        insulin_type = pen.insulin_type if pen else row.insulin_type
        choices[row.id] = dose_meal_choice(
            connection, user_id, row.shot_time, zone, insulin_type, row.intake_event_id, is_chosen=True
        )
    return choices


def _injection_pens(connection, user_id: int, rows) -> tuple[list, dict]:
    """Open pens for the edit selectors and the pen of each row, open or closed."""
    open_pens = list_open_insulin_pens(connection, user_id)
    row_pen_ids = {row.insulin_pen_id for row in rows if row.insulin_pen_id is not None}
    pens_by_id = {pen.id: pen for pen in open_pens}
    missing = sorted(row_pen_ids - pens_by_id.keys())
    pens_by_id.update({pen.id: pen for pen in list_insulin_pens_by_ids(connection, user_id, missing)})
    return open_pens, pens_by_id


from DayBetes_food.components.settings.shortcuts import (
    SHORTCUT_TOKENS_ID,
    new_token_notice,
    shortcut_tokens_list,
    shortcuts_settings_page,
)
from DayBetes_food.config import SESSION_COOKIE_SECURE
from DayBetes_food.database.queries import list_shortcut_tokens, revoke_shortcut_token
from DayBetes_food.services.shortcut import new_shortcut_token

def setup_settings_routes(rt):
    @rt("/settings")
    def get(req):
        user_id = get_current_user_id()
        morning_check_in = True
        if user_id:
            with get_connection() as connection:
                morning_check_in = get_morning_check_in(connection, int(user_id))
        return render_page(req, settings_main(current_user=req.state.user, morning_check_in=morning_check_in), show_cart=True)

    @rt(MORNING_CHECK_IN_URL)
    def post(req: Request, enabled: str = "", modal: str = ""):
        """The morning check-in on or off (frontend §9.18). From Settings the
        answer is the row read again; from the alarm clock's `Don't ask me
        again` (`modal`), `studyLogChanged` closes the clock and repaints the
        page, as a saved log does."""
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        if enabled not in ("true", "false"):
            return app_error_response(req, ValidationError, "Choose on or off.")
        with get_connection() as connection:
            set_morning_check_in(connection, int(user_id), enabled == "true")
            stored = get_morning_check_in(connection, int(user_id))
        if modal:
            notice = "No more check-ins. Settings brings them back."
            return HTMLResponse("", headers={"HX-Trigger": json.dumps({"studyLogChanged": {"modal": modal, "notice": notice}})})
        return render_fragment(morning_check_in_row(stored))

    # Guide of the data-quality fields (frontend_conventions.md §9.12).

    @rt("/settings/guide")
    def get(req):
        return render_page(req, GuidePage(), show_cart=False)

    @rt("/settings/guide/{topic}")
    def get(request: Request, topic: str):
        if request.headers.get("HX-Request") != "true":
            return app_error_response(request, AuthorizationError, _NOT_HTMX)
        if not get_current_user_id():
            return app_error_response(request, AuthenticationError, _NO_SESSION)
        topics = guide_topics_for(topic)
        if topics is None:
            return app_error_response(request, NotFoundError, "That guide topic does not exist.")
        return render_fragment(GuideModalBody(topics))

    # Settings Shortcuts (frontend_conventions.md §9.16, code_conventions.md §5.2.1).

    def _base_url(req) -> str:
        """This web's address as the phone reaches it, for the shortcut's URLs."""
        scheme = "https" if SESSION_COOKIE_SECURE else req.url.scheme
        return f"{scheme}://{req.headers.get('host') or req.url.netloc}"

    @rt("/settings/shortcuts")
    def get(req):
        user_id = get_current_user_id()
        if not user_id:
            raise AuthenticationError("Your session has expired.")
        with get_connection() as connection:
            tokens = list_shortcut_tokens(connection, int(user_id))
        return render_page(req, shortcuts_settings_page(tokens, _base_url(req)), show_cart=False)

    @rt("/settings/shortcuts")
    def post(req: Request, name: str = ""):
        """A new token: shown once, with the list repainted out of band."""
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, "Your session has expired.")
        with get_connection() as connection:
            try:
                token = new_shortcut_token(connection, int(user_id), name)
            except ValidationError as error:
                return app_error_response(req, error, str(error))
            tokens = list_shortcut_tokens(connection, int(user_id))
        return render_fragment(
            (
                new_token_notice(token),
                Div(shortcut_tokens_list(tokens), id=SHORTCUT_TOKENS_ID, hx_swap_oob="innerHTML"),
            )
        )

    @rt("/settings/shortcuts/{token_id}/revoke")
    def post(req: Request, token_id: PathId):
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, "Your session has expired.")
        with get_connection() as connection:
            if not revoke_shortcut_token(connection, int(user_id), token_id):
                return app_error_response(req, NotFoundError, "Token not found.")
            tokens = list_shortcut_tokens(connection, int(user_id))
        return render_fragment(shortcut_tokens_list(tokens))

    # Settings Tags (frontend_conventions.md §9.10).

    @rt("/settings/tags")
    def get(req):
        user_id = get_current_user_id()
        if not user_id:
            raise AuthenticationError("Your session has expired.")
        with get_connection() as connection:
            tags = list_tags(connection, int(user_id))
        return render_page(req, tags_settings_page(tags), show_cart=False)

    @rt("/settings/tags/list")
    def get(req, q: str = ""):
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, "Your session has expired.")
        with get_connection() as connection:
            tags = list_tags(connection, int(user_id), search=q)
        return render_fragment(tags_settings_list(tags, searching=bool((q or "").strip())))

    @rt("/settings/tags")
    def post(req: Request, name: str = ""):
        """Creates a personal tag and answers with the whole list."""
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, "Your session has expired.")
        try:
            clean_name = parse_tag_name(name)
        except ValidationError as error:
            return app_error_response(req, error, str(error))
        if system_tag_for_label(clean_name) is not None:
            return app_error_response(req, ConflictError, TAG_NAME_TAKEN)
        with get_connection() as connection:
            try:
                create_tag(
                    connection,
                    TagCreate(user_id=int(user_id), name=clean_name, color=tag_color_from_name(clean_name)),
                )
            except ConflictError as error:
                return app_error_response(req, error, str(error))
            tags = list_tags(connection, int(user_id))
        return render_fragment(tags_settings_list(tags))

    @rt("/settings/tags/{tag_id}/update")
    def post(req: Request, tag_id: PathId, name: str = "", color: str = ""):
        """Renames or recolors one of the user's tags; the row is read again by id."""
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, "Your session has expired.")
        try:
            payload = TagUpdate(name=parse_tag_name(name), color=parse_tag_color(color))
        except ValidationError as error:
            return app_error_response(req, error, str(error))
        if system_tag_for_label(payload.name) is not None:
            return app_error_response(req, ConflictError, TAG_NAME_TAKEN)
        with get_connection() as connection:
            try:
                update_tag(connection, int(user_id), tag_id, payload)
            except NotFoundError:
                return app_error_response(req, NotFoundError, "Tag not found.")
            except ConflictError as error:
                return app_error_response(req, error, str(error))
            tag = get_tag(connection, int(user_id), tag_id)
        if tag is None:
            return app_error_response(req, NotFoundError, "Tag not found.")
        return render_fragment(tag_settings_row(tag))

    @rt("/settings/tags/{tag_id}/delete")
    def post(req: Request, tag_id: PathId):
        """Deletes one of the user's tags and its links (§11.2.8); the row goes away."""
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, "Your session has expired.")
        with get_connection() as connection:
            try:
                delete_tag(connection, int(user_id), tag_id)
            except NotFoundError:
                return app_error_response(req, NotFoundError, "Tag not found.")
        return HTMLResponse("")

    @rt("/settings/meals")
    def get(req):
        """Settings > Meals (frontend_conventions.md §9.21)."""
        user_id = get_current_user_id()
        if not user_id:
            return HTMLResponse(status_code=401)
        with get_connection() as connection:
            min_carbs = get_auto_insulin_min_carbs(connection, int(user_id))
            overrides = get_meal_type_schedule(connection, int(user_id))
            logging_prefs = get_logging_prefs(connection, int(user_id))
            onboarding = get_onboarding(connection, int(user_id))
            splash_buttons = list_splash_buttons(connection, int(user_id))
        return render_page(
            req, meals_settings_page(min_carbs, overrides, logging_prefs, onboarding, splash_buttons), show_cart=False
        )

    def _save_onboarding(req: Request, save):
        """Shared by the two rows of what the welcome asked (frontend §9.28):
        `save(connection, user_id)` writes, or raises ValidationError."""
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                save(connection, int(user_id))
            except ValidationError as error:
                return app_error_response(req, ValidationError, str(error))
            onboarding = get_onboarding(connection, int(user_id))
            prefs = get_logging_prefs(connection, int(user_id))
        return render_fragment(
            onboarding_settings_block(onboarding.insulin_method, reviews_new_foods(onboarding.food_review, prefs))
        )

    @rt(INSULIN_METHOD_URL)
    def post(req: Request, insulin_method: str = ""):
        def save(connection, user_id):
            method = parse_enum(InsulinMethod, insulin_method, field="insulin_method")
            if method is None:
                raise ValidationError("Choose how you take insulin.")
            set_insulin_method(connection, user_id, method)

        return _save_onboarding(req, save)

    @rt(FOOD_REVIEW_URL)
    def post(req: Request, review: str = ""):
        return _save_onboarding(req, lambda connection, user_id: set_food_review(connection, user_id, parse_yes_no(review, "review")))

    def _save_logging(req: Request, change, open_group=None):
        """Shared by the three logging routes (frontend §9.27): `change` turns
        the stored prefs into the new ones, or raises ValidationError. The
        answer is the block read again (§6)."""
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                prefs = change(get_logging_prefs(connection, int(user_id)))
            except ValidationError as error:
                return app_error_response(req, ValidationError, str(error))
            set_logging_prefs(connection, int(user_id), prefs)
            stored = get_logging_prefs(connection, int(user_id))
        return render_fragment(logging_settings_block(stored, open_group))

    @rt("/settings/meals/logging_mode")
    def post(req: Request, mode: str = ""):
        """Quick or with meals (frontend §9.27). The list is kept as it was."""

        def change(prefs: LoggingPrefs) -> LoggingPrefs:
            chosen = parse_enum(LoggingMode, mode, field="mode")
            if chosen is None:
                raise ValidationError("Choose a mode.", fields={"mode": "required"})
            return LoggingPrefs(mode=chosen, preset=prefs.preset, fields=prefs.fields)

        response = _save_logging(req, change)
        if response.status_code == 200:
            # The cart button follows the mode on every page (frontend §9.27).
            response.headers["HX-Trigger"] = "loggingModeChanged"
        return response

    @rt("/settings/meals/logging_preset")
    def post(req: Request, preset: str = ""):
        """A shortcut ticks the list at once; only its name is kept (code §11.2.21)."""

        def change(prefs: LoggingPrefs) -> LoggingPrefs:
            chosen = parse_enum(LoggingPreset, preset, field="preset")
            if chosen is None:
                raise ValidationError("Choose a shortcut.", fields={"preset": "required"})
            return prefs_for_preset(prefs.mode, chosen)

        return _save_logging(req, change)

    @rt("/settings/meals/logging_field")
    def post(req: Request, field: str = "", ticked: str = ""):
        """Tick or untick one field. `ticked` is the state asked for, so a
        repeated request is a no-op (frontend §9.3.2)."""
        try:
            chosen = parse_enum(LoggingField, field, field="field")
        except ValidationError:
            chosen = None

        def change(prefs: LoggingPrefs) -> LoggingPrefs:
            if chosen is None:
                raise ValidationError("Invalid field.", fields={"field": "invalid"})
            if ticked not in ("true", "false"):
                raise ValidationError("Invalid ticked.", fields={"ticked": "invalid"})
            return prefs_with_field(prefs, chosen, ticked == "true")

        return _save_logging(req, change, FIELD_GROUP.get(chosen) if chosen else None)

    @rt("/settings/meals/insulin_threshold")
    def post(req: Request, auto_insulin_min_carbs: str = ""):
        """Carbs from which a planned meal gets insulin by default (measurement §8.2).
        It applies from the next change to a meal's foods, not to meals as they are."""
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, "Your session has expired.")
        try:
            grams = parse_auto_insulin_min_carbs(auto_insulin_min_carbs)
        except ValidationError as error:
            return app_error_response(req, ValidationError, str(error))
        with get_connection() as connection:
            set_auto_insulin_min_carbs(connection, int(user_id), grams)
            stored = get_auto_insulin_min_carbs(connection, int(user_id))
        return render_fragment(insulin_threshold_block(stored))

    def _splash_block(connection, user_id: int):
        """The block read again after a change (frontend §6, §9.21)."""
        return render_fragment(splash_settings_block(list_splash_buttons(connection, user_id)))

    @rt("/settings/meals/splash/options")
    def get(req: Request, q: str = ""):
        """The user's foods and dishes that match `q`, to pick a splash button.
        Base recipes are left out: a button adds one food (code §11.2.24)."""
        if req.headers.get("HX-Request") != "true":
            return app_error_response(req, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        search = (q or "").strip()[:100]
        rows = []
        if search:
            with get_connection() as connection:
                rows = get_rescue_entries_suggestions(connection, int(user_id), kind=None, search=search, limit=12)
            origins = {origin.value for origin in PortionOrigin}
            rows = [row for row in rows if row["entry_type"] in origins]
        return render_fragment(splash_food_options(rows, searching=bool(search)))

    @rt("/settings/meals/splash")
    def post(req: Request, entry_type: str = "", entry_id: str = "", amount_g: str = ""):
        """Add a food to the splash buttons, last, with `amount_g` grams; a food
        already there takes the new grams. 422 for bad values, 404 for a food the
        user cannot see, 409 with the list full."""
        if req.headers.get("HX-Request") != "true":
            return app_error_response(req, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        try:
            origin = parse_enum(PortionOrigin, entry_type, field="entry_type")
            origin_id = parse_optional_id(entry_id, "entry_id")
            if origin is None or origin_id is None:
                raise ValidationError("Choose a food.", fields={"entry_id": "required"})
            grams = parse_splash_grams(amount_g)
        except ValidationError as error:
            return app_error_response(req, ValidationError, str(error))
        with get_connection() as connection:
            try:
                with connection.transaction():
                    save_splash_button(connection, int(user_id), origin, origin_id, grams)
            except NotFoundError:
                return app_error_response(req, NotFoundError, "Food not found.")
            except ConflictError as error:
                return app_error_response(req, ConflictError, str(error))
            return _splash_block(connection, int(user_id))

    @rt("/settings/meals/splash/{splash_button_id}/amount")
    def post(req: Request, splash_button_id: PathId, amount_g: str = ""):
        """The grams of one splash button. 422 for a bad value (§7.1 channel)."""
        if req.headers.get("HX-Request") != "true":
            return app_error_response(req, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        try:
            grams = parse_splash_grams(amount_g)
        except ValidationError as error:
            return app_error_response(req, ValidationError, str(error))
        with get_connection() as connection:
            try:
                update_splash_button_amount(connection, int(user_id), splash_button_id, grams)
            except NotFoundError:
                return app_error_response(req, NotFoundError, SPLASH_GONE)
            return _splash_block(connection, int(user_id))

    @rt("/settings/meals/splash/{splash_button_id}/delete")
    def post(req: Request, splash_button_id: PathId):
        """Remove a splash button for good; the next ones move up."""
        if req.headers.get("HX-Request") != "true":
            return app_error_response(req, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                with connection.transaction():
                    remove_splash_button(connection, int(user_id), splash_button_id)
            except NotFoundError:
                return app_error_response(req, NotFoundError, SPLASH_GONE)
            return _splash_block(connection, int(user_id))

    @rt("/settings/meal_type_schedule/update")
    def post(req: Request, meal_type: str = "", start_time: str = "", end_time: str = ""):
        """
        Autosave of a time slot (start_time and end_time always together, see
        the meal_type_schedule_row docstring). meal_type is restricted to
        AUTO_ASSIGNABLE_MEAL_TYPES: snack/rescue never have a slot here
        (decision 2026-09-11).
        """
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return HTMLResponse(status_code=401)
        try:
            parsed_meal_type = MealType(meal_type)
        except ValueError:
            return HTMLResponse(status_code=422)
        if parsed_meal_type not in AUTO_ASSIGNABLE_MEAL_TYPES:
            return HTMLResponse(status_code=422)
        try:
            parsed_start = datetime.strptime((start_time or "").strip(), "%H:%M").time()
            parsed_end = datetime.strptime((end_time or "").strip(), "%H:%M").time()
        except ValueError:
            return HTMLResponse(status_code=422)
        with get_connection() as connection:
            try:
                upsert_meal_type_window(
                    connection,
                    user_id=int(user_id),
                    meal_type=parsed_meal_type,
                    start_time=parsed_start,
                    end_time=parsed_end,
                )
            except ValidationError:
                return HTMLResponse(status_code=422)
            overrides = get_meal_type_schedule(connection, int(user_id))
        return render_fragment(
            meal_type_schedule_row(
                parsed_meal_type,
                *resolve_meal_type_window(parsed_meal_type, overrides),
                is_default=parsed_meal_type not in overrides,
            )
        )

    @rt("/settings/meal_type_schedule/reset")
    def post(req: Request, meal_type: str = ""):
        """Delete the customized slot: the row goes back to showing (and using) the code default."""
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return HTMLResponse(status_code=401)
        try:
            parsed_meal_type = MealType(meal_type)
        except ValueError:
            return HTMLResponse(status_code=422)
        if parsed_meal_type not in AUTO_ASSIGNABLE_MEAL_TYPES:
            return HTMLResponse(status_code=422)
        with get_connection() as connection:
            delete_meal_type_window(connection, user_id=int(user_id), meal_type=parsed_meal_type)
            overrides = get_meal_type_schedule(connection, int(user_id))
        return render_fragment(
            meal_type_schedule_row(
                parsed_meal_type,
                *resolve_meal_type_window(parsed_meal_type, overrides),
                is_default=True,
            )
        )

    @rt("/settings/injections")
    def get(req):
        user_id = get_current_user_id()
        if not user_id:
            return HTMLResponse(status_code=401)
        with get_connection() as connection:
            rows = list_insulin_injections(
                connection,
                user_id=int(user_id),
                limit=INJECTIONS_PAGE_SIZE,
                offset=0,
            )
            open_pens, pens_by_id = _injection_pens(connection, int(user_id), rows)
            meal_choices = _injection_meals(connection, int(user_id), rows, pens_by_id)
        first_chunk = injections_settings_chunk(
            rows=rows,
            offset=0,
            page_size=INJECTIONS_PAGE_SIZE,
            previous_day=None,
            open_pens=open_pens,
            pens_by_id=pens_by_id,
            meal_choices=meal_choices,
        )
        return render_page(req, injections_settings_page(first_chunk), show_cart=False)

    @rt("/settings/injections/list")
    def get(req, offset: int = 0):
        if req.headers.get("HX-Request") != "true":
            return HTMLResponse(status_code=403)
        user_id = get_current_user_id()
        if not user_id:
            return HTMLResponse(status_code=401)
        clean_offset = max(0, int(offset or 0))
        with get_connection() as connection:
            rows = list_insulin_injections(
                connection,
                user_id=int(user_id),
                limit=INJECTIONS_PAGE_SIZE,
                offset=clean_offset,
            )
            previous_shot = get_injection_shot_time_at_offset(
                connection,
                user_id=int(user_id),
                offset=clean_offset,
            )
            open_pens, pens_by_id = _injection_pens(connection, int(user_id), rows)
            meal_choices = _injection_meals(connection, int(user_id), rows, pens_by_id)
        previous_day = previous_shot.date() if previous_shot else None
        return injections_settings_chunk(
            rows=rows,
            offset=clean_offset,
            page_size=INJECTIONS_PAGE_SIZE,
            previous_day=previous_day,
            open_pens=open_pens,
            pens_by_id=pens_by_id,
            meal_choices=meal_choices,
        )

    @rt("/settings/injections/{injection_id}/edit")
    def get(req: Request, injection_id: PathId):
        """The edit pop-up of one injection, with `Delete` and its confirmation,
        for a page that does not carry it: the History (frontend §9.14)."""
        if req.headers.get("HX-Request") != "true":
            return app_error_response(req, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            injection = get_insulin_injection(connection, int(user_id), int(injection_id))
            if injection is None:
                return app_error_response(req, NotFoundError, _INJECTION_GONE)
            open_pens, pens_by_id = _injection_pens(connection, int(user_id), [injection])
            meal_choices = _injection_meals(connection, int(user_id), [injection], pens_by_id)
        return render_fragment(injection_edit_modals(injection, open_pens, pens_by_id, meal_choices[injection.id]))

    @rt("/settings/injections/{injection_id}/delete")
    def post(req: Request, injection_id: PathId):
        """Delete an injection. Errors go through the visible error channel
        (error_conventions.md §7.1); success is `injectionUpdated`, which closes the
        pop-up and repaints the log."""
        if req.headers.get("HX-Request") != "true":
            return app_error_response(req, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        with get_connection() as connection:
            try:
                delete_insulin_injection(connection, user_id=int(user_id), injection_id=int(injection_id))
            except NotFoundError:
                return app_error_response(req, NotFoundError, _INJECTION_GONE)
        return _injection_updated(f"settings_injection_delete_{injection_id}")

    @rt("/settings/injections/{injection_id}/update")
    def post(
        req: Request,
        injection_id: PathId,
        insulin_pen_id: str = "",
        units: str = "",
        zone: str = "",
        shot_hour: str = "",
        shot_date: str = "",
        intake_event_id: str | None = None,
    ):
        """Edit an injection (frontend_conventions.md §9.9). A form error is 200 +
        message inside the pop-up (code §9.5); success is `injectionUpdated`."""
        if req.headers.get("HX-Request") != "true":
            return app_error_response(req, AuthorizationError, _NOT_HTMX)
        user_id = get_current_user_id()
        if not user_id:
            return app_error_response(req, AuthenticationError, _NO_SESSION)
        # The pen ('' = keep an old injection without one), the zone, required in
        # this form, and the dose: optional for rapid, required for basal (§8.1).
        try:
            shot_time = local_naive_to_utc_aware(parse_shot_local(shot_hour, shot_date))
            pen_id = parse_optional_id(insulin_pen_id, "insulin_pen_id")
            injection_zone = parse_enum(InjectionZone, zone, field="zone", normalize=str.lower)
            if injection_zone is None:
                raise ValidationError("Choose the injection zone.", fields={"zone": "required"})
            units_value = parse_insulin_units(units)
            event_id = parse_optional_id(intake_event_id, "intake_event_id")
        except ValidationError as error:
            return render_fragment(ModalFormError(str(error)))

        with get_connection() as connection:
            # The type is the one of the pen's brand (measurement §8.4); without a
            # pen, the injection keeps its own. The UPDATE checks the pen fits.
            current = get_insulin_injection(connection, int(user_id), int(injection_id))
            if current is None:
                return app_error_response(req, NotFoundError, _INJECTION_GONE)
            if pen_id is None:
                parsed_insulin_type = current.insulin_type
            else:
                pen = get_insulin_pen(connection, int(user_id), pen_id)
                if pen is None:
                    return app_error_response(req, NotFoundError, "That pen no longer exists.")
                parsed_insulin_type = pen.insulin_type
            # Only a rapid one has a meal; if the list did not load, it keeps its own.
            if parsed_insulin_type is not InsulinType.RAPID:
                event_id = None
            elif intake_event_id is None:
                event_id = current.intake_event_id
            elif event_id is not None and event_id != current.intake_event_id:
                try:
                    check_dose_meal(connection, int(user_id), event_id)
                except ValidationError as error:
                    return render_fragment(ModalFormError(str(error)))
            payload = InsulinInjectionUpdate(
                insulin_type=parsed_insulin_type,
                shot_time=shot_time,
                injection_zone=injection_zone,
                units=units_value,
                insulin_pen_id=pen_id,
                intake_event_id=event_id,
            )
            try:
                update_insulin_injection(
                    connection,
                    user_id=int(user_id),
                    injection_id=int(injection_id),
                    payload=payload,
                )
            except ValidationError as error:
                return render_fragment(ModalFormError(str(error)))
            except NotFoundError:
                # The row is there (read above): the chosen pen does not fit it.
                return render_fragment(ModalFormError("That pen is no longer in use. Choose another one."))
        return _injection_updated(f"settings_injection_edit_{injection_id}")
