"""Create and edit pages of a food, a dish, a recipe and a quick add (frontend_conventions.md §9.1)."""

import json

from DayBetes_food.domain.food_entry import edit_return_path

from dataclasses import dataclass
from fasthtml.common import *
from DayBetes_food.components.data_sources import ciqual_attribution, off_attribution
from DayBetes_food.components.injection_zone import asset_busted
from DayBetes_food.components.modal import ConfirmActionModal, close_modal_js, modal_confirm_button, open_modal_js
from DayBetes_food.components.navigation import back_js
from DayBetes_food.components.food.food_shared import (
    AMOUNT_METHOD_LABELS,
    MACROS_SOURCE_LABELS,
    SERVING_METHOD_LABELS,
)
from DayBetes_food.domain.catalog import CATALOG_BARCODE_MAX_LENGTH, CATALOG_NAME_MAX_LENGTH
from DayBetes_food.domain.food import FOOD_SUBTYPE_MAX_LENGTH
from DayBetes_food.components.meal_types import MEAL_TYPE_LABELS
from DayBetes_food.domain.recipe import (
    RECIPE_MEAL_TYPES,
    RECIPE_NAME_MAX_LENGTH,
    RECIPE_NOTES_MAX_LENGTH,
)
from DayBetes_food.domain.manual_intake import (
    MANUAL_INTAKE_DESCRIPTION_MAX_LENGTH,
    MANUAL_INTAKE_NAME_MAX_LENGTH,
    MANUAL_INTAKE_ORIGIN_MAX_LENGTH,
)
from DayBetes_food.domain.constants import (
    NOVA_MAX,
    NOVA_MIN,
    YUKA_MAX,
    YUKA_MIN,
    FoodCategory,
    FoodPhysicalState,
    LabelMode,
    LoggingField,
    MacrosSource,
    NutrientEntryMode,
    Nutriscore,
)
from DayBetes_food.components.food.food_widgets import (
    CONFIDENCE_LABELS,
    GLYCEMIC_INDEX_LABELS,
    _favorite_checkbox,
    _searchable_autocomplete_bootstrap_script,
    _searchable_autocomplete_input,
)
from DayBetes_food.components.food.food_list import MealSelector
from DayBetes_food.components.cart.cart_shared import CHECKBOX_CLS, check_icon
from DayBetes_food.components.logging_fields import MoreDetail
from DayBetes_food.domain.logging_fields import SHOW_ALL, LoggingPrefs
from DayBetes_food.components.food.food_label import (
    DetailGroup,
    DetailRow,
    FormHead,
    HeadLine,
    InlineNote,
    InlineAutocomplete,
    InlineSelect,
    LabelFooter,
    LabelLine,
    LabelValueInput,
    NutritionLabel,
    _value_text,
)


def _form_page_shell(content, result_id: str, *scripts):
    """Shared shell of the create and edit pages: one column of sections."""
    return Div(
        Div(content, cls="w-full"),
        Div(id=result_id, cls="text-sm w-full"),
        _searchable_autocomplete_bootstrap_script(),
        *scripts,
        data_hide_cart="true",
        # A create or edit page always opens at its top (navigation.js, frontend §5).
        data_form_page="true",
        cls="""
            flex flex-col items-center
            gap-4
            md:mt-7 lg:mt-7 mt-2
            md:w-xl lg:w-xl w-xs
            w-full mx-auto
        """,
    )


def _form_back_button(back_path: str | None = None):
    """Back to the previous page; `back_path` is the parent opened when there
    is none (the food's page when editing, Food when creating)."""
    return Button(
        "‹ Back",
        type="button",
        cls="text-sm font-medium text-gray-700 cursor-pointer px-1 py-1",
        onclick=back_js(back_path or "/food"),
    )


def _name_title_input(value: str, placeholder: str, maxlength: int | None = None):
    """The name reads as the page title and is edited in place, with no box."""
    return Div(
        Label("Name", cls="sr-only", **{"for": "field_name"}),
        Input(
            type="text",
            id="field_name",
            name="name",
            value=value,
            placeholder=placeholder,
            autocomplete="off",
            **({"maxlength": str(maxlength)} if maxlength is not None else {}),
            cls="""
                w-full text-2xl font-bold text-gray-900 placeholder:text-gray-400
                px-0 py-0.5 border-0 rounded-none
                bg-transparent shadow-none
                focus:outline-none
            """,
            style="background:transparent;border-color:transparent;box-shadow:none;",
        ),
    )


def _optional_section(title: str, summary: str, *groups, open_: bool = False):
    """Fields that are rarely needed, folded so they do not overwhelm the form.
    Without any group left (all moved to `More detail`), it is not drawn."""
    if not any(groups):
        return None
    return Details(
        Summary(
            Div(
                P(title, cls="text-sm font-semibold text-gray-900"),
                P(summary, cls="text-xs text-gray-500"),
                cls="flex flex-col gap-0.5",
            ),
            Span("›", cls="text-2xl leading-none text-gray-500 transition-transform group-open:rotate-90"),
            cls="flex items-center justify-between gap-3 cursor-pointer list-none [&::-webkit-details-marker]:hidden",
        ),
        Div(
            *[group for group in groups if group],
            cls="flex flex-col gap-4 mt-4 pt-4 border-t border-line-soft",
        ),
        open=open_,
        cls="group web_container relative w-full p-4",
    )


def _favorite_row(checked: bool = True):
    return Div(_favorite_checkbox(checked=checked, centered=True), cls="web_container w-full px-4 py-3")


def _form_submit(label: str, **attrs):
    return Button(
        label,
        type="submit",
        cls="web_button web_button_primary w-full px-4 py-3 text-sm md:text-base rounded-2xl",
        **attrs,
    )


def _label_scripts():
    """smart_macros.js parses the text; nutrition_label.js runs the label;
    inline_fields.js, the inline choices and the still tap."""
    return (
        Script(src=asset_busted("/js/inline_fields.js"), defer="defer"),
        Script(src=asset_busted("/js/smart_macros.js"), defer="defer"),
        Script(src=asset_busted("/js/nutrition_label.js"), defer="defer"),
    )


def _lower_first(text: str) -> str:
    """`By eye` reads `by eye` inside a sentence; `AI estimate` keeps its AI."""
    if len(text) > 1 and text[1].isupper():
        return text
    return text[:1].lower() + text[1:]


