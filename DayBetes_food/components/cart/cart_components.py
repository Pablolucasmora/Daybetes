import json

from fasthtml.common import *
from fasthtml.svg import Path as SvgPath, Svg

from DayBetes_food.components.meal_types import MEAL_TYPE_LABELS
from DayBetes_food.components.cart.cart_shared import (
    check_icon as _check_icon,
    CHECKBOX_CLS,
    MACRO_KEYS,
    MOVE_PLATE_SELECT_CLS,
    MovePlateIcon,
    calculate_macro_summary_metrics,
    display_unit,
    group_portions,
    macro_color,
    macro_text_color,
    parse_source_macro,
    portion_intake_amount,
    portion_macro_amount,
    portion_name,
    unit_amount,
)
from DayBetes_food.components.food.food_shared import (
    AMOUNT_METHOD_LABELS,
    MACROS_SOURCE_LABELS,
    NOT_GIVEN_LABEL,
    STORAGE_LABELS,
)
from DayBetes_food.components.glucose_chart import DoseLine
from DayBetes_food.components.record_edit import injection_edit_url, record_open_attrs
from DayBetes_food.components.guide import GuideHelpButton
from DayBetes_food.components.logging_fields import MoreDetail
from DayBetes_food.components.preparation import PreparationToConfirm
from DayBetes_food.components.insulin_pen import PenSelect, pen_label, units_text
from DayBetes_food.components.injection_zone import (
    InjectionZonePicker,
    injection_zone_label,
)
from DayBetes_food.domain.constants import (
    AmountInputUnit,
    ConservationMethod,
    FractionMethod,
    CookingMethod,
    FoodPhysicalState,
    InsulinType,
    IntakeEventState,
    KeepPartMode,
    LoggingField,
    MealType,
    PortionOrigin,
    Ripeness,
    StorageLocation,
)
from DayBetes_food.domain.portion_detail import (
    carbs_range,
    portion_carbs_margin,
    conservation_applies,
    cooking_applies,
    ripeness_applies,
    group_serving_g,
    source_has_no_macros,
)
from DayBetes_food.domain.recipe import RECIPE_NAME_MAX_LENGTH
from DayBetes_food.domain.splash_button import splash_label
from DayBetes_food.domain.intake_event import (
    carries_injection,
    INTAKE_EVENT_NAME_MAX_LENGTH,
    INTAKE_EVENT_NOTES_MAX_LENGTH,
)
from DayBetes_food.domain.intake_plate import (
    INTAKE_PLATE_NAME_MAX_LENGTH,
    plate_label,
    eaten_time_text,
    ended_time_text,
)
from DayBetes_food.components.data_sources import ciqual_attribution, off_attribution
from DayBetes_food.components.modal import (
    close_modal_js,
    ConfirmActionModal,
    modal_confirm_button,
    modal_icon_button,
    modal_secondary_button,
    ModalLayer,
    open_modal_js,
)
from DayBetes_food.domain.history import event_day as event_local_day
from DayBetes_food.domain.logging_fields import SHOW_ALL
from DayBetes_food.time_utils import local_now, to_local


def _checkbox(
    name: str,
    checked: bool,
    hx_post: str,
    input_id: str = "",
    aria_label: str = "",
    hx_target: str = "",
    hx_swap: str = "",
):
    return Label(
        Input(
            type="checkbox",
            name=name,
            value="true",
            checked=checked,
            aria_label=aria_label or name.replace("_", " ").title(),
            cls=CHECKBOX_CLS,
            hx_post=hx_post,
            hx_trigger="change",
            **({"id": input_id} if input_id else {}),
            **({"hx_target": hx_target} if hx_target else {}),
            **({"hx_swap": hx_swap} if hx_swap else {}),
        ),
        _check_icon(),
        cls="flex items-center cursor-pointer relative h-5 w-5",
    )


def amount_method_select_id(portion_id: int) -> str:
    return f"portion_amount_method_{portion_id}"


def PortionAmountMethodSelect(event_id: int, portion, ingredient_name: str):
    """How the amount of a portion was obtained (U2, study_conventions.md §6.3),
    written as text with a chevron (frontend §9.5).

    A native select shows its own new state, so the route only repaints the
    event's macros summary (amount_confidence, 9.5). The empty option is
    "not given" and is a state of its own (frontend_conventions.md 6).
    """
    current = portion.amount_method
    return _pick(
        Select(
            Option(NOT_GIVEN_LABEL, value="", selected=current is None),
            *[
                Option(label, value=method.value, selected=method is current)
                for method, label in AMOUNT_METHOD_LABELS.items()
            ],
            id=amount_method_select_id(portion.id),
            name="value",
            aria_label=f"How the amount of {ingredient_name} was obtained",
            data_inline_select="true",
            cls=_OVERLAY_SELECT_CLS,
            hx_post=f"/cart/portion/{portion.id}/amount_method",
            hx_trigger="change",
            hx_target=f"#macros_summary_event_{event_id}",
            hx_swap="outerHTML",
        ),
        AMOUNT_METHOD_LABELS.get(current, NOT_GIVEN_LABEL) if current is not None else NOT_GIVEN_LABEL,
        text_cls="text-[13px] font-medium text-gray-700",
    )


def _open_injection_modal_js(modal_id: str) -> str:
    return (
        f"const m=document.getElementById('{modal_id}');"
        "if(!m) return;"
        "const img=m.querySelector('[data-zone-map-image]');"
        "const hidden=m.querySelector('[data-zone-map-input]');"
        "if(img){"
        "const base=img.getAttribute('data-base-img')||'/images/content/injection_zones/injection_zones.webp';"
        "const zone=hidden&&hidden.value?hidden.value:'';"
        "const zoneBtn=zone?m.querySelector(\"[data-zone-map] [data-zone='\"+zone+\"']\"):null;"
        "const target=(zoneBtn&&zoneBtn.getAttribute('data-zone-img'))||base;"
        "img.dataset.fallbackStage='target';"
        "img.onerror=function(){"
        "if(this.dataset.fallbackStage==='target'){"
        "this.dataset.fallbackStage='base';"
        "this.src=base;"
        "return;"
        "}"
        "this.onerror=null;"
        "this.src='/images/content/injection.svg';"
        "};"
        "img.src=target;"
        "}"
        + open_modal_js(modal_id)
    )


# Controls inside the glass card are solid: no glass inside glass
# (frontend_conventions.md §8).
_SOFT_BUTTON_CLS = (
    "bg-white border border-line rounded-xl text-stone-900 cursor-pointer "
    "hover:bg-control transition-colors"
)
_FIELD_CLS = "web_input border border-line rounded-xl px-3 py-2 text-sm"
_SR_ONLY_STYLE = (
    "position:absolute;width:1px;height:1px;padding:0;margin:-1px;"
    "overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0;"
)


def _trash_button(label: str, onclick: str):
    return Button(
        Img(src="/images/content/delete.svg", alt=label, cls="w-4 h-4"),
        type="button",
        aria_label=label,
        title=label,
        cls="""
            w-8 h-8 shrink-0 rounded-xl
            flex items-center justify-center
            bg-transparent hover:bg-red-50 cursor-pointer transition-colors
        """,
        style="color:#b91c1c;",
        onclick=onclick,
    )



def is_eaten(event) -> bool:
    """A confirmed meal, opened from the history (frontend_conventions.md §9.14):
    the same card without what only makes sense before eating."""
    return event.state is IntakeEventState.CONSUMED


# Controls written as text in the card (frontend_conventions.md §9.5): a choice is
# its text and a small chevron over an invisible native select, kept in step by
# static/js/inline_fields.js; a number has no box, only a dashed line under it.
_OVERLAY_SELECT_CLS = "absolute inset-0 h-full w-full cursor-pointer appearance-none opacity-0"
_QUIET_NUMBER_CLS = "quiet_number"
_ICON_BUTTON_CLS = (
    "w-8 h-8 shrink-0 rounded-xl flex items-center justify-center bg-transparent "
    "text-muted hover:bg-control cursor-pointer transition-colors"
)


def _chevron():
    return Svg(
        SvgPath(d="M3 4.5 6 7.5 9 4.5"),
        viewBox="0 0 12 12",
        fill="none",
        stroke="currentColor",
        stroke_width="1.8",
        stroke_linecap="round",
        stroke_linejoin="round",
        aria_hidden="true",
        cls="w-3 h-3 shrink-0 text-muted",
    )


def _bookmark_icon():
    return Svg(
        SvgPath(d="M6 3.5h12v17l-6-4-6 4z"),
        viewBox="0 0 24 24",
        fill="none",
        stroke="currentColor",
        stroke_width="1.8",
        stroke_linecap="round",
        stroke_linejoin="round",
        aria_hidden="true",
        cls="w-[18px] h-[18px]",
    )


def _pick(select, text: str, *, quiet: bool = True, text_cls: str = ""):
    """A choice written as text: `select` is a native select built with
    `_OVERLAY_SELECT_CLS` and `data_inline_select`. `quiet` is the row's look (no
    line under it); otherwise the head's, with the dashed line of the forms."""
    look = "quiet_pick" if quiet else "inline_pick relative inline-flex items-center gap-1 min-w-0"
    return Span(
        Span(text, data_inline_select_text="true", data_keep_style="true", cls=text_cls or None),
        _chevron(),
        select,
        cls=look,
    )


def _overlay_input(text: str, text_attrs: dict, **input_attrs):
    """A time or a date written as text over its own native field (the head)."""
    return Span(
        Span(text, **text_attrs),
        _chevron(),
        Input(
            cls="quiet_time",
            onclick="try{this.showPicker()}catch(e){}",
            **input_attrs,
        ),
        cls="inline_pick relative inline-flex items-center gap-1 font-semibold",
    )


def _when_text(meal_time) -> str:
    return f"{meal_time:%a} {meal_time.day} {meal_time:%b}"


def EventHeader(event, save_recipe=()):
    """Name of the meal, edited where it is, with save as recipe (when it has two
    plates or more, §7.13) and delete; under it, a sentence with the kind of meal,
    the day and the time (frontend_conventions.md §9.5)."""
    meal_time = to_local(event.meal_time) or local_now()
    event_name_id = f"event_name_{event.id}"
    meal_hour_id = f"meal_hour_{event.id}"
    meal_date_id = f"meal_date_{event.id}"
    meal_type_id = f"meal_type_{event.id}"
    card_target = f"#cart_card_event_{event.id}"
    time_target = card_target if is_eaten(event) else "#cart_events_list"
    chosen_type = event.meal_type.value if event.meal_type else None
    return Div(
        Div(
            Form(
                Label("Event name", **{"for": event_name_id}, style=_SR_ONLY_STYLE),
                Input(
                    type="text",
                    id=event_name_id,
                    name="event_name",
                    value=event.name or "",
                    maxlength=str(INTAKE_EVENT_NAME_MAX_LENGTH),
                    placeholder="Name this meal",
                    aria_label="Event name",
                    cls="""
                        w-full font-extrabold text-[22px] leading-tight text-ink
                        px-0 py-0 border-0 rounded-none truncate
                        bg-transparent shadow-none
                        focus:outline-none
                    """,
                    style="background:transparent;border-color:transparent;box-shadow:none;",
                    hx_post=f"/cart/event/{event.id}/name",
                    hx_trigger="change",
                    hx_target=card_target,
                    hx_swap="outerHTML",
                    onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}",
                    onchange="this.blur();",
                    onclick="this.select();",
                ),
                cls="min-w-0 flex-1",
            ),
            *save_recipe,
            _trash_button("Delete meal", open_modal_js(f"delete_meal_confirm_{event.id}")),
            cls="flex items-center gap-0.5",
        ),
        Div(
            Form(
                Label("Meal type", **{"for": meal_type_id}, style=_SR_ONLY_STYLE),
                _pick(
                    Select(
                        # Explicit placeholder for the "not chosen" state: without it,
                        # an event.meal_type of None would leave the <select> with no
                        # <option selected>, and the browser marks the first option as
                        # chosen even though the database has NULL (§7.14 of
                        # code_conventions.md, decision 2026-09-11).
                        Option("Meal type", value="", selected=(event.meal_type is None), disabled=True),
                        *[
                            Option(MEAL_TYPE_LABELS.get(meal_type.value, meal_type.value), value=meal_type.value, selected=(event.meal_type is meal_type))
                            for meal_type in MealType
                        ],
                        id=meal_type_id,
                        name="meal_type",
                        aria_label="Meal type",
                        data_inline_select="true",
                        cls=_OVERLAY_SELECT_CLS,
                        hx_post=f"/cart/event/{event.id}/meal_type",
                        hx_trigger="change",
                        hx_target=card_target,
                        hx_swap="outerHTML",
                    ),
                    chosen_type.capitalize() if chosen_type else "Meal type",
                    quiet=False,
                    text_cls="font-semibold" if chosen_type else "font-medium text-muted",
                ),
                cls="contents",
            ),
            Form(
                Span("on", cls="text-muted"),
                _overlay_input(
                    _when_text(meal_time),
                    {},
                    type="date",
                    id=meal_date_id,
                    value=meal_time.strftime("%Y-%m-%d"),
                    name="meal_date",
                    aria_label="Meal date",
                    hx_post=f"/cart/event/{event.id}/meal_hour",
                    hx_trigger="change",
                    hx_include="closest form",
                    hx_target=time_target,
                    hx_swap="outerHTML",
                ),
                Span("at", cls="text-muted"),
                _overlay_input(
                    meal_time.strftime("%H:%M"),
                    {"data_time_text": "true"},
                    type="time",
                    id=meal_hour_id,
                    value=meal_time.strftime("%H:%M"),
                    name="meal_hour",
                    aria_label="Meal time",
                    oninput="var t=this.parentNode.querySelector('[data-time-text]');if(t&&this.value)t.textContent=this.value;",
                    hx_post=f"/cart/event/{event.id}/meal_hour",
                    hx_trigger="blur",
                    hx_include="closest form",
                    hx_target=time_target,
                    hx_swap="outerHTML",
                ),
                cls="contents",
            ),
            cls="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-[15px]",
        ),
        cls="flex flex-col gap-1.5",
    )


