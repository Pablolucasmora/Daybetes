from fasthtml.common import *

from DayBetes_food.components.cart.cart_components import CartCard
from DayBetes_food.components.cart.cart_leftovers import CartLeftoversModal
from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.components.insulin_pen import InsulinPenModal
from DayBetes_food.components.navigation import back_js
from DayBetes_food.domain.logging_fields import SHOW_ALL
from DayBetes_food.time_utils import local_today


def cart_events_list(
    events, portions_by_event, plates_by_event=None, rapid_pens=(), preparation=None, prefs=SHOW_ALL, splashes=()
):
    """
    Local container of the event cards (#cart_events_list). It is the target
    of the actions that can reorder the list (e.g. meal_hour, which changes
    the `meal_time DESC` order) without reloading the rest of the page
    (decision 2026-09-10, local cart refresh). `splashes`: the user's splash
    buttons (list_splash_buttons), the same on every card.
    """
    plates_by_event = plates_by_event or {}
    return Div(
        *[
            CartCard(
                event,
                portions_by_event.get(event.id, []),
                plates_by_event.get(event.id, []),
                rapid_pens,
                preparation,
                prefs=prefs,
                splashes=splashes,
            )
            for event in events
        ],
        id="cart_events_list",
        cls="flex flex-col items-center gap-6 w-full",
    )


def _cart_back_button():
    """Back to the page the cart was opened from, in the state it was left in
    (DiaBot, Food, Menu...); Menu when there is none (frontend_conventions.md §5)."""
    return Button(
        "‹ Back",
        type="button",
        cls="self-start text-sm font-medium text-gray-700 cursor-pointer px-1 py-1",
        onclick=back_js("/menu"),
    )


def cart_main(
    events,
    portions_by_event,
    plates_by_event=None,
    oob: bool = False,
    rapid_pens=(),
    brands=(),
    preparation=None,
    prefs=SHOW_ALL,
    splashes=(),
):
    """
    `oob=True` marks the root Div (#cart_body) as an out-of-band swap
    (hx-swap-oob), so that an endpoint that deletes/confirms the last planned
    event can inject the "empty cart" state without reloading the rest of
    the page (decision 2026-09-10, local cart refresh).
    """
    oob_attrs = {"hx_swap_oob": "true"} if oob else {}

    if not events:
        return Div(
            #_cart_back_button(),
            Div(
                Img(src="/images/ui/cart.svg", alt="", cls="w-10 h-10 opacity-70"),
                H1("Your cart is empty", cls="text-lg font-semibold text-gray-700"),
                P("Add ingredients from Food to start planning your meal.", cls="text-sm text-gray-500 text-center"),
                Button(
                    "Go to Food",
                    cls="web_button px-4 py-2 text-sm",
                    hx_get="/food",
                    hx_target="#main_content",
                    hx_swap="innerHTML",
                    hx_push_url="true",
                    **{
                        "hx-on:click": (
                            "var b=document.querySelector('#cart_button');"
                            "if(!b) return;"
                            "b.style.visibility='';"
                            "b.style.opacity='';"
                            "b.style.pointerEvents='';"
                            "b.classList.remove('invisible','opacity-0','pointer-events-none');"
                            "requestAnimationFrame(function(){ b.classList.add('opacity-100'); });"
                        )
                    },
                ),
                cls="""
                    web_container p-6 rounded-3xl
                    w-full
                    mt-5
                    flex flex-col items-center gap-3
                """
            ),
            id="cart_body",
            cls="""
                flex flex-col items-center
                justify-center gap-6
                md:mt-7 lg:mt-7 mt-2
                md:w-md lg:w-md w-[90vw]
                mx-auto
                transition-[width,margin,padding] duration-150
            """,
            data_hide_cart="true",
            **oob_attrs,
        )

    return Div(
        Div(
            _cart_back_button(),
            P("Cart", cls="web_section_label"),
            H1("Planned meals", cls="text-2xl font-bold text-gray-900"),
            P("Check what you are about to eat, then confirm it.", cls="text-sm text-gray-600"),
            cls="w-full px-1 flex flex-col gap-0.5",
        ),
        cart_events_list(events, portions_by_event, plates_by_event, rapid_pens, preparation, prefs, splashes),
        # Outside the cards, so repainting one does not remove an open pop-up.
        CartLeftoversModal(),
        # `+ New pen` of a card's pen selector (frontend_conventions.md §9.9).
        InsulinPenModal(brands, local_today().isoformat()),
        # With cache busting: /js/ is served with a one-week max-age
        # (main.py), so without the ?v= the browser would keep running the
        # previous version of the file after every change.
        Script(src=asset_busted("/js/cart_units.js"), defer="defer"),
        # The unit, `From`, the meal type and the pen written as text (frontend §9.5).
        Script(src=asset_busted("/js/inline_fields.js"), defer="defer"),
        Script(src=asset_busted("/js/cart_offset.js"), defer="defer"),
        id="cart_body",
        data_hide_cart="true",
        cls="""
            flex flex-col items-center
            gap-6
            md:mt-7 lg:mt-7 mt-2
            md:w-md lg:w-md w-[90vw]
            mx-auto
            transition-[width,margin,padding] duration-150
        """,
        **oob_attrs,
    )
