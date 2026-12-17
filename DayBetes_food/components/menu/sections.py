from fasthtml.common import *
from DayBetes_food.components.cart.cart_shared import (
    calculate_macro_summary_metrics,
    macro_color,
    parse_source_macro,
    portion_intake_amount,
    portion_macro_amount,
)
from DayBetes_food.components.injection_zone import (
    InjectionZoneHotspots,
    BASE_INJECTION_ZONE_IMAGE,
    INJECTION_ZONE_IMAGE_BY_ZONE,
    injection_zone_label,
    asset_busted,
)
from DayBetes_food.components.modal import (
    modal_confirm_button,
    ModalLayer,
    open_modal_js,
)
from DayBetes_food.components.food.rescue import RescueModal, rescue_open_attrs
from DayBetes_food.components.injection_meal import MEAL_NOT_READ, InjectionMealField
from DayBetes_food.components.insulin_pen import InsulinPenModal, PenSelect, open_pen_modal_js
from DayBetes_food.components.study_log import menu_study_block
from DayBetes_food.components.meal_types import MEAL_TYPE_LABELS
from DayBetes_food.domain.constants import InjectionZone, InsulinType, LoggingMode
from DayBetes_food.time_utils import local_now, to_local

def _meal_totals(portions) -> dict:
    """Totals of the meal as the cart shows them (live, measurement §6.9)."""
    totals = {"amount": sum(portion_intake_amount(p) for p in portions)}
    for key in ("carbs", "calories", "fats", "proteins", "fiber"):
        total = 0.0
        for portion in portions:
            value = parse_source_macro(portion, key)
            if value is not None:
                total += portion_macro_amount(portion) * float(value) / 100.0
        totals[key] = total
    return totals


def _current_meal_card(latest_event, portions):
    """What the user is eating now: the planned meal and its carbs, the number
    the insulin dose depends on. Tapping it opens the cart."""
    if not latest_event:
        return Div(
            P("Current meal", cls="web_section_label"),
            P("No meal in progress", cls="text-base font-semibold"),
            P("Add a food and a new meal starts.", cls="text-sm text-gray-600"),
            cls="web_container w-full p-5 flex flex-col gap-1",
        )

    totals = _meal_totals(portions)
    metrics = calculate_macro_summary_metrics(portions)
    amount_confidence = (
        latest_event.amount_confidence
        if latest_event.amount_confidence is not None
        else metrics["amount_confidence"]
    )
    reliability = macro_color(
        metrics["carbs_coverage"], amount_confidence, metrics["quality_confidence"]
    )
    meal_time = to_local(latest_event.meal_time)
    subtitle = " · ".join(
        part
        for part in (
            MEAL_TYPE_LABELS.get(latest_event.meal_type.value, latest_event.meal_type.value) if latest_event.meal_type else None,
            meal_time.strftime("%H:%M") if meal_time else None,
            f"{len(portions)} ingredient{'s' if len(portions) != 1 else ''}",
        )
        if part
    )
    secondary = (
        ("Fats", totals["fats"]),
        ("Proteins", totals["proteins"]),
        ("Fiber", totals["fiber"]),
    )
    return Div(
        Div(
            P("Current meal", cls="web_section_label"),
            Span("Open cart ›", cls="text-xs font-semibold text-gray-700"),
            cls="flex items-center justify-between",
        ),
        H2(latest_event.name or f"Meal #{latest_event.id}", cls="text-lg font-semibold truncate"),
        P(subtitle, cls="text-xs text-gray-600 -mt-1"),
        Div(
            Span(f"{totals['carbs']:.0f}", cls="text-4xl font-bold tabular-nums"),
            Span("g carbs", cls="text-sm font-medium text-gray-700"),
            Span(
                cls="ml-auto h-3 w-3 rounded-full self-center",
                style=f"background-color: {reliability};",
                title="Data reliability (green = reliable, red = uncertain)",
            ),
            cls="flex items-baseline gap-2 mt-2",
        ),
        P(
            f"{totals['amount']:.0f} g served · {totals['calories']:.0f} kcal",
            cls="text-xs text-gray-600",
        ),
        Div(
            *[
                Div(
                    P(label, cls="text-[11px] text-gray-600"),
                    P(f"{value:.1f} g", cls="text-sm font-semibold tabular-nums"),
                    cls="flex flex-col",
                )
                for label, value in secondary
            ],
            cls="grid grid-cols-3 gap-2 mt-2 pt-3 border-t border-white",
        ),
        role="button",
        tabindex="0",
        hx_get="/cart",
        hx_target="#main_content",
        hx_push_url="true",
        **{
            "hx-on:keydown": (
                "if(event.key==='Enter' || event.key===' '){"
                "event.preventDefault();"
                "this.click();"
                "}"
            )
        },
        cls="web_container w-full p-5 flex flex-col gap-1 cursor-pointer",
    )


