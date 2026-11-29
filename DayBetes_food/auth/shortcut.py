"""Authentication of the iPhone shortcut's requests (code_conventions.md §5.2.1):
a personal token in `Authorization: Bearer`, never a session or a cookie. The
invalid attempts of an IP are throttled with `auth_rate_limits`, with their own
limits."""

from datetime import datetime, timedelta, timezone

from DayBetes_food.auth.security import hash_token
from DayBetes_food.config import (
    SHORTCUT_AUTH_ATTEMPTS,
    SHORTCUT_AUTH_BLOCK_SECONDS,
    SHORTCUT_AUTH_WINDOW_SECONDS,
)
from DayBetes_food.database.connection import get_connection
from DayBetes_food.database.queries import (
    find_active_shortcut_token,
    get_auth_rate_limit,
    touch_shortcut_token,
    upsert_auth_rate_limit,
)
from DayBetes_food.errors import AuthenticationError, RateLimitError

_INVALID_TOKEN = "The shortcut token is not valid. Create a new one in Settings."


def bearer_token(authorization: str) -> str:
    scheme, _, token = (authorization or "").strip().partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def _register_failure(connection, key_hash: str, now: datetime) -> None:
    row = get_auth_rate_limit(connection, key_hash)
    attempts, first = 0, now
    if row and (now - row["first_attempt_at"]).total_seconds() <= SHORTCUT_AUTH_WINDOW_SECONDS:
        attempts, first = int(row["attempts"] or 0), row["first_attempt_at"]
    attempts += 1
    blocked_until = now + timedelta(seconds=SHORTCUT_AUTH_BLOCK_SECONDS) if attempts >= SHORTCUT_AUTH_ATTEMPTS else None
    upsert_auth_rate_limit(connection, key_hash, attempts, first, blocked_until, commit=False)


def authenticate_shortcut(token: str, client_ip: str) -> tuple[int, int]:
    """`(token id, user id)` of a valid token. Synchronous: run it in a thread.

    Raises:
        RateLimitError: this IP sent too many invalid tokens lately.
        AuthenticationError: no token, or one that is unknown or revoked.
    """
    now = datetime.now(timezone.utc)
    key_hash = hash_token(f"shortcut:{client_ip}")
    with get_connection() as connection:
        row = get_auth_rate_limit(connection, key_hash)
        if row and row["blocked_until"] and row["blocked_until"] > now:
            raise RateLimitError("Too many invalid shortcut tokens.")
        found = find_active_shortcut_token(connection, hash_token(token)) if token else None
        if found is None:
            _register_failure(connection, key_hash, now)
            connection.commit()
            raise AuthenticationError(_INVALID_TOKEN)
        touch_shortcut_token(connection, found[0], commit=True)
        return found
