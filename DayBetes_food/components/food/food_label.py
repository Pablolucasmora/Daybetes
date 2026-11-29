"""Pieces of the create pages built as a nutrition label (frontend_conventions.md
§9.1): the head with the name and who made it, inline fields without a box,
and the label itself, filled field by field or typed at once.

The label posts one field only, the smart-macros text (`<prefix>_smart_macros_raw`),
which the server parses as before (measurement §5.4). Its value fields have no
name: static/js/nutrition_label.js writes them into that text, and reads the
text back into them when it is typed at once."""

import json

from fasthtml.common import Button, Div, Input, Label, Option, P, Select, Span, Textarea

from DayBetes_food.components.modal import ConfirmActionModal, close_modal_js, modal_confirm_button, open_modal_js

from DayBetes_food.domain.nutrition import SMART_MACROS_MAX_LENGTH

# The rows of the label, in the order of a package: (field of the smart-macros
# grammar, shown name, unit, kind). `lead` is the carbs, bigger; `sub` hangs
# from the row above it ("of which").
LABEL_ROWS = (
    ("calories_100g", "Energy", "kcal", "plain"),
    ("carbs_100g", "Carbohydrate", "g", "lead"),
    ("sugars_100g", "of which sugars", "g", "sub"),
    ("fiber_100g", "Fibre", "g", "main"),
    ("proteins_100g", "Protein", "g", "main"),
    ("fats_100g", "Fat", "g", "main"),
    ("saturated_100g", "of which saturates", "g", "sub"),
)

# A value written on the label: no box, a dashed line under it; the box shows
# only while it is being edited (static/css/input.css).
_VALUE_CLS = "label_value text-right font-bold tabular-nums"
# A text field written inline in a sentence of the head or the label.
INLINE_FIELD_CLS = "inline_field font-semibold text-ink"


def LabelValueInput(
    name: str | None,
    value: str = "",
    *,
    macro: str | None = None,
    width: str = "w-16",
    inputmode: str = "decimal",
    placeholder: str = "–",
    **attrs,
):
    """A number written on the label, selected whole when tapped. `macro` marks a
    nutrient of the label; on the create pages it has no name (the text of
    smart macros is posted), on the edit pages it is posted by its own name.
    `width` is narrower inside a sentence."""
    extra = {"name": name or ""}
    if macro:
        extra["data_label_macro"] = macro
    return Input(
        type="text",
        inputmode=inputmode,
        autocomplete="off",
        value=value,
        placeholder=placeholder,
        onfocus="this.select();",
        cls=f"{_VALUE_CLS} {width}",
        **extra,
        **attrs,
    )


def InlineSelect(
    name: str, options: list[tuple[str, str]], selected: str = "", *, empty: str | None = "not said", **attrs
):
    """A choice written as text with a ⌄, over an invisible native select: the
    phone's own picker opens, and the text is as wide as what it says.
    static/js/nutrition_label.js keeps the text in step with the select.
    `empty` is the "not said" option (§6: a state of its own); None for a
    choice that always has a value."""
    chosen = next((text for value, text in options if value == selected), None)
    if chosen is None and empty is None and options:
        selected, chosen = options[0]
    return Span(
        Span(
            chosen or empty or "",
            data_inline_select_text="true",
            data_empty_text=empty or "",
            cls="text-ink font-semibold" if chosen else "text-muted font-medium",
        ),
        Span("⌄", cls="text-muted text-xs -mt-1", aria_hidden="true"),
        Select(
            *([Option(empty, value="", selected=not chosen)] if empty is not None else []),
            *[Option(text, value=value, selected=(value == selected)) for value, text in options],
            name=name,
            data_inline_select="true",
            cls="absolute inset-0 h-full w-full cursor-pointer appearance-none opacity-0",
            **attrs,
        ),
        cls="inline_pick relative inline-flex items-center gap-1",
    )


def InlineAutocomplete(
    name: str,
    options: list[str] | None,
    *,
    value: str | None = None,
    placeholder: str = "",
    allow_add: bool = True,
    added: bool = False,
    maxlength: int | None = None,
    case_mode: str = "lower",
    aria_label: str = "",
):
    """The searchable list of the forms (static/js/searchable_autocomplete.js,
    frontend §9.1) written inline: same behaviour, the text without a box."""
    normalized = sorted({(opt or "").strip() for opt in (options or []) if (opt or "").strip()})
    return Span(
        (Input(type="hidden", name=f"{name}__added", value="1" if added else "0", data_searchable_added_flag="true") if allow_add else None),
        Input(
            type="text",
            id=f"field_{name}",
            name=name,
            data_searchable_input="true",
            placeholder=placeholder,
            autocomplete="off",
            aria_label=aria_label or name,
            onclick="this.select()",
            cls=INLINE_FIELD_CLS,
            **({"value": value} if value is not None else {}),
            **({"maxlength": str(maxlength)} if maxlength is not None else {}),
        ),
        Div(
            data_searchable_suggestions="true",
            cls="searchable_suggestions absolute left-0 top-full mt-1.5 z-[70] w-56",
            style="display:none;",
        ),
        data_searchable_autocomplete="true",
        data_searchable_options=json.dumps(normalized),
        data_searchable_allow_add="1" if allow_add else "0",
        data_searchable_case_mode=case_mode,
        cls="relative inline-block min-w-0",
    )