def _portion_calories(portion) -> float:
    calories_100 = parse_source_macro(portion, "calories")
    if calories_100 is None:
        return 0.0
    return portion_macro_amount(portion) * float(calories_100) / 100.0


def _portion_macro(portion, macro_key: str) -> float:
    macro_100 = parse_source_macro(portion, macro_key)
    if macro_100 is None:
        return 0.0
    return portion_macro_amount(portion) * float(macro_100) / 100.0


def _eaten_plate_totals(portions) -> dict:
    """Served totals of each plate, for the `Eating` figures that
    static/js/cart_eaten.js scales by what is typed in `Eaten`
    (frontend_conventions.md §7.14). `amount` is the plate total that grams
    in `Eaten` are compared with, the same one confirm uses."""
    plates: dict[str, dict] = {}
    for portion in portions:
        if portion.plate_id is None:
            continue
        plate = plates.setdefault(
            str(int(portion.plate_id)), {"amount": 0.0, "kcal": 0.0, **{key: 0.0 for key, _, _ in MACRO_KEYS}}
        )
        plate["amount"] += portion_intake_amount(portion)
        plate["kcal"] += _portion_calories(portion)
        for macro_key, _, _ in MACRO_KEYS:
            plate[macro_key] += _portion_macro(portion, macro_key)
    return {
        plate_id: {key: round(value, 4) for key, value in totals.items()} for plate_id, totals in plates.items()
    }


_SURE_LEGEND = (("sure", 1.0), ("so-so", 0.5), ("rough", 0.0))


def _macro_dot(color: str, big: bool = False):
    size = "w-2.5 h-2.5" if big else "w-[7px] h-[7px]"
    return Span(cls=f"inline-block {size} rounded-full mr-1 shrink-0", style=f"background-color:{color};", aria_hidden="true")


def _percent(value) -> str:
    return f"{float(value) * 100:.0f} %"


# Source field, label, unit and decimals of the rest of the label in `How sure?`.
_OTHER_NUTRIENTS = (
    ("calories_100g", "Energy", "kcal", 0),
    ("caffeine", "Caffeine", "mg", 0),
    ("alcohol", "Alcohol", "g", 1),
)


def MacrosReliabilityModal(event, portions, metrics, amount_confidence, quality_confidence):
    """`How sure?` of the macros summary (frontend_conventions.md §9.5): what each
    dot is made of (measurement §6.2) and which ingredients lower it.

    The carbs as a range, the two signals every macro shares (how much of the
    food was weighed and how much has published macros), each macro's coverage
    with its dot, and per ingredient how it was measured, where its macros come
    from and its carbs margin.
    """
    modal_id = f"macros_reliability_{event.id}"
    low, high = carbs_range(portions)

    def signal(label, value, hint):
        return Div(
            Div(
                Span(label, cls="text-sm font-semibold text-ink"),
                Span(_percent(value), cls="text-sm font-bold tabular-nums text-ink"),
                cls="flex items-baseline justify-between gap-2",
            ),
            Div(
                Div(cls="h-full rounded-full bg-ink", style=f"width:{max(0.0, min(1.0, float(value))) * 100:.0f}%"),
                cls="h-1.5 rounded-full bg-line-soft overflow-hidden",
            ),
            P(hint, cls="text-xs text-muted"),
            cls="flex flex-col gap-1",
        )

    macro_rows = []
    for macro_key, label, coverage_key in MACRO_KEYS:
        coverage = metrics[coverage_key]
        total = sum(_portion_macro(portion, macro_key) for portion in portions)
        macro_rows.append(
            Tr(
                Td(Span(_macro_dot(macro_color(coverage, amount_confidence, quality_confidence)), label,
                        cls="inline-flex items-center"), cls="py-1.5"),
                Td(f"{total:.1f} g", cls="py-1.5 text-right tabular-nums font-semibold"),
                Td(_percent(coverage), cls="py-1.5 text-right tabular-nums text-muted"),
                cls="border-b border-line-soft last:border-b-0",
            )
        )

    # The rest of the label (user decision of 2026-12-18): energy, caffeine and
    # alcohol, so a coffee or a beer is seen somewhere. No dot: they do not count
    # in the meal's reliability (measurement §6.2).
    weight = sum(portion_macro_amount(portion) for portion in portions)
    other_rows = []
    for field, label, unit, digits in _OTHER_NUTRIENTS:
        known = [portion for portion in portions if getattr(portion.source, field, None) is not None]
        total = sum(portion_macro_amount(portion) * float(getattr(portion.source, field)) / 100.0 for portion in known)
        share = sum(portion_macro_amount(portion) for portion in known) / weight if weight else 0.0
        other_rows.append(
            Tr(
                Td(label, cls="py-1.5"),
                Td(f"{total:.{digits}f} {unit}", cls="py-1.5 text-right tabular-nums font-semibold"),
                Td(_percent(share), cls="py-1.5 text-right tabular-nums text-muted"),
                cls="border-b border-line-soft last:border-b-0",
            )
        )

    # One line per food and how it was measured: the same food split in two
    # rows reads as one.
    ingredients = {}
    for portion in portions:
        key = (portion_name(portion), portion.amount_method, portion.source.macros_source)
        ingredients.setdefault(key, [0.0, portion])[0] += portion_intake_amount(portion)
    ingredient_rows = [
        Div(
            Div(
                Span(name, cls="text-sm font-semibold text-ink min-w-0 truncate"),
                Span(f"± {portion_carbs_margin(sample) * 100:.0f} %", cls="text-xs font-semibold text-muted shrink-0 tabular-nums"),
                cls="flex items-baseline justify-between gap-2",
            ),
            P(
                f"{amount:.0f} g · "
                f"{AMOUNT_METHOD_LABELS.get(method, NOT_GIVEN_LABEL) if method else 'Amount not given'} · "
                f"{MACROS_SOURCE_LABELS.get(source, NOT_GIVEN_LABEL) if source else 'Macros source not given'}",
                cls="text-xs text-muted",
            ),
            cls="flex flex-col py-2 border-b border-line-soft last:border-b-0",
        )
        for (name, method, source), (amount, sample) in sorted(
            ingredients.items(), key=lambda item: -portion_carbs_margin(item[1][1])
        )
    ]

    return ModalLayer(
        Div(
            P("How sure are these macros?", cls="text-lg font-semibold"),
            modal_icon_button("×", aria_label="Close", onclick=close_modal_js(modal_id)),
            cls="flex items-start justify-between gap-2",
        ),
        Div(
            Span("Carbs", cls="text-xs font-semibold text-muted"),
            P(f"{low:.0f} – {high:.0f} g", cls="text-2xl font-extrabold text-ink tabular-nums"),
            P("Each ingredient's carbs, give or take its margin.", cls="text-xs text-muted"),
            cls="flex flex-col",
        ),
        signal("Weighed", amount_confidence, "Of the food, by weight, what was weighed: a scale or the package."),
        signal("Published macros", quality_confidence, "Of the food, what has macros from a label, an official source or Open Food Facts."),
        Div(
            P("By macro", cls="web_section_label"),
            Table(
                Thead(Tr(
                    Th("", cls="text-left"),
                    Th("Total", cls="text-right font-medium"),
                    Th("Known in", cls="text-right font-medium"),
                    cls="text-xs text-muted",
                )),
                Tbody(*macro_rows),
                cls="w-full text-sm",
            ),
            P("Known in: share of the food, by weight, whose macros include it.", cls="text-xs text-muted"),
            cls="flex flex-col gap-1",
        ),
        Div(
            P("Other nutrients", cls="web_section_label"),
            Table(Tbody(*other_rows), cls="w-full text-sm"),
            cls="flex flex-col gap-1",
        ),
        Div(
            P("By ingredient", cls="web_section_label"),
            *ingredient_rows,
            cls="flex flex-col",
        )
        if ingredient_rows
        else None,
        modal_id=modal_id,
        card_cls="gap-4 max-h-[85vh] overflow-y-auto",
    )


def MacrosSummary(event, portions, compact: bool = False):
    """The meal's macros. The full summary shows the carbs large and the rest in a
    row, each with a dot that says how sure it is (green to red: coverage, amount
    and macros quality, measurement §6.2). Under what was served, what is going
    to be eaten: the served totals of each plate scaled in the browser by its
    `Eaten` field, before confirming (frontend_conventions.md §7.14). Nothing of
    it is stored; coverage and the colours stay on the served amounts."""
    total_amount = sum(portion_intake_amount(p) for p in portions)
    inferred_metrics = calculate_macro_summary_metrics(portions)
    total_calories = sum(_portion_calories(portion) for portion in portions)

    amount_confidence = event.amount_confidence
    if amount_confidence is None:
        amount_confidence = inferred_metrics["amount_confidence"]
    # Depends on the food, so it is always live (measurement §6.9.4).
    quality_confidence = inferred_metrics["quality_confidence"]

    if compact:
        compact_keys = {"carbs", "proteins", "fats", "fiber"}
        pills = []
        for macro_key, label, coverage_key in MACRO_KEYS:
            if macro_key not in compact_keys:
                continue
            total = sum(_portion_macro(portion, macro_key) for portion in portions)
            coverage = inferred_metrics[coverage_key]
            pills.append(
                Div(
                    Span(label, cls="font-semibold"),
                    Span(f"{total:.1f} g"),
                    style=(
                        f"background-color: {macro_color(coverage, amount_confidence, quality_confidence)}; "
                        f"color: {macro_text_color(coverage, amount_confidence, quality_confidence)};"
                    ),
                    cls="rounded-md px-1.5 py-1 text-[10px] leading-tight flex justify-between gap-1.5",
                )
            )
        return Div(
            Span(f"Total: {total_amount:.1f} g | {total_calories:.0f} kcal", cls="text-[10px] text-gray-700 md:text-xs"),
            Div(*pills, cls="grid grid-cols-2 md:grid-cols-2 gap-1"),
            cls="flex flex-col gap-2",
        )

    def figures(macro_key, label, coverage_key):
        total = sum(_portion_macro(portion, macro_key) for portion in portions)
        coverage = inferred_metrics[coverage_key]
        color = macro_color(coverage, amount_confidence, quality_confidence)
        title = (
            f"Known {label.lower()} in {coverage * 100:.1f}% of ingredient amount | "
            f"Strictly weighted confidence: {float(amount_confidence) * 100:.1f}% | "
            f"Macros quality confidence: {float(quality_confidence) * 100:.1f}%"
        )
        return total, color, title

    carbs_key, carbs_label, carbs_coverage = MACRO_KEYS[0]
    carbs_total, carbs_color, carbs_title = figures(carbs_key, carbs_label, carbs_coverage)
    others = []
    for macro_key, label, coverage_key in MACRO_KEYS[1:]:
        total, color, title = figures(macro_key, label, coverage_key)
        others.append(
            Div(
                Span("Sat. fat" if macro_key == "saturated" else label, cls="block text-[11px] text-muted"),
                Div(
                    _macro_dot(color),
                    Span(f"{total:.1f}", data_eaten_value=macro_key, data_eaten_bare="true"),
                    cls="flex items-center text-[15px] font-bold tabular-nums",
                ),
                # Shown only while something is left on a plate.
                Span(f"of {total:.1f}", data_served_note="", cls="hidden text-[10px] text-muted"),
                title=title,
                cls="min-w-0",
            )
        )

    return Div(
        Div(
            Div(
                Span("Carbs", cls="block text-xs font-semibold text-muted"),
                Div(
                    _macro_dot(carbs_color, big=True),
                    Span(f"{carbs_total:.1f}", data_eaten_value=carbs_key, data_eaten_bare="true"),
                    Span("g", cls="text-base font-bold ml-0.5"),
                    cls="flex items-center text-4xl font-extrabold leading-none tabular-nums",
                ),
                Span(f"of {carbs_total:.1f} g", data_served_note="", cls="hidden text-xs text-muted"),
                title=carbs_title,
            ),
            Div(
                Span(f"{total_calories:.0f} kcal", cls="block text-[15px] font-bold text-ink"),
                Span(f"Served: {total_amount:.1f} g", cls="block"),
                Span(
                    Span("Eating: ", cls="font-semibold"),
                    Span("", data_eaten_total=""),
                    data_eaten_line="",
                    cls="hidden text-ink",
                ),
                cls="text-right text-[13px] text-muted leading-snug",
            ),
            cls="flex items-end justify-between gap-3",
        ),
        Div(*others, cls="grid grid-cols-5 gap-1 pt-2.5 border-t border-line-soft"),
        Div(
            *[
                Span(_macro_dot(macro_color(level, level, level)), word, cls="inline-flex items-center")
                for word, level in _SURE_LEGEND
            ],
            Button(
                "How sure? ›",
                type="button",
                aria_label="See how sure each macro is",
                cls="tap_area ml-auto bg-transparent border-0 p-0 text-xs font-semibold text-ink underline "
                "decoration-line underline-offset-4 cursor-pointer",
                onclick=open_modal_js(f"macros_reliability_{event.id}"),
            )
            if portions
            else None,
            cls="flex items-center gap-3 text-xs text-muted",
        ),
        MacrosReliabilityModal(event, portions, inferred_metrics, amount_confidence, quality_confidence)
        if portions
        else None,
        data_eaten_summary=str(event.id),
        data_eaten_plates=json.dumps(_eaten_plate_totals(portions), separators=(",", ":")),
        cls="flex flex-col gap-2.5 pt-3 border-t-[5px] border-ink",
    )


