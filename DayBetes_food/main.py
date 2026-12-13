from fasthtml.common import *
from datetime import datetime, timezone
from html import escape
import hmac
import logging
import secrets
import time
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import JSONResponse

from DayBetes_food.auth.context import reset_current_user_id, set_current_user_id
from DayBetes_food.auth.cookies import set_auth_cookies
from DayBetes_food.auth.security import generate_token
from DayBetes_food.auth.shortcut import authenticate_shortcut, bearer_token
from DayBetes_food.domain.shortcut import SHORTCUT_PATH_PREFIX
from DayBetes_food.routes.auth_routes import _client_ip
from DayBetes_food.auth.service import get_session_with_user, is_csrf_valid, refresh_session
from DayBetes_food.components.app_head import MANIFEST_PATH
from DayBetes_food.config import (
    ASSISTANT_ENABLED,
    CSRF_COOKIE_NAME,
    DB_INIT_ON_STARTUP,
    SESSION_COOKIE_NAME,
    SESSION_COOKIE_SAMESITE,
    SESSION_COOKIE_SECURE,
    SESSION_REFRESH_SECONDS,
)
from DayBetes_food.database.db_init import init_db
from DayBetes_food.services.assistant_turns import fail_interrupted_turns, shutdown_assistant_turns
from DayBetes_food.database.connection import close_pool, get_connection
from DayBetes_food.errors import (
    AppError,
    AuthenticationError,
    AuthorizationError,
    InfrastructureError,
    ValidationError,
)
from DayBetes_food.body_limit import BodySizeLimitMiddleware
from DayBetes_food.security_headers import add_security_headers
from DayBetes_food.time_utils import (
    TIMEZONE_COOKIE_NAME,
    parse_timezone,
    reset_request_timezone,
    set_request_timezone,
)
from DayBetes_food.http_errors import (
    app_error_headers,
    error_json_body,
    request_id as _request_id,
)
from DayBetes_food.routes import (
    setup_assistant_routes,
    setup_auth_routes,
    setup_food_routes,
    setup_fridge_routes,
    setup_insulin_routes,
    setup_main_routes,
    setup_cart_routes,
    setup_history_routes,
    setup_settings_routes,
    setup_shortcut_routes,
    setup_glucose_routes,
    setup_fitness_routes,
    setup_meal_guess_routes,
    setup_study_log_routes,
    setup_undo_routes,
    setup_welcome_routes,
)
from DayBetes_food.routes.undo_routes import undo_middleware
from DayBetes_food.routes.http_methods import check_single_method_routes, single_method_rt


async def lifespan(app):
    # Code before the yield runs once at startup, before serving requests;
    # code after it runs at shutdown. Replaces on_event("startup"), removed in
    # Starlette 1.0. FastHTML expects the bare generator, without
    # @asynccontextmanager: it wraps it itself.
    if DB_INIT_ON_STARTUP:
        init_db()
    if ASSISTANT_ENABLED:
        # Turns a restart cut are failed before serving (code_conventions.md §8.12).
        fail_interrupted_turns()
    yield
    if ASSISTANT_ENABLED:
        shutdown_assistant_turns()
    close_pool()


app, fasthtml_rt = fast_app(
    title="DayBetes",
    htmlkw={"lang": "en"},
    static_path='DayBetes_food/static',
    lifespan=lifespan,
    # FastHTML's own session cookie is not used (auth has its own sessions in
    # the database). A random key per process keeps FastHTML from writing a
    # .sesskey file, which the unprivileged user of the image cannot do.
    secret_key=secrets.token_hex(32),
)

logger = logging.getLogger(__name__)


def _error_html(message: str, *, fragment: bool) -> str:
    safe_message = escape(message)
    if fragment:
        return (
            '<div class="web_container p-3 rounded-xl border border-red-200 '
            'bg-red-50 text-sm text-red-700">'
            f"{safe_message}</div>"
        )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
        f"<title>{safe_message}</title></head><body>{_error_html(message, fragment=True)}</body></html>"
    )


