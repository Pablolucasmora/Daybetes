import logging
import os
import re

from dotenv import load_dotenv

load_dotenv()

VALID_APP_ENVIRONMENTS = {"development", "test", "production"}


def _as_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(
        f"Invalid boolean value for {name}: {raw!r}. "
        "Expected one of: 1/true/yes/on, 0/false/no/off."
    )


def _as_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise RuntimeError(f"Invalid integer value for {name}: {raw!r}.") from exc


def _as_int_in_range(name: str, default: int, minimum: int, maximum: int) -> int:
    value = _as_int(name, default)
    if not minimum <= value <= maximum:
        raise RuntimeError(f"{name} must be between {minimum} and {maximum}, got {value}.")
    return value


def _require(name: str) -> str:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        raise RuntimeError(f"{name} is required and cannot be empty")
    return raw.strip()


APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
if APP_ENV not in VALID_APP_ENVIRONMENTS:
    raise RuntimeError(
        f"Unknown APP_ENV {APP_ENV!r}. Expected one of: {sorted(VALID_APP_ENVIRONMENTS)}."
    )

# Single place where logging is configured (level and format). No other
# module may call logging.basicConfig() or print() for operational, startup
# or security events.
LOG_LEVEL = logging.DEBUG if APP_ENV in {"development", "test"} else logging.INFO
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

# Third-party noise that drowns our own DEBUG logs without adding anything:
# the multipart form parser emits five lines per field of every POST. Their
# level is raised instead of lowering the global one, so the app keeps its
# DEBUG output in development.
for _noisy_logger in ("python_multipart", "python_multipart.multipart", "multipart"):
    logging.getLogger(_noisy_logger).setLevel(logging.INFO)

DB_INIT_ON_STARTUP = _as_bool("DB_INIT_ON_STARTUP", APP_ENV == "development")

DATABASE_URL = _require("DATABASE_URL")
if not DATABASE_URL.startswith(("postgres://", "postgresql://")):
    raise RuntimeError(
        "DATABASE_URL must be a postgres:// or postgresql:// connection string"
    )

# Migrations identity (§12.6): owner of the schema, never used by routes/,
# services/ or database/queries/.
MIGRATIONS_DATABASE_URL = (os.getenv("MIGRATIONS_DATABASE_URL") or "").strip()
if DB_INIT_ON_STARTUP:
    if not MIGRATIONS_DATABASE_URL:
        logging.getLogger(__name__).critical(
            "MIGRATIONS_DATABASE_URL is required when DB_INIT_ON_STARTUP is enabled"
        )
        raise RuntimeError("MIGRATIONS_DATABASE_URL is required when DB_INIT_ON_STARTUP is enabled")
# The format is validated whenever the variable is set, even if the bootstrap
# does not run in this process (§8.1): the manual flow uses it as well.
if MIGRATIONS_DATABASE_URL and not MIGRATIONS_DATABASE_URL.startswith(("postgres://", "postgresql://")):
    raise RuntimeError("MIGRATIONS_DATABASE_URL must be a postgres:// or postgresql:// connection string")

# Connection pool of the app (code_conventions.md §2.1). A request waits up to
# the timeout for a free connection when all are in use.
DB_POOL_MIN_SIZE = _as_int_in_range("DB_POOL_MIN_SIZE", 2, 1, 20)
DB_POOL_MAX_SIZE = _as_int_in_range("DB_POOL_MAX_SIZE", 20, 1, 100)
if DB_POOL_MIN_SIZE > DB_POOL_MAX_SIZE:
    raise RuntimeError("DB_POOL_MIN_SIZE cannot be greater than DB_POOL_MAX_SIZE")
DB_POOL_TIMEOUT_SECONDS = _as_int_in_range("DB_POOL_TIMEOUT_SECONDS", 30, 1, 120)

# Runtime role that the bootstrap grants DML on the objects it creates.
DB_RUNTIME_ROLE = (os.getenv("DB_RUNTIME_ROLE") or "daybetes_app").strip()