def _unit_options(default_portion_base: float | None, base_unit: str):
    """Options of the amount unit selector.

    The conversion factors come from the central enum (measurement §11): the
    emitted value is the enum code and `data_factor` (presentation only) is
    generated from `grams_factor`. `portion` has no constant factor: its factor
    is the food's `unit_g`, resolved on the server from the database. With no
    serving (`default_portion_base is None`) the `serving` option is not offered
    and grams is selected (H15).
    """
    one_label = base_unit
    options = []
    if default_portion_base is not None:
        options.append(
            Option(
                f"serving ({default_portion_base:.0f}{base_unit})",
                value=AmountInputUnit.PORTION.value,
                selected=True,
                data_factor=f"{default_portion_base:.6f}",
                data_unit_label="serving",
                data_short_text="serving",
            )
        )
    options.extend(
        [
            Option(
                f"{one_label} (1{base_unit})",
                value=AmountInputUnit.GRAMS.value,
                selected=default_portion_base is None,
                data_factor=f"{AmountInputUnit.GRAMS.grams_factor:.6f}",
                data_unit_label=one_label,
                data_short_text=one_label,
            ),
            Option(
                f"lb ({AmountInputUnit.LB.grams_factor:.2f}{base_unit})",
                value=AmountInputUnit.LB.value,
                data_factor=f"{AmountInputUnit.LB.grams_factor:.6f}",
                data_unit_label="lb",
                data_short_text="lb",
            ),
            Option(
                f"oz ({AmountInputUnit.OZ.grams_factor:.2f}{base_unit})",
                value=AmountInputUnit.OZ.value,
                data_factor=f"{AmountInputUnit.OZ.grams_factor:.6f}",
                data_unit_label="oz",
                data_short_text="oz",
            ),
        ]
    )
    return options


def _portions_by_plate(portions):
    """Distribute an event's portions by plate, keeping their order.

    The visual grouping of equal rows happens **inside** each plate (§7.8):
    grouping by event would collapse into a single row the same food present
    in two plates, which is exactly what the §4.6.4 unique key allows to
    tell apart.
    """
    by_plate = {}
    for portion in portions:
        plate_id = portion.plate_id
        if plate_id is None:
            continue
        by_plate.setdefault(int(plate_id), []).append(portion)
    return by_plate


def plate_display_name(plate, plate_portions) -> str:
    """Visible name of a plate: its own, or the derived one (§4.6.3).

    The derived one is computed here, at render time, because it is not
    stored: it depends on the ingredients the plate has right now.
    """
    return plate_label(plate, plate_portions)


def _offset_minutes_js(minutes_id: str) -> str:
    """The typed minutes, or a text the server rejects when they are not a number:
    the browser gives such a field as empty, which would clear the offset."""
    field = f"document.getElementById('{minutes_id}')"
    return f"({field}.validity.badInput ? 'invalid' : {field}.value)"


def OffsetControl(event, control_id, offset_minutes, eaten_at, post_url, card_target, aria_name, input_cls):
    """Offset of a plate or an ingredient, in minutes or as an exact time, with the
    button that switches between them (frontend_conventions.md §7.3,
    measurement_conventions.md §4.5.1).

    The container's `data-mode` says which form is active; `Apply all` reads it
    with both fields. Switching saves at once: to minutes it keeps the current
    offset and clears the time; to a time it stores `meal_time + offset`. With
    no offset to start from, it only shows the empty time field.
    """
    is_time = eaten_at is not None
    minutes_id = f"{control_id}_minutes"
    time_id = f"{control_id}_time"
    minutes_value = "" if offset_minutes is None else str(int(offset_minutes))
    time_value = eaten_time_text(event.meal_time, event.timezone_at_event, eaten_at, offset_minutes)
    # Both fields share the container's sync queue, which `Apply all` also joins
    # (see _ApplyAllButton): its click replaces the request of the field's blur.
    common = dict(
        hx_post=post_url, hx_target=card_target, hx_swap="outerHTML",
        hx_sync=f"#{control_id}:replace",
    )
    # The switch too: its click comes after the blur that saves the field (§7.10).
    switch_sync = {"hx_sync": f"#{control_id}:replace"}

    if is_time:
        switch = dict(hx_post=post_url, hx_target=card_target, hx_swap="outerHTML", **switch_sync,
                      hx_vals=json.dumps({"offset_mode": "minutes", "offset_minutes": minutes_value}))
    elif time_value:
        switch = dict(hx_post=post_url, hx_target=card_target, hx_swap="outerHTML", **switch_sync,
                      hx_vals=json.dumps({"offset_mode": "time", "eaten_time": time_value}))
    else:
        # Nothing to save yet: the switch only swaps the field, both ways, and the
        # browser remembers it (static/js/cart_offset.js).
        switch = dict(onclick=f"dbOffsetToggle('{control_id}')")

    if is_time:
        result = "out of range" if offset_minutes is None else f"{int(offset_minutes):+d} min"
    else:
        result = "min"
    return Div(
        Input(
            # Without inputmode: the iPhone's numeric keypad has no minus sign, and the
            # keyboard of a number field does (frontend §4). The server checks the value.
            type="number",
            step="any",
            id=minutes_id,
            name="offset_minutes",
            value=minutes_value,
            aria_label=f"{aria_name} offset minutes",
            cls=f"{input_cls} no_spinner{' hidden' if is_time else ''}",
            hx_vals=f"js:{{offset_mode: 'minutes', offset_minutes: {_offset_minutes_js(minutes_id)}}}",
            hx_trigger="change",
            onclick="this.select()",
            **common,
        ),
        Input(
            type="time",
            id=time_id,
            name="eaten_time",
            value=time_value if is_time else "",
            aria_label=f"{aria_name} time eaten",
            cls=f"{input_cls} w-auto{'' if is_time else ' hidden'}",
            hx_vals=json.dumps({"offset_mode": "time"}),
            # On leaving the field, as the meal's time: a time field says `change` with
            # each digit. Not if it did not change, so a glance clears nothing.
            hx_trigger="blur changed",
            **common,
        ),
        Span(result, id=f"{control_id}_unit", cls="text-[13px] text-muted whitespace-nowrap"),
        Button(
            # Names the form it switches to; the active one is the field itself.
            "Min" if is_time else "Time",
            type="button",
            aria_label="Switch between minutes and exact time",
            title="Switch between minutes and exact time",
            cls="h-7 px-2.5 rounded-lg border border-line bg-surface text-xs font-semibold text-ink shrink-0 cursor-pointer",
            data_offset_switch="true",
            **switch,
        ),
        id=control_id,
        data_mode="time" if is_time else "minutes",
        data_offset_local="true" if not is_time and not time_value else None,
        cls="flex items-center gap-1.5",
    )


def EndControl(control_id, ended_at, timezone_name, post_url, card_target, label, aria_name):
    """When a meal or a plate ended (study_conventions.md §6.3,
    frontend_conventions.md §7.16): a time field and, next to it, `Now`, which
    stores this minute with one touch. With an end, a round button clears it:
    a phone's time field cannot be emptied by hand."""
    # `Now` joins the field's queue: its click comes after the blur that saves
    # what was being typed, and replaces it (§7.10).
    common = dict(hx_post=post_url, hx_target=card_target, hx_swap="outerHTML", hx_sync=f"#{control_id}:replace")
    time_id = f"{control_id}_time"
    return Div(
        Label(label, cls="text-[13px] text-muted", **{"for": time_id}),
        Input(
            type="time",
            id=time_id,
            name="ended_time",
            value=ended_time_text(ended_at, timezone_name),
            aria_label=f"{aria_name} end time",
            cls=f"{_QUIET_NUMBER_CLS} text-sm font-bold w-auto",
            hx_vals=json.dumps({"end_mode": "time"}),
            # On leaving the field, as the offset's time (§4); not if it did not change.
            hx_trigger="blur changed",
            **common,
        ),
        Button(
            "Now",
            type="button",
            aria_label=f"Set the {aria_name.lower()} end to now",
            title="Set to now",
            cls=f"{_SOFT_BUTTON_CLS} h-7 px-2.5 text-xs font-semibold shrink-0 rounded-lg",
            hx_vals=json.dumps({"end_mode": "now"}),
            **common,
        ),
        Button(
            Img(src="/images/content/dismiss.svg", alt="", cls="w-5 h-5"),
            type="button",
            aria_label=f"Clear the {aria_name.lower()} end time",
            title="Clear",
            cls="w-8 h-8 shrink-0 rounded-full flex items-center justify-center bg-transparent "
            "hover:bg-control cursor-pointer transition-colors active:scale-95",
            hx_vals=json.dumps({"end_mode": "time", "ended_time": ""}),
            **common,
        )
        if ended_at
        else None,
        id=control_id,
        cls="flex items-center gap-2",
    )


def _ApplyAllButton(plate, offset_input_id, card_target):
    """`Apply all`: propagate an offset to the whole plate (§4.6.2, §7.3/§7.4).

    It sends the value currently in the associated offset input, whether the
    header's or a row's: the endpoint is the same and so are the semantics
    (it sets the plate's offset and writes it into all its portions).

    `hx-sync` with the input is required, not cosmetic: clicking the button
    after typing in the input fires its `change` through the blur, and both
    requests refresh the same card. Without syncing, the first swap removes
    the second request's element from the DOM, its `htmx:afterRequest` never
    reaches the global listener and the loading overlay stays on forever
    (page_loading.js counts pending requests). With `replace`, the button's
    request cancels the input's and there is only one swap.
    """
    return Button(
        "Apply all",
        type="button",
        aria_label="Apply this offset to the whole plate",
        cls="h-7 px-2.5 rounded-lg bg-ink text-white text-xs font-semibold shrink-0 cursor-pointer",
        hx_post=f"/cart/plate/{plate.id}/apply_offset",
        hx_target=card_target,
        hx_swap="outerHTML",
        hx_sync=f"#{offset_input_id}:replace",
        **{"hx-vals": (
            f"js:{{offset_mode: document.getElementById('{offset_input_id}').dataset.mode, "
            f"offset_minutes: {_offset_minutes_js(f'{offset_input_id}_minutes')}, "
            f"eaten_time: document.getElementById('{offset_input_id}_time').value}}"
        )},
    )


def _MoveIngredientSelect(
    plate, plates, plate_labels, portion_id, item_key, ingredient_name, card_target, new_plate=True
):
    """`Move` selector: change the portion's plate (§7.5), as an icon beside the
    row's delete.

    The `+ New plate` option (value 0) creates the plate on the spot and
    moves the row into it; without plates in the user's list (`new_plate`
    False, frontend §9.27) it is not offered. The current plate is left out of
    the list: moving to itself is not an action.

    The labels arrive already resolved (`plate_labels`) because the name of a
    plate without its own name is derived from **its** ingredients (§4.6.3),
    which this row does not have at hand.
    """
    move_id = f"move_select_{item_key}"
    options = [Option("Move to…", value="", selected=True)]
    for other in plates:
        if other.id == plate.id:
            continue
        options.append(Option(plate_labels.get(other.id, ""), value=str(other.id)))
    if new_plate:
        options.append(Option("+ New plate", value="0"))

    return MovePlateIcon(
        Select(
            *options,
            id=move_id,
            name="target_plate_id",
            aria_label=f"Move {ingredient_name} to another plate",
            cls=MOVE_PLATE_SELECT_CLS,
            hx_post=f"/cart/portion/{portion_id}/move",
            hx_trigger="change",
            hx_target=card_target,
            hx_swap="outerHTML",
        )
    )


def _SaveRecipeButton(modal_id, label, aria_label, default_name, post_path, card_target, button_cls):
    """`Save as recipe` of a plate or a whole meal, and its pop-up with the name to use,
    editable (§7.13). It does not repaint the card (`hx-swap="none"`): the answer is the
    `recipeSaved` event, which shows the success notice. The target is still declared,
    as every cart action does (code_conventions.md §9.5).
    """
    name_id = f"{modal_id}_name"
    return (
        Button(
            label,
            type="button",
            aria_label=aria_label,
            cls=button_cls,
            onclick=open_modal_js(modal_id),
        ),
        ConfirmActionModal(
            modal_id=modal_id,
            title="Save as recipe",
            question=(
                "It will be added to your recipes as a favorite. Recipe name:",
                Input(
                    type="text",
                    id=name_id,
                    name="name",
                    value=default_name,
                    maxlength=str(RECIPE_NAME_MAX_LENGTH),
                    aria_label="Recipe name",
                    cls="web_input w-full border border-line rounded-xl px-3 py-2 mt-2 text-base",
                ),
            ),
            yes_button=modal_confirm_button(
                "Save",
                hx_post=post_path,
                hx_include=f"#{name_id}",
                hx_target=card_target,
                hx_swap="none",
                hx_disabled_elt="this",
                onclick=close_modal_js(modal_id),
            ),
        ),
    )


