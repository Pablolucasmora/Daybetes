"""Form controls and small pieces shared by the Food pages: labels with help, inputs, selects and searchable autocompletes (frontend_conventions.md §2, §9.1)."""

import json
from fasthtml.common import *
from fasthtml.svg import Path, Svg  # not pathlib.Path, which the star import brings
from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.components.cart.cart_shared import CHECKBOX_CLS
from DayBetes_food.components.navigation import back_js
from DayBetes_food.components.guide import GuideHelpButton
from DayBetes_food.components.food.food_shared import FORM_FIELD_CLS
from DayBetes_food.domain.constants import GlycemicIndex


# Presentation labels of the manual dish fields (§3.6: labels live in components).
GLYCEMIC_INDEX_LABELS = {
    GlycemicIndex.NONE: "No absorption",
    GlycemicIndex.LOW: "Slow",
    GlycemicIndex.MEDIUM: "Medium",
    GlycemicIndex.HIGH: "Fast",
}
# Declared confidence, ordinal 0-2 (measurement §6.10).
CONFIDENCE_LABELS = {0: "Not sure", 1: "More or less", 2: "Quite sure"}


FILTER_ITEM_CLS = """
    px-3 py-1.5 md:py-2
    w-full
    text-xs font-medium
    rounded-full
    transition-all duration-200
    cursor-pointer
    border border-line
"""


def _help_icon(help_text: str):
    return Button(
        "?",
        type="button",
        title=help_text,
        onclick=f"alert({help_text!r});",
        cls="""
            web_button tap_area rounded-full
            h-4 w-4 md:h-5 md:w-5
            text-[10px] md:text-xs
            p-0 leading-none
            flex items-center justify-center
            shadow-none
        """,
    )


def _label_with_help(
    text: str, help_text: str, for_id: str = "", label_attrs: dict | None = None, guide_topic: str | None = None
):
    """With `guide_topic`, the `?` opens the guide on that field instead of its
    help text (frontend_conventions.md §9.12)."""
    return Div(
        Label(
            text,
            cls="text-xs text-gray-700",
            **({"for": for_id} if for_id else {}),
            **(label_attrs or {}),
        ),
        GuideHelpButton(guide_topic, text) if guide_topic else _help_icon(help_text),
        cls="flex items-center gap-1",
    )


def on_after(target="this", reload_page=True):
    reload_snippet = "setTimeout(function() { location.reload(); }, 600);" if reload_page else ""
    return {"hx-on:htmx:after-request": f"""
    var btn = {target if target == "this" else f"document.getElementById('{target}')"};
    if(!btn) return;
    if(event.detail.successful) {{
        btn.style.backgroundColor = 'rgb(74, 222, 128)';
    }} else {{
        btn.style.backgroundColor = 'rgb(248, 113, 113)';
    }}
    setTimeout(function() {{ btn.style.backgroundColor = ''; }}, 300);
    {reload_snippet}
"""}


def _food_back_button(label: str = "Back"):
    return Button(
        label,
        type="button",
        cls="web_button self-start px-3 py-1.5 text-sm",
        onclick=back_js("/food"),
    )


def _searchable_autocomplete_input(
    label: str,
    name: str,
    options: list[str] | None = None,
    help_text: str = "",
    placeholder: str = "",
    allow_add: bool = True,
    value: str | None = None,
    case_mode: str = "lower",
    maxlength=None,
    added: bool = False,
    guide_topic: str | None = None,
):
    normalized_options = sorted({(opt or "").strip() for opt in (options or []) if (opt or "").strip()})
    options_json = json.dumps(normalized_options)
    placeholder_value = placeholder or f"Type {label.lower()}"
    help_value = help_text or f"Search and select {label.lower()}."
    input_id = f"field_{name}"
    return Div(
        _label_with_help(label, help_value, for_id=input_id, guide_topic=guide_topic),
        Div(
            (Input(type="hidden", name=f"{name}__added", value="1" if added else "0", data_searchable_added_flag="true") if allow_add else None),
            Input(
                type="text",
                id=input_id,
                name=name,
                data_searchable_input="true",
                placeholder=placeholder_value,
                autocomplete="off",
                cls=FORM_FIELD_CLS,
                onclick="this.select()",
                **({"value": value} if value is not None else {}),
                **({"maxlength": str(maxlength)} if maxlength is not None else {}),
            ),
            Div(
                data_searchable_suggestions="true",
                cls="searchable_suggestions absolute left-0 right-0 top-full mt-1 z-[70]",
                style="display:none;backdrop-filter:none;z-index:70;",
            ),
            data_searchable_autocomplete="true",
            data_searchable_options=options_json,
            data_searchable_allow_add="1" if allow_add else "0",
            data_searchable_case_mode=case_mode,
            cls="relative",
        ),
        cls="flex flex-col gap-1",
    )


