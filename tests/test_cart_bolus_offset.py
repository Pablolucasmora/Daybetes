"""The bolus panel and the offset switch of the cart (frontend_conventions.md §7.3, §9.5)."""

from datetime import datetime, timezone
from types import SimpleNamespace

from fasthtml.common import to_xml

from DayBetes_food.components.cart.cart_components import OffsetControl, _bolus_row


def _event(**fields):
    base = dict(
        id=7,
        insulin_pen_id=None,
        insulin_units=None,
        injection_zone=None,
        meal_time=datetime(2026, 11, 28, 13, 0, tzinfo=timezone.utc),
        timezone_at_event="Europe/Madrid",
    )
    base.update(fields)
    return SimpleNamespace(**base)


def test_the_bolus_says_what_is_missing():
    html = to_xml(_bolus_row(_event(), [], "choose zone", "#card"))
    assert 'data-bolus-panel="missing"' in html
    assert "Missing dose, zone, pen" in html
    assert "bolus_blank" in html


def test_an_offset_with_nothing_stored_switches_in_the_browser():
    """With no offset the switch saves nothing: it toggles both ways in the page."""
    event = _event()
    html = to_xml(OffsetControl(event, "plate_offset_1", None, None, "/x", "#card", "Plate", "quiet_number"))
    assert 'data-offset-local="true"' in html
    assert "dbOffsetToggle('plate_offset_1')" in html

    stored = to_xml(OffsetControl(event, "plate_offset_1", 15, None, "/x", "#card", "Plate", "quiet_number"))
    assert "data-offset-local" not in stored
    assert "dbOffsetToggle" not in stored
