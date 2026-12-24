"""Quick log pop-up: rescue, exercise and rough meal (frontend_conventions.md §9.6).

The pop-up is one `ModalLayer` whose body is requested from the server each
time it opens, so the date and time are those of that moment and the form
starts empty. Its lines are painted by the server too: the browser only
shows, hides and removes them, and moves the amount with the − / + buttons
(static/js/rescue.js).
"""

import json
from dataclasses import dataclass

from fasthtml.common import *

from DayBetes_food.components.modal import (
    MODAL_NAME_CLS,
    ModalLayer,
    close_modal_js,
    modal_confirm_button,
    modal_icon_button,
    modal_secondary_button,
)
from DayBetes_food.components.food.food_shared import amount_unit_option
from DayBetes_food.components.food.tags import SYSTEM_TAG_LABELS
from DayBetes_food.components.cart.cart_shared import CHECKBOX_CLS, check_icon
from DayBetes_food.components.guide import GuideHelpButton
from DayBetes_food.components.meal_types import MEAL_TYPE_LABELS
from DayBetes_food.components.insulin_pen import units_text
from DayBetes_food.components.logging_fields import MoreDetail
from DayBetes_food.domain.constants import AmountInputUnit, LoggingField, MealType, Ripeness, SystemTag
from DayBetes_food.domain.intake_event import SEPARATE_MEAL_VALUE, TYPES_APART_FROM_WAITING_MEALS
from DayBetes_food.domain.logging_fields import SHOW_ALL
from DayBetes_food.domain.tag import SYSTEM_TAG_MEAL_TYPE
from DayBetes_food.time_utils import local_today, to_local

RESCUE_MODAL_ID = "rescue_modal"
# Tab of the meal without detail (study_conventions.md §6.3). Not a system tag:
# it offers no foods, so it lives beside SystemTag instead of inside it.
ROUGH_TAB = "rough"
# `My foods` of the quick mode (frontend §9.27): every food of the user, no tag.
MY_FOODS_TAB = "mine"
# How the home asks for the pop-up on a snack (§9.2): every food of the user, as a snack.
SNACK_TAB = "snack"

# Solid controls: the pop-up card is a solid panel (frontend_conventions.md §8).
_FIELD_CLS = "web_input w-full rounded-lg border border-line px-2 py-1.5 text-sm"
# Native date/time controls share a row (frontend_conventions.md §3).
# iOS gives native date/time controls a wide intrinsic size: without
# appearance-none and a 0 minimum column they overflow the card on a phone.
_NATIVE_FIELD_CLS = (
    "web_input block w-full min-w-0 max-w-full appearance-none overflow-hidden "
    "rounded-lg border border-line px-1.5 py-1.5 text-sm text-center"
)
_STEP_BUTTON_CLS = """
    h-8 w-8 shrink-0 cursor-pointer
    text-base text-gray-700 hover:bg-control transition-colors
    flex items-center justify-center
"""

_SEARCH_ICON = NotStr(
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" aria-hidden="true" class="h-4 w-4">'
    '<circle cx="9" cy="9" r="5.5"/><path d="m13.5 13.5 3.5 3.5"/></svg>'
)


@dataclass(frozen=True)
class EatenTarget:
    """The eaten meal the pop-up adds to, from the history mode of Food (§9.14).
    `rough` is its form to correct the guess; None when it already has foods."""

    event_id: int
    label: str
    plate_id: str = ""
    rough: object = None


def rescue_open_attrs(kind: str = "", *, preload: bool = True) -> dict:
    """Attributes of any button that opens the rescue pop-up: it asks the
    server for a fresh form, and static/js/rescue.js opens the layer once the
    form is in, so the pop-up appears complete in a single animation (§9.6).
    `kind` is the tab it opens on, Rescue by default. `preload` keeps its form in
    memory, so it opens at once (§12). It sends the meal selector of the page: only
    the one of the history mode of Food, `eaten_event_id`, makes it add to a meal."""
    return {
        "hx_get": "/food/rescue/form" + (f"?kind={kind}" if kind else ""),
        "hx_include": "#meal_selector, #plate_selector_box select",
        "hx_target": "#rescue_modal_body",
        "hx_swap": "innerHTML",
        "hx_push_url": "false",
        "data_skip_page_loading": "true",
        **({"data_rescue_preload": "true"} if preload else {}),
    }


