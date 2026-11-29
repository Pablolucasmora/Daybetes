"""The taps of the iPhone shortcut to review, at the top of the To review list of
Food (frontend_conventions.md §9.16): one compact card each, with ✓ to accept,
⇄ to replace the food, the bin, and a discreet `Add to a meal`."""

from fasthtml.common import *

from DayBetes_food.components.modal import (
    ConfirmActionModal,
    ModalLayer,
    close_modal_js,
    modal_confirm_button,
    modal_secondary_button,
    open_modal_js,
)
from DayBetes_food.components.meal_types import MEAL_TYPE_LABELS
from DayBetes_food.time_utils import to_local

_SWAP_ICON = NotStr(
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" '
    'stroke-linejoin="round" aria-hidden="true" class="h-[18px] w-[18px]">'
    '<path d="M5 9h12l-3-3"/><path d="M19 15H7l3 3"/></svg>'
)
_CHECK_ICON = NotStr(
    '<svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" class="h-4 w-4">'
    '<path fill-rule="evenodd" clip-rule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4'
    'a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"/></svg>'
)
_ROUND_BUTTON_CLS = (
    "w-9 h-9 shrink-0 rounded-full flex items-center justify-center cursor-pointer border transition-transform "
    "active:scale-95"
)


def tap_card_id(event_id: int) -> str:
    return f"shortcut_tap_{event_id}"


def _servings_text(row: dict) -> tuple[str, str]:
    serving = row.get("serving_g")
    amount = float(row["amount"] or 0.0)
    if serving:
        return f"{amount / float(serving):g}".replace(".", ","), "serving" if abs(amount - float(serving)) < 0.01 else "servings"
    return f"{amount:.0f}", "g"


def ShortcutTapCard(row: dict):
    """One tap: its food, its time and amount; Replace, Accept and the bin, and
    under them, small, `Add to a meal`."""
    event_id = int(row["event_id"])
    card_id = tap_card_id(event_id)
    target = f"#{card_id}"
    replace_id = f"tap_replace_{event_id}"
    delete_id = f"tap_delete_{event_id}"
    meals_id = f"tap_meals_{event_id}"
    local = to_local(row["meal_time"])
    when = local.strftime("%-d %b, %H:%M") if local else ""
    kind = MEAL_TYPE_LABELS.get(row.get("meal_type") or "", "")
    value, unit = _servings_text(row)
    return Div(
        Div(
            Div(
                P(row["name"] or "Unnamed", cls="text-[15px] font-bold leading-snug truncate"),
                P(" · ".join(x for x in (kind, when) if x), cls="text-[12px] text-muted"),
                cls="flex flex-col min-w-0 flex-1",
            ),
            Button(
                _SWAP_ICON,
                type="button",
                aria_label=f"Replace {row['name']}",
                title="Replace",
                cls=f"{_ROUND_BUTTON_CLS} bg-surface border-line text-ink",
                hx_get=f"/food/tap/{event_id}/replace/options",
                hx_target=f"#{replace_id}_results",
                hx_swap="innerHTML",
                **{"hx-on:click": open_modal_js(replace_id)},
            ),
            Button(
                _CHECK_ICON,
                type="button",
                aria_label=f"Accept {row['name']}",
                title="Accept",
                cls=f"{_ROUND_BUTTON_CLS} bg-ink border-ink text-white",
                hx_post=f"/food/tap/{event_id}/accept",
                hx_target=target,
                hx_swap="outerHTML",
                hx_disabled_elt="this",
            ),
            Button(
                Img(src="/images/content/delete.svg", alt="", cls="h-[18px] w-[18px]"),
                type="button",
                aria_label=f"Delete {row['name']}",
                title="Delete",
                cls=f"{_ROUND_BUTTON_CLS} bg-transparent border-transparent",
                onclick=open_modal_js(delete_id),
            ),
            cls="flex items-center gap-1.5",
        ),
        Div(
            Form(
                Input(
                    type="text",
                    inputmode="decimal",
                    name="amount",
                    value=value,
                    aria_label=f"Amount of {row['name']}",
                    cls="quiet_number w-12 text-lg text-right",
                    onclick="this.select()",
                    hx_post=f"/food/tap/{event_id}/amount",
                    hx_trigger="change",
                    hx_target=target,
                    hx_swap="outerHTML",
                ),
                Span(unit, cls="text-sm font-semibold"),
                onsubmit="return false;",
                cls="flex items-baseline gap-1.5",
            ),
            # Rarely needed: the analysis places it by its time (study §6 N).
            Details(
                Summary(
                    "Add to a meal ›",
                    cls="text-[12px] text-muted cursor-pointer list-none [&::-webkit-details-marker]:hidden",
                    hx_get=f"/food/tap/{event_id}/meals",
                    hx_target=f"#{meals_id}",
                    hx_swap="innerHTML",
                    hx_trigger="click once",
                ),
                Div(id=meals_id, cls="flex flex-col gap-1.5 pt-2"),
                cls="ml-auto text-right",
            ),
            cls="flex items-start justify-between gap-2",
        ),
        ModalLayer(
            P(f"Replace {row['name']}", cls="text-lg font-semibold"),
            Input(
                type="search",
                name="q",
                placeholder="Search another food",
                autocomplete="off",
                aria_label="Search another food",
                cls="web_input bg-white border border-line rounded-lg px-2 py-1.5 text-base w-full",
                hx_get=f"/food/tap/{event_id}/replace/options",
                hx_trigger="input changed delay:300ms, search",
                hx_target=f"#{replace_id}_results",
                hx_swap="innerHTML",
                onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}",
            ),
            Div(id=f"{replace_id}_results", cls="max-h-72 overflow-y-auto flex flex-col gap-1.5"),
            modal_secondary_button("Cancel", cls="w-full py-2.5", onclick=close_modal_js(replace_id)),
            modal_id=replace_id,
            card_cls="gap-3",
        ),
        ConfirmActionModal(
            modal_id=delete_id,
            title="Delete tap",
            question=f"Delete {row['name']} at {when}? It was not taken.",
            yes_button=modal_confirm_button(
                "Yes",
                danger=True,
                hx_post=f"/food/tap/{event_id}/delete",
                hx_target=target,
                hx_swap="outerHTML",
                onclick=close_modal_js(delete_id),
            ),
        ),
        id=card_id,
        cls="web_container food_entry w-full rounded-2xl px-3.5 py-2.5 flex flex-col gap-1.5",
    )


