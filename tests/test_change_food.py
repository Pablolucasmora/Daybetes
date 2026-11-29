"""What a row leaves behind when its food is changed (frontend_conventions.md §7.1)."""

from types import SimpleNamespace

from DayBetes_food.domain.constants import FoodEntryType, PortionOrigin
from DayBetes_food.services import change_food


def _portion(origin, *, quick_add=False):
    return SimpleNamespace(origin=origin, origin_id=5, source=SimpleNamespace(is_quick_add=quick_add))


def _spy(monkeypatch, *, uses=()):
    calls = []
    monkeypatch.setattr(change_food, "delete_unused_quick_add", lambda c, u, i: calls.append(("quick_add", i)))
    monkeypatch.setattr(change_food, "delete_provisional_entry", lambda c, u, t, i: calls.append(("provisional", t, i)))
    monkeypatch.setattr(change_food, "list_entry_portions", lambda c, u, t, i: list(uses))
    return calls


def test_a_quick_add_left_behind_is_deleted(monkeypatch):
    calls = _spy(monkeypatch)
    change_food._forget_old_food(None, 1, _portion(PortionOrigin.MANUAL_INTAKE, quick_add=True))
    assert calls == [("quick_add", 5)]


def test_an_unused_food_is_offered_for_deletion_as_provisional(monkeypatch):
    # The query only deletes it while it is the user's and still to review.
    calls = _spy(monkeypatch)
    change_food._forget_old_food(None, 1, _portion(PortionOrigin.CATALOG))
    assert calls == [("provisional", FoodEntryType.CATALOG, 5)]


def test_a_food_still_used_elsewhere_is_kept(monkeypatch):
    calls = _spy(monkeypatch, uses=[{"id": 9}])
    change_food._forget_old_food(None, 1, _portion(PortionOrigin.CATALOG))
    assert calls == []
