"""The iPhone shortcut that logs a gel or a drink in one tap (code_conventions.md
§5.2.1, frontend_conventions.md §9.16): what its requests carry, already parsed."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from DayBetes_food.domain.constants import FoodEntryType, SystemTag
from DayBetes_food.domain.food import normalize_food_text
from DayBetes_food.errors import ValidationError

SHORTCUT_TOKEN_NAME_MAX_LENGTH = 60
SHORTCUT_PATH_PREFIX = "/shortcut/"
# The lists a shortcut can offer: the tabs of the quick log pop-up, without rescue,
# which is treated on the spot in the app.
SHORTCUT_LISTS = (SystemTag.EXERCISE, SystemTag.DRINKS)
# A tap may arrive late (no signal while running), never from the future.
SHORTCUT_MAX_FUTURE = timedelta(minutes=5)
SHORTCUT_MAX_AGE = timedelta(days=7)
# Grams of one tap of a food without a serving.
SHORTCUT_GRAMS_WITHOUT_SERVING = 100.0


@dataclass(frozen=True)
class ShortcutTokenRead:
    id: int
    name: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


@dataclass(frozen=True)
class ShortcutLog:
    """`POST /shortcut/log`, parsed (§3.1)."""

    tag: SystemTag
    entry_type: FoodEntryType  # a food, a dish or a base recipe (measurement §4.7)
    entry_id: int
    tapped_at: datetime
    request_id: str


def parse_token_name(raw) -> str:
    name = normalize_food_text(str(raw or ""))
    if not name:
        raise ValidationError("Give the token a name, such as iPhone or Watch.", fields={"name": "required"})
    if len(name) > SHORTCUT_TOKEN_NAME_MAX_LENGTH:
        raise ValidationError(
            f"The name can have at most {SHORTCUT_TOKEN_NAME_MAX_LENGTH} characters.", fields={"name": "too_long"}
        )
    return name


def parse_shortcut_list(raw) -> SystemTag:
    try:
        tag = SystemTag(str(raw or "").strip().lower())
    except ValueError:
        tag = None
    if tag not in SHORTCUT_LISTS:
        raise ValidationError("The list must be exercise or drinks.", fields={"list": "invalid"})
    return tag


def food_key(entry_type: FoodEntryType | str, entry_id: int) -> str:
    """How the shortcut names a food: `catalog:12`, `manual_intake:4` or, a base
    recipe, `recipe:7` (§5.2.1)."""
    value = entry_type.value if isinstance(entry_type, FoodEntryType) else str(entry_type)
    return f"{value}:{int(entry_id)}"


def parse_food_key(raw) -> tuple[FoodEntryType, int]:
    origin_text, _, id_text = str(raw or "").partition(":")
    try:
        origin = FoodEntryType(origin_text)
        entry_id = int(id_text)
    except ValueError as error:
        raise ValidationError("Unknown food.", fields={"food": "invalid"}) from error
    if entry_id <= 0:
        raise ValidationError("Unknown food.", fields={"food": "invalid"})
    return origin, entry_id


def parse_tapped_at(raw, now: datetime) -> datetime:
    """The time of the tap, with its zone; not in the future nor older than a week."""
    try:
        tapped_at = datetime.fromisoformat(str(raw or "").strip().replace("Z", "+00:00"))
    except ValueError as error:
        raise ValidationError("The time of the tap could not be read.", fields={"tapped_at": "invalid"}) from error
    if tapped_at.tzinfo is None:
        raise ValidationError("The time of the tap needs its time zone.", fields={"tapped_at": "invalid"})
    if tapped_at > now + SHORTCUT_MAX_FUTURE or tapped_at < now - SHORTCUT_MAX_AGE:
        raise ValidationError("The time of the tap is out of range.", fields={"tapped_at": "out_of_range"})
    return tapped_at


# The Shortcuts app has no UUID action: the id is the time with milliseconds and
# a random number, or anything of these characters (code_conventions.md §5.2.1).
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:+-]{8,64}$")


def parse_request_id(raw) -> str:
    value = str(raw or "").strip()
    if not _REQUEST_ID_RE.match(value):
        raise ValidationError("The tap has no valid id.", fields={"request_id": "invalid"})
    return value


def parse_shortcut_log(payload, now: datetime) -> ShortcutLog:
    if not isinstance(payload, dict):
        raise ValidationError("The body must be a JSON object.")
    entry_type, entry_id = parse_food_key(payload.get("food"))
    return ShortcutLog(
        tag=parse_shortcut_list(payload.get("list")),
        entry_type=entry_type,
        entry_id=entry_id,
        tapped_at=parse_tapped_at(payload.get("tapped_at"), now),
        request_id=parse_request_id(payload.get("request_id")),
    )


def shortcut_menu(rows: list[dict]) -> dict[str, str]:
    """What the shortcut shows, name -> key. A repeated name takes its brand or
    origin, and then its key, so every option is distinct."""
    menu: dict[str, str] = {}
    for row in rows:
        key = food_key(row["entry_type"], row["entry_id"])
        name = row["name"] or "Unnamed"
        if name in menu and row.get("subtitle"):
            name = f"{name} ({row['subtitle']})"
        if name in menu:
            name = f"{name} [{key}]"
        menu[name] = key
    return menu