def _sentence_options(labels: dict) -> list[tuple[str, str]]:
    return [(member.value, _lower_first(text)) for member, text in labels.items()]


def _placed(prefs: LoggingPrefs, field: LoggingField, value, extra: list, here, folded=None):
    """`here`, where the form draws it, when the user's list shows `field` or it
    has a value (frontend §9.27); otherwise `folded` (or `here`) goes to `extra`,
    the form's `More detail`, and nothing is drawn in place. Either way it is
    posted, so an edit never loses it."""
    if prefs.shows(field, value):
        return here
    extra.append(here if folded is None else folded)
    return None


def _group(title: str, *rows):
    """A `DetailGroup` with the rows still drawn in place; none, no group."""
    rows = [row for row in rows if row is not None]
    return DetailGroup(title, *rows) if rows else None


def _form_more_detail(extra: list, prefs: LoggingPrefs):
    """`More detail` at the end of a form (frontend §9.27)."""
    return MoreDetail(*extra, cls="web_container relative w-full p-4", fold=prefs.folds)


def _values_from_footer(
    selected: str | None, confidence: str | None = None, prefs: LoggingPrefs = SHOW_ALL, extra: list | None = None
):
    """U1 (study §6.3) at the foot of the label: where its values come from
    and, where the entry keeps it (food, dish), how sure they are (measurement
    §6.10). Quick add has no confidence: `confidence` None leaves it out."""
    extra = [] if extra is None else extra
    source = InlineSelect(
        "macros_source",
        [(member.value, text) for member, text in MACROS_SOURCE_LABELS.items()],
        selected or "",
        empty="Not said",
        aria_label="Values from",
    )
    sure = (
        InlineSelect("macros_confidence", _confidence_options(), confidence, empty="Not said", aria_label="Macros confidence")
        if confidence is not None
        else None
    )
    return Div(
        _placed(
            prefs, LoggingField.MACROS_SOURCE, selected or None, extra,
            LabelFooter(Span("Values from"), source), DetailRow("Values from", source),
        ),
        None
        if sure is None
        else _placed(
            prefs, LoggingField.MACROS_CONFIDENCE, confidence or None, extra,
            LabelFooter(Span("How sure"), sure), DetailRow("How sure", sure),
        ),
    )


def _caffeine_alcohol(
    caffeine: str = "", alcohol: str = "", *, new: bool = True, prefs: LoggingPrefs = SHOW_ALL, extra: list | None = None
):
    """Caffeine and alcohol on the label, under the nutrients: at hand, and
    each one a field of its own; alcohol in grams, not ml. A new food, dish or
    quick add starts them at 0, the value they almost always have (measurement
    §6.6, user decision of 2026-11-29); an edit page shows what is saved, where
    empty is still unknown.

    Left out of the user's list and empty (frontend §9.27), they go to `extra`,
    empty and without the 0: hidden is saved as not said."""
    said = bool(str(caffeine or "").strip() or str(alcohol or "").strip())
    if not prefs.shows(LoggingField.CAFFEINE_ALCOHOL, said or None):
        if extra is not None:
            extra.append(
                DetailGroup(
                    "Caffeine and alcohol",
                    DetailRow("Caffeine (mg)", LabelValueInput("caffeine", "", aria_label="Caffeine (mg)")),
                    DetailRow("Alcohol (g)", LabelValueInput("alcohol", "", aria_label="Alcohol (g)")),
                )
            )
        return ()
    if new:
        caffeine = caffeine if str(caffeine or "").strip() else "0"
        alcohol = alcohol if str(alcohol or "").strip() else "0"
    return (("caffeine", "Caffeine", "mg", caffeine), ("alcohol", "Alcohol", "g", alcohol))


def _confidence_options() -> list[tuple[str, str]]:
    """Declared confidence 0-2 (measurement §6.10); empty is "not declared"."""
    return [(str(value), text) for value, text in CONFIDENCE_LABELS.items()]


def _data_quality_group(default_amount_method: str, prefs: LoggingPrefs = SHOW_ALL, extra: list | None = None):
    # U2 (study §6.3): copied to every new portion (measurement §6.11).
    extra = [] if extra is None else extra
    return _group(
        "Data quality",
        _placed(
            prefs,
            LoggingField.AMOUNT_METHOD,
            default_amount_method or None,
            extra,
            DetailRow(
                "Amount usually from",
                InlineSelect(
                    "default_amount_method",
                    [(member.value, text) for member, text in AMOUNT_METHOD_LABELS.items()],
                    default_amount_method,
                    aria_label="Amount usually from",
                ),
            ),
        ),
    )


def _origin_input(origin_options: list[str] | None, value: str | None = None):
    # Free text (decision 2026-10-09): no "Add"; the suggestions only help.
    # The field is not called "origin": FastHTML resolves a route parameter
    # from the request headers before the form body, and every browser POST
    # carries an `Origin` header that would replace the typed value.
    return InlineAutocomplete(
        "source_origin",
        origin_options,
        value=value,
        placeholder="where or who made it",
        allow_add=False,
        maxlength=MANUAL_INTAKE_ORIGIN_MAX_LENGTH,
        aria_label="Origin",
    )


def _origin_line(origin_options: list[str] | None, value: str | None = None, prefs=SHOW_ALL, extra=None):
    """`from` origin under the name; left out of the list, in `More detail`."""
    extra = [] if extra is None else extra
    origin = _origin_input(origin_options, value)
    return _placed(prefs, LoggingField.ORIGIN, value or None, extra, HeadLine("from", origin), DetailRow("Origin", origin))


def _form_back_head(kind: str, title, *lines, back_path: str | None = None, clearable: bool = False):
    return FormHead(kind, title, *lines, back=_form_back_button(back_path), clearable=clearable)


def _form_create_head(kind: str, title, *lines):
    """The head of a create page: it also has `Clear` (frontend §9.1)."""
    return _form_back_head(kind, title, *lines, clearable=True)


def _text(values: dict, key: str) -> str:
    return _value_text(values.get(key))


