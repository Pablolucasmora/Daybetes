"""The floating cart button (frontend_conventions.md §14): the pill that says
what is in the cart, and the cart growing out of it (§10). Rendering only,
no database."""

from fasthtml.common import to_xml

from DayBetes_food.components.menu.layout import Cart, CartSummaryText, cart_pill_text
from DayBetes_food.domain.intake_event import CartSummary


def test_an_empty_cart_says_so():
    assert cart_pill_text(CartSummary(meals=0)) == "Cart · empty"


def test_one_meal_says_its_type_and_its_rows():
    assert cart_pill_text(CartSummary(meals=1, meal_type="dinner", items=3)) == "Dinner · 3 items"
    assert cart_pill_text(CartSummary(meals=1, meal_type="afternoon_snack", items=1)) == "Afternoon snack · 1 item"


def test_one_meal_without_foods_or_type():
    assert cart_pill_text(CartSummary(meals=1, meal_type="lunch", items=0)) == "Lunch · empty"
    assert cart_pill_text(CartSummary(meals=1, meal_type=None, items=2)) == "Meal · 2 items"
    assert cart_pill_text(CartSummary(meals=1, meal_type="untyped", items=2)) == "Meal · 2 items"


def test_several_meals_say_how_many():
    assert cart_pill_text(CartSummary(meals=3)) == "3 meals"


def test_only_the_empty_cart_is_muted():
    assert "text-muted" in to_xml(CartSummaryText(CartSummary(meals=0)))
    assert "text-muted" not in to_xml(CartSummaryText(CartSummary(meals=1, meal_type="dinner", items=2)))


def test_the_text_is_asked_for_apart_and_never_swaps_the_page():
    html = to_xml(Cart())
    summary = html[html.index('id="cart_summary"') - 300:]
    # The button's hx-target and hx-push-url are inherited: the text overrides them.
    assert 'hx-get="/cart/summary"' in summary
    assert 'hx-target="this"' in summary
    assert 'hx-push-url="false"' in summary
    assert "dbDataChanged from:body" in summary
    assert "dbCartShown from:body" in summary


def test_the_cart_opens_without_a_view_transition():
    # Its rise lives in the real page (cart_button.js): a view transition
    # drew the island without its live glass for a moment (frontend §10).
    html = to_xml(Cart())
    assert 'hx-swap="innerHTML"' in html
    assert "transition:true" not in html


def test_a_reload_hides_the_button_the_quick_mode_hid_before_painting():
    # The last answer of /cart/visibility, kept in this browser (frontend §14).
    html = to_xml(Cart())
    assert "db_cart_quick_hidden" in html


def test_the_empty_cart_has_its_back_button():
    from DayBetes_food.components.cart.cart_main import cart_main

    html = to_xml(cart_main([], {}))
    assert "Your cart is empty" in html
    assert "‹ Back" in html