def PlateHeader(event, plate, display_name, card_target, has_portions=False, with_offset=True):
    """Header of a plate (§7.3): its name, edited where it is, with save as recipe
    and delete beside it; under it, the offset with `Time` and `Apply all`, kept
    on the left, away from save and delete (frontend §9.5).

    Without `with_offset` (left out of the user's list, frontend §9.27) the
    offset row goes to the card's `More detail` (`PlateOffsetRow`).

    Clearing the name returns the plate to its derived name, which is what is
    shown as the placeholder. `Save as recipe` only appears when the plate has
    ingredients: an empty plate has nothing to save (§7.13).
    """
    name_input_id = f"plate_name_{plate.id}"
    confirm_id = f"delete_plate_confirm_{plate.id}"

    return Div(
        Div(
            Form(
                Label("Plate name", **{"for": name_input_id}, style=_SR_ONLY_STYLE),
                Input(
                    type="text",
                    id=name_input_id,
                    name="name",
                    value=plate.name or "",
                    maxlength=str(INTAKE_PLATE_NAME_MAX_LENGTH),
                    placeholder=display_name,
                    aria_label="Plate name",
                    cls="""
                        w-full font-bold text-base text-ink truncate
                        px-0 py-0 border-0 rounded-none
                        bg-transparent shadow-none
                        focus:outline-none placeholder:text-ink
                    """,
                    style="background:transparent;border-color:transparent;box-shadow:none;",
                    hx_post=f"/cart/plate/{plate.id}/name",
                    hx_trigger="change",
                    hx_target=card_target,
                    hx_swap="outerHTML",
                    onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}",
                    onchange="this.blur();",
                    onclick="this.select();",
                ),
                # min-w-0 is what lets `truncate` clip the name instead of pushing
                # the controls out of the card on mobile (§7.9).
                cls="min-w-0 flex-1",
            ),
            *(
                _SaveRecipeButton(
                    f"save_recipe_confirm_{plate.id}",
                    _bookmark_icon(),
                    "Save this plate as a recipe",
                    display_name,
                    f"/cart/plate/{plate.id}/recipe",
                    card_target,
                    _ICON_BUTTON_CLS,
                )
                if has_portions and not is_eaten(event)
                else ()
            ),
            _trash_button("Delete plate", open_modal_js(confirm_id)),
            cls="flex items-center gap-0.5 min-h-[30px]",
        ),
        PlateOffsetRow(event, plate, card_target) if with_offset else None,
        ConfirmActionModal(
            modal_id=confirm_id,
            title="Delete plate",
            question=(
                "Delete this plate and everything in it?" if has_portions else "Are you sure you want to delete this plate?"
            ),
            yes_button=modal_confirm_button(
                "Yes",
                danger=True,
                hx_post=f"/cart/plate/{plate.id}/delete",
                hx_target=card_target,
                hx_swap="outerHTML",
                onclick=close_modal_js(confirm_id),
            ),
        ),
        cls="flex flex-col gap-1.5",
    )


def PlateOffsetRow(event, plate, card_target, label: str = "When eaten"):
    """The plate's offset with `Apply all` (frontend §9.5)."""
    offset_input_id = f"plate_offset_{plate.id}"
    return Div(
        Label(label, cls="text-[13px] text-muted", **{"for": f"{offset_input_id}_minutes"}),
        OffsetControl(
            event,
            offset_input_id,
            plate.offset_minutes,
            plate.eaten_at,
            f"/cart/plate/{plate.id}/offset",
            card_target,
            "Plate",
            f"{_QUIET_NUMBER_CLS} w-11 text-[15px] text-right",
        ),
        _ApplyAllButton(plate, offset_input_id, card_target),
        cls="flex items-center gap-2 flex-wrap",
    )


def SplashRow(event, plate, splashes, card_target):
    """`Add a splash` under a plate's rows (frontend §9.5): one button per splash
    button of the user, `+ Olive oil 10 g`, that adds it to this plate
    (code_conventions.md §11.2.24). Nothing without buttons, and not on an eaten
    meal: what was eaten is added from the history, like the fridge (§9.14).

    The buttons share the row's queue (§7.10): a second tap before the answer
    replaces the first request, and the card it brings has both splashes."""
    shown = [button for button in splashes if button.available]
    if not shown or is_eaten(event):
        return None
    row_id = f"splash_row_{plate.id}"
    return Div(
        Span("Add a splash", cls="text-[13px] text-muted"),
        *[
            Button(
                f"+ {splash_label(button)}",
                type="button",
                aria_label=f"Add {splash_label(button)} to this plate",
                cls=f"{_SOFT_BUTTON_CLS} h-7 px-2.5 text-xs font-semibold rounded-lg",
                hx_post=f"/cart/plate/{plate.id}/splash/{button.id}",
                hx_target=card_target,
                hx_swap="outerHTML",
                hx_sync=f"#{row_id}:replace",
            )
            for button in shown
        ],
        id=row_id,
        cls="flex flex-wrap items-center gap-2",
    )


def PlateBlock(
    event,
    plate,
    plate_portions,
    plates,
    plate_labels,
    preparation=None,
    *,
    number=1,
    end=None,
    prefs=SHOW_ALL,
    splashes=(),
):
    """A plate inside the event card: its number on a rail that runs down its
    rows, its header, its rows, the splash buttons (`splashes`,
    list_splash_buttons) and, at the bottom, `end` (frontend §9.5).

    The header is always drawn, also for a single unnamed plate (§7.2,
    decision 2026-10-10): the plate's offset and `Apply all` live there. The
    end is the plate's own for all but the last, and the meal's for the last
    (§7.16).
    """
    card_target = f"#cart_card_event_{event.id}"
    grouped = group_portions(plate_portions)

    # Uniqueness by preparation (§4.6.4): when a plate has two or more rows of
    # the same food, each one highlights only the values that differ from the
    # other, so it is clear why they are separate (§7.8).
    by_food = {}
    for item in grouped:
        by_food.setdefault((item["origin"], item["origin_id"]), []).append(item)

    def _differences(item):
        siblings = by_food[(item["origin"], item["origin_id"])]
        if len(siblings) < 2:
            return []
        sample = item["sample"]
        result = []
        for field, label in (
            ("cooking", "Cooking"),
            ("conservation", "Conservation"),
            ("final_state", "Final state"),
            ("ripeness", "Ripeness"),
        ):
            if len({getattr(other["sample"], field) for other in siblings}) > 1:
                value = getattr(sample, field)
                result.append((label, value.value if value is not None else None))
        if len({bool(other["sample"].is_cooked_weight) for other in siblings}) > 1:
            result.append(("Weighed", "cooked" if sample.is_cooked_weight else "raw"))
        return result

    return Div(
        Div(
            Span(str(number), cls="w-[30px] h-[30px] rounded-full bg-ink text-white flex items-center justify-center font-extrabold text-sm"),
            Div(cls="w-0.5 flex-1 bg-line rounded-full mt-1.5"),
            cls="flex flex-col items-center",
            aria_hidden="true",
        ),
        Div(
            PlateHeader(
                event,
                plate,
                plate_labels[plate.id],
                card_target,
                has_portions=bool(plate_portions),
                with_offset=prefs.shows(LoggingField.OFFSET, plate.offset_minutes),
            ),
            *_plate_rows(event, plate, grouped, plates, plate_labels, preparation, _differences, prefs),
            SplashRow(event, plate, splashes, card_target),
            end,
            cls="min-w-0 flex flex-col gap-2 pb-4",
        ),
        # The history opens a meal at one of its plates (frontend §9.14).
        id=f"plate_block_{plate.id}",
        cls="grid grid-cols-[30px_minmax(0,1fr)] gap-x-2.5 scroll-mt-24",
    )


def _plate_rows(event, plate, grouped, plates, plate_labels, preparation, differences_of, prefs=SHOW_ALL):
    """The rows of a plate in their order. The ingredients of a base recipe are one
    row, where the first of them is (frontend §9.5, measurement §4.7)."""
    groups: dict[str, list] = {}
    for item in grouped:
        name = item["sample"].recipe_group
        if name is not None:
            groups.setdefault(name, []).append(item)
    rows = []
    drawn: set[str] = set()
    for item in grouped:
        name = item["sample"].recipe_group
        if name is None:
            rows.append(
                IngredientRow(
                    event,
                    plate,
                    item,
                    plates=plates,
                    plate_labels=plate_labels,
                    differences=differences_of(item),
                    to_confirm=(preparation or {}).get(int(item["sample"].id)),
                    prefs=prefs,
                )
            )
        elif name not in drawn:
            drawn.add(name)
            rows.append(RecipeGroupRow(event, plate, name, groups[name], plate_labels, preparation, prefs))
    return rows


def _preparation_summary(sample) -> str:
    """One short line with how the ingredient was prepared and weighed."""
    parts = [
        value.value
        for value in (sample.cooking, sample.final_state, sample.conservation, sample.ripeness)
        if value is not None
    ]
    if sample.is_cooked_weight:
        parts.append("weighed cooked")
    if sample.offset_minutes:
        parts.append(f"{int(sample.offset_minutes):+d} min")
    # Taken from a container: it goes back there if the row is deleted (measurement §4.8.6).
    if sample.source_fridge_id is not None:
        parts.append("from a container")
    return " · ".join(parts)


def _preparation_select(label: str, name: str, enum_cls, current, item_key: str):
    select_id = f"{name}_{item_key}"
    return Div(
        Label(label, cls="text-xs text-gray-600", **{"for": select_id}),
        Select(
            # NULL is "no data", shown as such and never as the first value of
            # the enum (frontend_conventions.md §6).
            Option("Not set", value="", selected=current is None),
            *[Option(option.value, value=option.value, selected=current is option) for option in enum_cls],
            id=select_id,
            name=name,
            cls=f"{_FIELD_CLS} w-full",
        ),
        cls="flex flex-col gap-1 min-w-0",
    )


def _settings_group(title: str, *content, guide_topic: str | None = None):
    """A titled group of the `Adjust` pop-up; `guide_topic` adds its `?` (frontend §9.12)."""
    return Div(
        Div(
            P(title, cls="web_section_label"),
            GuideHelpButton(guide_topic, title.lower()) if guide_topic else None,
            cls="flex items-center gap-1.5",
        ),
        *content,
        cls="flex flex-col gap-2 pt-3 border-t border-line-soft",
    )


_PILL_CHOICE_CLS = (
    "rounded-full border border-line cursor-pointer bg-control text-stone-900 "
    "peer-checked:bg-ink peer-checked:text-white peer-checked:border-ink"
)


def PillRadio(name: str, value: str, label: str, checked: bool, *, compact: bool = False, **attrs):
    """One option of a small set, as a pill; the checked one is ink. `compact` for
    a pill that shares a row with a field. Also used by the leftovers pop-up."""
    size = "px-2 py-1 text-xs" if compact else "px-3 py-1.5 text-sm"
    return Label(
        Input(type="radio", name=name, value=value, checked=checked, cls="peer sr-only", **attrs),
        Span(label, cls=f"inline-flex {size} {_PILL_CHOICE_CLS}"),
        cls="cursor-pointer",
    )


def _number_field(label: str, name: str, field_id: str, *, decimal: bool = True, placeholder: str = ""):
    return Div(
        Label(label, cls="text-xs text-gray-600", **{"for": field_id}),
        Input(
            type="text",
            id=field_id,
            name=name,
            inputmode="decimal" if decimal else "numeric",
            placeholder=placeholder,
            cls=f"{_FIELD_CLS} w-full min-w-0",
        ),
        cls="flex flex-col gap-1 min-w-0",
    )


def ContainersField(name: str):
    """How many equal containers: empty is one (measurement §4.8.5)."""
    return Div(
        Input(
            type="text",
            name=name,
            inputmode="numeric",
            placeholder="1",
            aria_label="Containers",
            cls=f"{_FIELD_CLS} w-14",
        ),
        Span("containers", cls="text-xs text-gray-600"),
        cls="flex items-center gap-2",
    )