def _catalog_head_lines(values: dict, brand_options, subtype_options, prefs=SHOW_ALL, extra=None):
    """`by` brand and `a` category · subtype, under the name (frontend §9.1).
    Brand and subtype left out of the user's list go to `extra` (§9.27)."""
    extra = [] if extra is None else extra
    brand = InlineAutocomplete(
        "brand",
        brand_options,
        value=_text(values, "brand"),
        placeholder="brand, optional",
        case_mode="title",
        added=bool(values.get("brand_is_new")),
        aria_label="Brand",
    )
    subtype = InlineAutocomplete(
        "subtype",
        subtype_options,
        value=_text(values, "subtype"),
        placeholder="subtype, e.g. yogurt",
        maxlength=FOOD_SUBTYPE_MAX_LENGTH,
        added=bool(values.get("subtype_is_new")),
        aria_label="Subtype",
    )
    subtype_here = _placed(
        prefs, LoggingField.SUBTYPE, _text(values, "subtype") or None, extra, subtype, DetailRow("Subtype", subtype)
    )
    return (
        _placed(prefs, LoggingField.BRAND, _text(values, "brand") or None, extra, HeadLine("by", brand), DetailRow("Brand", brand)),
        HeadLine(
            "a",
            InlineAutocomplete(
                "category",
                [category.value for category in FoodCategory],
                value=_text(values, "category"),
                placeholder="category",
                allow_add=False,
                aria_label="Category",
            ),
            Span("·", cls="text-muted") if subtype_here else None,
            subtype_here,
        ),
    )


def _serving_method(values: dict, prefs: LoggingPrefs, extra: list):
    """`Serving is` in the label's first line; left out of the list, in `extra`."""
    select = InlineSelect(
        "serving_method",
        _sentence_options(SERVING_METHOD_LABELS),
        _text(values, "serving_method"),
        aria_label="Serving is",
    )
    here = _placed(
        prefs, LoggingField.SERVING_METHOD, _text(values, "serving_method") or None, extra, select,
        DetailRow("Serving is", select),
    )
    return (Span("g ·"), here) if here is not None else (Span("g"),)


def _catalog_label(values: dict, label_mode: LabelMode, *, named: bool = False, prefs=SHOW_ALL, extra=None):
    """The food's label, per 100 g. `named`: the edit page posts each nutrient."""
    extra = [] if extra is None else extra
    return NutritionLabel(
        "catalog",
        title="Nutrition",
        mode=label_mode.value,
        prefill=values,
        named=named,
        per_line=LabelLine(
            Span("per 100 g · serving"),
            LabelValueInput("default_portion", _text(values, "default_portion"), width="w-14", aria_label="Default serving (g)"),
            *_serving_method(values, prefs, extra),
        ),
        footer=_values_from_footer(
            _text(values, "macros_source") or None, _text(values, "macros_confidence"), prefs, extra
        ),
        extras=_caffeine_alcohol(
            _text(values, "caffeine"), _text(values, "alcohol"), new=not named, prefs=prefs, extra=extra
        ),
    )


def _catalog_details(values: dict, barcode: str, open_: bool, prefs=SHOW_ALL, extra=None):
    extra = [] if extra is None else extra

    def row(field, key, element):
        return _placed(prefs, field, (barcode if key == "barcode" else _text(values, key)) or None, extra, element)

    groups = (
        _group(
            "Product",
            row(LoggingField.BARCODE, "barcode", DetailRow(
                "Barcode",
                LabelValueInput(
                    "barcode",
                    barcode,
                    width="w-40",
                    inputmode="numeric",
                    placeholder="optional",
                    pattern="[0-9]*",
                    maxlength=CATALOG_BARCODE_MAX_LENGTH,
                    aria_label="Barcode",
                ),
            )),
            # The food's starting state goes with the preparation (frontend §9.27).
            row(LoggingField.PREPARATION, "initial_state", DetailRow(
                "Initial state",
                InlineSelect(
                    "initial_state",
                    [(state.value, state.value) for state in FoodPhysicalState],
                    _text(values, "initial_state"),
                    aria_label="Initial state",
                ),
            )),
            row(LoggingField.COOKING_FACTOR, "cooking_factor", DetailRow(
                "Cooking factor",
                LabelValueInput("cooking_factor", _text(values, "cooking_factor"), aria_label="Cooking factor"),
            )),
        ),
        _group(
            "Health scores",
            row(LoggingField.NUTRISCORE, "nutriscore", DetailRow(
                "Nutri-Score",
                InlineSelect("nutriscore", [(n.value, n.value) for n in Nutriscore], _text(values, "nutriscore"), aria_label="Nutriscore"),
            )),
            row(LoggingField.NOVA, "nova", DetailRow(
                "NOVA",
                InlineSelect(
                    "nova",
                    [(str(level), str(level)) for level in range(NOVA_MIN, NOVA_MAX + 1)],
                    _text(values, "nova"),
                    aria_label="NOVA (1-4)",
                ),
            )),
            row(LoggingField.YUKA, "yuka", DetailRow(
                "Yuka",
                LabelValueInput(
                    "yuka", _text(values, "yuka"), inputmode="numeric", placeholder=f"{YUKA_MIN}-{YUKA_MAX}", aria_label="Yuka (0-100)"
                ),
            )),
        ),
        _data_quality_group(_text(values, "default_amount_method"), prefs, extra),
    )
    summary = "Barcode, health scores, data quality" if all(groups) else _groups_summary(groups)
    return _optional_section("More details", summary, *groups, open_=open_)


def _groups_summary(groups) -> str:
    """The summary of `More details` when the user's list left out some groups."""
    titles = [group.children[0].children[0] for group in groups if group is not None]
    return _lower_first(", ".join(titles)) if titles else ""


def _manual_head_lines(values: dict, origin_options, subtype_options, prefs=SHOW_ALL, extra=None):
    """`from` origin and `a` subtype, under the name (frontend §9.1). Left out
    of the user's list, they go to `extra` (§9.27)."""
    extra = [] if extra is None else extra
    subtype = InlineAutocomplete(
        "subtype",
        subtype_options,
        value=_text(values, "subtype") or None,
        placeholder="subtype, optional",
        maxlength=FOOD_SUBTYPE_MAX_LENGTH,
        added=bool(values.get("subtype_is_new")),
        aria_label="Subtype",
    )
    return (
        _origin_line(origin_options, _text(values, "origin") or None, prefs, extra),
        _placed(
            prefs, LoggingField.SUBTYPE, _text(values, "subtype") or None, extra,
            HeadLine("a", subtype), DetailRow("Subtype", subtype),
        ),
    )