def _review_reminder(review_count: int):
    """Provisional foods still to review (frontend §9.2): opens Food on To review."""
    if not review_count:
        return None
    text = "1 food to review" if review_count == 1 else f"{review_count} foods to review"
    return Button(
        Span(text, cls="text-sm font-semibold text-amber-800"),
        Span("Review ›", cls="text-xs font-semibold text-gray-700"),
        type="button",
        hx_get="/food?filter=review",
        hx_target="#main_content",
        hx_push_url="true",
        cls="web_container w-full px-5 py-3 flex items-center justify-between",
    )


def _section_title(text: str):
    return P(text, cls="web_section_label px-1")


def _quick_log_block():
    """The way to log a meal in Quick mode (frontend §9.2, §9.27): Food, where
    choosing a food saves it. No cart, so none of the ways that fill one."""
    return Div(
        _section_title("Log a meal"),
        Button(
            "What did you eat?",
            type="button",
            cls="web_button bg-white w-full text-left text-sm text-gray-500 px-4 py-3",
            hx_get="/food",
            hx_target="#main_content",
            hx_push_url="true",
        ),
        cls="web_container w-full p-4 flex flex-col gap-3",
    )


def quick_actions(
    latest_event,
    portions,
    pens=(),
    brands=(),
    review_count: int = 0,
    default_pen_id: int | None = None,
    today_daily=None,
    current_sensor=None,
    glucose_card=None,
    guess_reminder=None,
    morning_check_in: bool = True,
    logging_mode=None,
    injection_meals=MEAL_NOT_READ,
    sensor_brands=None,
    check_in=None,
):
    """`injection_meals`: the Meal field of `Log injection` as the route read it
    (`dose_meal_choice`, frontend §9.9); `sensor_brands`, the applicator's
    brands (§9.21). Both drawn with the page, so their pop-ups open full."""
    default_pen_type = next((pen.insulin_type for pen in pens if pen.id == default_pen_id), None)
    now = local_now()
    modal_id = "menu_injection_modal"
    open_js = open_modal_js(modal_id)
    selector_js = (
        f"const box=document.getElementById('{modal_id}');"
        "if(!box) return;"
        "const zone=this.getAttribute('data-zone')||'';"
        "const img=box.querySelector('[data-menu-injection-image]');"
        "const hidden=box.querySelector('[data-menu-injection-zone-input]');"
        "if(hidden){hidden.value=zone;}"
        "if(img){img.src=this.getAttribute('data-zone-img')||img.src;}"
        "box.querySelectorAll('[data-zone]').forEach(function(el){"
        "el.classList.remove('ring-2','ring-cyan-500','bg-cyan-50');"
        "});"
        "this.classList.add('ring-2','ring-cyan-500','bg-cyan-50');"
    )
    switch_insulin_js = (
        f"const box=document.getElementById('{modal_id}');"
        "if(!box) return;"
        "const sel=box.querySelector('[data-pen-select]');"
        "const hint=box.querySelector('[data-menu-dose-optional]');"
        "if(!sel||!hint) return;"
        # The dose is required for basal and optional for rapid (measurement §8.1);
        # the type is the one of the pen's brand (§8.4).
        "const opt=sel.options[sel.selectedIndex];"
        "hint.classList.toggle('hidden',!!opt&&opt.dataset.insulinType==='basal');"
    )
    zone_buttons = [
        Button(
            injection_zone_label(zone),
            type="button",
            cls="web_button px-3 py-2 text-xs",
            **{
                "data-zone": zone.value,
                "data-zone-img": asset_busted(INJECTION_ZONE_IMAGE_BY_ZONE[zone]),
                "onclick": selector_js,
            },
        )
        for zone in InjectionZone
    ]

    create_button_cls = "web_button w-full py-3 text-sm font-medium flex flex-col items-center gap-1"
    study_block, study_modals = menu_study_block(
        now, today_daily, current_sensor, morning_check_in=morning_check_in, sensor_brands=sensor_brands,
        check_in=check_in,
    )
    quick = logging_mode is LoggingMode.QUICK
    quick_grid = Div(
        # The glucose of the day goes first (frontend §9.2, §9.24).
        glucose_card,
        # Quick mode has no meal in progress, only a planned one left to confirm (§9.27).
        None if quick and not latest_event else _current_meal_card(latest_event, portions),
        _review_reminder(review_count),
        # A day without logged meals to confirm (frontend §9.26).
        guess_reminder,
        # The study logs of every day, at hand at the top (frontend §9.18).
        study_block,
        _quick_log_block()
        if quick
        else Div(
            _section_title("Add to your meal"),
            Div(
                Button(
                    "What did you eat?",
                    type="button",
                    cls="web_button bg-white flex-1 text-left text-sm text-gray-500 px-4 py-3",
                    hx_get="/food",
                    hx_target="#main_content",
                    hx_push_url="true",
                ),
                Button(
                    Img(src="/images/ui/bar_code.svg", alt="Scan a barcode", cls="w-7 h-7"),
                    type="button",
                    cls="web_button px-3 py-2 flex items-center justify-center",
                    hx_get="/scanner",
                    hx_target="#main_content",
                    hx_push_url="true",
                ),
                cls="flex gap-3",
            ),
            Div(
                Button(
                    Span("Quick add"),
                    Span("only carbs", cls="text-[11px] text-gray-500 font-normal"),
                    type="button",
                    cls=create_button_cls,
                    hx_get="/food/quick_add/form",
                    hx_target="#main_content",
                    hx_push_url="true",
                ),
                Button(
                    Span("New food"),
                    Span("packaged", cls="text-[11px] text-gray-500 font-normal"),
                    type="button",
                    cls=create_button_cls,
                    hx_get="/food/create/catalog/form",
                    hx_target="#main_content",
                    hx_push_url="true",
                ),
                Button(
                    Span("New dish"),
                    Span("homemade / out", cls="text-[11px] text-gray-500 font-normal"),
                    type="button",
                    cls=create_button_cls,
                    hx_get="/food/create/manual_intake/form",
                    hx_target="#main_content",
                    hx_push_url="true",
                ),
                # The Fridge pill of Food, with the current meal already chosen (§9.2).
                Button(
                    Span("From fridge"),
                    Span("leftovers", cls="text-[11px] text-gray-500 font-normal"),
                    type="button",
                    cls=create_button_cls,
                    hx_get="/food?filter=fridge",
                    hx_target="#main_content",
                    hx_push_url="true",
                ),
                cls="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-4 gap-3",
            ),
            cls="web_container w-full p-4 flex flex-col gap-3",
        ),
        Div(
            _section_title("Insulin"),
            Button(
                "Log injection",
                type="button",
                cls="web_button web_button_primary w-full py-3 text-sm",
                onclick=open_js,
            ),
            # Taking a new pen out of the fridge (frontend_conventions.md §9.9).
            Button(
                "New pen",
                type="button",
                cls="web_button w-full py-3 text-sm",
                onclick=open_pen_modal_js(),
            ),
            cls="web_container w-full p-4 flex flex-col gap-3",
        ),
        # Same pop-up as the bolt of the Food header (frontend_conventions.md §9.6).
        Div(
            _section_title("Rescue"),
            Button(
                "Log rescue",
                type="button",
                cls="web_button w-full py-3 text-sm",
                **rescue_open_attrs(),
            ),
            # Same pop-up, on its Rough tab: a meal without detail (study §6.3).
            Button(
                "Log rough meal",
                type="button",
                cls="web_button w-full py-3 text-sm",
                **rescue_open_attrs(rough=True),
            ),
            cls="web_container w-full p-4 flex flex-col gap-3",
        ),
        cls="w-xs md:w-md flex flex-col gap-5",
    )

    injection_modal = ModalLayer(
        P("Insulin injection", cls="text-lg font-semibold"),
        Form(
            # The type comes from the pen's brand (frontend_conventions.md §9.9).
            Div(
                Label("Pen", cls="text-xs text-gray-600", **{"for": "menu_injection_pen"}),
                # Chosen beforehand: basal while the day's one is missing, else
                # the usual rapid pen (measurement_conventions.md §8.4).
                PenSelect(
                    pens,
                    default_pen_id,
                    select_id="menu_injection_pen",
                    cls="web_input border border-white rounded-lg px-2 py-1 text-base w-full min-w-0",
                    onchange=switch_insulin_js,
                ),
                cls="flex flex-col gap-1",
            ),
            Div(
                Div(
                    Label("Injection hour", cls="text-xs text-gray-600"),
                    Div(
                        Input(
                            type="time",
                            name="shot_hour",
                            value=now.strftime("%H:%M"),
                            aria_label="Injection hour",
                            cls="web_input border border-white rounded-lg px-2 py-1 text-base",
                        ),
                        Button(
                            "Date",
                            type="button",
                            cls="web_button px-2 py-1 text-xs",
                            onclick=(
                                "const el=document.getElementById('menu_shot_date_wrap');"
                                "if(el){el.classList.toggle('hidden');}"
                            ),
                        ),
                        cls="flex items-center gap-2",
                    ),
                    Div(
                        Label("Injection date", cls="text-xs text-gray-600"),
                        Input(
                            type="date",
                            name="shot_date",
                            value=now.strftime("%Y-%m-%d"),
                            aria_label="Injection date",
                            cls="web_input border border-white rounded-lg px-2 py-1 text-base",
                        ),
                        id="menu_shot_date_wrap",
                        cls="hidden flex-col gap-1 mt-1",
                    ),
                    cls="flex flex-col gap-1 flex-1 min-w-0",
                ),
                Div(
                    Label(
                        "Dose (U)",
                        # Optional only for rapid: hidden when the chosen pen is basal.
                        Span(
                            " - optional",
                            data_menu_dose_optional="true",
                            cls="hidden" if default_pen_type is InsulinType.BASAL else None,
                        ),
                        cls="text-xs text-gray-600",
                    ),
                    Input(
                        type="text",
                        name="units",
                        inputmode="decimal",
                        pattern="[0-9]+([\\.,][0-9]+)?",
                        placeholder="e.g. 8.5",
                        aria_label="Dose in units",
                        cls="web_input border border-white rounded-lg px-2 py-1 text-sm",
                    ),
                    cls="flex flex-col gap-1 flex-1 min-w-0",
                ),
                cls="grid grid-cols-2 gap-3",
            ),
            InjectionMealField("menu_injection_meal", can_create=True, choice=injection_meals),
            Div(
                Img(
                    src=asset_busted(BASE_INJECTION_ZONE_IMAGE),
                    alt="Injection zones map",
                    # Not downloaded until its pop-up opens.
                    loading="lazy",
                    cls="w-full max-h-[38vh] md:max-h-[46vh] object-contain rounded-2xl border border-gray-200 bg-white",
                    data_menu_injection_image="true",
                ),
                InjectionZoneHotspots(modal_id),
                cls="w-full relative",
            ),
            Div(*zone_buttons, cls="flex flex-wrap gap-2"),
            Input(type="hidden", name="zone", value="", data_menu_injection_zone_input="true"),
            # Form errors land here (code_conventions.md §9.5); the pop-up closes
            # only on success, with `injectionLogged` (static/js/insulin_pens.js).
            Div(id="menu_injection_error"),
            Div(
                modal_confirm_button(
                    "OK",
                    cls="ml-auto",
                    hx_post="/menu/injection_log",
                    hx_include="closest form",
                    hx_target="#menu_injection_error",
                    hx_swap="innerHTML",
                    hx_disabled_elt="this",
                ),
            ),
            cls="flex flex-col gap-3",
        ),
        modal_id=modal_id,
        card_cls="gap-3",
    )

    actions = Div(
        quick_grid,
        injection_modal,
        InsulinPenModal(brands, now.date().isoformat()),
        RescueModal(),
        study_modals,
        cls="relative"
    )

    return actions
