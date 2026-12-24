from fasthtml.common import *
from DayBetes_food.components.cart.cart_shared import (
    calculate_macro_summary_metrics,
    macro_color,
    parse_source_macro,
    portion_intake_amount,
    portion_macro_amount,
)
from DayBetes_food.components.injection_zone import (
    InjectionZonePicker,
)
from DayBetes_food.components.modal import (
    modal_confirm_button,
    ModalLayer,
)
from DayBetes_food.components.food.rescue import RescueModal
from DayBetes_food.components.injection_meal import MEAL_NOT_READ, InjectionMealField
from DayBetes_food.components.insulin_pen import InsulinPenModal, PenSelect, open_pen_modal_js
from DayBetes_food.components.menu.kit import GlucoseStrip, Kit, Shelf
from DayBetes_food.components.pen_art import DosePen
from DayBetes_food.components.study_log import home_logs
from DayBetes_food.components.meal_types import MEAL_TYPE_LABELS
from DayBetes_food.domain.constants import InsulinType, LoggingMode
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


def _ticket(stub, *body, **attrs):
    return Div(
        Div(*stub, cls="meal_ticket_stub"), Div(*body, cls="meal_ticket_body"),
        cls="web_container meal_ticket" + (" cursor-pointer" if attrs else ""), **attrs,
    )