def _manual_label(
    values: dict, label_mode: LabelMode, *, named: bool = False, mode_id: str | None = None, prefs=SHOW_ALL, extra=None
):
    """The dish's label, per 100 g or per serving. On the edit page (`named`)
    each nutrient is posted and converted on screen when the mode changes
    (static/js/manual_intake_form.js)."""
    extra = [] if extra is None else extra
    return NutritionLabel(
        "manual",
        title="Nutrition",
        mode=label_mode.value,
        prefill=values,
        named=named,
        convert=named,
        per_line=Div(
            LabelLine(
                # Per 100 g (default, measurement §5.4) or the total of one
                # serving. Transport only: the server converts the totals.
                InlineSelect(
                    "nutrient_mode",
                    [
                        (NutrientEntryMode.PER_100G.value, "per 100 g"),
                        (NutrientEntryMode.PORTION_TOTAL.value, "in one serving"),
                    ],
                    NutrientEntryMode.PER_100G.value,
                    empty=None,
                    aria_label="Nutrients entered",
                    data_manual_mode="true",
                    onchange="dbManualModeChange(this)",
                    **({"id": mode_id} if mode_id else {}),
                ),
                Span("· serving"),
                LabelValueInput(
                    "default_portion",
                    _text(values, "default_portion"),
                    width="w-14",
                    aria_label="Serving weight (g)",
                    data_manual_weight="true",
                ),
                *_serving_method(values, prefs, extra),
            ),
            P("", data_manual_mode_hint="true", cls="text-[11px] text-amber-700 min-h-0"),
        ),
        footer=_values_from_footer(
            _text(values, "macros_source") or None, _text(values, "macros_confidence"), prefs, extra
        ),
        extras=_caffeine_alcohol(
            _text(values, "caffeine"), _text(values, "alcohol"), new=not named, prefs=prefs, extra=extra
        ),
    )


def _manual_details(values: dict, open_: bool, description_id: str, prefs=SHOW_ALL, extra=None):
    extra = [] if extra is None else extra
    description = InlineNote(
        "description",
        _text(values, "description"),
        placeholder="Notes about the dish, optional",
        maxlength=MANUAL_INTAKE_DESCRIPTION_MAX_LENGTH,
        textarea_id=description_id,
    )
    glycemic_rows = (
        DetailRow(
            "Absorption",
            InlineSelect(
                "glycemic_index",
                [(member.value, text) for member, text in GLYCEMIC_INDEX_LABELS.items()],
                _text(values, "glycemic_index"),
                aria_label="Glycemic index",
            ),
        ),
        DetailRow(
            "How sure",
            InlineSelect("ig_confidence", _confidence_options(), _text(values, "ig_confidence"), aria_label="IG confidence"),
        ),
    )
    glycemic = _placed(
        prefs,
        LoggingField.GLYCEMIC_INDEX,
        _text(values, "glycemic_index") or _text(values, "ig_confidence") or None,
        extra,
        Div(*glycemic_rows, cls="flex flex-col"),
        DetailGroup("Glycemic response", *glycemic_rows),
    )
    groups = (
        _group(
            "Description",
            _placed(prefs, LoggingField.NOTES, _text(values, "description") or None, extra, description,
                    DetailGroup("Description", description)),
        ),
        _group("Glycemic response", glycemic),
        _data_quality_group(_text(values, "default_amount_method"), prefs, extra),
    )
    summary = "Description, glycemic response, data quality" if all(groups) else _groups_summary(groups)
    return _optional_section("More details", summary, *groups, open_=open_)


def CreateCatalogPage(
    brand_options: list[str] | None = None,
    subtype_options: list[str] | None = None,
    prefill: dict | None = None,
    existing_item_id: int | None = None,
    off_notice: str | None = None,
    barcode_notice: str | None = None,
    alcohol_source_note: str | None = None,
    off_prefill_barcode: str | None = None,
    ciqual_note: str | None = None,
    add_to_recipe: tuple[int, int | None] | None = None,
    return_to_assistant: int | None = None,
    assistant_note: str | None = None,
    draft_key: str | None = None,
    label_mode: LabelMode = LabelMode.FIELDS,
    replace_portion: int | None = None,
    prefs: LoggingPrefs = SHOW_ALL,
):
    """A food written as its package (frontend §9.1): the name, by its brand,
    its category and subtype, then the nutrition label. The rest is folded
    under "More details" and opens by itself when the scanner prefilled it.

    `return_to_assistant` is the conversation that opened the form with a draft
    (frontend §9.11): saving goes back to it, and `draft_key` gives that draft
    its own browser draft (§7.14)."""
    result_id = "create_catalog_result_page"
    data = prefill or {}
    # The fields the user's list leaves out, for `More detail` (frontend §9.27).
    extra: list = []
    def _pv(key: str, fallback: str = ""):
        value = data.get(key)
        if value is None:
            return fallback
        return str(value)

    initial_barcode = _pv("barcode", "").strip()
    draft_suffix = draft_key or (initial_barcode if initial_barcode else "no_barcode")
    details_open = any(
        _pv(k, "").strip()
        for k in (
            "initial_state", "nutriscore", "nova", "yuka", "barcode", "cooking_factor",
            "macros_confidence", "default_amount_method",
        )
    )
    notices = Div(
        *(
            [P(off_notice, cls="text-xs text-amber-700")] if off_notice else []
        ),
        *(
            [P(barcode_notice, cls="text-xs text-amber-700")] if barcode_notice else []
        ),
        *(
            [off_attribution(off_prefill_barcode)] if off_prefill_barcode else []
        ),
        *(
            [P(ciqual_note, cls="text-xs text-gray-700"), ciqual_attribution()] if ciqual_note else []
        ),
        *([P(assistant_note, cls="text-xs text-gray-700")] if assistant_note else []),
        cls="web_container w-full px-4 py-3 flex flex-col gap-1",
    ) if (off_notice or barcode_notice or off_prefill_barcode or ciqual_note or assistant_note) else None
    existing_notice = (
        Div(
            P("A food with this barcode already exists.", cls="text-sm text-gray-700"),
            A(
                "Open it",
                hx_get=f"/food/item/catalog/{int(existing_item_id)}",
                hx_target="#main_content",
                hx_push_url="true",
                **{"hx-on:click": "window.scrollTo({ top: 0, behavior: 'auto' });"},
                cls="web_button web_button_primary px-3 py-1.5 text-xs w-fit shrink-0",
            ),
            cls="web_container w-full px-4 py-3 flex items-center justify-between gap-2",
        )
        if existing_item_id
        else None
    )
    form = Form(
        _form_create_head(
            "New food",
            _name_title_input(_pv("name"), "Name of the food", CATALOG_NAME_MAX_LENGTH),
            *_catalog_head_lines(data, brand_options, subtype_options, prefs, extra),
        ),
        *(
            [
                Input(type="hidden", name="prefill_source", value=_pv("prefill_source")),
                Input(type="hidden", name="prefill_source_id", value=_pv("prefill_source_id")),
            ]
            if _pv("prefill_source")
            else []
        ),
        # The food was chosen from a recipe's ingredient search: it goes in when saved (§9.7).
        *(
            [
                Input(type="hidden", name="add_to_recipe", value=str(add_to_recipe[0])),
                Input(type="hidden", name="add_to_recipe_plate", value=str(add_to_recipe[1] or "")),
            ]
            if add_to_recipe
            else []
        ),
        # A draft of the assistant: saving goes back to its conversation (§9.11).
        *(
            [Input(type="hidden", name="return_to_assistant", value=str(return_to_assistant))]
            if return_to_assistant
            else []
        ),
        # Opened from `Change food` of a meal row: saving replaces its food (§7.1).
        *([Input(type="hidden", name="replace_portion", value=str(replace_portion))] if replace_portion else []),
        notices,
        existing_notice,
        _catalog_label(data, label_mode, prefs=prefs, extra=extra),
        *([P(alcohol_source_note, cls="text-xs text-gray-600 px-1 -mt-2")] if alcohol_source_note else []),
        _catalog_details(data, initial_barcode, details_open, prefs, extra),
        _form_more_detail(extra, prefs),
        _favorite_row(data.get("favorite", True) is not False),
        _form_submit("Create food"),
        hx_post="/food/create/catalog",
        hx_target=f"#{result_id}",
        hx_swap="innerHTML",
        hx_push_url="false",
        data_draft_key=f"food_form_create_catalog_page::{draft_suffix}",
        cls="flex flex-col gap-4 w-full",
    )
    return _form_page_shell(form, result_id, *_label_scripts())


