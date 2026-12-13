import ipaddress
import logging

from fasthtml.common import *
from html import escape
from urllib.parse import quote_plus
from DayBetes_food.components.app_head import APP_HEAD_HTML
from DayBetes_food.database.queries import update_password_hash

logger = logging.getLogger(__name__)

from DayBetes_food.auth.cookies import clear_auth_cookies, set_auth_cookies
from DayBetes_food.auth.security import (
    generate_token,
    hash_password,
    burn_password_check,
    hash_token,
    is_strong_password,
    is_valid_email,
    is_valid_username,
    normalize_identifier,
    sanitize_text,
    verify_password,
)
from DayBetes_food.auth.models import USER_EMAIL_MAX_LENGTH, CreateUserCommand
from DayBetes_food.errors import ConflictError
from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.auth.service import (
    GENERIC_AUTH_ERROR,
    RATE_LIMITED_ERROR,
    clear_login_failures,
    create_session,
    create_user,
    get_user_by_identifier,
    purge_expired_sessions,
    register_login_failure,
    revoke_session,
    touch_user_login,
    rate_limit_login_allowed,
)
from DayBetes_food.config import (
    REGISTRATION_ENABLED,
    SESSION_COOKIE_NAME,
    TRUST_CF_CONNECTING_IP,
)
from DayBetes_food.database.connection import get_connection


def _normalize_ip(raw: str) -> str | None:
    """Validate and normalize an IP as in infra_conventions §9: IPv4 as is,
    IPv4-mapped IPv6 as that IPv4, and any other IPv6 as its /64."""
    try:
        ip = ipaddress.ip_address((raw or "").strip())
    except ValueError:
        return None
    if ip.version == 4:
        return str(ip)
    # Before the /64: ::ffff:a.b.c.d is an IPv4 client, and grouping it by /64
    # would put every IPv4 client under the same key.
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ipaddress.ip_network(f"{ip}/64", strict=False))


def _client_ip(request: Request) -> str:
    # X-Forwarded-For is never used: it can be spoofed (infra_conventions §9).
    if TRUST_CF_CONNECTING_IP:
        cf_ip = _normalize_ip(request.headers.get("cf-connecting-ip", ""))
        if cf_ip:
            return cf_ip
    if request.client:
        return _normalize_ip(request.client.host) or ""
    return ""


def _form_shell(title: str, action: str, csrf_token: str, fields_html: str, submit_text: str, alt_text: str, alt_href: str, error: str = "", status_code: int = 200, notice: str = ""):
    safe_title = escape(title)
    safe_action = escape(action)
    safe_csrf = escape(csrf_token or "")
    safe_submit = escape(submit_text)
    safe_alt_text = escape(alt_text)
    safe_alt_href = escape(alt_href)
    safe_error = escape(error or "")

    # A success notice is not an error: it does not go red.
    error_block = (
        f'<div class="text-sm text-red-700 text-center">{safe_error}</div>'
        if safe_error else
        f'<div class="text-sm font-medium text-ink text-center">{escape(notice)}</div>'
        if notice else
        '<div class="hidden"></div>'
    )
    alt_link = (
        f'<a href="{safe_alt_href}" class="text-sm text-gray-700 underline text-center">{safe_alt_text}</a>'
        if safe_alt_href else
        ""
    )
    html = f"""
    <!doctype html>
    <html lang="en" style="background-color: var(--color-page);">
      <head>
        <meta charset="utf-8">
        {APP_HEAD_HTML}
        <title>{safe_title}</title>
        <link rel="icon" type="image/svg+xml" href="/images/ui/favicon.svg?v=2">
        <link rel="stylesheet" href="{asset_busted("/css/output.css")}">
        <script src="{asset_busted("/js/browser_tweaks.js")}" defer></script>
        <script src="{asset_busted("/js/timezone.js")}" defer></script>
      </head>
      <body>
        <div class="min-h-dvh flex flex-col items-center justify-center gap-4 px-4">
          <div class="flex flex-col items-center gap-1 text-center">
            <img src="{asset_busted("/images/ui/Logo_DayBetes.webp")}" alt="DayBetes logo" class="w-52 mb-4">
            <h1 class="text-2xl font-bold text-gray-800">{safe_title}</h1>
            <p class="text-sm text-gray-600">Secure access to DayBetes</p>
          </div>
          <form action="{safe_action}" method="post" class="web_container p-5 rounded-3xl flex flex-col gap-3 w-full md:w-md lg:w-md">
            <input type="hidden" name="csrf_token" value="{safe_csrf}">
            {fields_html}
            <button type="submit" class="web_button w-full py-2.5 text-sm">{safe_submit}</button>
          </form>
          {error_block}
          {alt_link}
        </div>
      </body>
    </html>
    """
    return HTMLResponse(html, status_code=status_code)