def _clear_form_control(kind: str):
    """`Clear` of a create page (frontend §9.1): after a confirmation it empties
    every field of its form and its draft (static/js/form_drafts.js)."""
    modal_id = "clear_form_" + "".join(ch if ch.isalnum() else "_" for ch in kind.lower())
    return (
        Button(
            "Clear",
            type="button",
            aria_label="Clear every field",
            cls="text-[13px] font-semibold text-muted underline decoration-line underline-offset-4 bg-transparent border-0 py-1 px-1 cursor-pointer",
            onclick=open_modal_js(modal_id),
        ),
        ConfirmActionModal(
            modal_id=modal_id,
            title="Clear the form",
            question="Every field goes back to empty. This cannot be undone.",
            yes_button=modal_confirm_button(
                "Yes",
                danger=True,
                onclick=f"dbClearForm(this.closest('form'));{close_modal_js(modal_id)}",
            ),
        ),
    )


def FormHead(kind: str, title, *lines, back=None, clearable: bool = False):
    """Back and what is made, then the name as title and, under it, sentences
    that say who made it and where it goes (`from Casa Pepe`, `into Lunch`).
    `clearable`: a create page, with `Clear` beside what is made."""
    return Div(
        Div(
            back,
            Div(*(_clear_form_control(kind) if clearable else ()), Span(kind, cls="web_section_label"), cls="flex items-center gap-2"),
            cls="flex items-center justify-between",
        ),
        title,
        *[line for line in lines if line],
        cls="w-full px-1 flex flex-col gap-1.5",
    )


def HeadLine(word: str, *parts):
    """One sentence of the head: a muted word and what follows it."""
    return Div(
        Span(word, cls="text-muted"),
        *parts,
        cls="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-base",
    )


def _label_row(
    field: str, name: str, unit: str, kind: str, value: str, *, posted: bool = False, named: bool = False, convert: bool = False
):
    """A line of the label. A nutrient of the smart-macros text (`macro`) has
    no name unless `named` (edit pages); a `posted` one (caffeine, alcohol) is
    a field of its own, also editable while the label is typed at once.
    `convert`: the dish edit form converts it with the nutrient mode
    (static/js/manual_intake_form.js)."""
    convert_attrs = {"data_nutrient_field": "true"} if convert else {}
    name_cls = {
        "lead": "text-lg font-bold",
        "main": "font-bold",
        "plain": "",
        "sub": "pl-4 text-sm text-gray-700",
    }[kind]
    return Div(
        Label(name, cls=name_cls),
        Span(
            (
                # Clear puts caffeine and alcohol back to 0, as a new form starts (§9.1).
                LabelValueInput(field, value, aria_label=name, data_reset_value="0", **convert_attrs)
                if posted
                else LabelValueInput(
                    field if named else None,
                    value,
                    macro=field,
                    aria_label=name,
                    **convert_attrs,
                    **({"data_lead": "true"} if kind == "lead" else {}),
                )
            ),
            Span(unit, cls="w-8 text-sm text-muted"),
            cls="flex items-center gap-1.5",
        ),
        cls=f"label_row flex items-center justify-between gap-3 {'min-h-10' if kind == 'sub' else 'min-h-12'}",
    )


def _value_text(value) -> str:
    """A stored number as it is written: 125.0 reads 125."""
    if value in (None, ""):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# One word per field that parse_smart_macros understands, as in
# static/js/nutrition_label.js.
_SMART_WORDS = {
    "calories_100g": "kcal",
    "carbs_100g": "hc",
    "sugars_100g": "az",
    "fiber_100g": "fibra",
    "proteins_100g": "prot",
    "fats_100g": "grasas",
    "saturated_100g": "sat",
}


def smart_text(prefill: dict) -> str:
    """The smart-macros text of prefilled values (scanner, Ciqual, DiaBot)."""
    return " ".join(
        f"{_value_text(prefill[field])} {word}" for field, word in _SMART_WORDS.items() if _value_text(prefill.get(field))
    )