def RescueModal():
    """The rescue pop-up layer. Its body arrives with `GET /food/rescue/form`."""
    return ModalLayer(
        Div(id="rescue_modal_body", cls="flex flex-col gap-3"),
        modal_id=RESCUE_MODAL_ID,
        card_cls="gap-3 max-h-[88vh] overflow-y-auto",
    )


def carbs_meta(carbs_100g: float | None, serving_g: float | None) -> str:
    """Stored carbs of the food, the figure that matters to treat a low. It
    is a fact of the food, not a calculation over the typed amount."""
    if carbs_100g is None:
        return "Carbs unknown"
    if serving_g is not None:
        return f"{carbs_100g * serving_g / 100:.0f} g carbs per serving ({serving_g:.0f} g)"
    return f"{carbs_100g:.0f} g carbs / 100 g"


def serving_text(serving_g: float) -> str:
    """What one serving of a line weighs: "1 serving = 40 g"."""
    return f"1 serving = {round(serving_g, 1):g} g"


# Narrow on a phone, so the four tabs and the × fit in one row (§9.6).
_TAB_CLS = "rounded-md px-1.5 sm:px-3 py-1 text-[13px] sm:text-sm font-semibold cursor-pointer transition-colors"
_TAB_ACTIVE_CLS = "bg-white text-gray-900 shadow-sm"
_TAB_IDLE_CLS = "text-gray-600 hover:text-gray-900"


def _submit_label(meal_type: MealType) -> str:
    return "Log rescue" if meal_type is MealType.RESCUE else "Log meal"


def _tab_button(label: str, value: str, active: bool, meal_type: MealType | None):
    return Button(
        label,
        type="button",
        role="tab",
        aria_selected="true" if active else "false",
        data_rescue_tab=value,
        data_meal_type=meal_type.value if meal_type else "",
        data_active_cls=_TAB_ACTIVE_CLS,
        data_idle_cls=_TAB_IDLE_CLS,
        cls=f"{_TAB_CLS} {_TAB_ACTIVE_CLS if active else _TAB_IDLE_CLS}",
    )


def _kind_tabs(
    kind: SystemTag | None, rough: bool, has_rough: bool = True, quick: bool = False, my_meal_type: MealType | None = None
):
    """One tab per system tag, which offers the foods with its tag and selects its
    meal type below, and the Rough tab, which shows the form of a meal without
    detail instead (static/js/rescue.js). Rescue is the default (§9.6).

    `quick` is the Food page of the quick mode (frontend §9.27): the meal without
    detail goes first, and `My foods` (`kind` None) last, with the meal type of
    the time it is opened."""
    food_tabs = [
        _tab_button(SYSTEM_TAG_LABELS[tab], tab.value, not rough and tab is kind, SYSTEM_TAG_MEAL_TYPE[tab])
        for tab in SystemTag
    ]
    rough_tab = _tab_button("Rough", ROUGH_TAB, rough, None) if has_rough else None
    if quick:
        tabs = [rough_tab, *food_tabs, _tab_button("My foods", MY_FOODS_TAB, not rough and kind is None, my_meal_type)]
    else:
        # Opened from the home's Snack, its tab is there too (§9.2).
        snack = _tab_button("Snack", MY_FOODS_TAB, not rough, my_meal_type) if kind is None else None
        tabs = [*food_tabs, snack, rough_tab]
    return Div(
        *tabs,
        role="tablist",
        aria_label="What it is for",
        cls="inline-flex flex-wrap rounded-lg bg-control border border-line p-0.5 gap-0.5",
    )


def _date_time_row(date_value: str, time_value: str):
    return Div(
        Input(type="date", name="meal_date", value=date_value, required=True,
              aria_label="Date", cls=_NATIVE_FIELD_CLS),
        Input(type="time", name="meal_hour", value=time_value, required=True,
              aria_label="Time", cls=_NATIVE_FIELD_CLS),
        cls="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-2 w-full",
    )


