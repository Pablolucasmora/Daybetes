"""Settings, `Shortcuts` (frontend_conventions.md §9.16): the tokens of the iPhone
shortcuts, a new one shown only once, and how to build the shortcuts."""

from fasthtml.common import *

from DayBetes_food.components.modal import ConfirmActionModal, close_modal_js, modal_confirm_button, open_modal_js
from DayBetes_food.components.settings.subpage import SUBPAGE_CLS, SubpageHeader
from DayBetes_food.domain.shortcut import SHORTCUT_TOKEN_NAME_MAX_LENGTH, ShortcutTokenRead
from DayBetes_food.time_utils import to_local

SHORTCUT_TOKENS_ID = "shortcut_tokens"
NEW_TOKEN_ID = "shortcut_new_token"


def _when(value) -> str:
    local = to_local(value)
    return local.strftime("%-d %b %Y, %H:%M") if local else ""


def _token_row(token: ShortcutTokenRead):
    modal_id = f"revoke_token_{token.id}"
    used = f"Last used {_when(token.last_used_at)}" if token.last_used_at else "Never used"
    return Div(
        Div(
            P(token.name, cls="font-semibold text-stone-900"),
            P(
                f"Revoked {_when(token.revoked_at)}" if token.revoked_at else f"Created {_when(token.created_at)} · {used}",
                cls="text-xs text-muted",
            ),
            cls="flex flex-col min-w-0",
        ),
        None
        if token.revoked_at
        else Button(
            "Revoke",
            type="button",
            cls="text-[13px] font-semibold text-danger underline underline-offset-4 bg-transparent border-0 cursor-pointer shrink-0",
            onclick=open_modal_js(modal_id),
        ),
        None
        if token.revoked_at
        else ConfirmActionModal(
            modal_id=modal_id,
            title="Revoke token",
            question=f"The shortcuts that use {token.name} stop working. This cannot be undone.",
            yes_button=modal_confirm_button(
                "Yes",
                danger=True,
                hx_post=f"/settings/shortcuts/{token.id}/revoke",
                hx_target=f"#{SHORTCUT_TOKENS_ID}",
                hx_swap="innerHTML",
                onclick=close_modal_js(modal_id),
            ),
        ),
        cls=f"w-full flex items-center justify-between gap-3 py-2.5 border-b border-line-soft {'opacity-60' if token.revoked_at else ''}",
    )


def shortcut_tokens_list(tokens: list[ShortcutTokenRead]):
    if not tokens:
        return P("No tokens yet.", cls="text-sm text-muted py-2")
    return Div(*[_token_row(token) for token in tokens], cls="w-full flex flex-col")


def new_token_notice(token: str):
    """The new token, once: it is never shown again (code_conventions.md §11.2.13)."""
    return Div(
        P("Your new token", cls="web_section_label"),
        P("Copy it now and paste it in the shortcuts. It will not be shown again.", cls="text-xs text-warning"),
        Div(
            Code(token, id="shortcut_token_value", cls="text-xs break-all flex-1 min-w-0 select-all"),
            Button(
                "Copy",
                type="button",
                cls="web_button px-3 py-1.5 text-sm shrink-0",
                onclick=(
                    "var t=document.getElementById('shortcut_token_value').textContent;"
                    "navigator.clipboard&&navigator.clipboard.writeText(t).then(function(){"
                    "window.dbShowAppNotice&&window.dbShowAppNotice('Token copied');});"
                ),
            ),
            cls="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 py-2",
        ),
        cls="w-full flex flex-col gap-1.5",
    )


def _step(number: int, *content):
    return Li(
        Span(str(number), cls="w-6 h-6 shrink-0 rounded-full bg-ink text-white text-xs font-bold flex items-center justify-center"),
        Div(*content, cls="flex-1 min-w-0 text-sm text-gray-800 leading-relaxed"),
        cls="flex items-start gap-2.5",
    )


def _code(text: str):
    return Code(text, cls="text-[12px] bg-control border border-line rounded px-1 break-all")