def _redirect_with_error(path: str, message: str):
    return RedirectResponse(url=f"{path}?error={quote_plus(message)}", status_code=303)


def _registration_form(request: Request, error: str = "", status_code: int = 200):
    return _form_shell(
        title="Create account",
        action="/auth/register/submit",
        csrf_token=getattr(request.state, "csrf_token", ""),
        fields_html=f"""
            <input name="username" placeholder="Username (3-32 characters)" required="required"
              maxlength="32"
              class="web_input border border-white rounded-lg px-3 py-2 text-sm">
            <input type="email" name="email" placeholder="Email" required="required"
              maxlength="{USER_EMAIL_MAX_LENGTH}"
              class="web_input border border-white rounded-lg px-3 py-2 text-sm">
            <p class="text-xs text-gray-600">
              Username: 3-32 characters, only letters, numbers and underscore (_).
            </p>
            <input type="password" name="password" placeholder="Strong password" required="required"
              class="web_input border border-white rounded-lg px-3 py-2 text-sm">
            <input type="password" name="password_confirm" placeholder="Repeat password" required="required"
              class="web_input border border-white rounded-lg px-3 py-2 text-sm">
            <p class="text-xs text-gray-600">
              At least 12 characters and 3 of 4: uppercase, lowercase, numbers and symbols.
            </p>
        """,
        submit_text="Sign up",
        alt_text="Already have an account? Log in",
        alt_href="/auth/login",
        error=error,
        status_code=status_code,
    )


ACCOUNT_CREATED_NOTICE = "Account created. Log in to continue."


def _login_form(request: Request, error: str = "", status_code: int = 200, notice: str = ""):
    return _form_shell(
        title="Log in",
        action="/auth/login/submit",
        csrf_token=getattr(request.state, "csrf_token", ""),
        fields_html=f"""
            <input name="identifier" placeholder="Email or username" required="required"
              maxlength="{USER_EMAIL_MAX_LENGTH}"
              class="web_input border border-white rounded-lg px-3 py-2 text-sm">
            <input type="password" name="password" placeholder="Password" required="required"
              class="web_input border border-white rounded-lg px-3 py-2 text-sm">
        """,
        submit_text="Log in",
        alt_text="No account yet? Sign up" if REGISTRATION_ENABLED else "",
        alt_href="/auth/register" if REGISTRATION_ENABLED else "",
        error=error,
        status_code=status_code,
        notice=notice,
    )


def _setup_registration_routes(rt):
    @rt("/auth/register")
    def get(req: Request):
        if getattr(req.state, "user", None):
            return RedirectResponse(url="/menu", status_code=303)

        return _registration_form(req, error=req.query_params.get("error", ""))

    @rt("/auth/register/submit")
    def post(
        request: Request,
        username: str = "",
        email: str = "",
        password: str = "",
        password_confirm: str = "",
    ):
        if getattr(request.state, "user", None):
            return RedirectResponse(url="/menu", status_code=303)

        # Every attempt counts, valid or not, per client IP (§5.2): signing up
        # has no failure to wait for, and it creates rows.
        limiter_key_hash = hash_token(f"register:{_client_ip(request)}")
        with get_connection() as connection:
            if not rate_limit_login_allowed(connection, limiter_key_hash):
                return _registration_form(request, error=RATE_LIMITED_ERROR, status_code=429)
            register_login_failure(connection, limiter_key_hash)

        username = normalize_identifier(sanitize_text(username))
        email = normalize_identifier(sanitize_text(email))

        # `is_valid_username` limits it to 3-32 characters, stricter than the
        # column's VARCHAR(50): rejecting by regex already covers the limit.
        if not is_valid_username(username):
            return _redirect_with_error("/auth/register", "Invalid username: use 3-32 characters (letters, numbers or _)")
        # `is_valid_email` does not limit length, so the column limit is
        # checked and rejected here; it used to be silently truncated, which
        # could register an account with an email other than the one typed
        # (§7.3).
        if len(email) > USER_EMAIL_MAX_LENGTH:
            return _redirect_with_error(
                "/auth/register",
                f"Invalid email: at most {USER_EMAIL_MAX_LENGTH} characters",
            )
        if not is_valid_email(email):
            return _redirect_with_error("/auth/register", "Invalid email")
        if password != password_confirm or not is_strong_password(password):
            return _redirect_with_error(
                "/auth/register",
                "Invalid password: at least 12 characters and 3 of 4 types (uppercase, lowercase, numbers, symbols)",
            )

        try:
            with get_connection() as connection:
                user_id = create_user(
                    connection,
                    CreateUserCommand(
                        email=email,
                        username=username,
                        password_hash=hash_password(password),
                    ),
                )
        except ConflictError:
            return _redirect_with_error("/auth/register", "That email or username is already registered")

        # Straight in, to the welcome (decision of the user, 2026-12-12): the
        # same session as a login, opened only once the account exists. When
        # sign-up needs a verified email, the session waits for it
        # (code_conventions.md §5.2).
        session_token = generate_token()
        csrf_token = generate_token()
        try:
            with get_connection() as connection:
                with connection.transaction():
                    touch_user_login(connection, user_id, commit=False)
                    create_session(
                        connection,
                        user_id=user_id,
                        session_token=session_token,
                        csrf_token=csrf_token,
                        ip_hash=hash_token(_client_ip(request)),
                        user_agent_hash=hash_token(request.headers.get("user-agent", "")),
                        commit=False,
                    )
        except Exception:
            # The account is there: logging in by hand still works.
            logger.error("Session after sign-up failed for user_id=%s", user_id, exc_info=True)
            return RedirectResponse(url="/auth/login?created=1", status_code=303)

        response = RedirectResponse(url="/welcome", status_code=303)
        set_auth_cookies(response, session_token=session_token, csrf_token=csrf_token)
        return response


