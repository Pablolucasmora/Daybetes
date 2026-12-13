"""Pop-ups drawn with their page open with their content: nothing arrives
after they open (frontend_conventions.md §9.9, §9.21, §10). Rendering only,
no database."""

from datetime import datetime
from types import SimpleNamespace

from fasthtml.common import to_xml

from DayBetes_food.components.applicator import ApplicatorModal, SensorBrands, sensor_brands_for
from DayBetes_food.components.injection_meal import InjectionMealField
from DayBetes_food.services.meal_doses import DoseMealChoice, MealChoice

NOW = datetime(2026, 12, 13, 13, 30)


def test_the_meal_field_read_by_the_route_needs_no_request_to_show():
    meal = MealChoice(5, datetime(2026, 12, 13, 13, 0), "Lunch")
    html = to_xml(InjectionMealField("f", can_create=True, choice=DoseMealChoice([meal], 5, NOW.date())))
    assert "Loading…" not in html
    assert "intersect" not in html
    assert "13:00 · Lunch" in html
    # Still asked again when the time or the pen change.
    assert "shot_hour" in html


def test_a_dose_that_is_not_rapid_has_no_meal_field():
    html = to_xml(InjectionMealField("f", choice=None))
    assert "<select" not in html


def test_without_the_list_the_field_asks_for_it_when_seen():
    assert "intersect once" in to_xml(InjectionMealField("f"))


def test_the_applicator_opens_with_its_brands():
    brands = (SimpleNamespace(id=1, name="Libre", life_days=14), SimpleNamespace(id=2, name="Dexcom", life_days=10))
    html = to_xml(ApplicatorModal("m", NOW, post_url="/log/sensor", error_id="e", sensor_brands=SensorBrands(brands, 2)))
    assert "/log/sensor/brands?selected" not in html
    assert "Dexcom" in html


def test_a_new_sensor_starts_on_the_brand_in_place_or_the_first():
    brands = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    worn = SimpleNamespace(brand=SimpleNamespace(id=2))
    assert sensor_brands_for(brands, worn).new_id == 2
    assert sensor_brands_for(brands, None).new_id == 1
    assert sensor_brands_for([], None).new_id is None