def _error_response(request: Request, error: AppError, request_id: str):
    is_json = "application/json" in request.headers.get("accept", "").lower()
    is_htmx = request.headers.get("HX-Request") == "true"
    headers = {"X-Request-ID": request_id}
    status_code = 200 if is_htmx and isinstance(error, ValidationError) else error.status_code
    if is_json:
        return JSONResponse(
            error_json_body(error, request_id),
            status_code=error.status_code,
            headers=headers,
        )
    return HTMLResponse(
        _error_html(error.public_message, fragment=is_htmx),
        status_code=status_code,
        headers=headers,
    )


async def _handle_app_error(request: Request, error: AppError):
    request_id = _request_id(request)
    if error.log_level == "error":
        cause = error.__cause__
        if cause is not None:
            logger.error(
                "Application error",
                exc_info=(type(cause), cause, cause.__traceback__),
                extra={"error_code": error.code, "request_id": request_id},
            )
        else:
            logger.error(
                "Application error",
                extra={"error_code": error.code, "request_id": request_id},
            )
    return _error_response(request, error, request_id)


async def _handle_unexpected_error(request: Request, error: Exception):
    request_id = _request_id(request)
    logger.error(
        "Unexpected application error",
        exc_info=(type(error), error, error.__traceback__),
        extra={"error_code": "infrastructure_error", "request_id": request_id},
    )
    # Starlette answers this one outside every middleware.
    return add_security_headers(_error_response(request, InfrastructureError(), request_id))


app.add_exception_handler(AppError, _handle_app_error)
app.add_exception_handler(Exception, _handle_unexpected_error)

app.add_middleware(GZipMiddleware, minimum_size=512)

STATIC_CACHE_CONTROL = "public, max-age=604800"
PRELOAD_CACHE_CONTROL = "private, max-age=10"
ASSET_PREFIXES = ("/css/", "/js/", "/images/")
# Prefixes end in "/" so that a future route such as /authors or /images-admin
# is not public by accident; the exact paths are listed apart.
PUBLIC_PATH_PREFIXES = ("/auth/", "/css/", "/js/", "/images/")
PUBLIC_EXACT_PATHS = {"/", "/auth", "/favicon.ico", "/robots.txt", MANIFEST_PATH}
# Everything else needs the CSRF token, also a method nobody has thought of (§5.2).
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# Forms sent before there is a session, with the page that shows each one. There is no
# session to tie their token to, so they only prove it matches the cookie (§5.2).
SESSIONLESS_FORM_PAGES = {"/auth/login/submit": "/auth/login", "/auth/register/submit": "/auth/register"}


def _is_public_path(path: str) -> bool:
    return path in PUBLIC_EXACT_PATHS or path.startswith(PUBLIC_PATH_PREFIXES)