def CreateManualPage(
    subtype_options: list[str] | None = None,
    origin_options: list[str] | None = None,
    prefill: dict | None = None,
    return_to_assistant: int | None = None,
    draft_key: str | None = None,
    label_mode: LabelMode = LabelMode.FIELDS,
    prefs: LoggingPrefs = SHOW_ALL,
):
    """Reusable dish (code_conventions.md §11.2.3): name and carbs required.
    Written as a label (frontend §9.1): the name, where it comes from, its
    subtype, and the nutrition per 100 g or per serving.

    With `prefill`, a dish draft of the assistant (§8.12, frontend §9.11): its
    values are shown for review, `return_to_assistant` sends the save back to the
    conversation and `draft_key` gives it its own browser draft (§7.14)."""
    result_id = "create_manual_result_page"
    data = prefill or {}
    extra: list = []

    def _pv(key: str) -> str:
        value = data.get(key)
        return "" if value is None else str(value)

    details_open = any(
        _pv(key) for key in (
            "description", "glycemic_index", "ig_confidence",
            "macros_confidence", "default_amount_method",
        )
    )
    note = data.get("assistant_note")
    form = Form(
        _form_create_head(
            "New dish",
            _name_title_input(_pv("name"), "Name of the dish", MANUAL_INTAKE_NAME_MAX_LENGTH),
            *_manual_head_lines(data, origin_options, subtype_options, prefs, extra),
        ),
        *(
            [Input(type="hidden", name="return_to_assistant", value=str(return_to_assistant))]
            if return_to_assistant
            else []
        ),
        Div(P(note, cls="text-xs text-gray-700"), cls="web_container w-full px-4 py-3") if note else None,
        _manual_label(data, label_mode, prefs=prefs, extra=extra),
        _manual_details(data, details_open, "manual_description", prefs, extra),
        _form_more_detail(extra, prefs),
        _favorite_row(data.get("favorite", True) is not False),
        _form_submit("Create dish"),
        Script(src=asset_busted("/js/manual_intake_form.js"), defer="defer"),
        hx_post="/food/create/manual_intake",
        hx_target=f"#{result_id}",
        hx_swap="innerHTML",
        hx_push_url="false",
        data_draft_key=f"food_form_create_manual_page::{draft_key}" if draft_key else "food_form_create_manual_page",
        cls="flex flex-col gap-4 w-full",
    )
    return _form_page_shell(form, result_id, *_label_scripts())