def _KeepPartForm(portion_id: int, card_target: str, modal_id: str, post_url: str | None = None):
    """After cooking: what stays on the plate, in % or weighed, and where the rest
    goes (frontend_conventions.md §7.15). The weighed fields show only with
    `Weighed` checked, with CSS (`group-has`), without script."""
    return Form(
        Div(
            PillRadio("keep_mode", KeepPartMode.PERCENT.value, "In %", True),
            PillRadio("keep_mode", KeepPartMode.WEIGHED.value, "Weighed", False, data_keep_weighed="true"),
            cls="flex items-center gap-2",
        ),
        Div(
            _number_field("On the plate (%)", "plate_percent", f"keep_percent_{portion_id}", placeholder="50"),
            cls="group-has-[[data-keep-weighed]:checked]/keep:hidden",
        ),
        Div(
            _number_field("Cooked total (g)", "cooked_total", f"keep_total_{portion_id}"),
            _number_field("On the plate (g)", "plated_grams", f"keep_plated_{portion_id}"),
            cls="hidden grid-cols-2 gap-2 group-has-[[data-keep-weighed]:checked]/keep:grid",
        ),
        Div(
            Div(
                *[
                    PillRadio("location", location.value, STORAGE_LABELS[location], location is StorageLocation.FRIDGE)
                    for location in StorageLocation
                ],
                cls="flex items-center gap-2",
            ),
            ContainersField("containers"),
            cls="flex items-center justify-between gap-2 flex-wrap",
        ),
        modal_confirm_button(
            "Keep the rest",
            cls="w-full py-2.5",
            hx_post=post_url or f"/cart/portion/{portion_id}/fridge",
            hx_include="closest form",
            hx_target=card_target,
            hx_swap="outerHTML",
            onclick=close_modal_js(modal_id),
        ),
        onsubmit="return false;",
        cls="group/keep flex flex-col gap-2",
    )


_CHANGE_ROW_CLS = """
    w-full text-left px-3 py-1.5 rounded-lg cursor-pointer
    bg-control border border-line hover:bg-line-soft
    transition-colors flex items-center justify-between gap-3
"""


def _change_row(name: str, meta: str, **attrs):
    return Button(
        Div(
            Span(name or "Unnamed", cls="text-sm min-w-0 max-w-full line-clamp-2 break-words font-semibold text-gray-900"),
            Span(meta, cls="block max-w-full text-[11px] text-gray-500 truncate") if meta else None,
            cls="flex flex-col items-start min-w-0 flex-1",
        ),
        Span("›", aria_hidden="true", cls="shrink-0 text-lg leading-none text-gray-500"),
        type="button",
        cls=_CHANGE_ROW_CLS,
        **attrs,
    )


def ChangeFoodOptions(portion_id: int, event_id: int, own_rows, ciqual_foods, off_products, searching: bool):
    """Results of `Change food` (frontend §7.1): the user's foods change the row at
    once; one of Ciqual or Open Food Facts opens its form, which replaces the row
    when saved."""
    if not searching:
        return P("Type the food you meant.", cls="text-xs text-gray-600 px-1")
    card_target = f"#cart_card_event_{event_id}"
    blocks = []
    if own_rows:
        blocks.append(
            Div(
                *[
                    _change_row(
                        row["name"],
                        " · ".join(x for x in (row["subtitle"], f"{float(row['carbs_100g']):g} g carbs / 100 g" if row["carbs_100g"] is not None else "") if x),
                        aria_label=f"Change to {row['name']}",
                        hx_post=f"/cart/portion/{portion_id}/change/{row['entry_type']}/{row['entry_id']}",
                        hx_target=card_target,
                        hx_swap="outerHTML",
                        hx_disabled_elt="this",
                    )
                    for row in own_rows
                ],
                cls="flex flex-col gap-1.5",
            )
        )
    for title, items, query, attribution in (
        ("From Ciqual", ciqual_foods, lambda f: f"ciqual={f.code}", ciqual_attribution()),
        ("From Open Food Facts", off_products, lambda p: f"barcode={p.code}", off_attribution()),
    ):
        if not items:
            continue
        blocks.append(P(title, cls="web_section_label pt-1"))
        blocks.append(
            Div(
                *[
                    _change_row(
                        getattr(item, "name_es", None) or getattr(item, "name", None),
                        " · ".join(
                            x for x in (getattr(item, "brand", None), f"{float(item.carbs_100g):g} g carbs / 100 g" if item.carbs_100g is not None else "") if x
                        ),
                        aria_label=f"Review and change to {getattr(item, 'name_es', None) or getattr(item, 'name', '')}",
                        hx_get=f"/food/create/catalog/form?{query(item)}&replace_portion={portion_id}",
                        hx_target="#main_content",
                        hx_swap="innerHTML",
                        hx_push_url="true",
                    )
                    for item in items
                ],
                cls="flex flex-col gap-1.5",
            )
        )
        blocks.append(attribution)
    if not blocks:
        return P("No foods match that search.", cls="text-xs text-gray-600 px-1")
    return Div(*blocks, cls="flex flex-col gap-1.5")


def _change_food_section(portion_id: int, item_key: str):
    """`Change food` at the top of `Adjust` (frontend §7.1), folded: a search whose
    results come from `/cart/portion/{id}/change/options`."""
    results_id = f"change_food_results_{item_key}"
    return Details(
        Summary(
            P("Change food", cls="web_section_label"),
            Span("›", cls="text-lg leading-none text-gray-500 transition-transform group-open:rotate-90"),
            cls="flex items-center justify-between gap-2 cursor-pointer list-none [&::-webkit-details-marker]:hidden",
        ),
        Div(
            Input(
                type="search",
                name="q",
                placeholder="Search the right food",
                autocomplete="off",
                aria_label="Search the food to change to",
                cls=f"{_FIELD_CLS} w-full",
                hx_get=f"/cart/portion/{portion_id}/change/options",
                hx_trigger="input changed delay:300ms, search",
                hx_target=f"#{results_id}",
                hx_swap="innerHTML",
                hx_sync="this:replace",
                onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}",
            ),
            Div(id=results_id, cls="max-h-64 overflow-y-auto flex flex-col gap-1.5"),
            cls="flex flex-col gap-2 pt-2",
        ),
        cls="group pt-1",
    )


def IngredientSettingsModal(
    event, plate, sample, item_key, ingredient_name, plates, plate_labels, card_target, prefs=SHOW_ALL
):
    """Everything about an ingredient that is not its amount, in a pop-up:
    how it was prepared, how it was weighed, when it was eaten and its plate.

    It keeps the row short, and it is where a wrong or forgotten preparation
    is corrected from the cart. The ingredient's own offset is here; the
    plate's, with `Apply all`, is in the plate header (§7.4).

    A field the user leaves out of their list (frontend §9.27) and that has no
    value goes under `More detail` at the end; the preparation selects stay in
    their form, folded, so saving it still sends all of them.
    """
    portion_id = int(sample.id)
    modal_id = f"ingredient_settings_{item_key}"
    offset_input_id = f"offset_input_{item_key}"
    shows_cooked_weight = sample.origin is PortionOrigin.CATALOG and (
        sample.source.cooking_factor is not None or sample.is_cooked_weight
    )
    show_preparation = prefs.shows(
        LoggingField.PREPARATION, sample.cooking or sample.final_state or sample.conservation
    )
    show_ripeness = prefs.shows(LoggingField.RIPENESS, sample.ripeness)
    preparation_selects = [
        # Not for a food with no preparation (study §2.1); an older value stays visible to clear it.
        _preparation_select("Cooking", "cooking", CookingMethod, sample.cooking, item_key)
        if sample.cooking is not None or cooking_applies(sample.origin, sample.source.category, sample.source.subtype)
        else None,
        _preparation_select("Final state", "final_state", FoodPhysicalState, sample.final_state, item_key),
        # Starchy foods, fruit and dishes only (study §2.1); an older value stays visible to clear it.
        _preparation_select("Conservation", "conservation", ConservationMethod, sample.conservation, item_key)
        if sample.conservation is not None or conservation_applies(sample.origin, sample.source.category)
        else None,
    ]
    # Fruits of a meal only (study §6.3); saved with the rest of the preparation.
    ripeness_select = (
        _preparation_select("Ripeness", "ripeness", Ripeness, sample.ripeness, item_key)
        if ripeness_applies(sample.destination, sample.source.category)
        else None
    )
    shown_selects = (preparation_selects if show_preparation else []) + ([ripeness_select] if show_ripeness else [])
    folded_selects = (preparation_selects if not show_preparation else []) + (
        [ripeness_select] if not show_ripeness else []
    )
    folded_selects = [select for select in folded_selects if select is not None]
    weighing = (
        _settings_group(
            "Weighing",
            # Catalog origins with a known factor, plus an inherited TRUE portion whose
            # food has lost its factor: it is shown so it can be unmarked (decisions
            # 2026-09-24 / 2026-09-25).
            Div(
                Label("Weighed cooked", cls="text-sm text-gray-700"),
                _checkbox(
                    name="is_cooked_weight",
                    checked=bool(sample.is_cooked_weight),
                    hx_post=f"/cart/portion/{portion_id}/is_cooked_weight",
                    aria_label=f"Cooked weight for {ingredient_name}",
                    hx_swap="outerHTML",
                    # Whole card, not only the summary: the flag is part of the
                    # uniqueness key (4.6.4), so toggling it can merge two rows.
                    hx_target=card_target,
                ),
                cls="flex items-center justify-between gap-2",
            ),
            guide_topic="cooked_weight",
        )
        if shows_cooked_weight
        else None
    )
    # FALSE is the column's default, not something the user said (frontend §9.27).
    show_weighing = prefs.shows(LoggingField.COOKED_WEIGHT, sample.is_cooked_weight or None)
    timing = _settings_group(
        "Timing",
        Div(
            Label("When eaten", cls="text-xs text-gray-600 w-24 shrink-0", **{"for": f"{offset_input_id}_minutes"}),
            OffsetControl(
                event,
                offset_input_id,
                sample.offset_minutes,
                sample.eaten_at,
                f"/cart/portion/{portion_id}/offset",
                card_target,
                ingredient_name,
                f"{_FIELD_CLS} w-20",
            ),
            cls="flex items-center gap-2 flex-wrap",
        ),
    )
    show_timing = prefs.shows(LoggingField.OFFSET, sample.offset_minutes)
    show_amount_method = prefs.shows(LoggingField.AMOUNT_METHOD, sample.amount_method)
    return ModalLayer(
        Div(
            P(ingredient_name, cls="text-lg font-semibold leading-snug"),
            P("Fix anything that was set wrong.", cls="text-sm text-gray-600"),
            cls="flex flex-col gap-0.5",
        ),
        _change_food_section(portion_id, item_key),
        _settings_group(
            "Preparation",
            Form(
                Div(*shown_selects, cls="grid grid-cols-2 gap-2") if shown_selects else None,
                MoreDetail(
                    Div(*folded_selects, cls="grid grid-cols-2 gap-2"),
                    summary="Preparation you usually skip",
                    fold=prefs.folds,
                )
                if folded_selects
                else None,
                modal_confirm_button(
                    "Save preparation",
                    cls="w-full py-2.5",
                    hx_post=f"/cart/portion/{portion_id}/preparation",
                    hx_include="closest form",
                    hx_target=card_target,
                    hx_swap="outerHTML",
                    onclick=close_modal_js(modal_id),
                ),
                cls="flex flex-col gap-2",
            ),
            guide_topic="preparation",
        )
        if shown_selects or folded_selects
        else None,
        weighing if show_weighing else None,
        # Folded: it is needed only after cooking, and open it fills the pop-up.
        # Not on an eaten meal: what it took was eaten (frontend §9.14).
        None if is_eaten(event) else Details(
            Summary(
                P("Keep part in fridge", cls="web_section_label"),
                Span("›", cls="text-lg leading-none text-gray-500 transition-transform group-open:rotate-90"),
                cls="flex items-center justify-between gap-2 cursor-pointer list-none [&::-webkit-details-marker]:hidden",
            ),
            Div(
                P(
                    "Cooked more than you eat? Say what goes on the plate; the rest goes to a container.",
                    cls="text-xs text-gray-600",
                ),
                _KeepPartForm(portion_id, card_target, modal_id),
                cls="flex flex-col gap-2 pt-2",
            ),
            cls="group pt-3 border-t border-line-soft",
        ),
        timing if show_timing else None,
        MoreDetail(
            None if show_amount_method else _amount_method_row(event, sample, ingredient_name),
            None if show_weighing else weighing,
            None if show_timing else timing,
            cls="pt-3 border-t border-line-soft",
            fold=prefs.folds,
        ),
        modal_secondary_button("Done", cls="w-full py-2.5", onclick=close_modal_js(modal_id)),
        modal_id=modal_id,
        card_cls="gap-3 max-h-[85vh] overflow-y-auto",
    )


def _amount_method_row(event, sample, ingredient_name):
    """`From` of a row: how its amount was obtained (U2)."""
    return Div(
        Label("From", cls="text-[12.5px] text-muted shrink-0", **{"for": amount_method_select_id(int(sample.id))}),
        GuideHelpButton("amount_method", "Amount from"),
        PortionAmountMethodSelect(event.id, sample, ingredient_name),
        cls="flex items-center gap-1.5 pt-1.5 border-t border-line-soft min-w-0",
    )