def _current_meal_card(latest_event, portions, cart_meals: int = 1):
    """What the user is eating now, as a ticket: on its stub the carbs, the number
    the insulin dose depends on. Tapping it opens the cart, whose floating button
    the home does not show (frontend §14), so it also says how many more wait there."""
    if not latest_event:
        return _ticket(
            (Span("–", cls="meal_ticket_carbs"), Span("g carbs", cls="meal_ticket_unit")),
            P("Current meal", cls="web_section_label"),
            P("No meal in progress", cls="text-base font-semibold"),
            P("Add a food and a new meal starts.", cls="text-xs text-muted"),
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
            f"{len(portions)} item{'s' if len(portions) != 1 else ''}",
        )
        if part
    )
    more = f"+{cart_meals - 1} in cart ›" if cart_meals > 1 else "Open cart ›"
    return _ticket(
        (
            Span(f"{totals['carbs']:.0f}", cls="meal_ticket_carbs"),
            Span(
                "g carbs",
                Span(
                    cls="h-2 w-2 rounded-full",
                    style=f"background-color: {reliability};",
                    title="Data reliability (green = reliable, red = uncertain)",
                ),
                cls="meal_ticket_unit",
            ),
        ),
        Div(
            P("Current meal", cls="web_section_label"),
            Span(more, cls="text-xs font-semibold text-ink shrink-0"),
            cls="flex items-center justify-between gap-2",
        ),
        H2(latest_event.name or f"Meal #{latest_event.id}", cls="text-base font-semibold truncate"),
        P(subtitle, cls="text-xs text-muted truncate"),
        P(
            f"{totals['calories']:.0f} kcal · F {totals['fats']:.0f} · P {totals['proteins']:.0f} · Fiber {totals['fiber']:.0f}",
            cls="text-xs text-muted truncate",
        ),
        role="button",
        tabindex="0",
        hx_get="/cart",
        hx_target="#main_content",
        hx_push_url="true",
        # Rises as from the floating button (static/js/cart_button.js).
        data_cart_open="true",
        **{
            "hx-on:keydown": (
                "if(event.key==='Enter' || event.key===' '){"
                "event.preventDefault();"
                "this.click();"
                "}"
            )
        },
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


def _page_attrs(url: str) -> dict:
    return {"hx_get": url, "hx_target": "#main_content", "hx_push_url": "true"}


def _add_food_block(quick: bool):
    """The ways to add food: what was eaten, looked up in Food or scanned, and, as
    text, the ones used now and then. Quick mode has no cart, so only Food, where
    choosing a food saves it (frontend §9.2, §9.27)."""
    search = Button("What did you eat?", type="button", cls="home_search_text", **_page_attrs("/food"))
    if quick:
        return Div(_section_title("Log a meal"), Div(search, cls="home_search"), cls="flex flex-col gap-2")
    links = (
        ("Only carbs", "/food/quick_add/form"),
        ("New food", "/food/create/catalog/form"),
        ("New dish", "/food/create/manual_intake/form"),
        # The Fridge pill of Food, with the current meal already chosen (§9.2).
        ("From fridge", "/food?filter=fridge"),
    )
    return Div(
        _section_title("Add to your meal"),
        Div(
            search,
            Button(
                Img(src="/images/ui/bar_code.svg", alt="", cls="w-6 h-6 invert"),
                type="button",
                aria_label="Scan a barcode",
                cls="home_search_scan",
                **_page_attrs("/scanner"),
            ),
            cls="home_search",
        ),
        Div(
            *[Button(label, type="button", cls="kit_link py-1.5", **_page_attrs(url)) for label, url in links],
            cls="flex justify-between px-1",
        ),
        cls="flex flex-col gap-2",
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
    cart_meals: int = 1,
    usual_pens=None,
):
    """`usual_pens`: the id of the default pen of each insulin type.
    `injection_meals`: the Meal field of `Log injection` as the route read it
    (`dose_meal_choice`, frontend §9.9); `sensor_brands`, the applicator's
    brands (§9.21). Both drawn with the page, so their pop-ups open full."""
    default_pen_type = next((pen.insulin_type for pen in pens if pen.id == default_pen_id), None)
    kit_pens = [pen for kind in InsulinType for pen in pens if pen.id == (usual_pens or {}).get(kind)]
    now = local_now()
    modal_id = "menu_injection_modal"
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

    auto_check_in, study_modals = home_logs(
        now, today_daily, current_sensor, morning_check_in=morning_check_in, sensor_brands=sensor_brands,
        check_in=check_in,
    )
    quick = logging_mode is LoggingMode.QUICK
    blocks = Div(
        # The glucose of now and the glucometer go first (frontend §9.2, §9.24).
        GlucoseStrip(glucose_card),
        # Quick mode has no meal in progress, only a planned one left to confirm (§9.27).
        None if quick and not latest_event else _current_meal_card(latest_event, portions, cart_meals),
        _review_reminder(review_count),
        # A day without logged meals to confirm (frontend §9.26).
        guess_reminder,
        _add_food_block(quick),
        Div(_section_title("Log right away"), Shelf(), cls="flex flex-col gap-2"),
        Div(
            Div(
                _section_title("Your kit"),
                Div(
                    Button("New pen", type="button", cls="kit_link py-1.5", onclick=open_pen_modal_js()),
                    # Meds, periods, notes and every log (§9.18).
                    Button("All logs", type="button", cls="kit_link py-1.5", **_page_attrs("/log")),
                    cls="flex gap-4 px-1",
                ),
                cls="flex items-center justify-between",
            ),
            Kit(
                kit_pens,
                modal_id,
                now,
                # The pop-up proposes the basal pen until its dose of the day is in (§8.4).
                basal_done=default_pen_type is not InsulinType.BASAL,
                current_sensor=current_sensor,
                morning_check_in=morning_check_in,
                check_in_done=today_daily is not None,
                **auto_check_in,
            ),
            cls="flex flex-col gap-1",
        ),
        cls="w-xs md:w-md flex flex-col gap-5",
    )

    injection_modal = ModalLayer(
        P("Log injection", cls="text-lg font-semibold"),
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
                Label(
                    "Dose (U)",
                    # Optional only for rapid: hidden when the chosen pen is basal.
                    Span(
                        " - optional",
                        data_menu_dose_optional="true",
                        cls="hidden" if default_pen_type is InsulinType.BASAL else None,
                    ),
                    cls="text-xs text-gray-600",
                    **{"for": "menu_injection_units"},
                ),
                DosePen(pens, default_pen_id, input_id="menu_injection_units"),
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
            ),
            InjectionMealField("menu_injection_meal", can_create=True, choice=injection_meals),
            InjectionZonePicker(),
            # Form errors land here (code_conventions.md §9.5); the pop-up closes
            # only on success, with `injectionLogged` (static/js/insulin_pens.js).
            Div(id="menu_injection_error"),
            Div(
                modal_confirm_button(
                    "Log injection",
                    cls="w-full",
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
        card_cls="gap-3 max-h-[88vh] overflow-y-auto",
    )

    actions = Div(
        blocks,
        injection_modal,
        InsulinPenModal(brands, now.date().isoformat()),
        RescueModal(),
        study_modals,
        # The ticket opens the cart here (frontend §14).
        data_hide_cart="true",
        cls="relative"
    )

    return actions