def _is_htmx_request(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def _supplied_csrf_token_is_valid(path: str, supplied_token: str, csrf_cookie: str, session_row) -> bool:
    """Double submit, plus the token stored with the session when there can be one (§5.2)."""
    if not supplied_token or not hmac.compare_digest(supplied_token.encode(), csrf_cookie.encode()):
        return False
    return path in SESSIONLESS_FORM_PAGES or is_csrf_valid(session_row, supplied_token)


def _response_sets_cookie(response, cookie_name: str) -> bool:
    prefix = f"{cookie_name}=".encode()
    return any(key == b"set-cookie" and value.startswith(prefix) for key, value in response.raw_headers)


def _read_session(session_cookie: str):
    """`(session, refreshed)`: the session and its user, or None without a valid one,
    and whether it was due and has just been refreshed."""
    refreshed = False
    with get_connection() as connection:
        session_row = get_session_with_user(connection, session_cookie)
        if session_row:
            last_seen = session_row.last_seen_at
            if last_seen and (datetime.now(timezone.utc) - last_seen).total_seconds() >= SESSION_REFRESH_SECONDS:
                refreshed = refresh_session(connection, session_row.id)
        return session_row, refreshed


async def _shortcut_request(request: Request, call_next):
    """The iPhone shortcut's routes (code_conventions.md §5.2.1): only a token in
    `Authorization: Bearer`. No session, no cookies and no CSRF: a browser never
    sends that header by itself. Its errors are JSON in the §6 format."""
    try:
        token_id, user_id = await run_in_threadpool(
            authenticate_shortcut, bearer_token(request.headers.get("authorization", "")), _client_ip(request)
        )
    except AppError as error:
        rid = _request_id(request)
        body = error_json_body(error, rid)
        body["error"]["message"] = str(error)
        return JSONResponse(body, status_code=error.status_code, headers={"X-Request-ID": rid})
    request.state.user = {"id": user_id}
    request.state.shortcut_token_id = token_id
    ctx_token = set_current_user_id(user_id)
    try:
        return await call_next(request)
    finally:
        reset_current_user_id(ctx_token)


async def auth_security_middleware(request: Request, call_next):
    # Static assets and the manifest are cacheable (Cache-Control: public, see
    # add_response_headers) and may be served from a CDN/edge. If this path
    # wrote a CSRF cookie here, that Set-Cookie header could be cached and
    # replayed to different visitors, poisoning their CSRF cookie with a token
    # that does not belong to their session. A GET for a public asset has
    # nothing to authenticate or CSRF-validate.
    path = request.url.path
    if request.method in SAFE_METHODS and (path.startswith(ASSET_PREFIXES) or path == MANIFEST_PATH):
        return await call_next(request)
    if path.startswith(SHORTCUT_PATH_PREFIX):
        return await _shortcut_request(request, call_next)

    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME) or generate_token()
    request.state.csrf_token = csrf_cookie
    request.state.user = None

    session_cookie = request.cookies.get(SESSION_COOKIE_NAME, "")
    session_row, session_refreshed = None, False
    if session_cookie:
        # In a thread: the driver is synchronous, and waiting for the database
        # here would stop every other request of the process.
        session_row, session_refreshed = await run_in_threadpool(_read_session, session_cookie)
        if session_row:
            request.state.user = {
                "id": session_row.user_id,
                "email": session_row.email,
                "username": session_row.username,
            }

    if request.method not in SAFE_METHODS:
        supplied_token = request.headers.get("X-CSRF-Token", "")
        if not supplied_token and request.headers.get("content-type", "").startswith("application/x-www-form-urlencoded"):
            # Caches the body: form() alone consumes it, and the route would get an empty form.
            await request.body()
            form = await request.form()
            supplied_token = str(form.get("csrf_token", ""))

        if not _supplied_csrf_token_is_valid(request.url.path, supplied_token, csrf_cookie, session_row):
            # A plain form sent with an old token: its page again, with a valid one,
            # instead of a JSON error the browser would show as it is.
            form_page = SESSIONLESS_FORM_PAGES.get(request.url.path)
            if form_page:
                return RedirectResponse(url=form_page, status_code=303)
            # A CSRF failure is a `403` with a generic message (§9), but in the
            # project's error format: the middleware runs outside the global
            # boundary (an exception raised here never reaches
            # `_handle_app_error`), so it builds the response through the same
            # shared channel instead of improvising `{"detail": ...}`, which §6
            # forbids. For HTMX the body is empty and the notice travels in the
            # §7.1 headers, as in the cart routes: that way the "tab left open
            # since yesterday" gets its own message instead of an opaque `403`
            # (finding 52 of audit/audit_intake_event.md).
            csrf_error = AuthorizationError()
            csrf_message = "Your session has expired. Reload the page and try again."
            if _is_htmx_request(request):
                return HTMLResponse(
                    "",
                    status_code=csrf_error.status_code,
                    headers=app_error_headers(request, csrf_error, csrf_message),
                )
            csrf_request_id = _request_id(request)
            return JSONResponse(
                error_json_body(csrf_error, csrf_request_id),
                status_code=csrf_error.status_code,
                headers={"X-Request-ID": csrf_request_id},
            )

    if not request.state.user and not _is_public_path(request.url.path):
        if _is_htmx_request(request):
            return HTMLResponse("", status_code=401, headers={"HX-Redirect": "/auth/login"})
        if request.method == "GET":
            return RedirectResponse(url="/auth/login", status_code=302)
        # Same reason as the `403` above: the single §6 format, no
        # `{"detail": ...}`.
        auth_error = AuthenticationError()
        auth_request_id = _request_id(request)
        return JSONResponse(
            error_json_body(auth_error, auth_request_id),
            status_code=auth_error.status_code,
            headers={"X-Request-ID": auth_request_id},
        )

    ctx_token = set_current_user_id(request.state.user["id"] if request.state.user else None)
    # The browser's zone for this request (time_utils, measurement §9).
    tz_token = set_request_timezone(parse_timezone(request.cookies.get(TIMEZONE_COOKIE_NAME)))
    try:
        response = await call_next(request)
    finally:
        reset_request_timezone(tz_token)
        reset_current_user_id(ctx_token)

    # The cookies last what the session lasts, so they are renewed with it; not when
    # the route just set or cleared them (login, logout), nor with a CSRF token that
    # is not the session's.
    if (
        session_refreshed
        and not _response_sets_cookie(response, SESSION_COOKIE_NAME)
        and is_csrf_valid(session_row, csrf_cookie)
    ):
        set_auth_cookies(response, session_token=session_cookie, csrf_token=csrf_cookie)

    # If the route itself (e.g. login/register) already set the CSRF cookie
    # bound to the session it just created, do not overwrite it with the
    # "orphan" token generated at the start of this function: doing so left the
    # browser with a cookie that was never stored in auth_sessions, and every
    # later POST (logout included) failed with 403.
    if request.cookies.get(CSRF_COOKIE_NAME) != csrf_cookie and not _response_sets_cookie(response, CSRF_COOKIE_NAME):
        response.set_cookie(
            CSRF_COOKIE_NAME,
            csrf_cookie,
            httponly=False,
            secure=SESSION_COOKIE_SECURE,
            samesite=SESSION_COOKIE_SAMESITE,
            path="/",
        )
    return response