def QuickAddPage(
    events: list,
    plate_options: list,
    selected_plate_id: int | None,
    origin_options: list[str] | None = None,
    label_mode: LabelMode = LabelMode.FIELDS,
    prefs: LoggingPrefs = SHOW_ALL,
):
    """Quick add (code_conventions.md §11.2.3): a one-off meal logged into a
    plate and never offered again. Name, estimated weight and carbs are
    required; the label is the total eaten (measurement §5.4).

    The meal and plate selector must stay outside the Form: its "New Meal"
    input has its own hx_post and must not submit the form. Its values travel
    with hx_include, as in AddButton (frontend §7.7). To read in the head
    ("into Lunch ⌄ Plate 1 ⌄") under the name, the form is `display: contents`
    and its pieces are placed with `order`."""
    result_id = "quick_add_result"
    extra: list = []
    amount_method = InlineSelect(
        "amount_method",
        _sentence_options(AMOUNT_METHOD_LABELS),
        "",
        empty="how measured?",
        aria_label="Weight from",
    )
    amount_method_here = _placed(
        prefs, LoggingField.AMOUNT_METHOD, None, extra, amount_method, DetailRow("Weight from", amount_method)
    )
    notes = InlineNote(
        "description",
        placeholder="e.g. shared the dessert",
        maxlength=MANUAL_INTAKE_DESCRIPTION_MAX_LENGTH,
        textarea_id="quick_add_notes",
    )
    notes_here = _placed(prefs, LoggingField.NOTES, None, extra, notes, DetailGroup("Notes", notes))
    form = Form(
        Div(
            _name_title_input("", "What did you eat?", MANUAL_INTAKE_NAME_MAX_LENGTH),
            # Optional (§11.2.3, decision 2026-11-21): it finds repetitions (§8.12).
            _origin_line(origin_options, None, prefs, extra),
            cls="order-1 w-full px-1 flex flex-col gap-1.5 -mt-2.5",
        ),
        Div(
            NutritionLabel(
                "quick",
                title="Nutrition",
                mode=label_mode.value,
                per_line=LabelLine(
                    Span("in all"),
                    LabelValueInput("default_portion", "", width="w-14", aria_label="Estimated weight (g)"),
                    Span("g ·" if amount_method_here is not None else "g"),
                    # U2 (study §6.3): optional, empty by default; nothing is guessed.
                    amount_method_here,
                ),
                footer=_values_from_footer(None, prefs=prefs, extra=extra),
                # Totals of what was eaten, like the macros (§11.2.3, measurement §5.4).
                extras=_caffeine_alcohol(prefs=prefs, extra=extra),
            ),
            _optional_section("Notes", "Anything worth remembering, optional", notes_here),
            _form_more_detail(extra, prefs),
            _form_submit("Add to meal", **{"hx-disabled-elt": "this"}),
            cls="order-3 w-full flex flex-col gap-4",
        ),
        hx_post="/food/quick_add",
        hx_target=f"#{result_id}",
        hx_swap="innerHTML",
        hx_push_url="false",
        hx_include="#meal_selector, #plate_selector",
        data_draft_key="food_form_quick_add",
        cls="contents",
    )
    content = Div(
        FormHead("Quick add", None, back=_form_back_button(), clearable=True),
        form,
        Div(
            HeadLine(
                "into",
                Div(
                    MealSelector(
                        events or [],
                        selected_id=(events[0].id if events else None),
                        plate_options=plate_options,
                        selected_plate_id=selected_plate_id,
                    ),
                    cls="form_into",
                ),
            ),
            cls="order-2 w-full px-1 -mt-2.5",
        ),
        cls="flex flex-col gap-4 w-full",
    )
    return _form_page_shell(content, result_id, *_label_scripts())


def _recipe_also_for_line(selected):
    """The other meal types it is eaten as, written as words that are on (ink)
    or off (muted): the search also finds it under them. Adding it to a new
    meal uses the main one."""
    return HeadLine(
        "also",
        *[
            Label(
                Input(type="checkbox", name="extra_meal_types", value=meal.value, checked=meal.value in selected, cls="sr-only"),
                Span(_lower_first(MEAL_TYPE_LABELS.get(meal.value, meal.value))),
                cls="inline_toggle",
            )
            for meal in RECIPE_MEAL_TYPES
        ],
    )


@dataclass(frozen=True)
class RecipeDraftLine:
    """One ingredient of a recipe draft of the assistant, as the form shows it."""

    name: str
    grams: float
    preparation: str  # "griddle · solid · weighed cooked", or ""
    new_dish_carbs_g: float | None  # a new dish: its estimated carbs; None for a food


@dataclass(frozen=True)
class RecipeDraftForm:
    """A recipe draft of the assistant for the create form (frontend §9.11)."""

    message_id: int
    tool_use_id: str
    name: str
    meal_type: str
    extra_meal_types: tuple
    servings: str
    notes: str
    plates: tuple  # (plate name or None, tuple[RecipeDraftLine, ...])
    favorite: bool = True


def _recipe_draft_line(line: RecipeDraftLine):
    meta = [f"{line.grams:g} g"]
    if line.preparation:
        meta.append(line.preparation)
    if line.new_dish_carbs_g is not None:
        meta.append(f"{line.new_dish_carbs_g:g} g carbs")
    return Li(
        Div(
            Span(line.name, cls="text-sm text-gray-900 break-words"),
            Span("New dish", cls="text-[10px] font-semibold uppercase text-amber-800")
            if line.new_dish_carbs_g is not None
            else None,
            cls="flex items-center gap-2 min-w-0",
        ),
        P(" · ".join(meta), cls="text-xs text-gray-500"),
        cls="flex flex-col",
    )


def _recipe_draft_section(draft: RecipeDraftForm):
    """The ingredients the assistant proposes: read only, saved with the recipe."""
    several = len(draft.plates) > 1
    blocks = []
    for index, (plate_name, lines) in enumerate(draft.plates, start=1):
        blocks.append(
            Div(
                P(plate_name or f"Plate {index}", cls="text-xs font-semibold text-muted") if several else None,
                Ul(*(_recipe_draft_line(line) for line in lines), cls="flex flex-col gap-1.5"),
                cls="flex flex-col gap-1.5",
            )
        )
    return Div(
        P("Ingredients", cls="text-lg font-bold"),
        P(
            "Proposed by the assistant. They are added when you save; edit them afterwards in the recipe.",
            cls="text-xs text-muted",
        ),
        Div(*blocks, cls="flex flex-col gap-3 mt-1"),
        cls="web_container relative w-full p-4 flex flex-col gap-1",
    )


def _recipe_base_line(checked: bool):
    """`One item` with its box: a sauce or dough inside a dish, or a drink taken on
    its own; one row in the cart, and it can be a food of the quick log lists
    (frontend §9.7, measurement §4.7). Unchecked sends nothing: not a base."""
    return Label(
        Span(
            Input(type="checkbox", name="is_base", value="true", checked=checked, cls=CHECKBOX_CLS),
            check_icon(),
            cls="relative inline-flex h-5 w-5 shrink-0",
        ),
        Span("One item", cls="text-ink font-semibold"),
        Span("a sauce, a drink…", cls="text-muted"),
        cls="flex items-center gap-2 text-base cursor-pointer w-fit",
    )


def _recipe_head_lines(meal_type: str, extra_meal_types, servings: str, is_base: bool = False):
    """`for` its main meal type, `also` the others, `makes` its servings, and
    whether it is a base recipe (frontend §9.1, §9.7)."""
    return (
        HeadLine(
            "for",
            InlineSelect(
                "meal_type",
                [(meal.value, _lower_first(MEAL_TYPE_LABELS.get(meal.value, meal.value))) for meal in RECIPE_MEAL_TYPES],
                meal_type,
                empty="which meal?",
                aria_label="Meal type",
            ),
        ),
        _recipe_also_for_line(extra_meal_types),
        # Optional. Adding a recipe to a meal then asks how many servings (measurement §4.7).
        HeadLine(
            "makes",
            LabelValueInput("servings", servings, width="w-10", inputmode="numeric", aria_label="Servings"),
            Span("servings", cls="text-muted"),
        ),
        _recipe_base_line(is_base),
    )