def _waiting_meal_texts(event) -> tuple[str, str]:
    """A meal of the cart waiting with its injection: its name with its time, and
    its dose. The day too when it is not today."""
    name = event.name or (MEAL_TYPE_LABELS.get(event.meal_type.value, event.meal_type.value) if event.meal_type else "Meal")
    local = to_local(event.meal_time)
    if local is not None:
        name += f" · {local:%H:%M}" if local.date() == local_today() else f" · {local:%-d %b %H:%M}"
    dose = f"{units_text(event.insulin_units)} U" if event.insulin_units is not None else "injection"
    return name, dose


def _waiting_option(value: str, text, submit_label: str = ""):
    return Label(
        Input(type="radio", name="waiting_meal", value=value, data_submit_label=submit_label, cls="peer sr-only"),
        Span(
            text,
            cls=(
                "flex items-center justify-between gap-3 w-full rounded-lg border border-line bg-surface px-3 py-2 "
                "text-sm font-medium text-gray-900 transition-colors "
                "peer-checked:border-ink peer-checked:bg-control peer-focus-visible:ring-2 peer-focus-visible:ring-ink/30"
            ),
        ),
        cls="block cursor-pointer",
    )


def WaitingMealQuestion(waiting, hidden: bool = False):
    """Which meal this is for, while meals of the cart wait with their injection and
    no food (frontend_conventions.md §9.6). Nothing comes chosen and the button stays
    off until something is (static/js/rescue.js), so a food never ends in a meal the
    user did not mean. Nothing to ask without waiting meals."""
    if not waiting:
        return None
    options = []
    for event in waiting:
        name, dose = _waiting_meal_texts(event)
        options.append(
            _waiting_option(
                str(event.id),
                (Span(name, cls="min-w-0 truncate"), Span(dose, cls="shrink-0 text-muted tabular-nums")),
                submit_label=f"Add to {name}",
            )
        )
    return Div(
        P("Which meal is it for?", cls="text-sm font-semibold text-ink"),
        *options,
        _waiting_option(SEPARATE_MEAL_VALUE, "Separate meal"),
        role="radiogroup",
        aria_label="Which meal is it for?",
        data_waiting_question="true",
        cls=f"flex flex-col gap-1.5{' hidden' if hidden else ''}",
    )


def _meal_type_select(meal_type: MealType):
    """The meal type follows the tab and can still be changed: glucose tablets
    that are not a rescue go in as a snack or another type (§9.6)."""
    return Select(
        *[
            Option(MEAL_TYPE_LABELS[option.value], value=option.value, selected=option is meal_type)
            for option in MealType
        ],
        name="meal_type",
        id="rescue_meal_type",
        aria_label="Meal type",
        # These types never ask for a waiting meal; changing it rewrites the
        # button and shows or hides the question (static/js/rescue.js).
        data_apart_types=" ".join(option.value for option in TYPES_APART_FROM_WAITING_MEALS),
        cls=_FIELD_CLS,
    )


def RescueBody(
    date_value: str,
    time_value: str,
    options: list[dict],
    kind: SystemTag | None = SystemTag.RESCUE,
    rough: bool = False,
    target: EatenTarget | None = None,
    quick: bool = False,
    inline: bool = False,
    my_meal_type: MealType | None = None,
    waiting=(),
):
    """Body of the pop-up: the tabs and, under them, the rescue form and the
    rough meal form, one of them hidden. Switching tabs only swaps which one
    shows, so what was typed in either stays (§9.6). With `target` both go to
    that eaten meal, and a line says so (§9.14).

    `quick` adds `My foods` (frontend §9.27); `inline` is the same body as the
    Food page of the quick mode instead of a pop-up, so it has no ×. `waiting`
    are the meals of the cart with an injection and no food, asked about in both."""
    rough_form = (
        target.rough if target else RoughForm(date_value, time_value, hidden=not rough, inline=inline, waiting=waiting)
    )
    return Div(
        Div(
            _kind_tabs(kind, rough, has_rough=rough_form is not None, quick=quick, my_meal_type=my_meal_type),
            None if inline else modal_icon_button("×", aria_label="Close", onclick=close_modal_js(RESCUE_MODAL_ID)),
            cls="flex items-center justify-between gap-3",
        ),
        P("Adding to ", Span(target.label, cls="font-semibold text-ink"), cls="text-sm text-muted") if target else None,
        RescueForm(
            date_value, time_value, options, kind, hidden=rough, target=target, my_meal_type=my_meal_type, inline=inline,
            waiting=waiting,
        ),
        rough_form,
        cls="flex flex-col gap-3",
    )