_COOKIE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SESSION_COOKIE_NAME = (os.getenv("SESSION_COOKIE_NAME") or "daybetes_session").strip()
CSRF_COOKIE_NAME = (os.getenv("CSRF_COOKIE_NAME") or "daybetes_csrf").strip()
for _cookie_variable, _cookie_name in (
    ("SESSION_COOKIE_NAME", SESSION_COOKIE_NAME),
    ("CSRF_COOKIE_NAME", CSRF_COOKIE_NAME),
):
    if not _COOKIE_NAME_RE.match(_cookie_name):
        raise RuntimeError(f"{_cookie_variable} must be 1-64 letters, digits, '_' or '-'.")
if SESSION_COOKIE_NAME == CSRF_COOKIE_NAME:
    raise RuntimeError("SESSION_COOKIE_NAME and CSRF_COOKIE_NAME must be different.")

_DAY_SECONDS = 60 * 60 * 24
SESSION_TTL_SECONDS = _as_int_in_range("SESSION_TTL_SECONDS", 14 * _DAY_SECONDS, 5 * 60, 365 * _DAY_SECONDS)
SESSION_RETENTION_SECONDS = _as_int_in_range(
    "SESSION_RETENTION_SECONDS", 14 * _DAY_SECONDS, 0, 365 * _DAY_SECONDS
)
SESSION_REFRESH_SECONDS = _as_int_in_range("SESSION_REFRESH_SECONDS", 30 * 60, 60, SESSION_TTL_SECONDS)
SESSION_COOKIE_SECURE = _as_bool("SESSION_COOKIE_SECURE", APP_ENV != "development")
SESSION_COOKIE_SAMESITE = (os.getenv("SESSION_COOKIE_SAMESITE") or "lax").strip().lower()
if SESSION_COOKIE_SAMESITE not in {"lax", "strict", "none"}:
    raise RuntimeError("SESSION_COOKIE_SAMESITE must be one of: lax, strict, none")
# Browsers drop a SameSite=None cookie that is not Secure.
if SESSION_COOKIE_SAMESITE == "none" and not SESSION_COOKIE_SECURE:
    raise RuntimeError("SESSION_COOKIE_SAMESITE=none requires SESSION_COOKIE_SECURE=true")

# User registration: open in development and closed by default in production
# (§8.1). When closed, its routes are not registered and answer 404.
REGISTRATION_ENABLED = _as_bool("REGISTRATION_ENABLED", APP_ENV == "development")

# Client IP (infra_conventions §9): CF-Connecting-IP can only be trusted when
# Cloudflare Tunnel is the only way into the app, i.e. in production.
TRUST_CF_CONNECTING_IP = _as_bool("TRUST_CF_CONNECTING_IP", APP_ENV == "production")

# Login and sign-up attempts (code_conventions.md §5.2).
AUTH_RATE_LIMIT_ATTEMPTS = _as_int_in_range("AUTH_RATE_LIMIT_ATTEMPTS", 6, 1, 100)
AUTH_RATE_LIMIT_WINDOW_SECONDS = _as_int_in_range("AUTH_RATE_LIMIT_WINDOW_SECONDS", 10 * 60, 10, _DAY_SECONDS)
AUTH_RATE_LIMIT_BLOCK_SECONDS = _as_int_in_range("AUTH_RATE_LIMIT_BLOCK_SECONDS", 15 * 60, 10, _DAY_SECONDS)

# iPhone shortcut (code_conventions.md §5.2.1): attempts with an invalid token per
# IP, and logs per user and hour.
SHORTCUT_AUTH_ATTEMPTS = _as_int_in_range("SHORTCUT_AUTH_ATTEMPTS", 10, 1, 100)
SHORTCUT_AUTH_WINDOW_SECONDS = _as_int_in_range("SHORTCUT_AUTH_WINDOW_SECONDS", 10 * 60, 10, _DAY_SECONDS)
SHORTCUT_AUTH_BLOCK_SECONDS = _as_int_in_range("SHORTCUT_AUTH_BLOCK_SECONDS", 30 * 60, 10, _DAY_SECONDS)
SHORTCUT_LOG_MAX_PER_HOUR = _as_int_in_range("SHORTCUT_LOG_MAX_PER_HOUR", 60, 1, 1000)