def ShortcutReviewSection(rows: list[dict]):
    """`From the shortcut`, before what DiaBot added (frontend §9.16)."""
    if not rows:
        return None
    return Div(
        Span("From the shortcut", cls="web_section_label px-1"),
        *[ShortcutTapCard(row) for row in rows],
        cls="flex flex-col items-center md:gap-3 lg:gap-3 gap-2 md:w-md lg:w-md w-xs",
    )


def TapReplaceOptions(event_id: int, rows: list[dict], searching: bool):
    """Foods to replace a tap with: its list first; with a search, every visible food."""
    if not rows:
        return P("No foods match that search." if searching else "Search any food.", cls="text-xs text-gray-600 px-1")
    return Div(
        *[
            Button(
                Span(row["name"] or "Unnamed", cls="text-sm font-semibold text-gray-900 truncate"),
                Span(row["subtitle"] or "", cls="text-[11px] text-gray-500 truncate"),
                type="button",
                cls="w-full text-left px-3 py-1.5 rounded-lg cursor-pointer bg-control border border-line hover:bg-line-soft flex flex-col items-start",
                hx_post=f"/food/tap/{event_id}/replace/{row['entry_type']}/{row['entry_id']}",
                hx_target=f"#{tap_card_id(event_id)}",
                hx_swap="outerHTML",
                **{"hx-on:click": close_modal_js(f"tap_replace_{event_id}")},
            )
            for row in rows
        ],
        cls="flex flex-col gap-1.5",
    )


def TapMealOptions(event_id: int, meals: list):
    """Meals within three hours of the tap; choosing one moves it there."""
    if not meals:
        return P("No meals near this time.", cls="text-[12px] text-muted")
    buttons = []
    for meal in meals:
        local = to_local(meal.meal_time)
        label = " · ".join(
            x
            for x in (
                meal.name or MEAL_TYPE_LABELS.get(meal.meal_type.value if meal.meal_type else "", "Meal"),
                local.strftime("%H:%M") if local else "",
            )
            if x
        )
        buttons.append(
            Button(
                label,
                type="button",
                cls="text-[12px] text-ink underline underline-offset-4 bg-transparent border-0 cursor-pointer text-right",
                hx_post=f"/food/tap/{event_id}/move/{meal.id}",
                hx_target=f"#{tap_card_id(event_id)}",
                hx_swap="outerHTML",
            )
        )
    return Div(*buttons, cls="flex flex-col items-end gap-1")