def RescueForm(
    date_value: str, time_value: str, options: list[dict], kind: SystemTag | None = SystemTag.RESCUE,
    hidden: bool = False, target: EatenTarget | None = None, my_meal_type: MealType | None = None,
    inline: bool = False, waiting=(),
):
    """Rescue and Exercise: food picker, lines, meal type, time and actions.
    Compact: it has to fit a phone screen with the keyboard closed. It arrives
    with the initial food list inside, so it is painted in one go (§9.6). With
    `target` there is no meal type or time to ask: that meal has its own.
    `kind` None is `My foods` (frontend §9.27), with the meal type of the time."""
    meal_type = SYSTEM_TAG_MEAL_TYPE[kind] if kind is not None else (my_meal_type or MealType.SNACK)
    where = (
        (
            Input(type="hidden", name="eaten_event_id", value=str(target.event_id)),
            Input(type="hidden", name="plate_id", value=target.plate_id),
        )
        if target
        else (
            _meal_type_select(meal_type),
            WaitingMealQuestion(waiting, hidden=meal_type in TYPES_APART_FROM_WAITING_MEALS),
            _date_time_row(date_value, time_value),
        )
    )
    return Form(
        # The tab the food list follows; not stored: the meal type below is what counts.
        Input(type="hidden", id="rescue_kind_input", name="kind", value=kind.value if kind is not None else MY_FOODS_TAB),
        Div(
            Label(
                Span(_SEARCH_ICON, cls="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted"),
                Input(
                    id="rescue_search_input",
                    name="q",
                    type="search",
                    placeholder="Search a food",
                    autocomplete="off",
                    aria_label="Search a food",
                    enterkeyhint="search",
                    # Enter (the keyboard's Search key) would submit the
                    # rescue: here it only closes the keyboard.
                    onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}",
                    cls="web_input w-full rounded-lg border border-line pl-8 pr-2 py-1.5 text-sm",
                ),
                cls="relative block",
            ),
            Div(
                RescueOptions(options, searching=False, kind=kind),
                id="rescue_picker_results",
                hx_get="/food/rescue/options",
                # rescueKind: a tab was chosen (static/js/rescue.js).
                hx_trigger="input changed delay:220ms from:#rescue_search_input, rescueKind",
                hx_include="#rescue_search_input, #rescue_kind_input",
                # Explicit: otherwise it inherits the form's hx-target
                # (#rescue_form_error) and the results land below the list.
                hx_target="this",
                hx_swap="innerHTML",
                cls="max-h-[36vh] overflow-y-auto",
            ),
            id="rescue_picker",
            cls="flex flex-col gap-2",
        ),
        Div(id="rescue_lines", cls="flex flex-col gap-2 empty:hidden"),
        Button(
            "+ Add another food",
            type="button",
            id="rescue_add_another",
            cls="hidden self-start text-sm font-medium text-gray-600 hover:text-gray-900 cursor-pointer",
        ),
        *where,
        Div(id="rescue_form_error", cls="empty:hidden"),
        Div(
            # On the page there is nothing to close: Clear empties the lines.
            modal_secondary_button("Clear", data_rescue_clear="true", cls="w-full")
            if inline
            else modal_secondary_button("Cancel", onclick=close_modal_js(RESCUE_MODAL_ID), cls="w-full"),
            # The pop-up buttons are type="button": this one submits the form
            # through htmx with requestSubmit().
            modal_confirm_button(
                "Add to meal" if target else _submit_label(meal_type),
                id="rescue_submit",
                disabled=True,
                onclick="this.form.requestSubmit();",
                cls="w-full disabled:opacity-40 disabled:cursor-not-allowed",
            ),
            cls="grid grid-cols-2 gap-2",
        ),
        hx_post="/food/rescue/log",
        hx_target="#rescue_form_error",
        hx_swap="innerHTML",
        data_skip_page_loading="true",
        id="rescue_form",
        cls=f"flex flex-col gap-3{' hidden' if hidden else ''}",
    )


