"""Dishes read from restaurant menus (code_conventions.md §8.12, "Cartas"; §11.2.12).

What DiaBot keeps of a menu: the place, and for each dish its name, its main
ingredients in DiaBot's own words, its section, its price and, when the menu
prints them, its macros. Never the photo or the menu's literal text. Pure logic:
no database.
"""

import math
import re
from dataclasses import dataclass
from datetime import datetime

from DayBetes_food.domain.constants import MenuSection
from DayBetes_food.domain.food import normalize_food_text
from DayBetes_food.domain.manual_intake import MANUAL_INTAKE_DESCRIPTION_MAX_LENGTH, MANUAL_INTAKE_ORIGIN_MAX_LENGTH
from DayBetes_food.domain.nutrition import SMART_MACROS_MAX_LENGTH, parse_smart_macros
from DayBetes_food.domain.search_text import normalize_search_text
from DayBetes_food.errors import ValidationError

# The place is a dish's origin (§11.2.3): same form and length.
MENU_PLACE_MAX_LENGTH = MANUAL_INTAKE_ORIGIN_MAX_LENGTH
MENU_ITEM_NAME_MAX_LENGTH = 255  # = VARCHAR(255)
MENU_ITEM_DESCRIPTION_MAX_LENGTH = 300  # = VARCHAR(300)
MENU_PRICE_MAX = 999999.99  # = NUMERIC(8,2)
MENU_MACROS_MAX_LENGTH = SMART_MACROS_MAX_LENGTH  # = VARCHAR(500)
MENU_MACROS_AMOUNT_MAX_LENGTH = 60  # = VARCHAR(60)
# Dishes one save_menu call may carry, and dishes search_menu returns (§8.12).
MENU_ITEMS_PER_SAVE = 60
MENU_SEARCH_RESULTS_MAX = 8
# Saved places search_menu names when the place it was given has no dish (§8.12).
MENU_PLACES_LISTED_MAX = 30
# Words that do not tell two places apart ("La Tasca", "Tasca").
_PLACE_ARTICLES = frozenset({"el", "la", "los", "las", "the"})
# Rows the Menus page reads at most, and dishes of each place it shows under All
# places (frontend §9.13); dishes that Food's search shows before `See all`.
MENU_PAGE_ROWS_MAX = 500
MENU_PLACE_PREVIEW = 4
MENU_FOOD_SEARCH_ROWS = 3

# Order and headings of the sections on the Menus page (frontend §9.13).
MENU_SECTION_LABELS = {
    MenuSection.STARTER: "Starters",
    MenuSection.MAIN: "Mains",
    MenuSection.SIDE: "Sides",
    MenuSection.DESSERT: "Desserts",
    MenuSection.DRINK: "Drinks",
    MenuSection.OTHER: "Other",
}


@dataclass(frozen=True)
class MenuItemCreate:
    name: str
    description: str | None
    section: MenuSection
    price: float | None
    # What the menu prints, as smart macros, and the amount it is for; both or none.
    macros_text: str | None = None
    macros_amount: str | None = None


@dataclass(frozen=True)
class MenuItemRead:
    id: int
    place: str
    name: str
    description: str | None
    section: MenuSection
    price: float | None
    updated_at: datetime
    macros_text: str | None = None
    macros_amount: str | None = None

    @property
    def macros(self) -> dict[str, float]:
        """Field per 100 g -> what the menu prints for `macros_amount`."""
        return {field: value for field, value in parse_smart_macros(self.macros_text or "").items() if value is not None}


@dataclass(frozen=True)
class MenuPlace:
    """One place of the Menus page: its name, how many dishes and when last saved."""
    place: str
    item_count: int
    updated_at: datetime


def _text(raw, field: str, max_length: int, *, required: bool) -> str | None:
    if raw is None:
        if required:
            raise ValidationError(f"{field} is required.", fields={field: "required"})
        return None
    if not isinstance(raw, str):
        raise ValidationError(f"{field} must be text.", fields={field: "invalid"})
    text = normalize_food_text(raw)
    if not text:
        if required:
            raise ValidationError(f"{field} is required.", fields={field: "required"})
        return None
    if len(text) > max_length:
        raise ValidationError(f"{field} can have at most {max_length} characters.", fields={field: "too_long"})
    return text