def _searchable_compact_input(
    name: str,
    options: list[str] | None = None,
    value: str | None = None,
    placeholder: str = "",
    allow_add: bool = False,
    autosave: bool = False,
):
    normalized_options = sorted({(opt or "").strip() for opt in (options or []) if (opt or "").strip()})
    options_json = json.dumps(normalized_options)
    return Div(
        (Input(type="hidden", name=f"{name}__added", value="0", data_searchable_added_flag="true") if allow_add else None),
        Input(
            type="text",
            name=name,
            data_searchable_input="true",
            placeholder=placeholder or "Search",
            autocomplete="off",
            cls=f"{FORM_FIELD_CLS} min-w-0",
            **(
                {
                    "oninput": (
                        "if(!this.form) return;"
                        "clearTimeout(this._dbAutoSaveTimer);"
                        "this._dbAutoSaveTimer=setTimeout(()=>{if(this.form) htmx.trigger(this.form,'submit');},350);"
                    ),
                    "onblur": "if(this.form) htmx.trigger(this.form,'submit');",
                    "onchange": "if(this.form) htmx.trigger(this.form,'submit');",
                }
                if autosave
                else {}
            ),
            **({"value": value} if value is not None else {}),
        ),
        Div(
            data_searchable_suggestions="true",
            cls="searchable_suggestions absolute left-0 right-0 top-full mt-1 z-[200]",
                style="display:none;backdrop-filter:none;z-index:200;",
        ),
        data_searchable_autocomplete="true",
        data_searchable_options=options_json,
        data_searchable_allow_add="1" if allow_add else "0",
        cls="relative w-full min-w-0",
    )


def _searchable_autocomplete_bootstrap_script():
    """The script of the searchable inputs (static/js/searchable_autocomplete.js).
    It guards against a second run, so a page can include it more than once."""
    return Script(src=asset_busted("/js/searchable_autocomplete.js"))


def _favorite_checkbox(name: str = "favorite", checked: bool = True, centered: bool = False):
    checkbox_id = f"field_{name}"
    return Div(
        Label(
            Input(
                type="checkbox",
                id=checkbox_id,
                name=name,
                value="true",
                checked=checked,
                cls=CHECKBOX_CLS,
            ),
            Span(
                Svg(
                    Path(
                        d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z",
                        fill_rule="evenodd",
                        clip_rule="evenodd",
                    ),
                    xmlns="http://www.w3.org/2000/svg",
                    cls="h-3.5 w-3.5",
                    viewBox="0 0 20 20",
                    fill="currentColor",
                    stroke="currentColor",
                    stroke_width="1",
                ),
                cls="""
                    absolute text-white opacity-0 peer-checked:opacity-100
                    top-1/2 left-1/2 transform -translate-x-1/2 -translate-y-1/2
                    pointer-events-none
                """,
            ),
            cls="flex items-center cursor-pointer relative h-5 w-5",
        ),
        Label("Favorite", cls="text-xs text-gray-700 cursor-pointer", **{"for": checkbox_id}),
        _help_icon("Mark as favorite so it appears highlighted and in Favs filter."),
        cls=(
            "flex items-center justify-center gap-2 col-span-1 md:col-span-2"
            if centered
            else "flex items-center justify-end gap-2 col-span-1 md:col-span-2"
        ),
    )