def _recipe_notes_card(notes: str, textarea_id: str):
    return Div(
        P("Notes", cls="text-lg font-bold"),
        InlineNote(
            "notes",
            notes,
            placeholder="Steps, tips, where it comes from… optional",
            maxlength=RECIPE_NOTES_MAX_LENGTH,
            textarea_id=textarea_id,
        ),
        cls="web_container relative w-full px-4 pt-4 pb-3 flex flex-col gap-1",
    )


def CreateRecipePage(draft: RecipeDraftForm | None = None, return_to_assistant: int | None = None):
    """A recipe in the language of the other create pages (frontend §9.1): the
    name, and under it what it is eaten as and how many servings it makes;
    then its notes. Its nutrition comes from the ingredients, added next.

    With `draft`, the form of a recipe draft of the assistant (frontend §9.11):
    the fields prefilled and its ingredients below, all saved together."""
    result_id = "create_recipe_result_page"
    form = Form(
        _form_create_head(
            "New recipe",
            _name_title_input(draft.name if draft else "", "Name of the recipe", RECIPE_NAME_MAX_LENGTH),
            *_recipe_head_lines(
                draft.meal_type if draft else "", draft.extra_meal_types if draft else (), draft.servings if draft else ""
            ),
        ),
        *(
            [
                Input(type="hidden", name="assistant_message", value=str(draft.message_id)),
                Input(type="hidden", name="assistant_tool", value=draft.tool_use_id),
                Input(type="hidden", name="return_to_assistant", value=str(return_to_assistant or "")),
            ]
            if draft
            else []
        ),
        _recipe_notes_card(draft.notes if draft else "", "create_recipe_notes"),
        _recipe_draft_section(draft) if draft else P(
            "You add the ingredients on the next screen.", cls="text-xs text-muted px-1 -mt-2"
        ),
        _favorite_row(draft.favorite if draft else True),
        _form_submit("Create recipe"),
        hx_post="/food/create/recipe",
        hx_target=f"#{result_id}",
        hx_swap="innerHTML",
        hx_push_url="false",
        # A draft of the assistant has its own browser draft (frontend §9.11).
        data_draft_key=(
            f"food_form_create_recipe_page::assistant_{draft.message_id}_{draft.tool_use_id}"
            if draft
            else "food_form_create_recipe_page"
        ),
        cls="flex flex-col gap-4 w-full",
    )
    return _form_page_shell(form, result_id, Script(src=asset_busted("/js/inline_fields.js"), defer="defer"))


def _review_notice(entry: dict, return_to: str | None = None):
    """The note of a provisional food or dish (code_conventions.md §8.12), with the
    switch to the other kind in case DiaBot picked the wrong one (frontend §9.3)."""
    if not entry.get("needs_review"):
        return None
    source = MACROS_SOURCE_LABELS.get(_enum_or_none(MacrosSource, entry.get("macros_source")))
    parts = ["To review: DiaBot added it while you ate."]
    if source:
        parts.append(f"Macros from: {source}.")
    parts.append("Check every value and save it.")
    return Div(
        P(" ".join(parts), cls="text-xs text-amber-800"),
        _convert_control(entry, return_to),
        _quick_add_control(entry, return_to),
        cls="web_container rounded-2xl px-4 py-3 flex flex-col gap-2",
    )


def _quick_add_control(entry: dict, return_to: str | None):
    """Not worth keeping: it becomes a quick add in each meal that has it and is
    deleted (services/provisional.py). Asks first in a pop-up: it cannot be undone."""
    result_id = f"quick_add_result_{entry['id']}"
    modal_id = f"quick_add_confirm_{entry['id']}"
    kind = "food" if entry["entry_type"] == "catalog" else "dish"
    return Div(
        Span("Only for this meal, not worth keeping?", cls="text-xs text-gray-600"),
        Button(
            "Make it a quick add",
            type="button",
            cls="web_button rounded-xl px-3 py-1.5 text-xs self-start",
            onclick=open_modal_js(modal_id),
        ),
        Div(id=result_id),
        ConfirmActionModal(
            modal_id=modal_id,
            title="Make it a quick add",
            question=(
                f"It stays in your meals as a quick add, with the same grams and macros, and this {kind} "
                "leaves your foods, with its favorites and tags. This cannot be undone. Continue?"
            ),
            yes_button=modal_confirm_button(
                "Yes",
                danger=True,
                hx_post=f"/food/quick_add_from/{entry['entry_type']}/{entry['id']}",
                hx_vals=json.dumps({"return_to": return_to or ""}),
                hx_params="return_to",
                hx_target=f"#{result_id}",
                hx_swap="innerHTML",
                hx_on__after_request=(
                    close_modal_js(modal_id)
                    + ";if(event.detail.successful&&window.dbShowAppNotice)"
                    + "window.dbShowAppNotice('Now a quick add in your meals');"
                ),
                data_skip_page_loading="true",
            ),
        ),
        cls="flex flex-col gap-2",
    )


def _convert_control(entry: dict, return_to: str | None):
    """Turn it into the other kind: a new entry, still to review, takes its place
    in every meal (services/provisional.py). A food needs a category, so a dish
    asks for it under the button, with the same field as the food forms. Its
    own fields only, and its own message box: it sits inside the edit form."""
    is_food = entry["entry_type"] == "catalog"
    block_id = f"convert_block_{entry['id']}"
    result_id = f"convert_result_{entry['id']}"
    button = Button(
        "Make it a dish" if is_food else "Make it a food",
        type="button",
        cls="web_button rounded-xl px-3 py-1.5 text-xs self-start",
        hx_post=f"/food/convert/{entry['entry_type']}/{entry['id']}",
        hx_vals=json.dumps({"return_to": return_to or ""}),
        hx_params="category,return_to",
        hx_include=f"#{block_id}",
        hx_target=f"#{result_id}",
        hx_swap="innerHTML",
        data_skip_page_loading="true",
    )
    hint = "Made by someone else, not a packaged food?" if is_food else "A packaged or basic food, not a dish?"
    category = (
        _searchable_autocomplete_input(
            "Category*",
            "category",
            [category.value for category in FoodCategory],
            help_text="Main category of the food. Required to make it a food.",
            allow_add=False,
        )
        if not is_food
        else None
    )
    return Div(
        Span(hint, cls="text-xs text-gray-600"),
        button,
        category,
        Div(id=result_id),
        id=block_id,
        cls="flex flex-col gap-2",
    )