# Tri-state selector of the Rough tab (frontend_conventions.md §6): three radio
# buttons, "—" (not given), "No" and "Yes", in a white box with the line border
# of the cart's fields. "Yes" takes the colour of its macro as in the history
# charts (§8, §9.14). Radios need no script: the browser keeps the choice.
_SEGMENT_CLS = (
    "block rounded-lg px-3 py-1 text-[13px] font-semibold text-gray-500 cursor-pointer transition-colors "
    "peer-checked:text-gray-900 peer-focus-visible:ring-2 peer-focus-visible:ring-ink/30"
)
_SEGMENT_ON_CLS = {
    "": "peer-checked:bg-control",
    "false": "peer-checked:bg-control",
    "true:fats": "peer-checked:bg-macro-fats/35",
    "true:proteins": "peer-checked:bg-macro-proteins/35",
}
_MACRO_DOT_CLS = {"fats": "bg-macro-fats", "proteins": "bg-macro-proteins"}


def TriStateSegment(name: str, label: str, macro: str, value: bool | None = None):
    """A nullable flag of the Rough tab: its label with the dot of its macro,
    and the selector "—" / "No" / "Yes" on the right. "—" is "not given",
    never "no" (frontend_conventions.md §6). Each option is a radio button,
    so the form sends "", "false" or "true"."""
    state = "" if value is None else ("true" if value else "false")
    options = (("", "—", "Not given"), ("false", "No", "No"), ("true", "Yes", "Yes"))
    return Div(
        Span(
            Span(cls=f"h-2 w-2 shrink-0 rounded-full {_MACRO_DOT_CLS[macro]}", aria_hidden="true"),
            Span(label),
            cls="flex items-center gap-2 text-sm font-medium text-gray-900",
        ),
        Div(
            *[
                Label(
                    Input(
                        type="radio",
                        name=name,
                        value=option,
                        checked=option == state,
                        aria_label=f"{label}: {spoken}",
                        cls="peer sr-only",
                    ),
                    Span(
                        text,
                        cls=f"{_SEGMENT_CLS} {_SEGMENT_ON_CLS[f'true:{macro}' if option == 'true' else option]}",
                    ),
                )
                for option, text, spoken in options
            ],
            role="radiogroup",
            aria_label=label,
            cls="inline-flex rounded-xl border border-line bg-surface p-0.5 gap-0.5",
        ),
        cls="flex items-center justify-between gap-3",
    )


# Ruler of the rough carbs (study_conventions.md §6.3), like a kitchen scale:
# dragging it writes the number in steps of ROUGH_RULER_STEP_G. Above its end
# the number is typed. It only writes the field: the range has no name.
ROUGH_RULER_MAX_G = 150
ROUGH_RULER_STEP_G = 5
# A native date or time control spread over its text and invisible: the text
# is what shows, the control is what a tap opens.
_HIDDEN_PICKER_CLS = "absolute inset-0 h-full w-full cursor-pointer appearance-none opacity-0"


def _picker_text(text: str, text_id: str, text_cls: str = "", **field):
    """A date or a time as text: its native control lies over it, invisible, so a
    tap opens the phone's own picker (static/js/rescue.js rewrites the text)."""
    return Label(
        Span(text, id=text_id, cls=text_cls),
        Input(required=True, cls=_HIDDEN_PICKER_CLS, **field),
        cls="relative cursor-pointer",
    )


def _rough_when(date_label: str, date_value: str, time_value: str, separator, time_cls: str, date_cls: str = ""):
    return (
        _picker_text(date_label, "rough_date_text", date_cls, type="date", name="meal_date", value=date_value,
                     aria_label="Date", id="rough_date_input"),
        separator,
        _picker_text(time_value, "rough_time_text", time_cls, type="time", name="meal_hour", value=time_value,
                     aria_label="Time", id="rough_time_input"),
    )


def _rough_bar(date_label: str, date_value: str, time_value: str):
    """Insulin and the time of the pop-up, in one bar: a white box with the line
    border of the cart's fields, the cart's own checkbox and the time as text."""
    return Div(
        Label(
            Span(
                Input(type="checkbox", name="insulin", value="true", aria_label="Insulin", cls=CHECKBOX_CLS),
                check_icon(),
                cls="relative flex h-5 w-5 items-center",
            ),
            Span("Insulin", cls="text-sm font-medium text-gray-900"),
            cls="flex items-center gap-2 cursor-pointer",
        ),
        Div(
            *_rough_when(date_label, date_value, time_value, Span(",", aria_hidden="true"), "ml-1 tabular-nums"),
            Span("›", aria_hidden="true", cls="ml-1.5 text-muted"),
            cls="flex items-center text-sm font-semibold text-gray-900",
        ),
        id="rough_bar",
        cls="flex items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3 py-2.5",
    )


