"""The meal of an injection in its two forms, `Log injection` and the edit of the
injection log (frontend_conventions.md §9.9). It is asked for when the pop-up
opens, and again when the time or the pen changes: both decide which meals fit."""

from fasthtml.common import *

from DayBetes_food.domain.constants import InsulinType

NO_MEAL_LABEL = "No meal · correction"
NEW_MEAL_VALUE = "new"  # creates the meal with the injection (code_conventions.md §11.2.20)

_FIELD_CLS = "web_input border border-white rounded-lg px-2 py-1 text-base w-full min-w-0"
_ASK_AGAIN = "change[['shot_hour','shot_date','insulin_pen_id'].includes(target.name)] from:closest form"


def _labelled(select, select_id: str):
    return Div(Label("Meal", cls="text-xs text-gray-600", **{"for": select_id}), select, cls="flex flex-col gap-1")


# No `choice` given: the field asks for its list itself.
MEAL_NOT_READ = object()


def InjectionMealField(select_id: str, *, event_id: int | None = None, is_chosen: bool = False, type_without_pen=InsulinType.RAPID, can_create: bool = False, choice=MEAL_NOT_READ):
    """Where the meals arrive. `is_chosen`: the injection already says its meal
    (or that it has none), so the list does not propose another one.
    `type_without_pen`: the type of an old injection that has no pen.
    `can_create`: offer `+ New meal`. `choice`: the list as the route read it
    (`dose_meal_choice`; None, no field for a dose that is not rapid). Without
    it, the field asks for it the first time its pop-up is seen."""
    asked = f"select_id={select_id}&type_without_pen={type_without_pen.value}" + ("&can_create=1" if can_create else "")
    if choice is MEAL_NOT_READ:
        content = (
            _labelled(Select(Option("Loading…"), id=select_id, disabled=True, cls=_FIELD_CLS), select_id),
            # Not sent as the field until the list arrives: "not loaded" is not "no meal".
            Input(type="hidden", name="meal_before", value=str(event_id or "")),
            Input(type="hidden", name="meal_chosen", value="1" if is_chosen else ""),
        )
        trigger = f"intersect once, {_ASK_AGAIN}"
    else:
        content = (
            InjectionMealSelect(select_id, choice.meals, choice.selected_id, choice.day, is_chosen=is_chosen, can_create=can_create)
            if choice is not None
            else ()
        )
        # A save can add the meal it is for (a planned one eaten meanwhile).
        trigger = f"{_ASK_AGAIN}, dbDataChanged from:body"
    return Div(
        *content,
        hx_get=f"/insulin/injection_meals?{asked}",
        hx_trigger=trigger,
        hx_include="closest form",
        hx_params="shot_hour,shot_date,insulin_pen_id,intake_event_id,meal_before,meal_chosen",
        hx_swap="innerHTML",
        hx_sync="this:replace",
        cls="empty:hidden",
    )


def _meal_text(meal, day) -> str:
    """`13:30 · Lunch`, with its date on another day, and `· in cart` for a
    meal not confirmed yet."""
    if meal.at is None:
        when = None
    else:
        when = f"{meal.at:%H:%M}" if meal.at.date() == day else f"{meal.at:%d %b %H:%M}"
    return " · ".join(part for part in (when, meal.title, "in cart" if meal.in_cart else None) if part)


def InjectionMealSelect(select_id: str, meals, selected_id: int | None, day, *, is_chosen: bool, can_create: bool = False, is_new: bool = False):
    """The meals around the injection, those in the cart (`· in cart`), and
    `No meal · correction`. `day`: the local
    day of the injection; a meal of another one says its date. `can_create`
    adds `+ New meal`, and `is_new` says it is the one chosen."""
    options = [Option(_meal_text(meal, day), value=str(meal.id), selected=meal.id == selected_id) for meal in meals]
    options.append(Option(NO_MEAL_LABEL, value="", selected=selected_id is None and not is_new))
    if can_create:
        options.append(Option("+ New meal", value=NEW_MEAL_VALUE, selected=is_new))
    return (
        _labelled(
            Select(
                *options,
                id=select_id,
                name="intake_event_id",
                # From here on, a change of the time keeps what the user chose.
                onchange="this.form.elements.meal_chosen.value='1';",
                cls=_FIELD_CLS,
            ),
            select_id,
        ),
        Input(type="hidden", name="meal_chosen", value="1" if is_chosen else ""),
    )
