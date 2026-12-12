"""Splash buttons: the oils and dressings a user adds to a plate with one tap
(code_conventions.md §11.2.22, frontend_conventions.md §9.5 and §9.21)."""

from dataclasses import dataclass

from DayBetes_food.domain.constants import AmountMethod, PortionOrigin
from DayBetes_food.domain.food import FOOD_DEFAULT_PORTION_RANGE
from DayBetes_food.domain.nutrition import parse_number
from DayBetes_food.errors import ValidationError

# At most four buttons per user, in this order (ck_splash_button_position).
SPLASH_BUTTONS_MAX = 4
# The grams of a splash are a serving of that food, so they share its range.
SPLASH_BUTTON_AMOUNT_RANGE = FOOD_DEFAULT_PORTION_RANGE
# What the grams field of Settings starts at: "about 10 g" (audit/deuda_pendiente.md).
SPLASH_BUTTON_DEFAULT_GRAMS = 10
# A splash is a household measure (U2, study_conventions.md §6.3).
SPLASH_AMOUNT_METHOD = AmountMethod.HOUSEHOLD


@dataclass(frozen=True)
class SplashButtonRead:
    """One button of the user's list. `available` is False when the user can no
    longer see the food (unpublished or archived and not kept): it stays in
    Settings to be removed, but the cart does not offer it."""

    id: int
    position: int
    origin: PortionOrigin
    origin_id: int
    name: str
    amount_g: float
    available: bool


def parse_splash_grams(raw) -> float:
    """The grams typed in Settings: above 0 and up to the serving limit. Empty is
    an error: a button always adds a known amount."""
    try:
        value = parse_number(raw, "amount_g", SPLASH_BUTTON_AMOUNT_RANGE)
    except ValidationError as error:
        raise ValidationError(
            f"The grams must be a number above 0 and up to {int(SPLASH_BUTTON_AMOUNT_RANGE.maximum)}.",
            fields=error.fields,
        ) from error
    if value is None:
        raise ValidationError("Write how many grams a splash is.", fields={"amount_g": "required"})
    return float(value)


def splash_label(button: SplashButtonRead) -> str:
    """What the cart button says after its `+`: `Olive oil 10 g`."""
    return f"{button.name} {button.amount_g:g} g"