def IngredientRow(
    event,
    plate,
    grouped_item,
    plates=(),
    plate_labels=None,
    differences=(),
    to_confirm=None,
    *,
    movable=True,
    prefs=SHOW_ALL,
):
    """Row of an ingredient inside a plate, as a white card (frontend §9.5): its
    name with delete, how it was prepared, its amount with the unit and the grams
    it makes, and `From` (how the amount was obtained, U2) with `Adjust`. The rest
    lives in `IngredientSettingsModal`, behind `Adjust` (§7.1). `to_confirm`
    holds the values offered for each missing preparation field; with it, the
    row shows the preparation to confirm. `prefs`: the user's field list
    (frontend §9.27); a field left out of it and without a value moves into
    `Adjust`.
    """
    sample = grouped_item["sample"]
    portion_id = int(sample.id)
    unit_g = unit_amount(sample)
    unit_label = display_unit(sample)
    amount = float(grouped_item["total_amount_g"] or 0.0)
    if unit_g is not None:
        units_count = amount / unit_g if unit_g > 0 else 0.0
    else:
        # No serving: the selector offers grams and the amount is shown in grams.
        units_count = amount
    # The key carries the plate and the portion: each row needs its own ids.
    item_key = f"{plate.id}_{portion_id}"
    display_input_id = f"display_input_{item_key}"
    grams_input_id = f"grams_input_{item_key}"
    unit_select_id = f"unit_select_{item_key}"
    default_display = f"{units_count:.2f}".replace(".", ",")
    confirm_id = f"delete_food_confirm_{item_key}"
    ingredient_name = portion_name(sample)
    card_target = f"#cart_card_event_{event.id}"
    summary = _preparation_summary(sample)
    unit_options = _unit_options(unit_g, unit_label)
    # The row says only the unit ("serving"); the grams it makes go beside it.
    unit_text = "serving" if unit_g is not None else unit_label
    # A food without macros (water) keeps only its amount (frontend §9.15).
    plain = source_has_no_macros(sample.source)
    asks_preparation = prefs.shows(LoggingField.PREPARATION)
    if not asks_preparation and not summary:
        summary_line = None
    else:
        summary_line = Span(
            summary or "Preparation not set",
            cls=f"text-[12.5px] {'text-muted' if summary else 'text-gray-400'}",
        )

    return Div(
        Div(
            Div(
                Div(ingredient_name, cls="text-[15px] font-bold leading-snug"),
                Span(
                    " · ".join(f"{label}: {value or '—'}" for label, value in differences),
                    cls="text-[11px] text-amber-700",
                ) if differences else None,
                None if plain else summary_line,
                cls="flex flex-col min-w-0 flex-1",
            ),
            # An ingredient of a base recipe stays with it (frontend §9.5).
            _MoveIngredientSelect(
                plate, plates, plate_labels or {}, portion_id, item_key, ingredient_name, card_target,
                new_plate=LoggingField.PLATES in prefs.visible,
            )
            if movable and (LoggingField.PLATES in prefs.visible or len(plates) > 1)
            else None,
            _trash_button("Delete food", open_modal_js(confirm_id)),
            cls="flex items-start gap-0.5",
        ),
        Form(
            Input(
                type="text",
                inputmode="decimal",
                id=display_input_id,
                name="amount_value",
                value=default_display,
                aria_label=f"Amount for {ingredient_name}",
                cls=f"{_QUIET_NUMBER_CLS} w-12 shrink-0 text-xl text-right",
                hx_post=f"/cart/portion/{portion_id}/amount",
                hx_trigger="change",
                hx_include="closest form",
                hx_target=card_target,
                hx_swap="outerHTML",
                oninput=f"dbRecalcGrams('{display_input_id}','{unit_select_id}','{grams_input_id}')",
                onclick="this.select()",
            ),
            # Presentation-only helper: it is not submitted (no name); the
            # server converts `amount_value` + `amount_unit` itself (§7.13).
            Input(type="hidden", id=grams_input_id, value=f"{amount:.6f}"),
            _pick(
                Select(
                    *unit_options,
                    id=unit_select_id,
                    name="amount_unit",
                    data_display_id=display_input_id,
                    data_grams_id=grams_input_id,
                    data_persist_key=f"cart_unit_{item_key}",
                    data_inline_select="true",
                    aria_label=f"Unit selector for {ingredient_name}",
                    cls=_OVERLAY_SELECT_CLS,
                    onchange=f"dbRecalcDisplayFromGrams('{display_input_id}','{unit_select_id}','{grams_input_id}')",
                ),
                unit_text,
                text_cls="text-[15px] font-semibold shrink-0",
            ),
            Span(f"{amount:.0f} g", cls="text-[12.5px] text-muted whitespace-nowrap") if unit_g is not None else None,
            None
            if plain
            else Button(
                "Adjust",
                type="button",
                aria_label=f"Adjust {ingredient_name}",
                cls="ml-auto self-center shrink-0 text-[13px] font-semibold text-ink underline decoration-line underline-offset-4 bg-transparent border-0 py-1 pl-1 cursor-pointer",
                onclick=open_modal_js(f"ingredient_settings_{item_key}"),
            ),
            cls="flex items-baseline gap-1.5 pr-1",
        ),
        PreparationToConfirm(
            to_confirm,
            ingredient_name,
            hx_post=f"/cart/portion/{portion_id}/preparation/confirm",
            hx_target=card_target,
            dismiss_key=f"prep_dismissed_{portion_id}",
        )
        if to_confirm and not plain and asks_preparation
        else None,
        None
        if plain or not prefs.shows(LoggingField.AMOUNT_METHOD, sample.amount_method)
        else _amount_method_row(event, sample, ingredient_name),
        ConfirmActionModal(
            modal_id=confirm_id,
            title="Delete food",
            question="Are you sure you want to delete this food?",
            yes_button=modal_confirm_button(
                "Yes",
                danger=True,
                hx_post=f"/cart/portion/{portion_id}/delete",
                hx_target=card_target,
                hx_swap="outerHTML",
                onclick=close_modal_js(confirm_id),
            ),
        ),
        None
        if plain
        else IngredientSettingsModal(
            event, plate, sample, item_key, ingredient_name, plates, plate_labels, card_target, prefs
        ),
        cls="bg-surface border border-line-soft rounded-2xl pl-3 pr-1.5 pt-3 pb-1.5 flex flex-col gap-2.5",
    )


def _group_amount_method(items):
    """The `From` of a base recipe: its ingredients' when they all share it, else
    "not given" (any choice then writes it to all of them)."""
    methods = {item["sample"].amount_method for item in items}
    return methods.pop() if len(methods) == 1 else None


def RecipeGroupModal(
    event, plate, name: str, items, plate_labels, preparation, anchor_id: int, modal_id: str, prefs=SHOW_ALL
):
    """`Adjust` of a base recipe (frontend §9.5): each ingredient folded in a line
    and, open, the same row it would have loose in the cart (without moving it);
    then what applies to the whole recipe: its offset and Keep part in fridge.
    After a change the card is repainted and modal.js opens this again."""
    card_target = f"#cart_card_event_{event.id}"
    item_key = f"group_{plate.id}_{anchor_id}"
    offset_input_id = f"offset_input_{item_key}"
    first = items[0]["sample"]
    lines = []
    for item in items:
        sample = item["sample"]
        lines.append(
            Details(
                Summary(
                    Span(portion_name(sample), cls="font-semibold truncate min-w-0"),
                    Span(f"{float(item['total_amount_g'] or 0.0):.0f} g", cls="text-xs text-muted shrink-0"),
                    Span("›", cls="text-lg leading-none text-gray-500 transition-transform group-open:rotate-90"),
                    cls="flex items-center gap-2 cursor-pointer list-none [&::-webkit-details-marker]:hidden",
                ),
                Div(
                    IngredientRow(
                        event,
                        plate,
                        item,
                        plate_labels=plate_labels,
                        to_confirm=(preparation or {}).get(int(sample.id)),
                        movable=False,
                        prefs=prefs,
                    ),
                    cls="pt-2",
                ),
                id=f"group_line_{sample.id}",
                data_keep_open="true",
                cls="group rounded-xl border border-line px-3 py-2",
            )
        )
    return ModalLayer(
        Div(
            P(name, cls="text-lg font-semibold leading-snug"),
            P("Base recipe. Tap an ingredient to change it.", cls="text-sm text-gray-600"),
            cls="flex flex-col gap-0.5",
        ),
        Div(*lines, cls="flex flex-col gap-2"),
        None
        if not prefs.shows(LoggingField.OFFSET, first.offset_minutes)
        else _settings_group(
            "Timing",
            Div(
                Label("When eaten", cls="text-xs text-gray-600 w-24 shrink-0", **{"for": f"{offset_input_id}_minutes"}),
                OffsetControl(
                    event,
                    offset_input_id,
                    first.offset_minutes,
                    first.eaten_at,
                    f"/cart/portion/{anchor_id}/group/offset",
                    card_target,
                    name,
                    f"{_FIELD_CLS} w-20",
                ),
                cls="flex items-center gap-2 flex-wrap",
            ),
        ),
        None if is_eaten(event) else Details(
            Summary(
                P("Keep part in fridge", cls="web_section_label"),
                Span("›", cls="text-lg leading-none text-gray-500 transition-transform group-open:rotate-90"),
                cls="flex items-center justify-between gap-2 cursor-pointer list-none [&::-webkit-details-marker]:hidden",
            ),
            Div(
                P(
                    "Made more than you eat? Say what goes on the plate; the rest goes to containers.",
                    cls="text-xs text-gray-600",
                ),
                _KeepPartForm(anchor_id, card_target, modal_id, post_url=f"/cart/portion/{anchor_id}/group/fridge"),
                cls="flex flex-col gap-2 pt-2",
            ),
            cls="group pt-3 border-t border-line-soft",
        ),
        modal_secondary_button("Done", cls="w-full py-2.5", onclick=close_modal_js(modal_id)),
        modal_id=modal_id,
        card_cls="gap-3 max-h-[85vh] overflow-y-auto",
        reopen_after_swap=True,
    )


def _group_amount_controls(name: str, anchor_id: int, item_key: str, grams: float, serving_g, card_target: str):
    """The amount of a base recipe (frontend §9.5). With the grams of a serving
    kept when it was added (measurement §4.7), in servings by default with the
    unit selector of a loose ingredient; without them, in grams."""
    post = {
        "hx_post": f"/cart/portion/{anchor_id}/group/amount",
        "hx_trigger": "change",
        "hx_target": card_target,
        "hx_swap": "outerHTML",
    }
    if not serving_g:
        return (
            Input(
                type="text",
                inputmode="decimal",
                name="amount_value",
                value=f"{grams:.0f}",
                aria_label=f"Grams of {name}",
                cls=f"{_QUIET_NUMBER_CLS} w-14 shrink-0 text-xl text-right",
                onclick="this.select()",
                **post,
            ),
            Span("g", cls="text-[15px] font-semibold shrink-0"),
        )
    display_id = f"group_display_{item_key}"
    select_id = f"group_unit_{item_key}"
    grams_id = f"group_grams_{item_key}"
    return (
        Input(
            type="text",
            inputmode="decimal",
            id=display_id,
            name="amount_value",
            value=f"{grams / serving_g:.2f}".replace(".", ","),
            aria_label=f"Amount of {name}",
            cls=f"{_QUIET_NUMBER_CLS} w-12 shrink-0 text-xl text-right",
            hx_include="closest form",
            oninput=f"dbRecalcGrams('{display_id}','{select_id}','{grams_id}')",
            onclick="this.select()",
            **post,
        ),
        # Presentation only, not submitted: the server converts the value itself (§7.13).
        Input(type="hidden", id=grams_id, value=f"{grams:.6f}"),
        _pick(
            Select(
                *_unit_options(serving_g, "g"),
                id=select_id,
                name="amount_unit",
                data_display_id=display_id,
                data_grams_id=grams_id,
                data_persist_key=f"cart_unit_{item_key}",
                data_inline_select="true",
                aria_label=f"Unit of {name}",
                cls=_OVERLAY_SELECT_CLS,
                onchange=f"dbRecalcDisplayFromGrams('{display_id}','{select_id}','{grams_id}')",
            ),
            "serving",
            text_cls="text-[15px] font-semibold shrink-0",
        ),
        Span(f"{grams:.0f} g", cls="text-[12.5px] text-muted whitespace-nowrap"),
    )


def recipe_group_summary(items) -> str:
    """The line under a base recipe's name: how many ingredients and, as a loose
    ingredient shows it (`_preparation_summary`), its timing. It is set in
    `Adjust` for all of them, so it is shown when they share it."""
    count = len(items)
    parts = [f"Base recipe · {count} ingredient{'s' if count != 1 else ''}"]
    offsets = {item["sample"].offset_minutes for item in items}
    if len(offsets) == 1 and (offset := offsets.pop()):
        parts.append(f"{int(offset):+d} min")
    return " · ".join(parts)