def _rough_head(title: str, date_label: str, date_value: str, time_value: str, on_delete: str):
    """The head of the cart's card (§9.5): the meal, large, and when it was."""
    return Div(
        Div(
            P(title, cls="flex-1 min-w-0 truncate text-[22px] font-extrabold leading-tight text-ink"),
            Button(
                Img(src="/images/content/delete.svg", alt="", cls="w-4 h-4"),
                type="button",
                aria_label="Delete meal",
                title="Delete meal",
                onclick=on_delete,
                cls="w-8 h-8 shrink-0 rounded-xl flex items-center justify-center hover:bg-red-50 cursor-pointer transition-colors",
            ),
            cls="flex items-center gap-2",
        ),
        Div(
            *_rough_when(
                date_label, date_value, time_value, Span("at", cls="text-muted"), "inline_pick font-semibold tabular-nums",
                "inline_pick font-semibold",
            ),
            cls="flex items-baseline gap-1.5 text-sm text-ink",
        ),
        cls="flex flex-col gap-1.5",
    )


def _rough_doses(doses):
    """The doses of the meal (study §4.7), already drawn as lines."""
    return Div(
        P("Insulin", cls="web_section_label"),
        *(doses or [P("No injection for this meal", cls="text-sm text-muted")]),
        cls="flex flex-col gap-2 pt-4 border-t-2 border-ink",
    )


def RoughForm(
    date_value: str,
    time_value: str,
    hidden: bool = True,
    date_label: str = "Today",
    *,
    carbs: float | None = None,
    high_fat: bool | None = None,
    high_protein: bool | None = None,
    event_id: int | None = None,
    title: str = "",
    doses=(),
    on_delete: str = "",
    in_pop_up: bool = False,
    inline: bool = False,
    waiting=(),
):
    """Rough tab: a meal without detail (study_conventions.md §6.3). The carbs
    guess is the big number in the middle, with a ruler under it; then
    whether it was fatty or rich in protein, and a bar with insulin and the
    time. It has to be filled in seconds, so there is nothing else (§9.6).

    With `event_id` it corrects that meal from the history (frontend §9.14):
    filled in, with the cart's head (`title`, the day and the time, and
    `on_delete` behind the bin), the lines of its `doses` (corrected in its
    injections) and `Save`. `in_pop_up` is that correction from the bolt of the
    history mode: only the guess, and the time goes hidden, as it is. `inline`
    is the Food page of the quick mode (frontend §9.27): nothing to cancel.
    `waiting`: the meals of the cart it can fill in, as in the food form; that meal
    has its own time and insulin, so choosing one hides the bar that asks for them."""
    correcting = event_id is not None
    editing = correcting and not in_pop_up
    if in_pop_up:
        bottom = (
            Input(type="hidden", name="meal_date", value=date_value),
            Input(type="hidden", name="meal_hour", value=time_value),
        )
    else:
        bottom = (
            (_rough_doses(doses),)
            if editing
            else (WaitingMealQuestion(waiting), _rough_bar(date_label, date_value, time_value))
        )
    log_button = dict(
        id="rough_submit",
        # With a question to answer it waits for the answer (static/js/rescue.js).
        disabled=bool(waiting),
        onclick="this.form.requestSubmit();",
        cls="w-full disabled:opacity-40 disabled:cursor-not-allowed",
    )
    carbs_text = "" if carbs is None else f"{carbs:g}"
    return Form(
        _rough_head(title, date_label, date_value, time_value, on_delete) if editing else None,
        Div(
            Label(
                Input(
                    type="text",
                    name="rough_carbs",
                    id="rough_carbs_input",
                    value=carbs_text,
                    inputmode="decimal",
                    placeholder="?",
                    autocomplete="off",
                    enterkeyhint="done",
                    aria_label="Carbs in grams, rough guess",
                    # Enter closes the keyboard instead of logging the meal.
                    onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}",
                    # The whole number is selected, so typing replaces it.
                    onfocus="this.select();",
                    # As wide as what is typed, so the number and "g carbs"
                    # stay centred together (static/js/rescue.js sizes it).
                    style=f"width:{max(1, len(carbs_text)) + 0.3}ch",
                    cls=(
                        "min-w-0 bg-transparent text-center text-5xl font-bold leading-none text-ink tabular-nums "
                        "placeholder:text-line focus:outline-none"
                    ),
                ),
                Span("g carbs", cls="text-lg font-semibold text-muted"),
                cls="flex items-baseline justify-center gap-2 cursor-text",
            ),
            cls="pt-5 border-t-[5px] border-ink" if editing else "pt-2",
        ),
        Div(
            Div(cls="rough_ruler_ticks", aria_hidden="true"),
            Div(id="rough_needle", cls="rough_ruler_needle hidden", aria_hidden="true"),
            Div(
                *[Span(str(mark)) for mark in range(0, ROUGH_RULER_MAX_G + 1, 50)],
                cls="rough_ruler_marks",
                aria_hidden="true",
            ),
            Input(
                type="range",
                id="rough_carbs_range",
                # Empty name: never sent (FastHTML would copy the id into it).
                name="",
                min="0",
                max=str(ROUGH_RULER_MAX_G),
                step=str(ROUGH_RULER_STEP_G),
                value="0",
                aria_label="Carbs ruler",
            ),
            cls="rough_ruler",
        ),
        Div(
            TriStateSegment("rough_high_fat", "High fat", "fats", high_fat),
            TriStateSegment("rough_high_protein", "High protein", "proteins", high_protein),
            cls="flex flex-col gap-2.5",
        ),
        *bottom,
        Div(id="rough_form_error", cls="empty:hidden"),
        (
            modal_confirm_button("Save", onclick="this.form.requestSubmit();", cls="w-full")
            if editing
            else modal_confirm_button("Log rough meal", **log_button)
            if inline
            else Div(
                modal_secondary_button("Cancel", onclick=close_modal_js(RESCUE_MODAL_ID), cls="w-full"),
                modal_confirm_button("Save", onclick="this.form.requestSubmit();", cls="w-full")
                if correcting
                else modal_confirm_button("Log rough meal", **log_button),
                cls="grid grid-cols-2 gap-2",
            )
        ),
        hx_post=f"/history/rough/{event_id}" if correcting else "/food/rescue/rough",
        hx_target="#rough_form_error",
        hx_swap="innerHTML",
        data_skip_page_loading="true",
        id="rough_form",
        cls=f"flex flex-col {'gap-5' if editing else 'gap-3.5'}{' hidden' if hidden else ''}",
    )


