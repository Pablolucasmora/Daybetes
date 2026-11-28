import json

from fasthtml.common import *

from DayBetes_food.components.cart.cart_shared import (
    CHECKBOX_CLS,
    MACRO_KEYS,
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
from DayBetes_food.components.food.food_shared import AMOUNT_METHOD_LABELS, NOT_GIVEN_LABEL, STORAGE_LABELS
from DayBetes_food.components.guide import GuideHelpButton
from DayBetes_food.components.preparation import PreparationToConfirm
from DayBetes_food.components.insulin_pen import PenSelect, units_text
from DayBetes_food.components.injection_zone import (
    BASE_INJECTION_ZONE_IMAGE,
    INJECTION_ZONE_IMAGE_BY_ZONE,
    injection_zone_image,
    injection_zone_label,
    asset_busted,
)
from DayBetes_food.domain.constants import (
    AmountInputUnit,
    ConservationMethod,
    FractionMethod,
    CookingMethod,
    FoodPhysicalState,
    InjectionZone,
    InsulinType,
    IntakeEventState,
    KeepPartMode,
    MealType,
    PortionOrigin,
    Ripeness,
    StorageLocation,
)
from DayBetes_food.domain.portion_detail import ripeness_applies
from DayBetes_food.domain.recipe import RECIPE_NAME_MAX_LENGTH
from DayBetes_food.domain.intake_event import (
    INTAKE_EVENT_NAME_MAX_LENGTH,
    INTAKE_EVENT_NOTES_MAX_LENGTH,
)
from DayBetes_food.domain.intake_plate import (
    INTAKE_PLATE_NAME_MAX_LENGTH,
    plate_label,
    eaten_time_text,
    ended_time_text,
)
from DayBetes_food.components.modal import (
    close_modal_js,
    ConfirmActionModal,
    modal_confirm_button,
    modal_secondary_button,
    ModalLayer,
    open_modal_js,
)
from DayBetes_food.domain.history import event_day as event_local_day
from DayBetes_food.time_utils import local_now, to_local


def _check_icon():
    return Span(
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
    )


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
    """How the amount of a portion was obtained (U2, study_conventions.md §6.3).

    A native select shows its own new state, so the route only repaints the
    event's macros summary (amount_confidence, 9.5). The empty option is
    "not given" and is a state of its own (frontend_conventions.md 6).
    """
    current = portion.amount_method
    return Select(
        Option(NOT_GIVEN_LABEL, value="", selected=current is None),
        *[
            Option(label, value=method.value, selected=method is current)
            for method, label in AMOUNT_METHOD_LABELS.items()
        ],
        id=amount_method_select_id(portion.id),
        name="value",
        aria_label=f"How the amount of {ingredient_name} was obtained",
        cls=f"{_FIELD_CLS} min-w-0",
        hx_post=f"/cart/portion/{portion.id}/amount_method",
        hx_trigger="change",
        hx_target=f"#macros_summary_event_{event_id}",
        hx_swap="outerHTML",
    )


def _open_injection_modal_js(modal_id: str) -> str:
    return (
        f"const m=document.getElementById('{modal_id}');"
        "if(!m) return;"
        "const img=m.querySelector('[data-injection-image]');"
        "const hidden=m.querySelector('[data-injection-zone-input]');"
        "if(img){"
        "const base=img.getAttribute('data-base-img')||'/images/content/injection_zones/injection_zones.webp';"
        "const zone=hidden&&hidden.value?hidden.value:'';"
        "const zoneBtn=zone?m.querySelector(\"[data-zone='\"+zone+\"']\"):null;"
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
_PILL_FIELD_CLS = "web_input border border-line rounded-full px-3 py-1.5 text-sm"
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
            w-9 h-9 shrink-0 rounded-xl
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


def EventHeader(event):
    """Name of the meal with its delete button, then when and what kind of
    meal it is, as small pills."""
    meal_time = to_local(event.meal_time) or local_now()
    event_name_id = f"event_name_{event.id}"
    meal_hour_id = f"meal_hour_{event.id}"
    meal_date_id = f"meal_date_{event.id}"
    meal_type_id = f"meal_type_{event.id}"
    card_target = f"#cart_card_event_{event.id}"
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
                    placeholder=f"Intake event #{event.id}",
                    aria_label="Event name",
                    cls="""
                        w-full font-bold text-xl text-black
                        px-0 py-0 border-0 rounded-none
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
            _trash_button("Delete meal", open_modal_js(f"delete_meal_confirm_{event.id}")),
            cls="flex items-center gap-2",
        ),
        Div(
            Form(
                Input(
                    type="time",
                    id=meal_hour_id,
                    value=meal_time.strftime("%H:%M"),
                    name="meal_hour",
                    aria_label="Meal time",
                    cls=_PILL_FIELD_CLS,
                    hx_post=f"/cart/event/{event.id}/meal_hour",
                    hx_trigger="blur",
                    hx_include="closest form",
                    hx_target=card_target if is_eaten(event) else "#cart_events_list",
                    hx_swap="outerHTML",
                ),
                Button(
                    meal_time.strftime("%b %d"),
                    type="button",
                    aria_label="Change the meal date",
                    cls=f"{_SOFT_BUTTON_CLS} rounded-full px-3 py-1.5",
                    onclick=f"document.getElementById('meal_date_wrap_{event.id}').classList.toggle('hidden');",
                ),
                Div(
                    Label("Meal date", cls="text-xs text-gray-600", **{"for": meal_date_id}),
                    Input(
                        type="date",
                        id=meal_date_id,
                        value=meal_time.strftime("%Y-%m-%d"),
                        name="meal_date",
                        aria_label="Meal date",
                        cls=_PILL_FIELD_CLS,
                        hx_post=f"/cart/event/{event.id}/meal_hour",
                        hx_trigger="change",
                        hx_include="closest form",
                        hx_target=card_target if is_eaten(event) else "#cart_events_list",
                        hx_swap="outerHTML",
                    ),
                    id=f"meal_date_wrap_{event.id}",
                    cls="hidden w-full flex items-center gap-2",
                ),
                cls="flex flex-wrap items-center gap-2",
            ),
            Form(
                Label("Meal type", **{"for": meal_type_id}, style=_SR_ONLY_STYLE),
                Select(
                    # Explicit placeholder for the "not chosen" state: without it,
                    # an event.meal_type of None would leave the <select> with no
                    # <option selected>, and the browser marks the first option as
                    # chosen even though the database has NULL — the user would
                    # confirm believing in a meal_type that was never saved (§7.14
                    # of code_conventions.md, decision 2026-09-11). It should never
                    # show except for time-slot gaps or an event created before this fix.
                    Option("— Meal type —", value="", selected=(event.meal_type is None), disabled=True),
                    *[Option(meal_type.value, value=meal_type.value, selected=(event.meal_type is meal_type)) for meal_type in MealType],
                    id=meal_type_id,
                    name="meal_type",
                    aria_label="Meal type",
                    cls=_PILL_FIELD_CLS,
                    hx_post=f"/cart/event/{event.id}/meal_type",
                    hx_trigger="change",
                    hx_target=card_target,
                    hx_swap="outerHTML",
                    onchange="this.blur();",
                ),
            ),
            cls="flex flex-wrap items-center gap-2",
        ),
        cls="flex flex-col gap-2",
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


def MacrosSummary(event, portions, compact: bool = False):
    """The meal's macros. The full summary shows what was served and, under it,
    what is going to be eaten: the served totals of each plate scaled in the
    browser by its `Eaten` field, before confirming (frontend_conventions.md
    §7.14). Nothing of it is stored; coverage and the colours stay on the
    served amounts."""
    total_amount = sum(portion_intake_amount(p) for p in portions)
    inferred_metrics = calculate_macro_summary_metrics(portions)
    total_calories = sum(_portion_calories(portion) for portion in portions)

    amount_confidence = event.amount_confidence
    if amount_confidence is None:
        amount_confidence = inferred_metrics["amount_confidence"]
    # Depends on the food, so it is always live (measurement §6.9.4).
    quality_confidence = inferred_metrics["quality_confidence"]

    compact_keys = {"carbs", "proteins", "fats", "fiber"}
    pills = []
    pill_cls = (
        "rounded-md px-1.5 py-1 text-[10px] leading-tight flex justify-between gap-1.5"
        if compact
        else "rounded-md px-2 py-1 text-xs md:rounded-lg md:px-3 md:py-2 md:text-sm flex justify-between gap-2"
    )
    for macro_key, label, coverage_key in MACRO_KEYS:
        if compact and macro_key not in compact_keys:
            continue
        total = sum(_portion_macro(portion, macro_key) for portion in portions)

        coverage = inferred_metrics[coverage_key]

        label_block = Span(label, cls="font-semibold")
        if not compact:
            label_block = Div(
                Span(label, cls="font-semibold"),
                Button(
                    "?",
                    type="button",
                    title=f"Coverage: {coverage * 100:.1f}%",
                    onclick=f"alert('Coverage: {coverage * 100:.1f}%');",
                    cls="""
                        rounded-full border border-current/50 bg-white/40
                        h-4 w-4 md:h-5 md:w-5
                        text-[10px] md:text-xs
                        p-0 leading-none cursor-pointer
                        flex items-center justify-center
                    """,
                ),
                cls="flex items-center gap-1"
            )

        pills.append(
            Div(
                label_block,
                Span(f"{total:.1f} g")
                if compact
                else Span(
                    Span(f"{total:.1f} g", data_eaten_value=macro_key),
                    # Shown only while something is left on a plate.
                    Span(f"of {total:.1f}", data_served_note="", cls="hidden text-[10px] md:text-xs opacity-75"),
                    cls="flex flex-col items-end leading-tight",
                ),
                style=(
                    f"background-color: {macro_color(coverage, amount_confidence, quality_confidence)}; "
                    f"color: {macro_text_color(coverage, amount_confidence, quality_confidence)};"
                ),
                title=(
                    f"Known {label.lower()} in "
                    f"{coverage * 100:.1f}% of ingredient amount | "
                    f"Strictly weighted confidence: {float(amount_confidence) * 100:.1f}% | "
                    f"Macros quality confidence: {float(quality_confidence) * 100:.1f}%"
                ),
                cls=pill_cls,
            )
        )

    header = (
        Span(f"Total: {total_amount:.1f} g | {total_calories:.0f} kcal", cls="text-[10px] text-gray-700 md:text-xs")
        if compact
        else Div(
            Div(
                H3("Meal macros", cls="font-semibold text-sm md:text-base"),
                Span(
                    f"Served: {total_amount:.1f} g | {total_calories:.0f} kcal",
                    cls="text-xs md:text-sm text-gray-700",
                ),
                cls="flex items-center justify-between gap-2",
            ),
            Span(
                Span("Eating: ", cls="font-semibold"),
                Span("", data_eaten_total=""),
                data_eaten_line="",
                cls="hidden self-end text-xs md:text-sm text-gray-900",
            ),
            cls="flex flex-col gap-0.5",
        )
    )

    eaten_attrs = (
        {}
        if compact
        else {
            "data_eaten_summary": str(event.id),
            "data_eaten_plates": json.dumps(_eaten_plate_totals(portions), separators=(",", ":")),
        }
    )
    return Div(
        header,
        Div(*pills, cls="grid grid-cols-2 md:grid-cols-2 gap-1" if compact else "grid grid-cols-2 gap-1 md:gap-2"),
        cls="flex flex-col gap-2",
        **eaten_attrs,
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
            ),
            Option(
                f"lb ({AmountInputUnit.LB.grams_factor:.2f}{base_unit})",
                value=AmountInputUnit.LB.value,
                data_factor=f"{AmountInputUnit.LB.grams_factor:.6f}",
                data_unit_label="lb",
            ),
            Option(
                f"oz ({AmountInputUnit.OZ.grams_factor:.2f}{base_unit})",
                value=AmountInputUnit.OZ.value,
                data_factor=f"{AmountInputUnit.OZ.grams_factor:.6f}",
                data_unit_label="oz",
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
        switch = dict(onclick=(
            f"var c=document.getElementById('{control_id}');c.dataset.mode='time';"
            f"document.getElementById('{minutes_id}').classList.add('hidden');"
            f"var t=document.getElementById('{time_id}');t.classList.remove('hidden');"
            f"document.getElementById('{control_id}_unit').textContent='';this.textContent='Min';t.focus();"
        ))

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
        Span(result, id=f"{control_id}_unit", cls="text-xs text-gray-600 whitespace-nowrap"),
        Button(
            # Names the form it switches to; the active one is the field itself.
            "Min" if is_time else "Time",
            type="button",
            aria_label="Switch between minutes and exact time",
            title="Switch between minutes and exact time",
            cls="px-2 py-1 rounded-lg border border-line text-xs text-gray-700 shrink-0 cursor-pointer",
            **switch,
        ),
        id=control_id,
        data_mode="time" if is_time else "minutes",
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
        Label(label, cls="text-xs text-gray-600", **{"for": time_id}),
        Input(
            type="time",
            id=time_id,
            name="ended_time",
            value=ended_time_text(ended_at, timezone_name),
            aria_label=f"{aria_name} end time",
            cls="web_input border border-line rounded-xl px-2 py-1.5 text-sm w-auto",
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
            cls=f"{_SOFT_BUTTON_CLS} px-3 py-1.5 text-xs font-semibold shrink-0",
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
        cls="px-3 py-2 rounded-xl text-xs font-semibold text-white shrink-0 cursor-pointer",
        style="background-color:#1d4ed8;border-color:#1d4ed8;",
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


def _MoveIngredientSelect(plate, plates, plate_labels, portion_id, item_key, ingredient_name, card_target):
    """`Move` selector: change the portion's plate (§7.5).

    The `+ New plate` option (value 0) creates the plate on the spot and
    moves the row into it. The current plate is left out of the list: moving
    to itself is not an action.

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
    options.append(Option("+ New plate", value="0"))

    return Div(
        Label("Plate", cls="text-xs text-gray-600 w-24 shrink-0", **{"for": move_id}),
        Select(
            *options,
            id=move_id,
            name="target_plate_id",
            aria_label=f"Move {ingredient_name} to another plate",
            cls=f"{_FIELD_CLS} flex-1 min-w-0",
            hx_post=f"/cart/portion/{portion_id}/move",
            hx_trigger="change",
            hx_target=card_target,
            hx_swap="outerHTML",
        ),
        cls="flex items-center gap-2"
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


def PlateHeader(event, plate, display_name, card_target, has_portions=False):
    """Header of a plate (§7.3): title, offset, `Apply all`, `Save as recipe`
    and delete.

    The title is edited like the event's (same control, autosave on blur).
    Clearing it returns the plate to its derived name, which is what is shown
    as the placeholder. `Save as recipe` only appears when the plate has
    ingredients: an empty plate has nothing to save (§7.13).
    """
    name_input_id = f"plate_name_{plate.id}"
    offset_input_id = f"plate_offset_{plate.id}"
    confirm_id = f"delete_plate_confirm_{plate.id}"

    return Div(
        Div(
            Form(
                Label(
                    "Plate name",
                    **{"for": name_input_id},
                    style="position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0;",
                ),
                Input(
                    type="text",
                    id=name_input_id,
                    name="name",
                    value=plate.name or "",
                    maxlength=str(INTAKE_PLATE_NAME_MAX_LENGTH),
                    placeholder=display_name,
                    aria_label="Plate name",
                    cls="""
                        w-full font-semibold text-black truncate
                        px-0 py-0 border-0 rounded-none
                        bg-transparent shadow-none
                        focus:outline-none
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
            _trash_button("Delete plate", open_modal_js(confirm_id)),
            cls="flex items-center gap-2",
        ),
        Div(
            Label("Offset", cls="text-xs text-gray-600", **{"for": f"{offset_input_id}_minutes"}),
            OffsetControl(
                event,
                offset_input_id,
                plate.offset_minutes,
                plate.eaten_at,
                f"/cart/plate/{plate.id}/offset",
                card_target,
                "Plate",
                "web_input border border-line rounded-xl px-2 py-1.5 w-16 text-sm",
            ),
            _ApplyAllButton(plate, offset_input_id, card_target),
            *(
                _SaveRecipeButton(
                    f"save_recipe_confirm_{plate.id}",
                    "Save as recipe",
                    "Save this plate as a recipe",
                    display_name,
                    f"/cart/plate/{plate.id}/recipe",
                    card_target,
                    f"{_SOFT_BUTTON_CLS} px-3 py-2 text-xs font-semibold shrink-0",
                )
                if has_portions and not is_eaten(event)
                else ()
            ),
            cls="flex items-center gap-2 flex-wrap",
        ),
        ConfirmActionModal(
            modal_id=confirm_id,
            title="Delete plate",
            question="Are you sure you want to delete this plate?",
            yes_button=modal_confirm_button(
                "Yes",
                danger=True,
                hx_post=f"/cart/plate/{plate.id}/delete",
                hx_target=card_target,
                hx_swap="outerHTML",
                onclick=close_modal_js(confirm_id),
            ),
        ),
        cls="flex flex-col gap-1.5"
    )


def PlateBlock(event, plate, plate_portions, plates, plate_labels, preparation=None, *, with_end=False):
    """A plate inside the event card: its header and its rows.

    The header is always drawn, also for a single unnamed plate (§7.2,
    decision 2026-10-10): the plate's offset and `Apply all` live there.
    `with_end` adds the plate's end at the bottom; the last plate has none,
    because it ends with its meal (§7.16).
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
        PlateHeader(event, plate, plate_labels[plate.id], card_target, has_portions=bool(plate_portions)),
        *[
            IngredientRow(
                event,
                plate,
                item,
                plates=plates,
                plate_labels=plate_labels,
                differences=_differences(item),
                to_confirm=(preparation or {}).get(int(item["sample"].id)),
            )
            for item in grouped
        ],
        EndControl(
            f"plate_end_{plate.id}",
            plate.ended_at,
            event.timezone_at_event,
            f"/cart/plate/{plate.id}/end",
            card_target,
            "Plate ended",
            "Plate",
        ) if with_end else "",
        # The history opens a meal at one of its plates (frontend §9.14).
        id=f"plate_block_{plate.id}",
        cls="flex flex-col gap-2 border border-line rounded-2xl p-2.5 bg-white/30 scroll-mt-24",
    )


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


def _KeepPartForm(portion_id: int, card_target: str, modal_id: str):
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
            hx_post=f"/cart/portion/{portion_id}/fridge",
            hx_include="closest form",
            hx_target=card_target,
            hx_swap="outerHTML",
            onclick=close_modal_js(modal_id),
        ),
        onsubmit="return false;",
        cls="group/keep flex flex-col gap-2",
    )


def IngredientSettingsModal(event, plate, sample, item_key, ingredient_name, plates, plate_labels, card_target):
    """Everything about an ingredient that is not its amount, in a pop-up:
    how it was prepared, how it was weighed, when it was eaten and its plate.

    It keeps the row short, and it is where a wrong or forgotten preparation
    is corrected from the cart. The ingredient's own offset is here; the
    plate's, with `Apply all`, is in the plate header (§7.4).
    """
    portion_id = int(sample.id)
    modal_id = f"ingredient_settings_{item_key}"
    offset_input_id = f"offset_input_{item_key}"
    shows_cooked_weight = sample.origin is PortionOrigin.CATALOG and (
        sample.source.cooking_factor is not None or sample.is_cooked_weight
    )
    return ModalLayer(
        Div(
            P(ingredient_name, cls="text-lg font-semibold leading-snug"),
            P("Fix anything that was set wrong.", cls="text-sm text-gray-600"),
            cls="flex flex-col gap-0.5",
        ),
        _settings_group(
            "Preparation",
            Form(
                Div(
                    _preparation_select("Cooking", "cooking", CookingMethod, sample.cooking, item_key),
                    _preparation_select("Final state", "final_state", FoodPhysicalState, sample.final_state, item_key),
                    _preparation_select("Conservation", "conservation", ConservationMethod, sample.conservation, item_key),
                    # Fruits of a meal only (study §6.3); saved with the rest of the preparation.
                    _preparation_select("Ripeness", "ripeness", Ripeness, sample.ripeness, item_key)
                    if ripeness_applies(sample.destination, sample.source.category)
                    else None,
                    cls="grid grid-cols-2 gap-2",
                ),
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
        ),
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
        ) if shows_cooked_weight else None,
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
        _settings_group(
            "Timing and plate",
            Div(
                Label("Offset", cls="text-xs text-gray-600 w-24 shrink-0", **{"for": f"{offset_input_id}_minutes"}),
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
            _MoveIngredientSelect(
                plate, plates, plate_labels or {}, portion_id, item_key, ingredient_name, card_target
            ),
        ),
        modal_secondary_button("Done", cls="w-full py-2.5", onclick=close_modal_js(modal_id)),
        modal_id=modal_id,
        card_cls="gap-3 max-h-[85vh] overflow-y-auto",
    )


def IngredientRow(event, plate, grouped_item, plates=(), plate_labels=None, differences=(), to_confirm=None):
    """Row of an ingredient inside a plate: its name, how it was prepared, its
    amount and `Strictly weighted`. The rest lives in
    `IngredientSettingsModal`, behind `Adjust` (frontend_conventions.md §7.1).
    `to_confirm` holds the values offered for each missing preparation field;
    with it, the row shows the preparation to confirm.
    """
    sample = grouped_item["sample"]
    portion_id = int(sample.id)
    unit_g = unit_amount(sample)
    unit_label = display_unit(sample)
    amount = float(grouped_item["total_amount_g"] or 0.0)
    if unit_g is not None:
        units_count = amount / unit_g if unit_g > 0 else 0.0
        side_label = "serving"
    else:
        # No serving: the selector offers grams and the amount is shown in grams.
        units_count = amount
        side_label = unit_label
    # The key carries the plate and the portion: each row needs its own ids.
    item_key = f"{plate.id}_{portion_id}"
    display_input_id = f"display_input_{item_key}"
    grams_input_id = f"grams_input_{item_key}"
    unit_select_id = f"unit_select_{item_key}"
    side_unit_id = f"side_unit_{item_key}"
    default_display = f"{units_count:.2f}".replace(".", ",")
    confirm_id = f"delete_food_confirm_{item_key}"
    ingredient_name = portion_name(sample)
    card_target = f"#cart_card_event_{event.id}"
    summary = _preparation_summary(sample)

    return Div(
        Div(
            Div(
                Div(ingredient_name, cls="font-semibold leading-snug"),
                Span(
                    " · ".join(f"{label}: {value or '—'}" for label, value in differences),
                    cls="text-[11px] text-amber-700",
                ) if differences else None,
                Span(
                    summary or "Preparation not set",
                    cls=f"text-xs {'text-gray-600' if summary else 'text-gray-400'}",
                ),
                cls="flex flex-col min-w-0 flex-1",
            ),
            Button(
                "Adjust",
                type="button",
                aria_label=f"Adjust {ingredient_name}",
                cls=f"{_SOFT_BUTTON_CLS} px-3 py-1.5 text-xs font-medium shrink-0",
                onclick=open_modal_js(f"ingredient_settings_{item_key}"),
            ),
            _trash_button("Delete food", open_modal_js(confirm_id)),
            cls="flex items-start gap-1.5",
        ),
        PreparationToConfirm(
            to_confirm,
            ingredient_name,
            hx_post=f"/cart/portion/{portion_id}/preparation/confirm",
            hx_target=card_target,
            dismiss_key=f"prep_dismissed_{portion_id}",
        )
        if to_confirm
        else None,
        Form(
            Input(
                type="text",
                inputmode="decimal",
                id=display_input_id,
                name="amount_value",
                value=default_display,
                aria_label=f"Amount for {ingredient_name}",
                cls=f"{_FIELD_CLS} w-20",
                hx_post=f"/cart/portion/{portion_id}/amount",
                hx_trigger="change",
                hx_include="closest form",
                hx_target=card_target,
                hx_swap="outerHTML",
                oninput=f"dbRecalcGrams('{display_input_id}','{unit_select_id}','{grams_input_id}')",
                onclick="this.select()",
            ),
            Span(side_label, id=side_unit_id, cls="text-xs text-gray-600"),
            # Presentation-only helper: it is not submitted (no name); the
            # server converts `amount_value` + `amount_unit` itself (§7.13).
            Input(type="hidden", id=grams_input_id, value=f"{amount:.6f}"),
            Select(
                *_unit_options(unit_g, unit_label),
                id=unit_select_id,
                name="amount_unit",
                data_display_id=display_input_id,
                data_grams_id=grams_input_id,
                data_side_unit_id=side_unit_id,
                data_persist_key=f"cart_unit_{item_key}",
                aria_label=f"Unit selector for {ingredient_name}",
                cls=f"{_FIELD_CLS} ml-auto min-w-0",
                onchange=f"dbRecalcDisplayFromGrams('{display_input_id}','{unit_select_id}','{grams_input_id}','{side_unit_id}')",
            ),
            cls="flex items-center gap-2",
        ),
        Div(
            Label("Amount from", cls="text-xs text-gray-600 shrink-0", **{"for": amount_method_select_id(portion_id)}),
            GuideHelpButton("amount_method", "Amount from"),
            PortionAmountMethodSelect(event.id, sample, ingredient_name),
            cls="flex items-center gap-2",
        ),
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
        IngredientSettingsModal(
            event, plate, sample, item_key, ingredient_name, plates, plate_labels, card_target
        ),
        cls="bg-white/70 border border-line-soft rounded-2xl p-3 flex flex-col gap-2",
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
        Label("Notes", cls="text-xs text-gray-600", **{"for": notes_id}),
        Input(
            type="text",
            id=notes_id,
            name="notes",
            value=event.notes or "",
            maxlength=str(INTAKE_EVENT_NOTES_MAX_LENGTH),
            placeholder="Add a note for this meal",
            aria_label="Meal notes",
            cls=f"{_FIELD_CLS} w-full",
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


def _EatenRow(plate_id: int, label: str, with_help: bool = False):
    """How much of one plate was eaten: empty is all of it, in % by default
    (measurement_conventions.md §4.4, decision 2026-11-07). The value and the unit
    (a pair of radios) are named after the plate: a draft is kept by field name
    (static/js/form_drafts.js), so each plate needs its own."""
    value_id = f"ingested_value_{plate_id}"
    return Div(
        Input(type="hidden", name="plate_id", value=str(plate_id)),
        Label(label, cls="text-xs text-gray-600 shrink-0 max-w-[40%] truncate", **{"for": value_id}),
        # One `?` for the whole section, on its first row (frontend §9.12).
        GuideHelpButton("eaten", "Eaten") if with_help else None,
        Input(
            type="text",
            id=value_id,
            inputmode="decimal",
            name=f"ingested_value_{plate_id}",
            aria_label=f"Eaten of {label}",
            placeholder="All of it",
            cls=f"{_FIELD_CLS} flex-1 min-w-0",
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
        Label(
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


def ConfirmSection(event, eaten_plates: list[tuple[int, str]]):
    """What was eaten of each plate with ingredients, `(plate_id, shown name)`, and
    the button. With one plate it reads just `Eaten`. A plate not eaten whole opens
    the leftovers pop-up before confirming (frontend_conventions.md §7.14). What is
    typed is a draft kept in this browser until the meal is confirmed."""
    single = len(eaten_plates) == 1
    return Form(
        *[
            _EatenRow(plate_id, "Eaten" if single else f"Eaten · {label}", with_help=index == 0)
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
    return ConfirmActionModal(
        modal_id=confirm_id,
        title="Delete meal",
        question="Are you sure you want to delete this meal?",
        yes_button=modal_confirm_button(
            "Yes",
            danger=True,
            hx_post=f"/cart/event/{event.id}/delete",
            hx_target=f"#cart_card_event_{event.id}",
            hx_swap="outerHTML",
            onclick=close_modal_js(confirm_id),
        ),
    )


def InjectionZoneModal(event):
    modal_id = f"injection_zone_modal_{event.id}"
    selected_zone = event.injection_zone
    base_image = asset_busted(BASE_INJECTION_ZONE_IMAGE)
    image = asset_busted(injection_zone_image(selected_zone))
    selector_js = (
        f"const mid='{modal_id}';"
        "const box=document.getElementById(mid);"
        "if(!box) return;"
        "const zone=this.getAttribute('data-zone')||'';"
        "const img=box.querySelector('[data-injection-image]');"
        "const hidden=box.querySelector('[data-injection-zone-input]');"
        "if(hidden){hidden.value=zone;}"
        "if(img){img.src=this.getAttribute('data-zone-img')||img.src;}"
        "box.querySelectorAll('[data-zone]').forEach(function(el){"
        "el.classList.remove('ring-2','ring-cyan-500','bg-cyan-50');"
        "});"
        "this.classList.add('ring-2','ring-cyan-500','bg-cyan-50');"
    )
    zone_buttons = [
        Button(
            injection_zone_label(zone),
            type="button",
            cls=(
                "web_button px-3 py-2 text-xs "
                + ("ring-2 ring-cyan-500 bg-cyan-50" if selected_zone is zone else "")
            ),
            **{
                "data-zone": zone.value,
                "data-zone-img": asset_busted(INJECTION_ZONE_IMAGE_BY_ZONE[zone]),
                "onclick": selector_js,
            },
        )
        for zone in InjectionZone
    ]

    return ModalLayer(
        P("Injection zone", cls="text-lg font-semibold"),
        Div(
            Img(
                src=image,
                alt="Injection zones map",
                # Not downloaded until its pop-up opens.
                loading="lazy",
                cls="w-full max-h-[38vh] md:max-h-[46vh] object-contain rounded-2xl border border-gray-200 bg-white",
                data_injection_image="true",
                data_base_img=base_image,
            ),
            cls="w-full",
        ),
        Div(*zone_buttons, cls="flex flex-wrap gap-2"),
        Form(
            Input(
                type="hidden",
                name="zone",
                value=(selected_zone.value if selected_zone else ""),
                data_injection_zone_input="true",
            ),
            modal_confirm_button(
                "OK",
                cls="ml-auto",
                hx_post=f"/cart/event/{event.id}/injection_zone",
                hx_include="closest form",
                hx_target=f"#cart_card_event_{event.id}",
                hx_swap="outerHTML",
                onclick=(
                    "const z=this.form?this.form.querySelector('[data-injection-zone-input]'):null;"
                    "if(!z||!z.value){alert('Select a zone first.');return false;}"
                    + close_modal_js(modal_id)
                ),
            ),
            cls="w-full flex items-center",
        ),
        modal_id=modal_id,
        card_cls="gap-3",
    )


def _toggle_row(label: str, hint: str, control, extra=None):
    return Div(
        Div(
            P(label, cls="text-sm font-medium text-gray-800"),
            P(hint, cls="text-xs text-gray-500"),
            cls="flex flex-col min-w-0 flex-1",
        ),
        extra,
        control,
        cls="flex items-center gap-3",
    )


def _bolus_row(event, rapid_pens, zone_label: str, card_target: str):
    """Zone, pen and dose of the meal's bolus, side by side (frontend_conventions.md
    §9.9). Each saves on its own when it changes, like the rest of the cart."""
    pen_ids = {pen.id for pen in rapid_pens}
    selected_pen = event.insulin_pen_id if event.insulin_pen_id in pen_ids else None
    return Div(
        Button(
            Img(src="/images/content/injection.svg", alt="", cls="w-4 h-4"),
            Span(zone_label),
            type="button",
            aria_label="Injection zone",
            cls=f"{_SOFT_BUTTON_CLS} px-3 py-1.5 text-xs flex items-center gap-1.5 shrink-0",
            onclick=_open_injection_modal_js(f"injection_zone_modal_{event.id}"),
        ),
        PenSelect(
            rapid_pens,
            selected_pen,
            select_id=f"insulin_pen_{event.id}",
            only_type=InsulinType.RAPID,
            cls=f"{_PILL_FIELD_CLS} min-w-0 flex-1 text-xs",
            hx_post=f"/cart/event/{event.id}/insulin_pen",
            # `+ New pen` opens the pop-up instead of saving (static/js/insulin_pens.js).
            hx_trigger="change[this.value!=='new']",
            hx_target=card_target,
            hx_swap="outerHTML",
        ),
        Input(
            type="text",
            name="insulin_units",
            inputmode="decimal",
            pattern="[0-9]+([\\.,][0-9]+)?",
            placeholder="U",
            value=units_text(event.insulin_units) if event.insulin_units is not None else "",
            aria_label="Dose in units",
            title="Dose in units",
            cls=f"{_PILL_FIELD_CLS} w-16 shrink-0 text-xs text-center",
            hx_post=f"/cart/event/{event.id}/insulin_units",
            hx_trigger="change",
            hx_target=card_target,
            hx_swap="outerHTML",
        ),
        cls="flex items-center gap-2",
    )


def _eaten_text(fraction: float | None) -> str:
    if fraction is None:
        return "Not recorded"
    return "All" if fraction >= 0.999 else f"{fraction * 100:.0f} %"


def AfterMealSection(event, plates, plate_labels, eating_out_toggle, injections=()):
    """The end of an eaten meal's card (frontend_conventions.md §9.14): what
    was eaten of each plate, read only, its injections, `Eating out` and notes."""
    eaten_rows = [
        Div(
            Span(plate_labels[plate.id], cls="text-sm text-gray-800 truncate"),
            Span(_eaten_text(plate.eaten_fraction), cls="text-sm text-gray-600 tabular-nums shrink-0"),
            cls="flex items-center justify-between gap-2",
        )
        for plate in plates
    ]
    shot_rows = [
        Div(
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
            cls="flex items-center justify-between gap-2",
        )
        for shot in injections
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
        NotesSection(event),
        cls="flex flex-col gap-3 pt-4 border-t border-line-soft",
    )


def CartCard(event, portions, plates=(), rapid_pens=(), preparation=None, injections=()):
    """One planned meal, read from top to bottom in the order it is used:
    what it is, what it has, the details that matter before eating, and the
    confirmation (frontend_conventions.md §7.1). An eaten meal, opened from the
    history, ends with what happened after it instead (§9.14)."""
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
    zone_label = injection_zone_label(event.injection_zone) if event.injection_zone else "Choose zone"
    eaten = is_eaten(event)
    eating_out_toggle = _toggle_row(
        "Eating out",
        "Restaurant or someone else's kitchen",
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
    return Div(
        EventHeader(event),
        DeleteMealModal(event),
        Div(
            MacrosSummary(event, portions),
            id=f"macros_summary_event_{event.id}",
        ),
        Div(
            P("Plates", cls="web_section_label"),
            *[
                PlateBlock(
                    event,
                    plate,
                    portions_by_plate.get(plate.id, []),
                    plates,
                    plate_labels,
                    preparation,
                    with_end=index < len(plates) - 1,
                )
                for index, plate in enumerate(plates)
            ],
            EndControl(
                f"meal_end_{event.id}",
                event.ended_at,
                event.timezone_at_event,
                f"/cart/event/{event.id}/end",
                card_target,
                "Meal ended",
                "Meal",
            ),
            Button(
                "+ Add plate",
                type="button",
                aria_label="Add plate to this meal",
                cls=f"{_SOFT_BUTTON_CLS} w-full px-2 py-2 text-sm border-dashed",
                hx_post=f"/cart/event/{event.id}/plate",
                hx_target=card_target,
                hx_swap="outerHTML",
            ),
            # With one plate its own button already saves the same thing (§7.13).
            *(
                _SaveRecipeButton(
                    f"save_meal_recipe_confirm_{event.id}",
                    "Save meal as recipe",
                    "Save this whole meal as a recipe",
                    event.name or next((plate_labels[p.id] for p in plates if portions_by_plate.get(p.id)), ""),
                    f"/cart/event/{event.id}/recipe",
                    card_target,
                    f"{_SOFT_BUTTON_CLS} w-full px-2 py-2 text-sm",
                )
                if sum(1 for p in plates if portions_by_plate.get(p.id)) >= 2 and not is_eaten(event)
                else ()
            ),
            cls="flex flex-col gap-2",
        ),
        AfterMealSection(event, plates, plate_labels, eating_out_toggle, injections)
        if eaten
        else Div(
            P("Before you confirm", cls="web_section_label"),
            eating_out_toggle,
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
            NotesSection(event),
            cls="flex flex-col gap-3 pt-4 border-t border-line-soft",
        ),
        None if eaten else InjectionZoneModal(event),
        None
        if eaten
        else Div(
            ConfirmSection(
                event, [(plate.id, plate_labels[plate.id]) for plate in plates if portions_by_plate.get(plate.id)]
            ),
            cls="pt-4 border-t border-line-soft",
        ),
        id=f"cart_card_event_{event.id}",
        cls="""
            web_container p-4 rounded-3xl
            md:w-md lg:w-md w-[90vw]
            flex flex-col gap-4
            mx-auto
            transition-[width,margin,padding] duration-150
        """,
    )


