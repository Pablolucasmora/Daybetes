from fasthtml.common import *
from DayBetes_food.components.menu.layout import IslandLogo
from DayBetes_food.components.injection_meal import MEAL_NOT_READ
from DayBetes_food.components.menu.sections import quick_actions


def _greeting(user):
    return H1(
        f"Hi {user.username}" if user else "Hi",
        cls="w-xs md:w-md px-1 text-2xl font-bold text-gray-900 truncate",
    )


def main_menu(
    user, latest_event, portions, pens, brands, review_count: int = 0, default_pen_id: int | None = None, today_daily=None,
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
    """The home page from the data the route read (code_conventions.md §1.4)."""

    return Header(IslandLogo()
                  ,cls="""
                  flex items-center justify-center
                  """), Div(
                      _greeting(user),
                      quick_actions(
                          latest_event, portions, pens, brands, review_count=review_count,
                          default_pen_id=default_pen_id,
                          today_daily=today_daily,
                          current_sensor=current_sensor,
                          glucose_card=glucose_card,
                          guess_reminder=guess_reminder,
                          morning_check_in=morning_check_in,
                          logging_mode=logging_mode,
                          injection_meals=injection_meals,
                          sensor_brands=sensor_brands,
                          check_in=check_in,
                          cart_meals=cart_meals,
                          usual_pens=usual_pens,
                      ),
                      cls="""
                      mt-2
                      flex flex-col items-center justify-center
                      gap-4
                      """)