def parse_menu_place(raw) -> str:
    """The place of a menu, normalized like a dish's origin; required."""
    return _text(raw, "place", MENU_PLACE_MAX_LENGTH, required=True)


def _place_key(place: str) -> str:
    words = re.findall(r"\w+", normalize_search_text(place))
    return " ".join([word for word in words if word not in _PLACE_ARTICLES] or words)


def saved_place_name(place: str, saved: list[str]) -> str:
    """`place` as it is already saved, when only case, accents, punctuation or
    articles differ; otherwise as given. A name that is merely similar is another
    place: joining two restaurants would mix their dishes (§8.12, "Cartas")."""
    if place in saved:
        return place
    key = _place_key(place)
    return next((name for name in saved if _place_key(name) == key), place)


def parse_menu_price(raw) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValidationError("price must be a number.", fields={"price": "invalid"})
    price = float(raw)
    if not math.isfinite(price) or price < 0 or price > MENU_PRICE_MAX:
        raise ValidationError(f"price must be between 0 and {MENU_PRICE_MAX}.", fields={"price": "out_of_range"})
    return round(price, 2)


def parse_menu_macros(macros, amount) -> tuple[str | None, str | None]:
    """The macros a menu prints for a dish, as smart macros ("650 kcal 45 carbs"),
    and the amount they are for ("whole dish", "100 g"). Both or neither."""
    text = _text(macros, "macros", MENU_MACROS_MAX_LENGTH, required=False)
    amount = _text(amount, "macros_amount", MENU_MACROS_AMOUNT_MAX_LENGTH, required=False)
    if text is None:
        return None, None
    if amount is None:
        raise ValidationError(
            "macros_amount is required with macros: the amount they are for.", fields={"macros_amount": "required"}
        )
    if not any(value is not None for value in parse_smart_macros(text).values()):
        raise ValidationError("macros has no value.", fields={"macros": "invalid"})
    return text, amount


def parse_menu_items(raw) -> list[MenuItemCreate]:
    """The dishes of a save_menu call, validated. The same name twice (ignoring
    case) keeps the last one, as the unique index would."""
    if not isinstance(raw, list) or not raw:
        raise ValidationError("items must be a list of dishes.", fields={"items": "required"})
    if len(raw) > MENU_ITEMS_PER_SAVE:
        raise ValidationError(
            f"At most {MENU_ITEMS_PER_SAVE} dishes per call: save the rest in another call.",
            fields={"items": "too_many"},
        )
    items: dict[str, MenuItemCreate] = {}
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValidationError("Each dish must be an object.", fields={"items": "invalid"})
        try:
            section = MenuSection(entry.get("section"))
        except ValueError as error:
            raise ValidationError("section is not a known section.", fields={"section": "invalid"}) from error
        macros_text, macros_amount = parse_menu_macros(entry.get("macros"), entry.get("macros_amount"))
        item = MenuItemCreate(
            name=_text(entry.get("name"), "name", MENU_ITEM_NAME_MAX_LENGTH, required=True),
            description=_text(
                entry.get("description"), "description", MENU_ITEM_DESCRIPTION_MAX_LENGTH, required=False
            ),
            section=section,
            price=parse_menu_price(entry.get("price")),
            macros_text=macros_text,
            macros_amount=macros_amount,
        )
        items.pop(item.name.lower(), None)
        items[item.name.lower()] = item
    return list(items.values())


def menu_macros_note(item: MenuItemRead, portions: float, note: str | None) -> str:
    """The notes of a quick add with the macros of a menu: what it prints, then the
    model's note, within the column's limit (§7.3)."""
    printed = f"From the menu: {item.macros_text} ({item.macros_amount})"
    printed += f" x {portions:g}." if portions != 1 else "."
    return (f"{printed} {note}" if note else printed)[:MANUAL_INTAKE_DESCRIPTION_MAX_LENGTH]


def menu_sections(items: list[MenuItemRead]) -> list[tuple[MenuSection, list[MenuItemRead]]]:
    """The dishes of one place by section, in the order of MENU_SECTION_LABELS."""
    by_section: dict[MenuSection, list[MenuItemRead]] = {}
    for item in items:
        by_section.setdefault(item.section, []).append(item)
    return [(section, by_section[section]) for section in MENU_SECTION_LABELS if section in by_section]