def setup_auth_routes(rt):
    @rt("/auth/login")
    def get(req: Request):
        if getattr(req.state, "user", None):
            return RedirectResponse(url="/menu", status_code=303)

        # A fixed text, not one from the URL: a link cannot make the page say anything.
        notice = ACCOUNT_CREATED_NOTICE if req.query_params.get("created") == "1" else ""
        return _login_form(req, error=req.query_params.get("error", ""), notice=notice)

    if REGISTRATION_ENABLED:
        _setup_registration_routes(rt)

    @rt("/auth/login/submit")
    def post(request: Request, identifier: str = "", password: str = ""):
        if getattr(request.state, "user", None):
            return RedirectResponse(url="/menu", status_code=303)

        identifier = normalize_identifier(sanitize_text(identifier))
        limiter_key_hash = hash_token(f"{identifier}:{_client_ip(request)}")

        with get_connection() as connection:
            purge_expired_sessions(connection)
            if not rate_limit_login_allowed(connection, limiter_key_hash):
                # 429 so the client can tell a block from a wrong password
                # (§5.2). The block is per identifier and IP, and a missing
                # user is blocked the same way, so it reveals nothing.
                return _login_form(request, error=RATE_LIMITED_ERROR, status_code=429)

            # An identifier longer than the column cannot match any user: it
            # is rejected without truncating it (§7.3) and through the same
            # path as a nonexistent user, so both cases look the same
            # (error_conventions.md §3.5).
            if len(identifier) > USER_EMAIL_MAX_LENGTH:
                burn_password_check(password)
                register_login_failure(connection, limiter_key_hash)
                return _redirect_with_error("/auth/login", GENERIC_AUTH_ERROR)

            # A missing or inactive user spends the same Argon2 time as a wrong
            # password and gets the same answer (§5.2: no user enumeration).
            # An inactive user never gets a session.
            user = get_user_by_identifier(connection, identifier)
            if not user or not user.is_active:
                burn_password_check(password)
                register_login_failure(connection, limiter_key_hash)
                return _redirect_with_error("/auth/login", GENERIC_AUTH_ERROR)

            # A hash without the pepper is rehashed with it (legacy accounts).
            is_valid, new_hash = verify_password(user.password_hash, password or "")
            if not is_valid:
                register_login_failure(connection, limiter_key_hash)
                return _redirect_with_error("/auth/login", GENERIC_AUTH_ERROR)

            ip_hash = hash_token(_client_ip(request))
            ua_hash = hash_token(request.headers.get("user-agent", ""))
            session_token = generate_token()
            csrf_token = generate_token()
            try:
                with connection.transaction():
                    if new_hash:
                        update_password_hash(connection, user.id, new_hash, commit=False)
                    clear_login_failures(connection, limiter_key_hash, commit=False)
                    touch_user_login(connection, user.id, commit=False)
                    create_session(
                        connection,
                        user_id=user.id,
                        session_token=session_token,
                        csrf_token=csrf_token,
                        ip_hash=ip_hash,
                        user_agent_hash=ua_hash,
                        commit=False,
                    )
            except Exception:
                logger.error("Login transaction failed for user_id=%s", user.id, exc_info=True)
                return _redirect_with_error("/auth/login", "Could not log in")

        response = RedirectResponse(url="/menu", status_code=303)
        set_auth_cookies(response, session_token=session_token, csrf_token=csrf_token)
        return response

    @rt("/auth/logout")
    def post(request: Request):
        session_token = request.cookies.get(SESSION_COOKIE_NAME, "")
        if session_token:
            with get_connection() as connection:
                revoke_session(connection, session_token)

        response = RedirectResponse(url="/auth/login", status_code=303)
        clear_auth_cookies(response)
        return response
