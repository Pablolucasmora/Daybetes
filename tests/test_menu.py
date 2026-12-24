"""Dishes read from restaurant menus (code_conventions.md §8.12, "Cartas";
§11.2.12): pure logic of domain/menu.py, no database."""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from DayBetes_food.domain.constants import MenuSection
from DayBetes_food.domain.menu import (
    MENU_ITEMS_PER_SAVE,
    MenuItemRead,
    menu_sections,
    parse_menu_items,
    parse_menu_place,
    parse_menu_price,
    saved_place_name,
)
from DayBetes_food.errors import ValidationError


def test_place_is_normalized_and_required():
    assert parse_menu_place("  La   Tasca ") == "La Tasca"
    with pytest.raises(ValidationError):
        parse_menu_place("   ")


def test_items_keep_the_last_of_a_repeated_name():
    items = parse_menu_items(
        [
            {"name": "Patatas bravas", "description": None, "section": "starter", "price": None},
            {"name": "patatas  bravas", "description": "potato, spicy sauce", "section": "starter", "price": 6},
        ]
    )
    assert len(items) == 1
    assert items[0].name == "patatas bravas"
    assert items[0].description == "potato, spicy sauce"
    assert items[0].price == 6.0


@pytest.mark.parametrize(
    "raw",
    [
        [],
        [{"name": "", "description": None, "section": "main", "price": None}],
        [{"name": "Arroz", "description": None, "section": "brunch", "price": None}],
        [{"name": "Arroz", "description": None, "section": "main", "price": -1}],
        [{"name": "Arroz", "description": "x" * 301, "section": "main", "price": None}],
        [{"name": f"Dish {i}", "description": None, "section": "main", "price": None} for i in range(MENU_ITEMS_PER_SAVE + 1)],
    ],
)
def test_items_reject_what_the_table_would(raw):
    with pytest.raises(ValidationError):
        parse_menu_items(raw)


def test_price_rejects_booleans_and_rounds():
    with pytest.raises(ValidationError):
        parse_menu_price(True)
    assert parse_menu_price(12.345) == 12.35


def test_sections_follow_the_page_order():
    now = datetime(2026, 11, 22, tzinfo=timezone.utc)
    items = [
        MenuItemRead(1, "La Tasca", "Flan", None, MenuSection.DESSERT, None, now),
        MenuItemRead(2, "La Tasca", "Bravas", None, MenuSection.STARTER, None, now),
        MenuItemRead(3, "La Tasca", "Arroz", None, MenuSection.MAIN, None, now),
    ]
    assert [section for section, _ in menu_sections(items)] == [MenuSection.STARTER, MenuSection.MAIN, MenuSection.DESSERT]


@pytest.mark.parametrize("said", ["la tasca", "Tasca", "LA TASCÁ", "La Tasca.", "La Tasca"])
def test_a_place_said_another_way_is_the_saved_one(said):
    assert saved_place_name(said, ["Bar Pepe", "La Tasca"]) == "La Tasca"


@pytest.mark.parametrize("said", ["La Tasca de Pepe", "Tasquita", "Pepe", "El"])
def test_a_similar_place_is_never_joined(said):
    """Two restaurants with similar names must not mix their dishes."""
    assert saved_place_name(said, ["Bar Pepe", "La Tasca"]) == said


def test_a_search_in_an_unknown_place_gives_the_saved_places(monkeypatch):
    from DayBetes_food.domain.menu import MenuPlace
    from DayBetes_food.services import assistant_tools as tools

    now = datetime(2026, 12, 23, tzinfo=timezone.utc)
    monkeypatch.setattr(tools, "list_menu_places", lambda c, u: [MenuPlace("La Tasca de Pepe", 3, now)])
    monkeypatch.setattr(tools, "search_menu_items", lambda *args: [])
    ctx = SimpleNamespace(connection=None, user_id=1)

    found = tools._search_menu(ctx, {"query": "arroz", "place": "Casa Pepe"})
    assert found["results"] == [] and found["saved_places"] == ["La Tasca de Pepe"]
    assert "saved_places" not in tools._search_menu(ctx, {"query": "arroz", "place": None})


def test_a_menu_is_saved_under_the_name_it_already_has(monkeypatch):
    from DayBetes_food.domain.menu import MenuPlace
    from DayBetes_food.services import assistant_tools as tools

    now = datetime(2026, 12, 23, tzinfo=timezone.utc)
    monkeypatch.setattr(tools, "list_menu_places", lambda c, u: [MenuPlace("La Tasca", 3, now)])
    monkeypatch.setattr(tools, "save_menu_items", lambda c, u, place, items: len(items))
    dish = {"name": "Arroz", "description": None, "section": "main", "price": None}
    ctx = SimpleNamespace(connection=None, user_id=1)
    assert tools._save_menu(ctx, {"place": "tasca", "items": [dish]}) == {"place": "La Tasca", "saved": 1}


def _dish(**values):
    return {"name": "Arroz", "description": None, "section": "main", "price": None, **values}


def test_printed_macros_are_kept_with_their_amount():
    item = parse_menu_items([_dish(macros="650 kcal  45 carbs", macros_amount="whole dish")])[0]
    assert (item.macros_text, item.macros_amount) == ("650 kcal 45 carbs", "whole dish")
    # An amount without macros says nothing; a dish without them stays empty.
    for dish in (_dish(), _dish(macros_amount="100 g")):
        item = parse_menu_items([dish])[0]
        assert item.macros_text is None and item.macros_amount is None


@pytest.mark.parametrize(
    "values",
    [
        {"macros": "650 kcal"},
        {"macros": "2 salt", "macros_amount": "100 g"},
        {"macros": "kcal 650", "macros_amount": "100 g"},
        {"macros": "650 kcal", "macros_amount": "x" * 61},
    ],
)
def test_macros_the_table_or_the_grammar_reject(values):
    with pytest.raises(ValidationError):
        parse_menu_items([_dish(**values)])


def test_the_macros_check_of_the_table():
    from DayBetes_food.database.schema import DBSchema

    assert "(macros_text IS NULL) = (macros_amount IS NULL)" in DBSchema.menu_item