async def add_response_headers(request, call_next):
    """Security headers for every response, the ones the auth middleware answers by
    itself included (§5.5), the cache of the assets and, with a session, the time
    the server took (§8.4)."""
    started = time.perf_counter()
    response = add_security_headers(await call_next(request))
    # Not without a session: how long a login takes is nobody's business.
    if getattr(request.state, "user", None):
        response.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - started) * 1000:.1f}"
    path = request.url.path
    if path.startswith(ASSET_PREFIXES):
        response.headers.setdefault("Cache-Control", STATIC_CACHE_CONTROL)
    elif request.headers.get("HX-Preloaded") == "true" and request.method == "GET" and response.status_code == 200:
        # A preload is kept 10 s in this browser only, so the tap that follows
        # finds it (frontend_conventions.md §12). It varies on X-Data-Version,
        # which preload.js raises after every save, so it never outlives a change.
        response.headers["Cache-Control"] = PRELOAD_CACHE_CONTROL
        response.headers["Vary"] = "HX-Request, X-Data-Version"
    return response


# Starlette 1.0 removed the @app.middleware decorator. Each add_middleware
# wraps the previous ones, so the order of these lines sets the execution
# order: the body limit is the outer layer and GZip the inner one.
# Inside the auth middleware, which sets the user it needs (frontend §9.17).
app.add_middleware(BaseHTTPMiddleware, dispatch=undo_middleware)
app.add_middleware(BaseHTTPMiddleware, dispatch=auth_security_middleware)
app.add_middleware(BaseHTTPMiddleware, dispatch=add_response_headers)
# Outermost: a too large body is stopped before anything reads it (H-31).
app.add_middleware(BodySizeLimitMiddleware)

# --- COMPONENT INITIALIZATION ---

rt = single_method_rt(fasthtml_rt)

setup_main_routes(rt)

setup_auth_routes(rt)

setup_food_routes(rt)

setup_fridge_routes(rt)

setup_insulin_routes(rt)

setup_cart_routes(rt)

setup_history_routes(rt)

setup_settings_routes(rt)
setup_shortcut_routes(rt)
setup_glucose_routes(rt)
setup_fitness_routes(rt)
setup_meal_guess_routes(rt)
setup_study_log_routes(rt)
setup_undo_routes(rt)
setup_welcome_routes(rt)

# Only when configured: without a key its URLs are 404 (code_conventions.md §8.12).
if ASSISTANT_ENABLED:
    setup_assistant_routes(rt)

check_single_method_routes(app.routes)