def _edit_return_input(return_to: str | None):
    return Input(type="hidden", name="return_to", value=return_to) if return_to else None


def _enum_or_none(enum_cls, value):
    if value is None or isinstance(value, enum_cls):
        return value
    try:
        return enum_cls(value)
    except ValueError:
        return None


def _edit_actions(back_path: str):
    return Div(
        Button(
            "Cancel",
            type="button",
            cls="web_button w-full px-4 py-3 text-sm md:text-base rounded-2xl",
            hx_get=back_path,
            hx_target="#main_content",
            hx_swap="innerHTML",
            hx_push_url="true",
            **{"hx-on:click": "window.scrollTo({ top: 0, behavior: 'auto' });"},
        ),
        Button(
            "Save changes",
            type="submit",
            cls="web_button web_button_primary w-full px-4 py-3 text-sm md:text-base rounded-2xl",
        ),
        cls="grid grid-cols-2 gap-3 w-full",
    )


def _edit_head(kind: str, name: str, back_path: str, maxlength: int, *lines):
    return _form_back_head(f"Edit {kind}", _name_title_input(name, "Name", maxlength), *lines, back_path=back_path)


def EditCatalogPage(
    entry: dict,
    brand_options: list[str] | None = None,
    subtype_options: list[str] | None = None,
    return_to: str | None = None,
    label_mode: LabelMode = LabelMode.FIELDS,
    prefs: LoggingPrefs = SHOW_ALL,
):
    """The food's create page with its values (frontend §9.1). The label posts
    every nutrient by its name, as the edit route reads them."""
    result_id = f"edit_catalog_result_{entry['id']}"
    # Opened from To review or the chat, Back goes there, as Save does (§9.3).
    back_path = edit_return_path(return_to) or f"/food/item/catalog/{entry['id']}"
    extra: list = []
    details_open = any(
        _text(entry, key)
        for key in ("barcode", "initial_state", "cooking_factor", "nutriscore", "nova", "yuka", "default_amount_method")
    )
    form = Form(
        _edit_head(
            "food",
            _text(entry, "name"),
            back_path,
            CATALOG_NAME_MAX_LENGTH,
            *_catalog_head_lines(entry, brand_options, subtype_options, prefs, extra),
        ),
        _review_notice(entry, return_to),
        _edit_return_input(return_to),
        _catalog_label(entry, label_mode, named=True, prefs=prefs, extra=extra),
        _catalog_details(entry, _text(entry, "barcode"), details_open, prefs, extra),
        _form_more_detail(extra, prefs),
        _edit_actions(back_path),
        hx_post=f"/food/edit/catalog/{entry['id']}",
        hx_target=f"#{result_id}",
        hx_swap="innerHTML",
        hx_push_url="false",
        data_draft_key=f"food_form_edit_catalog_{entry['id']}",
        cls="flex flex-col gap-4 w-full",
    )
    return _form_page_shell(form, result_id, *_label_scripts())


def EditManualPage(
    entry: dict,
    subtype_options: list[str] | None = None,
    origin_options: list[str] | None = None,
    return_to: str | None = None,
    label_mode: LabelMode = LabelMode.FIELDS,
    prefs: LoggingPrefs = SHOW_ALL,
):
    """Full replacement of a reusable dish (H1), on its create page with its
    values (frontend §9.1). It opens in "per 100 g" mode with the stored
    values, converted on screen if the mode changes (measurement §5.4).
    Publishing is the detail page's action (decision 2026-10-09), and favorite
    is not part of the edit, as in catalog."""
    result_id = f"edit_manual_result_{entry['id']}"
    back_path = edit_return_path(return_to) or f"/food/item/manual_intake/{entry['id']}"
    extra: list = []
    details_open = any(
        _text(entry, key) for key in ("description", "glycemic_index", "ig_confidence", "default_amount_method")
    )
    form = Form(
        _edit_head(
            "dish",
            _text(entry, "name"),
            back_path,
            MANUAL_INTAKE_NAME_MAX_LENGTH,
            *_manual_head_lines(entry, origin_options, subtype_options, prefs, extra),
        ),
        _review_notice(entry, return_to),
        _edit_return_input(return_to),
        _manual_label(
            entry, label_mode, named=True, mode_id=f"edit_manual_{entry['id']}_nutrient_mode", prefs=prefs, extra=extra
        ),
        _manual_details(entry, details_open, "edit_manual_description", prefs, extra),
        _form_more_detail(extra, prefs),
        _edit_actions(back_path),
        Script(src=asset_busted("/js/manual_intake_form.js"), defer="defer"),
        hx_post=f"/food/edit/manual_intake/{entry['id']}",
        hx_target=f"#{result_id}",
        hx_swap="innerHTML",
        hx_push_url="false",
        data_draft_key=f"food_form_edit_manual_{entry['id']}",
        data_manual_convert="true",
        cls="flex flex-col gap-4 w-full",
    )
    return _form_page_shell(form, result_id, *_label_scripts())


def EditRecipePage(
    entry: dict,
):
    """The recipe's create page with its values (frontend §9.1)."""
    result_id = f"edit_recipe_result_{entry['id']}"
    back_path = f"/food/item/recipe/{entry['id']}"
    form = Form(
        _edit_head(
            "recipe",
            _text(entry, "name"),
            back_path,
            RECIPE_NAME_MAX_LENGTH,
            *_recipe_head_lines(
                _text(entry, "meal_type"),
                entry.get("extra_meal_types") or (),
                _text(entry, "servings"),
                bool(entry.get("is_base")),
            ),
        ),
        _recipe_notes_card(_text(entry, "notes"), "edit_recipe_notes"),
        _edit_actions(back_path),
        hx_post=f"/food/edit/recipe/{entry['id']}",
        hx_target=f"#{result_id}",
        hx_swap="innerHTML",
        hx_push_url="false",
        data_draft_key=f"food_form_edit_recipe_{entry['id']}",
        cls="flex flex-col gap-4 w-full",
    )
    return _form_page_shell(form, result_id, Script(src=asset_busted("/js/inline_fields.js"), defer="defer"))
