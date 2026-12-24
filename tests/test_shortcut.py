"""The iPhone shortcut (code_conventions.md §5.2.1): what its requests carry."""

from datetime import datetime, timedelta, timezone

import pytest

from DayBetes_food.auth.shortcut import bearer_token
from DayBetes_food.domain.constants import FoodEntryType, MealType, SystemTag
from DayBetes_food.domain.shortcut import (
    parse_food_key,
    parse_request_id,
    parse_shortcut_list,
    parse_shortcut_log,
    parse_tapped_at,
    parse_token_name,
    shortcut_menu,
)
from DayBetes_food.domain.tag import SYSTEM_TAG_MEAL_TYPE
from DayBetes_food.errors import ValidationError

NOW = datetime(2026, 11, 29, 18, 0, tzinfo=timezone.utc)


def test_the_token_travels_as_bearer_only():
    assert bearer_token("Bearer abc123") == "abc123"
    assert bearer_token("bearer  abc123 ") == "abc123"
    assert bearer_token("Basic abc123") == ""
    assert bearer_token("") == ""


def test_the_tabs_of_the_quick_log_are_the_shortcut_lists():
    assert parse_shortcut_list("rescue") is SystemTag.RESCUE
    assert parse_shortcut_list("exercise") is SystemTag.EXERCISE
    assert parse_shortcut_list("DRINKS") is SystemTag.DRINKS
    for bad in ("", "lunch"):
        with pytest.raises(ValidationError):
            parse_shortcut_list(bad)


def test_each_list_logs_its_own_meal_type():
    assert SYSTEM_TAG_MEAL_TYPE[SystemTag.RESCUE] is MealType.RESCUE
    assert SYSTEM_TAG_MEAL_TYPE[SystemTag.DRINKS] is MealType.DRINK


def test_a_food_key_names_its_table_and_id():
    assert parse_food_key("catalog:12") == (FoodEntryType.CATALOG, 12)
    assert parse_food_key("manual_intake:4") == (FoodEntryType.MANUAL_INTAKE, 4)
    # A base recipe is one item too (measurement §4.7).
    assert parse_food_key("recipe:7") == (FoodEntryType.RECIPE, 7)
    for bad in ("plate:1", "catalog:", "catalog:-3", "12"):
        with pytest.raises(ValidationError):
            parse_food_key(bad)


def test_the_tap_time_needs_a_zone_and_a_sensible_range():
    assert parse_tapped_at("2026-11-29T17:30:00Z", NOW) == datetime(2026, 11, 29, 17, 30, tzinfo=timezone.utc)
    assert parse_tapped_at("2026-11-29T18:30:00+01:00", NOW) == NOW - timedelta(minutes=30)
    for bad in ("2026-11-29T17:30:00", (NOW + timedelta(minutes=10)).isoformat(), (NOW - timedelta(days=8)).isoformat(), "x"):
        with pytest.raises(ValidationError):
            parse_tapped_at(bad, NOW)


def test_the_tap_id_is_short_text_the_shortcuts_app_can_make():
    assert parse_request_id("20261129183015123-4821") == "20261129183015123-4821"
    for bad in ("short", "has spaces in it", "x" * 65, ""):
        with pytest.raises(ValidationError):
            parse_request_id(bad)


def test_a_whole_log_is_parsed():
    log = parse_shortcut_log(
        {"food": "catalog:93", "list": "exercise", "tapped_at": "2026-11-29T17:59:00Z", "request_id": "202611291759-1234"},
        NOW,
    )
    assert (log.tag, log.entry_type, log.entry_id) == (SystemTag.EXERCISE, FoodEntryType.CATALOG, 93)
    with pytest.raises(ValidationError):
        parse_shortcut_log(["not", "an", "object"], NOW)


def test_repeated_names_in_the_menu_stay_distinct():
    rows = [
        {"entry_type": "catalog", "entry_id": 1, "name": "Gel", "subtitle": "Maurten"},
        {"entry_type": "catalog", "entry_id": 2, "name": "Gel", "subtitle": "SIS"},
        {"entry_type": "catalog", "entry_id": 3, "name": "Gel", "subtitle": ""},
    ]
    assert shortcut_menu(rows) == {"Gel": "catalog:1", "Gel (SIS)": "catalog:2", "Gel [catalog:3]": "catalog:3"}


def test_a_token_needs_a_short_name():
    assert parse_token_name("  iPhone   15 ") == "iPhone 15"
    with pytest.raises(ValidationError):
        parse_token_name("")
    with pytest.raises(ValidationError):
        parse_token_name("x" * 61)