# Recipes are not offered here: a system tag on a recipe is only a mark (§9.4.1).
_MY_FOODS_EMPTY = "Nothing logged yet. Search any food: the ones you log show up here first."
_EMPTY_MESSAGES = {
    tag: f"No {label.lower()} foods yet. Search any food, or tag a food or dish as {label}: the ones you log show up here."
    for tag, label in SYSTEM_TAG_LABELS.items()
}


def RescueOptions(rows: list[dict], searching: bool, kind: SystemTag | None = SystemTag.RESCUE):
    """Foods of the picker: the tab's foods first. One compact row per food."""
    if not rows:
        message = "No foods match that search." if searching else _EMPTY_MESSAGES.get(kind, _MY_FOODS_EMPTY)
        return P(message, cls="text-xs text-gray-600 px-1 py-1")
    return Div(
        *[
            Button(
                Div(
                    Span(row["name"] or "Unnamed", cls=f"text-sm {MODAL_NAME_CLS}"),
                    Span(
                        " · ".join(x for x in (row["subtitle"], carbs_meta(row["carbs_100g"], row["serving_g"])) if x),
                        cls="block max-w-full text-[11px] text-gray-500 truncate",
                    ),
                    cls="flex flex-col items-start min-w-0 flex-1",
                ),
                Span("+", aria_hidden="true", cls="shrink-0 text-xl leading-none text-gray-600"),
                type="button",
                aria_label=f"Add {row['name']}",
                cls="""
                    w-full text-left px-3 py-1.5 rounded-lg cursor-pointer
                    bg-control border border-line hover:bg-line-soft
                    transition-colors flex items-center justify-between gap-3
                """,
                hx_get=f"/food/rescue/line/{row['entry_type']}/{row['entry_id']}",
                hx_target="#rescue_lines",
                hx_swap="beforeend",
                data_skip_page_loading="true",
                data_rescue_pick=f"{row['entry_type']}:{row['entry_id']}",
            )
            for row in rows
        ],
        cls="flex flex-col gap-1.5",
    )


