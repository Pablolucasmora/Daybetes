"""The Food page of the quick mode (frontend_conventions.md §9.27): no cart,
the meal without detail first, the quick log tabs and `My foods`, on the page
instead of in a pop-up. What is chosen is logged at once, as an eaten meal."""

from fasthtml.common import A, Div, H1, P


def QuickFoodPage(body, hide_cart: bool):
    """`body` is the quick log body (`RescueBody(..., quick=True, inline=True)`),
    built by the route. `hide_cart`: no meal left in the cart, so its button
    goes (static/js/cart_button.js)."""
    return Div(
        Div(
            H1("Log", cls="text-2xl font-bold text-ink"),
            P("What you choose is saved as eaten.", cls="text-sm text-muted"),
            cls="flex flex-col gap-0.5 px-1",
        ),
        Div(
            body,
            # The same id as the pop-up, so static/js/rescue.js drives it;
            # `data-rescue-inline` tells it there is no pop-up to open or close.
            id="rescue_modal_body",
            data_rescue_inline="true",
            cls="web_container w-full p-4 flex flex-col gap-3",
        ),
        A(
            "Manage my foods",
            href="/food?library=true",
            cls="self-center text-sm font-medium text-gray-600 hover:text-gray-900 underline-offset-2 hover:underline",
        ),
        Div(data_hide_cart="true", hidden=True) if hide_cart else None,
        cls="flex flex-col gap-4 w-full max-w-xl mx-auto px-3 pt-4 md:pt-8 pb-40",
    )