def RecipeGroupRow(event, plate, name: str, items, plate_labels, preparation, prefs=SHOW_ALL):
    """A base recipe in a plate as one row (frontend §9.5): its name, how many
    ingredients, its grams (changing them scales every ingredient), its carbs,
    `From` for all of them and `Adjust`. Its preparation to confirm is inside
    `Adjust`."""
    anchor_id = int(items[0]["sample"].id)
    item_key = f"group_{plate.id}_{anchor_id}"
    modal_id = f"recipe_group_settings_{item_key}"
    confirm_id = f"delete_group_confirm_{item_key}"
    card_target = f"#cart_card_event_{event.id}"
    grams = sum(float(item["total_amount_g"] or 0.0) for item in items)
    carbs = sum(_portion_macro(item["sample"], "carbs") for item in items)
    method = _group_amount_method(items)
    method_id = f"group_amount_method_{item_key}"
    count = len(items)
    serving_g = group_serving_g([item["sample"] for item in items])
    return Div(
        Div(
            Div(
                Div(name, cls="text-[15px] font-bold leading-snug"),
                Span(
                    recipe_group_summary(items),
                    cls="text-[12.5px] text-muted",
                ),
                cls="flex flex-col min-w-0 flex-1",
            ),
            _trash_button("Delete recipe", open_modal_js(confirm_id)),
            cls="flex items-start gap-0.5",
        ),
        Form(
            *_group_amount_controls(name, anchor_id, item_key, grams, serving_g, card_target),
            Span(f"{carbs:.1f} g carbs", cls="text-[12.5px] text-muted whitespace-nowrap"),
            Button(
                "Adjust",
                type="button",
                aria_label=f"Adjust {name}",
                cls="ml-auto self-center shrink-0 text-[13px] font-semibold text-ink underline decoration-line underline-offset-4 bg-transparent border-0 py-1 pl-1 cursor-pointer",
                onclick=open_modal_js(modal_id),
            ),
            onsubmit="return false;",
            cls="flex items-baseline gap-1.5 pr-1",
        ),
        None
        if not prefs.shows(LoggingField.AMOUNT_METHOD, method)
        else Div(
            Label("From", cls="text-[12.5px] text-muted shrink-0", **{"for": method_id}),
            GuideHelpButton("amount_method", "Amount from"),
            _pick(
                Select(
                    Option(NOT_GIVEN_LABEL, value="", selected=method is None),
                    *[
                        Option(label, value=value.value, selected=value is method)
                        for value, label in AMOUNT_METHOD_LABELS.items()
                    ],
                    id=method_id,
                    name="value",
                    aria_label=f"How the amount of {name} was obtained",
                    data_inline_select="true",
                    cls=_OVERLAY_SELECT_CLS,
                    hx_post=f"/cart/portion/{anchor_id}/group/amount_method",
                    hx_trigger="change",
                    hx_target=card_target,
                    hx_swap="outerHTML",
                ),
                AMOUNT_METHOD_LABELS.get(method, NOT_GIVEN_LABEL) if method is not None else NOT_GIVEN_LABEL,
                text_cls="text-[13px] font-medium text-gray-700",
            ),
            cls="flex items-center gap-1.5 pt-1.5 border-t border-line-soft min-w-0",
        ),
        ConfirmActionModal(
            modal_id=confirm_id,
            title="Delete recipe",
            question=f"Delete {name} and its {count} ingredient{'s' if count != 1 else ''} from this meal?",
            yes_button=modal_confirm_button(
                "Yes",
                danger=True,
                hx_post=f"/cart/portion/{anchor_id}/group/delete",
                hx_target=card_target,
                hx_swap="outerHTML",
                onclick=close_modal_js(confirm_id),
            ),
        ),
        RecipeGroupModal(event, plate, name, items, plate_labels, preparation, anchor_id, modal_id, prefs),
        cls="bg-surface border border-line-soft rounded-2xl pl-3 pr-1.5 pt-3 pb-1.5 flex flex-col gap-2.5",
    )


def NotesSection(event):
    """
    Free-text note of the event, right above "Confirm meal".

    It saves itself when leaving the field (`change`), like the event name:
    there is no save button in the cart. The `maxlength` is a UX aid; the real
    limit is checked by the route, which returns 422 if it is exceeded,
    without truncating (§7.3, finding 44 of audit/audit_intake_event.md).
    """
    notes_id = f"event_notes_{event.id}"
    return Form(
        Label("Notes", **{"for": notes_id}, style=_SR_ONLY_STYLE),
        Input(
            type="text",
            id=notes_id,
            name="notes",
            value=event.notes or "",
            maxlength=str(INTAKE_EVENT_NOTES_MAX_LENGTH),
            placeholder="Add a note for this meal…",
            aria_label="Meal notes",
            cls="inline_note text-sm",
            hx_post=f"/cart/event/{event.id}/notes",
            hx_trigger="change",
            hx_target=f"#cart_card_event_{event.id}",
            hx_swap="outerHTML",
            onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}",
            onchange="this.blur();",
        ),
        cls="flex flex-col gap-1 w-full",
    )


def eaten_draft_key(event_id: int) -> str:
    """Key of the browser draft of the eaten fields of a meal (frontend §7.14). The
    same prefix is in static/js/fridge.js, which clears it when the meal is confirmed."""
    return f"cart_eaten_{event_id}"


def _EatenRow(plate_id: int, label: str, with_help: bool = False, weighed: bool = True):
    """How much of one plate was eaten: empty is all of it, in % by default
    (measurement_conventions.md §4.4, decision 2026-11-07). The value and the unit
    (a pair of radios) are named after the plate: a draft is kept by field name
    (static/js/form_drafts.js), so each plate needs its own. Without `weighed`
    (amounts left out of the user's list, frontend §9.27) there is no
    `Weighed` pill and nothing is said about how it was obtained."""
    value_id = f"ingested_value_{plate_id}"
    return Div(
        Input(type="hidden", name="plate_id", value=str(plate_id)),
        Label(label, cls="text-[15px] text-muted shrink-0 max-w-[40%] truncate", **{"for": value_id}),
        # One `?` for the whole section, on its first row (frontend §9.12).
        GuideHelpButton("eaten", "Eaten") if with_help else None,
        Input(
            type="text",
            id=value_id,
            inputmode="decimal",
            name=f"ingested_value_{plate_id}",
            aria_label=f"Eaten of {label}",
            placeholder="All of it",
            cls=f"{_QUIET_NUMBER_CLS} flex-1 min-w-0 text-lg",
        ),
        # The units come from the central enum the route validates: no loose
        # literals here (§4.3 of code_conventions.md; finding 47).
        Div(
            *[
                PillRadio(
                    f"ingested_unit_{plate_id}", unit.value, unit.value, unit is AmountInputUnit.PERCENT, compact=True
                )
                for unit in (AmountInputUnit.PERCENT, AmountInputUnit.GRAMS)
            ],
            role="radiogroup",
            aria_label=f"Unit of what was eaten of {label}",
            cls="flex items-center gap-1 shrink-0",
        ),
        # How the part eaten was obtained: by eye unless marked (study §6.3).
        None
        if not weighed
        else Label(
            Input(
                type="checkbox",
                name=f"eaten_method_{plate_id}",
                value=FractionMethod.WEIGHED.value,
                aria_label=f"What was eaten of {label} was weighed",
                cls="peer sr-only",
            ),
            Span("Weighed", cls=f"inline-flex px-2 py-1 text-xs {_PILL_CHOICE_CLS}"),
            title="Both the plate and what you ate were weighed. Unmarked: by eye.",
            cls="cursor-pointer shrink-0",
        ),
        cls="flex items-center gap-2",
    )


def _EatenAllRow(event_id: int):
    """What was eaten of the whole meal, in %: it writes the same share in every
    plate (static/js/cart_eaten.js). It has no name, so it is neither sent nor kept
    in the draft: the plates are the data, and it shows their share when it is the
    same in all of them (frontend_conventions.md §7.14)."""
    field_id = f"eaten_all_{event_id}"
    return Div(
        Label("Eaten · Whole meal", cls="text-[15px] font-semibold text-ink shrink-0", **{"for": field_id}),
        GuideHelpButton("eaten", "Eaten"),
        Input(
            type="text",
            id=field_id,
            name="",  # FastHTML would name it after its id
            inputmode="decimal",
            autocomplete="off",
            placeholder="All of it",
            data_eaten_all="",
            cls=f"{_QUIET_NUMBER_CLS} flex-1 min-w-0 text-lg",
        ),
        Span("%", cls="text-sm text-muted shrink-0"),
        cls="flex items-center gap-2",
    )


def ConfirmSection(event, eaten_plates: list[tuple[int, str]], prefs=SHOW_ALL):
    """What was eaten of each plate with ingredients, `(plate_id, shown name)`, and
    the button. With one plate it reads just `Eaten`; with several, a first row
    sets the same share in all of them. A plate not eaten whole opens
    the leftovers pop-up before confirming (frontend_conventions.md §7.14). What is
    typed is a draft kept in this browser until the meal is confirmed."""
    single = len(eaten_plates) == 1
    return Form(
        None if single else _EatenAllRow(event.id),
        *[
            _EatenRow(
                plate_id,
                "Eaten" if single else f"Eaten · {label}",
                with_help=single and index == 0,
                weighed=prefs.shows(LoggingField.AMOUNT_METHOD),
            )
            for index, (plate_id, label) in enumerate(eaten_plates)
        ],
        Button(
            "Confirm meal",
            type="button",
            cls="web_button web_button_primary w-full px-4 py-3 rounded-2xl",
            hx_post=f"/cart/event/{event.id}/confirm",
            hx_include="closest form",
            hx_target=f"#cart_card_event_{event.id}",
            hx_swap="outerHTML",
        ),
        data_draft_key=eaten_draft_key(event.id),
        data_draft_done_event="mealConfirmed",
        onsubmit="return false;",
        cls="flex flex-col gap-3",
    )


def DeleteMealModal(event):
    confirm_id = f"delete_meal_confirm_{event.id}"
    if is_eaten(event):
        # An eaten meal is archived and the history goes back to its day (§9.14).
        return ConfirmActionModal(
            modal_id=confirm_id,
            title="Delete meal",
            question="Remove this meal from your history?",
            yes_button=modal_confirm_button(
                "Yes",
                danger=True,
                hx_post=f"/cart/event/{event.id}/archive",
                hx_swap="none",
                onclick=close_modal_js(confirm_id),
                **{
                    "hx-on::after-request": (
                        f"if (event.detail.successful) dbBack('/history?day={event_local_day(event).isoformat()}');"
                    )
                },
            ),
        )
    delete_attrs = dict(
        hx_post=f"/cart/event/{event.id}/delete",
        hx_target=f"#cart_card_event_{event.id}",
        hx_swap="outerHTML",
        onclick=close_modal_js(confirm_id),
    )
    if carries_injection(event):
        # Its injection is not saved until the meal is confirmed: asked, so that
        # a dose already given is not lost with the meal (§9.5).
        dose = f"injection of {units_text(event.insulin_units)} U" if event.insulin_units is not None else "injection"
        return ConfirmActionModal(
            modal_id=confirm_id,
            title="Delete meal",
            question=f"This meal has an {dose}. Keep the injection, without a meal?",
            yes_button=modal_confirm_button(
                "Keep injection", hx_vals='{"keep_injection": "true"}', **delete_attrs
            ),
            no_button=modal_confirm_button("Delete both", danger=True, **delete_attrs),
        )
    return ConfirmActionModal(
        modal_id=confirm_id,
        title="Delete meal",
        question="Are you sure you want to delete this meal?",
        yes_button=modal_confirm_button(
            "Yes",
            danger=True,
            **delete_attrs,
        ),
    )


def InjectionZoneModal(event):
    modal_id = f"injection_zone_modal_{event.id}"
    return ModalLayer(
        P("Injection zone", cls="text-lg font-semibold"),
        Form(
            InjectionZonePicker(event.injection_zone),
            modal_confirm_button(
                "OK",
                cls="ml-auto",
                hx_post=f"/cart/event/{event.id}/injection_zone",
                hx_include="closest form",
                hx_target=f"#cart_card_event_{event.id}",
                hx_swap="outerHTML",
                # With no zone marked, OK saves the zone as cleared.
                onclick=close_modal_js(modal_id),
            ),
            cls="w-full flex flex-col items-end gap-3",
        ),
        modal_id=modal_id,
        card_cls="gap-3",
    )


def _toggle_row(label: str, hint: str, control, extra=None):
    return Div(
        Div(
            P(label, cls="text-[15px] font-semibold text-ink"),
            P(hint, cls="text-[12.5px] text-muted"),
            cls="flex flex-col min-w-0 flex-1",
        ),
        extra,
        control,
        cls="flex items-center gap-3",
    )