def NutritionLabel(
    prefix: str,
    *,
    title: str,
    per_line,
    footer,
    prefill: dict | None = None,
    hint: str = "",
    extras: tuple[tuple[str, str, str, str], ...] = (),
    named: bool = False,
    convert: bool = False,
    mode: str = "fields",
):
    """The label of a create page. `per_line` says what the values refer to
    ("per 100 g", "in all 350 g"); `footer` holds where they come from.

    Two ways to fill it (`Fields` / `Type it`), chosen in its head; each device
    remembers the last one (static/js/nutrition_label.js). Both write the same
    smart-macros text, the only field posted for the nutrients. `extras` are
    other lines posted on their own (name, shown name, unit, value): caffeine
    and alcohol, at hand under the nutrients.

    `named`: the edit pages post every nutrient by its own name, and the text
    is only a way to fill them. `mode` is the way the user fills it by default
    (`users.label_mode`); changing it in the label keeps it as the new default.
    """
    prefill = prefill or {}
    raw_name = f"{prefix}_smart_macros_raw"
    tab_cls = "whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-semibold cursor-pointer text-gray-600 transition-colors"
    return Div(
        Div(
            P(title, cls="text-lg font-bold"),
            Div(
                *[
                    Span(text, role="radio", tabindex="0", data_label_mode=mode, cls=tab_cls)
                    for mode, text in (("fields", "Fields"), ("type", "Type it"))
                ],
                role="radiogroup",
                aria_label="How to fill the label",
                cls="inline-flex shrink-0 rounded-xl border border-line bg-surface p-0.5 gap-0.5",
            ),
            cls="flex items-center justify-between gap-3",
        ),
        per_line,
        Div(
            Input(
                type="text",
                id=f"{prefix}_smart_macros_text",
                name="" if named else raw_name,
                value=smart_text(prefill),
                placeholder="e.g. 120kcal 30hc 12az 20prot 10 grasas",
                maxlength=SMART_MACROS_MAX_LENGTH,
                autocomplete="off",
                data_label_raw="true",
                cls="web_input w-full rounded-xl border border-line px-3 py-2.5 text-sm font-semibold",
            ),
            P(hint or "Write it as it comes: the label fills itself.", cls="text-xs text-muted mt-1"),
            data_label_type_box="true",
            cls="hidden mt-2",
        ),
        P("", data_label_error="true", role="status", cls="hidden text-xs text-danger mt-1"),
        Div(cls="h-[5px] rounded-full bg-ink mt-2.5"),
        *[
            item
            for index, (field, name, unit, kind) in enumerate(LABEL_ROWS)
            for item in (
                ([Div(cls="h-0.5 rounded-full bg-ink")] if index == 1 else [])
                + [_label_row(field, name, unit, kind, _value_text(prefill.get(field)), named=named, convert=convert)]
            )
        ],
        Div(cls="h-0.5 rounded-full bg-ink"),
        *[_label_row(name, text, unit, "plain", value, posted=True, convert=convert) for name, text, unit, value in extras],
        Div(cls="h-0.5 rounded-full bg-ink") if extras else None,
        footer,
        data_nutrition_label=prefix,
        data_mode_default=mode,
        data_skip_page_loading="true",
        cls="nutrition_label web_container relative w-full px-6 pt-5 pb-4 flex flex-col",
    )


def LabelLine(*parts):
    """A sentence under the label's title or at its foot, with inline fields."""
    return Div(*parts, cls="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-sm text-gray-700 mt-1.5")


def LabelFooter(*parts):
    return Div(*parts, cls="flex items-center justify-between gap-3 pt-2.5 text-sm text-muted")



def DetailRow(label: str, control, *, for_id: str | None = None):
    """A line of "More details": its name on the left, its value written on
    the right, without a box, as on the label."""
    return Div(
        Label(label, cls="text-sm text-gray-800", **({"for": for_id} if for_id else {})),
        control,
        cls="flex items-center justify-between gap-3 min-h-11 border-b border-line-soft last:border-b-0",
    )


def DetailGroup(title: str, *rows):
    """A small group of lines inside "More details"."""
    return Div(
        P(title, cls="text-xs font-semibold text-muted"),
        Div(*[row for row in rows if row], cls="flex flex-col"),
        cls="flex flex-col gap-0.5",
    )


def InlineNote(name: str, value: str = "", *, placeholder: str = "", maxlength: int | None = None, textarea_id: str | None = None):
    """A longer text (notes, a description) written on a line that grows."""
    return Textarea(
        value,
        name=name,
        id=textarea_id or f"field_{name}",
        rows="1",
        placeholder=placeholder,
        cls="inline_note text-sm",
        **({"maxlength": str(maxlength)} if maxlength is not None else {}),
    )