AUTH_TOKEN_PEPPER = _require("AUTH_TOKEN_PEPPER")
PASSWORD_PEPPER = _require("PASSWORD_PEPPER")

# User that the schema bootstrap creates when the password is set (db_init.py).
# Empty password = no default user.
DEFAULT_USER_EMAIL = (os.getenv("DEFAULT_USER_EMAIL") or "default@daybetes.local").strip()
DEFAULT_USER_USERNAME = (os.getenv("DEFAULT_USER_USERNAME") or "default_user").strip()
DEFAULT_USER_PASSWORD = os.getenv("DEFAULT_USER_PASSWORD") or ""

# Open Food Facts adapter (H17, §8.1). It is only a prefill of the create form,
# so the timeout stays short and there are no retries.
OPEN_FOOD_FACTS_BASE_URL = (
    os.getenv("OPEN_FOOD_FACTS_BASE_URL") or "https://world.openfoodfacts.org"
).strip().rstrip("/")
if not OPEN_FOOD_FACTS_BASE_URL.startswith("https://"):
    raise RuntimeError("OPEN_FOOD_FACTS_BASE_URL must be an https:// URL")
OPEN_FOOD_FACTS_TIMEOUT_SECONDS = _as_int("OPEN_FOOD_FACTS_TIMEOUT_SECONDS", 6)
if not 1 <= OPEN_FOOD_FACTS_TIMEOUT_SECONDS <= 30:
    raise RuntimeError("OPEN_FOOD_FACTS_TIMEOUT_SECONDS must be between 1 and 30")

# Assistant for logging meals (code_conventions.md §8.12). The key is an
# optional secret: empty means the assistant does not exist in the app (its
# routes are not registered and nothing links to it), and no data leaves it.
ANTHROPIC_API_KEY = (os.getenv("ANTHROPIC_API_KEY") or "").strip()
ASSISTANT_ENABLED = bool(ANTHROPIC_API_KEY)
# Changed without touching code (§8.12). The model id is not validated against a
# list: a wrong one fails on the first message with the generic error.
# Haiku with high effort by default (user's decision of 2026-11-17): far cheaper,
# and good enough for logging meals.
ASSISTANT_MODEL = (os.getenv("ASSISTANT_MODEL") or "claude-haiku-5-5").strip()
# The small model that names each chat after its first answer (§8.12, "Títulos").
ASSISTANT_TITLE_MODEL = (os.getenv("ASSISTANT_TITLE_MODEL") or "claude-haiku-5-5").strip()
ASSISTANT_EFFORT = (os.getenv("ASSISTANT_EFFORT") or "high").strip().lower()
if ASSISTANT_EFFORT not in {"low", "medium", "high", "xhigh", "max"}:
    raise RuntimeError("ASSISTANT_EFFORT must be one of: low, medium, high, xhigh, max")
# One call to the API. Each call also gets at most what is left of the message
# budget below.
ASSISTANT_TIMEOUT_SECONDS = _as_int_in_range("ASSISTANT_TIMEOUT_SECONDS", 60, 5, 300)
# Whole message of the user, retries and tool rounds included. It must stay under
# the time Cloudflare waits for an answer (about 100 s): a request cut there
# keeps running here, and the user, who sees an error, sends it again.
ASSISTANT_MESSAGE_BUDGET_SECONDS = _as_int_in_range("ASSISTANT_MESSAGE_BUDGET_SECONDS", 75, 20, 95)
# Rounds of tools per message: at the limit it stops, keeps what was done and says so.
ASSISTANT_MAX_TOOL_ROUNDS = _as_int_in_range("ASSISTANT_MAX_TOOL_ROUNDS", 8, 1, 20)