def _rescue_unit_options(serving_g: float | None):
    """Amount units of a line (AmountInputUnit without `%`). `portion` only
    exists when the food has a serving, and then it is the starting one."""
    options = []
    if serving_g is not None:
        options.append(amount_unit_option("servings", AmountInputUnit.PORTION, serving_g, selected=True))
    options.extend(
        [
            amount_unit_option("g", AmountInputUnit.GRAMS, selected=serving_g is None),
            amount_unit_option("oz", AmountInputUnit.OZ),
            amount_unit_option("lb", AmountInputUnit.LB),
        ]
    )
    return options


def RescueLine(
    entry_type: str, entry_id: int, name: str, serving_g: float | None, is_fruit: bool = False, prefs=SHOW_ALL
):
    """One food of the rescue: name, amount with − / + and unit, and for a fruit
    its ripeness (study §6.3), in its `More detail` when the user's list leaves
    it out (frontend §9.27).

    `data-rescue-serving-g` is presentation only: picking the same food again
    adds one serving's grams to a line in grams (§9.6). The server still
    converts every amount from the food in the database (§7.13). Every line
    sends one `ripeness`, empty when it is not a fruit, so the lists of the
    form stay aligned."""
    return Div(
        Input(type="hidden", name="entry_type", value=entry_type),
        Input(type="hidden", name="entry_id", value=str(entry_id)),
        Div(
            Span(name or "Unnamed", cls=f"text-sm flex-1 {MODAL_NAME_CLS}"),
            modal_icon_button("×", aria_label=f"Remove {name}", data_rescue_remove="true"),
            cls="flex items-start justify-between gap-2 min-w-0",
        ),
        Div(
            Div(
                Button("−", type="button", aria_label="Less", data_rescue_step="-1", cls=_STEP_BUTTON_CLS),
                Input(
                    type="text",
                    name="amount_value",
                    value="1" if serving_g is not None else "",
                    inputmode="decimal",
                    required=True,
                    placeholder="0",
                    aria_label="Amount",
                    onfocus="this.select()",
                    cls="web_input w-full min-w-0 border-0 bg-white text-center text-sm font-semibold py-1 focus:scale-100 focus:shadow-none",
                ),
                Button("+", type="button", aria_label="More", data_rescue_step="1", cls=_STEP_BUTTON_CLS),
                cls="flex items-center rounded-lg border border-line bg-white overflow-hidden",
            ),
            Select(
                *_rescue_unit_options(serving_g),
                name="amount_unit",
                aria_label="Unit",
                data_amount_convert="true",
                cls=_FIELD_CLS,
            ),
            data_amount_row="true",
            cls="grid grid-cols-[1fr_6.5rem] gap-2",
        ),
        # What one serving is, since the line starts in servings (§9.6).
        P(serving_text(serving_g), cls="text-[11px] text-muted px-1") if serving_g is not None else None,
        (
            _ripeness_field(prefs)
            if is_fruit
            else Input(type="hidden", name="ripeness", value="")
        ),
        data_rescue_line=f"{entry_type}:{entry_id}",
        data_rescue_serving_g=(f"{serving_g:.3f}" if serving_g is not None else ""),
        cls="rounded-xl bg-control border border-line px-3 py-2 flex flex-col gap-1.5",
    )


def _ripeness_field(prefs):
    """The ripeness of a fruit's line: in view when the list asks for it,
    otherwise in the line's `More detail` (frontend §9.27). A new line has no
    value yet, so `shows` is just the list."""
    field = Div(
        Select(
            Option("Ripeness not set", value="", selected=True),
            *[Option(ripeness.value, value=ripeness.value) for ripeness in Ripeness],
            name="ripeness",
            aria_label="Ripeness",
            cls=f"{_FIELD_CLS} flex-1 min-w-0",
        ),
        GuideHelpButton("ripeness", "Ripeness"),
        cls="flex items-center gap-2",
    )
    if prefs.shows(LoggingField.RIPENESS):
        return field
    return MoreDetail(field, summary="Ripeness", fold=prefs.folds)
