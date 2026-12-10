from fasthtml.common import *


# Pop-ups live in a <dialog> opened with showModal(): the browser paints it in
# the top layer, above the whole page. A plain `fixed inset-0` overlay is not
# enough, because a glass ancestor (backdrop-filter) becomes the containing
# block of its fixed children and the dimmed layer only covered that card
# (frontend_conventions.md §8).

MODAL_CARD_CLS = "bg-surface border border-line-soft shadow-xl rounded-3xl"
# The dimmed, blurred layer every pop-up shares, the glucometer's included
# (§9.19): it only has no card.
MODAL_LAYER_CLS = "fixed inset-0 flex items-center justify-center bg-ink/30 backdrop-blur-md px-4 opacity-0 transition-opacity duration-200"


def open_modal_js(modal_id: str) -> str:
    return f"dbOpenModal('{modal_id}');"


def close_modal_js(modal_id: str) -> str:
    return f"dbCloseModal('{modal_id}');"


# Every pop-up has the same buttons (frontend_conventions.md §8): the action
# in ink, or in red when it deletes or archives, and a light secondary one.
_MODAL_BUTTON_CLS = "px-4 py-2 rounded-xl text-sm font-semibold cursor-pointer transition-colors"


# A long name inside a pop-up (a food, a recipe): up to two lines, then an
# ellipsis; a single long word breaks instead of overflowing the card.
MODAL_NAME_CLS = "min-w-0 max-w-full line-clamp-2 break-words font-semibold text-gray-900"

_MODAL_ICON_BUTTON_CLS = """
    h-7 w-7 shrink-0 rounded-full cursor-pointer
    text-gray-500 hover:bg-line-soft transition-colors
    flex items-center justify-center text-lg leading-none
"""


def modal_icon_button(symbol: str, *, aria_label: str, **attrs):
    """Small round button of a pop-up with a single symbol (×, ‹)."""
    return Button(symbol, type="button", aria_label=aria_label, cls=_MODAL_ICON_BUTTON_CLS, **attrs)


def modal_confirm_button(label: str, *, danger: bool = False, submit: bool = False, cls: str = "", **attrs):
    """Main action of a pop-up: red if it deletes something, ink otherwise.
    `submit`: it sends the form it is in."""
    colour = "bg-danger hover:bg-danger/90" if danger else "bg-ink hover:bg-ink/90"
    return Button(label, type="submit" if submit else "button", cls=f"{_MODAL_BUTTON_CLS} text-white {colour} {cls}", **attrs)


def modal_secondary_button(label: str, *, cls: str = "", **attrs):
    """Secondary action of a pop-up (No, Done...)."""
    return Button(
        label,
        type="button",
        cls=f"{_MODAL_BUTTON_CLS} bg-control border border-line text-stone-900 hover:bg-line-soft {cls}",
        **attrs,
    )


def ModalFormError(message: str):
    """Validation message inside a pop-up form (code_conventions.md §9.5). Solid,
    not glass: it sits in a solid card (frontend_conventions.md §8)."""
    return P(
        message,
        role="alert",
        cls="text-sm text-danger bg-danger/5 border border-danger/25 rounded-xl px-3 py-2",
    )


def ModalLayer(*content, modal_id: str, card_cls: str = "gap-4", reopen_after_swap: bool = False):
    """Full-page dimmed and blurred layer with a solid card in the middle.

    `modal_id` names the layer, which is what `open_modal_js` and
    `close_modal_js` look up. A click outside the card closes it. Every
    pop-up has the same card; `card_cls` only adds spacing or scrolling.
    `reopen_after_swap`: when an htmx swap replaces it while open, modal.js
    opens it again, with the same sections unfolded (the `Adjust` of a base
    recipe, frontend §9.5).
    """
    return Dialog(
        Div(
            Div(
                *content,
                onclick="event.stopPropagation()",
                # showModal() focuses the first focusable element, and on a
                # phone a focused <select> opens its picker on its own. The
                # card takes the focus instead.
                tabindex="-1",
                autofocus=True,
                data_modal_card="true",
                cls=f"{MODAL_CARD_CLS} w-[92vw] max-w-md p-5 flex flex-col outline-none {card_cls}",
            ),
            id=modal_id,
            onclick=close_modal_js(modal_id),
            cls=MODAL_LAYER_CLS,
        ),
        cls="db_modal",
        **({"data_reopen_after_swap": "true"} if reopen_after_swap else {}),
    )


def ConfirmActionModal(modal_id: str, title: str, question, yes_button, no_button=None):
    """Yes/No pop-up. `yes_button` is a `modal_confirm_button`; `question`
    can carry inline nodes (a code in bold). `no_button` replaces the default
    "No", which only closes the pop-up."""
    return ModalLayer(
        Div(
            P(title, cls="text-lg font-semibold"),
            P(question, cls="text-sm md:text-base text-gray-700"),
            cls="flex flex-col gap-1",
        ),
        Div(
            yes_button,
            no_button or modal_secondary_button("No", onclick=close_modal_js(modal_id)),
            cls="flex items-center gap-2 justify-end",
        ),
        modal_id=modal_id,
    )