def _bolus_row(event, rapid_pens, zone_label: str, card_target: str):
    """Dose, zone and pen of the meal's bolus, as a sentence: "4 U in abdomen ⌄
    with NovoRapid ⌄" (frontend_conventions.md §9.5, §9.9). Each saves on its own
    when it changes, like the rest of the cart; the zone opens its map."""
    pen_ids = {pen.id for pen in rapid_pens}
    selected_pen = event.insulin_pen_id if event.insulin_pen_id in pen_ids else None
    pen_text = next((pen_label(pen) for pen in rapid_pens if pen.id == selected_pen), "Choose pen")
    chosen_zone = event.injection_zone is not None
    missing = [
        name
        for name, given in (
            ("dose", event.insulin_units is not None),
            ("zone", chosen_zone),
            ("pen", selected_pen is not None),
        )
        if not given
    ]
    sentence = Div(
        Input(
            type="text",
            name="insulin_units",
            inputmode="decimal",
            pattern="[0-9]+([\\.,][0-9]+)?",
            # Empty, a faint "0.0" says there is a dose to write (§9.5).
            placeholder="0.0",
            value=units_text(event.insulin_units) if event.insulin_units is not None else "",
            aria_label="Dose in units",
            title="Dose in units",
            cls=f"{_QUIET_NUMBER_CLS} w-11 text-[17px] text-center"
            + ("" if event.insulin_units is not None else " bolus_blank"),
            hx_post=f"/cart/event/{event.id}/insulin_units",
            hx_trigger="change",
            hx_target=card_target,
            hx_swap="outerHTML",
            onclick="this.select()",
        ),
        Span("U in", cls="text-muted"),
        Button(
            Span(zone_label, cls="font-semibold" if chosen_zone else "font-semibold text-warning"),
            _chevron(),
            type="button",
            aria_label="Injection zone",
            cls="inline_pick inline-flex items-center gap-1 bg-transparent border-0 p-0 cursor-pointer text-ink",
            onclick=_open_injection_modal_js(f"injection_zone_modal_{event.id}"),
        ),
        Span("with", cls="text-muted"),
        _pick(
            PenSelect(
                rapid_pens,
                selected_pen,
                select_id=f"insulin_pen_{event.id}",
                only_type=InsulinType.RAPID,
                data_inline_select="true",
                cls=_OVERLAY_SELECT_CLS,
                hx_post=f"/cart/event/{event.id}/insulin_pen",
                # `+ New pen` opens the pop-up instead of saving (static/js/insulin_pens.js).
                hx_trigger="change[this.value!=='new']",
                hx_target=card_target,
                hx_swap="outerHTML",
            ),
            pen_text,
            quiet=False,
            text_cls="font-semibold" if selected_pen else "font-semibold text-warning",
        ),
        cls="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-[15px]",
    )
    # Not a tinted box: a rule on its left, like a plate's rail, in `warning`
    # while something is missing and in ink once it is complete; the missing
    # parts are named beside the title (frontend_conventions.md §9.5).
    status = (
        P(f"Missing {', '.join(missing)}", cls="text-[12.5px] font-semibold text-warning")
        if missing
        else P("✓ Done", cls="text-[12.5px] font-semibold text-muted")
    )
    return Div(
        Div(
            P("Bolus", cls="text-[15px] font-bold text-ink"),
            status,
            cls="flex items-baseline justify-between gap-2",
        ),
        sentence,
        data_bolus_panel="missing" if missing else "ready",
        cls="flex flex-col gap-1.5 pl-3.5 py-0.5 border-l-[3px] "
        + ("border-warning" if missing else "border-ink"),
    )


def _eaten_text(fraction: float | None) -> str:
    if fraction is None:
        return "Not recorded"
    # Above 100 % is a dish repeated (measurement §4.4).
    return "All" if abs(fraction - 1.0) < 0.001 else f"{fraction * 100:.0f} %"


def RoughSummary(event):
    """In place of the macros while an eaten meal has no food (§9.14): its rough
    guess, never a 0, and the way to its foods."""
    carbs = "?" if event.rough_carbs is None else f"{event.rough_carbs:g}"
    return Div(
        Span("Carbs, rough guess", cls="text-xs font-semibold text-muted"),
        P(
            f"≈ {carbs}",
            Span("g", cls="ml-1 text-base font-bold"),
            cls="text-4xl font-extrabold leading-none text-ink tabular-nums",
        ),
        P("Add its foods and the app works out the rest.", cls="text-sm text-muted"),
        modal_confirm_button(
            "+ Add food",
            cls="w-full mt-1.5 min-h-11",
            hx_get=f"/food?eaten_meal={event.id}",
            hx_target="#main_content",
            hx_push_url="/food",
        ),
        cls="flex flex-col gap-1.5 pt-3 border-t-[5px] border-ink",
    )


def AfterMealSection(event, plates, plate_labels, eating_out_toggle, injections=(), doses=(), *, show_notes=True):
    """The end of an eaten meal's card (frontend_conventions.md §9.14): what
    was eaten of each plate, read only, its injections, `Eating out` and notes.
    `doses`: the rapid ones joined to it (study §4.7); `injections`, the ones
    logged with it, which give the zone and the ones that are not rapid."""
    zones = {shot.id: shot.injection_zone for shot in injections}
    joined = {dose.app_id for dose in doses}
    eaten_rows = [
        Div(
            Span(plate_labels[plate.id], cls="text-sm text-gray-800 truncate"),
            Span(_eaten_text(plate.eaten_fraction), cls="text-sm text-gray-600 tabular-nums shrink-0"),
            cls="flex items-center justify-between gap-2",
        )
        for plate in plates
    ]
    # Each injection opens its edit pop-up (§9.14), in the page's slot.
    shot_rows = [
        Button(
            Span(
                f"{to_local(shot.shot_time):%H:%M} · {'Rapid' if shot.insulin_type is InsulinType.RAPID else 'Basal'}",
                cls="text-sm text-gray-800",
            ),
            Span(
                " · ".join(
                    part
                    for part in (
                        f"{shot.units:g} U" if shot.units is not None else "Units not given",
                        injection_zone_label(shot.injection_zone) if shot.injection_zone else "",
                    )
                    if part
                ),
                cls="text-sm text-gray-600 tabular-nums",
            ),
            type="button",
            aria_label=f"Edit the injection at {to_local(shot.shot_time):%H:%M}",
            cls="w-full flex items-center justify-between gap-2 text-left cursor-pointer",
            **record_open_attrs(injection_edit_url(shot.id)),
        )
        for shot in injections
        if shot.id not in joined
    ]
    shot_rows += [
        DoseLine(dose, injection_zone_label(zones[dose.app_id]) if zones.get(dose.app_id) else "") for dose in doses
    ]
    return Div(
        P("After the meal", cls="web_section_label"),
        Div(P("Eaten", cls="text-xs text-gray-600"), *eaten_rows, cls="flex flex-col gap-1") if eaten_rows else None,
        Div(
            P("Insulin", cls="text-xs text-gray-600"),
            *(shot_rows or [P("No injection for this meal", cls="text-sm text-gray-500")]),
            cls="flex flex-col gap-1",
        ),
        eating_out_toggle,
        NotesSection(event) if show_notes else None,
        cls="flex flex-col gap-3 pt-4 border-t border-line-soft",
    )


def CartCard(
    event,
    portions,
    plates=(),
    rapid_pens=(),
    preparation=None,
    injections=(),
    doses=(),
    prefs=SHOW_ALL,
    splashes=(),
):
    """One planned meal, read from top to bottom in the order it is used:
    what it is, what it has, the details that matter before eating, and the
    confirmation (frontend_conventions.md §7.1). An eaten meal, opened from the
    history, ends with what happened after it instead (§9.14).

    `prefs` is the user's field list (frontend §9.27): a field left out of it
    and without a value is drawn under the card's `More detail`, folded.
    `splashes` are the user's splash buttons (list_splash_buttons), drawn on
    every plate."""
    plates = list(plates)
    portions_by_plate = _portions_by_plate(portions)
    # The visible names are resolved once: each plate needs them for its
    # header and every row needs them for the `Move` selector.
    plate_labels = {
        plate.id: plate_display_name(plate, portions_by_plate.get(plate.id, []))
        for plate in plates
    }
    eating_out_id = f"eating_out_{event.id}"
    insulin_dose_id = f"insulin_dose_{event.id}"
    card_target = f"#cart_card_event_{event.id}"
    zone_label = injection_zone_label(event.injection_zone).lower() if event.injection_zone else "choose zone"
    eaten = is_eaten(event)
    without_food = eaten and event.is_rough
    eating_out_toggle = _toggle_row(
        "Eating out",
        # NULL is "not said", never shown as an unticked "no" (frontend §6).
        "Not said yet" if event.eating_out is None else "Restaurant or someone else's kitchen",
        _checkbox(
            name="eating_out",
            checked=event.eating_out,
            hx_post=f"/cart/event/{event.id}/eating_out",
            input_id=eating_out_id,
            aria_label="Eating out",
            hx_target=card_target,
            hx_swap="outerHTML",
        ),
    )
    show_eating_out = prefs.shows(LoggingField.EATING_OUT, event.eating_out)
    show_notes = prefs.shows(LoggingField.NOTES, event.notes)
    plates_with_food = [p for p in plates if portions_by_plate.get(p.id)]
    # Always, with food: the whole meal as a recipe, also with one plate (§7.13,
    # decision of the user of 2026-11-29).
    save_meal = (
        _SaveRecipeButton(
            f"save_meal_recipe_confirm_{event.id}",
            _bookmark_icon(),
            "Save this whole meal as a recipe",
            event.name or next((plate_labels[p.id] for p in plates_with_food), ""),
            f"/cart/event/{event.id}/recipe",
            card_target,
            _ICON_BUTTON_CLS,
        )
        if plates_with_food and not eaten
        else ()
    )
    meal_end = EndControl(
        f"meal_end_{event.id}",
        event.ended_at,
        event.timezone_at_event,
        f"/cart/event/{event.id}/end",
        card_target,
        "Meal ended",
        "Meal",
    )

    def plate_end(index, plate):
        if index == len(plates) - 1:
            return meal_end
        return EndControl(
            f"plate_end_{plate.id}",
            plate.ended_at,
            event.timezone_at_event,
            f"/cart/plate/{plate.id}/end",
            card_target,
            "Plate ended",
            "Plate",
        )

    def shown_end(index, plate):
        ended_at = event.ended_at if index == len(plates) - 1 else plate.ended_at
        return plate_end(index, plate) if prefs.shows(LoggingField.END_TIME, ended_at) else None

    show_meal_end = prefs.shows(LoggingField.END_TIME, event.ended_at)
    # A second plate is drawn once there is one: it exists (frontend §9.27).
    show_add_plate = prefs.shows(LoggingField.PLATES) or len(plates) > 1
    add_plate = Button(
        "+ Add plate",
        type="button",
        aria_label="Add plate to this meal",
        cls="w-[calc(100%-2.5rem)] ml-10 px-2 py-2.5 rounded-2xl border-[1.5px] border-dashed border-line bg-transparent text-sm font-semibold text-gray-700 cursor-pointer hover:bg-control",
        hx_post=f"/cart/event/{event.id}/plate",
        hx_target=card_target,
        hx_swap="outerHTML",
    )
    folded = [
        None if show_eating_out else eating_out_toggle,
        None if show_notes else NotesSection(event),
        *[
            PlateOffsetRow(event, plate, card_target, f"When eaten · {plate_labels[plate.id]}")
            for plate in plates
            if not prefs.shows(LoggingField.OFFSET, plate.offset_minutes)
        ],
        *[
            plate_end(index, plate)
            for index, plate in enumerate(plates)
            if shown_end(index, plate) is None
        ],
        None if plates or show_meal_end or without_food else meal_end,
        None if show_add_plate or without_food else Button(
            "+ Add plate",
            type="button",
            aria_label="Add plate to this meal",
            cls="web_button px-3 py-1.5 text-sm self-start",
            hx_post=f"/cart/event/{event.id}/plate",
            hx_target=card_target,
            hx_swap="outerHTML",
        ),
    ]
    if without_food and not show_meal_end:
        folded.append(meal_end)
    more_detail = MoreDetail(
        *folded, cls="pt-3 border-t border-line-soft", id=f"more_detail_event_{event.id}", fold=prefs.folds
    )

    return Div(
        EventHeader(event, save_meal),
        DeleteMealModal(event),
        Div(
            RoughSummary(event) if without_food else MacrosSummary(event, portions),
            id=f"macros_summary_event_{event.id}",
        ),
        # Without food there are no plates: the first one brings its own (§9.14).
        (Div(meal_end, cls="pt-4 border-t-2 border-ink") if show_meal_end else None)
        if without_food
        else Div(
            P("Plates", cls="web_section_label"),
            *[
                PlateBlock(
                    event,
                    plate,
                    portions_by_plate.get(plate.id, []),
                    plates,
                    plate_labels,
                    preparation,
                    number=index + 1,
                    end=shown_end(index, plate),
                    prefs=prefs,
                    splashes=splashes,
                )
                for index, plate in enumerate(plates)
            ],
            # A meal without plates still has its end.
            None if plates or not show_meal_end else meal_end,
            add_plate if show_add_plate else None,
            # A line between the meal's head (name, time, macros) and its plates
            # (frontend §9.5, decision of the user of 2026-11-29).
            cls="flex flex-col gap-2 pt-4 border-t-2 border-ink",
        ),
        AfterMealSection(
            event,
            plates,
            plate_labels,
            eating_out_toggle if show_eating_out else None,
            injections,
            doses,
            show_notes=show_notes,
        )
        if eaten
        else Div(
            P("Before you confirm", cls="web_section_label"),
            eating_out_toggle if show_eating_out else None,
            _toggle_row(
                "Insulin",
                "You injected for this meal",
                _checkbox(
                    name="insulin_dose",
                    checked=event.insulin_dose,
                    hx_post=f"/cart/event/{event.id}/insulin_dose",
                    input_id=insulin_dose_id,
                    aria_label="Insulin",
                    hx_target=card_target,
                    hx_swap="outerHTML",
                ),
            ),
            _bolus_row(event, rapid_pens, zone_label, card_target) if event.insulin_dose else "",
            NotesSection(event) if show_notes else None,
            cls="flex flex-col gap-3",
        ),
        more_detail,
        None if eaten else InjectionZoneModal(event),
        None
        if eaten
        else Div(
            ConfirmSection(event, [(plate.id, plate_labels[plate.id]) for plate in plates_with_food], prefs),
            cls="pt-3 border-t-[5px] border-ink",
        ),
        id=f"cart_card_event_{event.id}",
        cls="""
            web_container px-[18px] pt-5 pb-[18px] rounded-3xl
            md:w-md lg:w-md w-[90vw]
            flex flex-col gap-5
            mx-auto
            transition-[width,margin,padding] duration-150
        """,
    )