def shortcut_guide(base_url: str):
    """How to build the shortcuts in the Shortcuts app; the same for Rescue, Gel and Drink."""
    foods_url = f"{base_url}/shortcut/foods?list=rescue"
    log_url = f"{base_url}/shortcut/log"
    return Div(
        P("Build the shortcut", cls="web_section_label"),
        P(
            "Make one for each: Rescue (list rescue), Gel (list exercise) and Drink (list drinks). These steps "
            "are for Rescue; in the others, change the name and write their list where it says rescue.",
            cls="text-xs text-muted",
        ),
        Ol(
            _step(1, "In the Shortcuts app, tap + and name it ", B("Rescue"), "."),
            _step(
                2,
                "Add ",
                B("Get Contents of URL"),
                " with ",
                _code(foods_url),
                ". In Headers, add ",
                _code("Authorization"),
                " with the value ",
                _code("Bearer <your token>"),
                ".",
            ),
            _step(3, "Add ", B("Get Dictionary Value"), ": value for ", _code("menu"), " in Contents of URL."),
            _step(4, "Add ", B("Choose from List"), " with that Dictionary Value. Prompt: What did you take?"),
            _step(
                5,
                "Add ",
                B("Get Dictionary Value"),
                ": value for Chosen Item in the Dictionary Value of step 3. That is the food.",
            ),
            _step(6, "Add ", B("Format Date"), ": Current Date, ISO 8601, with the time. That is the time of the tap."),
            _step(
                7,
                "Add ",
                B("Format Date"),
                " again with the custom format ",
                _code("yyyyMMddHHmmssSSS"),
                ", then ",
                B("Random Number"),
                " from 1000 to 9999, then ",
                B("Text"),
                " with both joined by a hyphen. That is the id of the tap.",
            ),
            _step(
                8,
                "Add ",
                B("Get Contents of URL"),
                " with ",
                _code(log_url),
                ", method POST, the same header, and Request Body JSON with: ",
                _code("food"),
                " (step 5), ",
                _code("list"),
                " = ",
                _code("rescue"),
                ", ",
                _code("tapped_at"),
                " (step 6) and ",
                _code("request_id"),
                " (step 7).",
            ),
            _step(9, "Optional: ", B("Show Notification"), " with Logged. In its details, turn on Show on Apple Watch."),
            cls="flex flex-col gap-2.5",
        ),
        P("Without signal", cls="web_section_label pt-2"),
        P(
            "As it is, the shortcut needs a connection. To log without one, save the body of step 8 as a line "
            "in a file (Append to Text File, DayBetes/queue.txt) instead of sending it, and add a second "
            "shortcut that reads that file, sends each line to the same URL and empties it; run it at the end "
            "of each one. A line sent twice is logged once, and the time is the time of the tap.",
            cls="text-xs text-gray-700 leading-relaxed",
        ),
        cls="w-full flex flex-col gap-2",
    )


def shortcuts_settings_page(tokens: list[ShortcutTokenRead], base_url: str):
    return Div(
        SubpageHeader("Shortcuts"),
        P(
            "Log a rescue, a gel or a drink from an iPhone or Apple Watch shortcut, in one tap. Each token only lets a "
            "shortcut list your Rescue, Exercise and Drinks foods and log one of them.",
            cls="text-sm text-gray-700",
        ),
        Form(
            Input(
                name="name",
                type="text",
                placeholder="Token name, such as iPhone",
                aria_label="Token name",
                autocomplete="off",
                maxlength=str(SHORTCUT_TOKEN_NAME_MAX_LENGTH),
                required=True,
                cls="web_input min-w-0 flex-1 rounded-2xl border border-white px-4 py-2 text-sm",
            ),
            Button("New token", type="submit", cls="web_button px-4 py-2 text-sm"),
            hx_post="/settings/shortcuts",
            hx_target=f"#{NEW_TOKEN_ID}",
            hx_swap="innerHTML",
            hx_disabled_elt="find button[type=submit]",
            cls="w-full flex items-center gap-2",
        ),
        Div(id=NEW_TOKEN_ID, cls="w-full empty:hidden"),
        Div(shortcut_tokens_list(tokens), id=SHORTCUT_TOKENS_ID, cls="w-full"),
        shortcut_guide(base_url),
        cls=SUBPAGE_CLS,
    )
