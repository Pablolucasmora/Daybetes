"""Shared builders for the tests of domain/ (code_conventions.md, preamble):
pure logic only, no database and no network."""

import os
from types import SimpleNamespace

import pytest

# Modules that read the configuration on import are collected at module level:
# placeholders where it is missing (CI), never a connection. Real values win.
if not os.getenv("DATABASE_URL"):
    os.environ["DATABASE_URL"] = "postgresql://unused@localhost/unused"
    os.environ["DB_INIT_ON_STARTUP"] = "false"
for _name in ("AUTH_TOKEN_PEPPER", "PASSWORD_PEPPER"):
    os.environ.setdefault(_name, "unused-in-this-test")

from DayBetes_food.domain.constants import PortionOrigin  # noqa: E402


@pytest.fixture
def portion():
    """A portion as the metrics read it: amount, method, origin and its food."""

    def build(amount, amount_method=None, *, carbs=10.0, macros_source=None, plate_id=1, cooked=False, factor=None, name="Rice"):
        source = SimpleNamespace(
            name=name,
            carbs_100g=carbs,
            sugars_100g=None,
            fats_100g=1.0,
            saturated_100g=None,
            proteins_100g=2.0,
            fiber_100g=None,
            macros_source=macros_source,
            cooking_factor=factor,
        )
        return SimpleNamespace(
            id=1,
            amount=amount,
            amount_method=amount_method,
            origin=PortionOrigin.CATALOG,
            is_cooked_weight=cooked,
            plate_id=plate_id,
            source=source,
        )

    return build


@pytest.fixture
def app_config(monkeypatch):
    """components/ read the configuration on import: placeholders where it is
    missing (CI), never a connection."""
    if not os.getenv("DATABASE_URL"):
        monkeypatch.setenv("DATABASE_URL", "postgresql://unused@localhost/unused")
        monkeypatch.setenv("DB_INIT_ON_STARTUP", "false")
    for name in ("AUTH_TOKEN_PEPPER", "PASSWORD_PEPPER"):
        if not os.getenv(name):
            monkeypatch.setenv(name, "unused-in-this-test")
