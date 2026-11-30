"""Dataclasses and pure rules of `recipe` (code_conventions.md §3.1, §3.6, §7.11, §11.2.4).

This module imports no psycopg, routes or components. The SQL-row-to-dataclass
conversion lives in DayBetes_food/database/mappers.py.
"""

from dataclasses import dataclass
from datetime import datetime

from DayBetes_food.domain.constants import (
    ConservationMethod,
    CookingMethod,
    FoodPhysicalState,
    MealType,
    StorageLocation,
    parse_enum,
)
from DayBetes_food.domain.food import normalize_food_text
from DayBetes_food.domain.fridge import KeepPart
from DayBetes_food.domain.nutrition import NumericRange, parse_number
from DayBetes_food.domain.portion_detail import parse_amount_grams
from DayBetes_food.errors import ValidationError

RECIPE_NAME_MAX_LENGTH = 255  # = VARCHAR(255)
# TEXT column: the limit is a domain rule (§7.3). It is this large because the
# notes can hold the whole preparation of the dish.
RECIPE_NOTES_MAX_LENGTH = 20000
RECIPE_SERVINGS_RANGE = NumericRange(1, 100)
# What is added to a meal can be half a serving (measurement_conventions.md §4.7).
RECIPE_ADD_SERVINGS_RANGE = NumericRange(0.01, 100)

# Rescue has its own flow and never carries insulin, so it is not a recipe type
# (frontend_conventions.md §9.6).
# Not rescue, which has its own flow, nor drink, logged on its own at the moment.
RECIPE_MEAL_TYPES = tuple(meal_type for meal_type in MealType if meal_type not in (MealType.RESCUE, MealType.DRINK))


def parse_recipe_name(raw) -> str:
    """Required name, normalized (normalize_food_text), <= 255 characters."""
    name = normalize_food_text(raw)
    if not name:
        raise ValidationError("Recipe name is required.", fields={"name": "required"})
    if len(name) > RECIPE_NAME_MAX_LENGTH:
        raise ValidationError(
            f"Recipe name must be {RECIPE_NAME_MAX_LENGTH} characters or fewer.", fields={"name": "too_long"}
        )
    return name


def parse_recipe_notes(raw) -> str | None:
    """Optional free text: strip only (line breaks are kept); '' -> None; never truncated."""
    notes = str(raw or "").strip()
    if not notes:
        return None
    if len(notes) > RECIPE_NOTES_MAX_LENGTH:
        raise ValidationError(
            f"Notes must be {RECIPE_NOTES_MAX_LENGTH} characters or fewer.", fields={"notes": "too_long"}
        )
    return notes


def parse_recipe_meal_type(raw) -> MealType | None:
    """Closed list without rescue; '' -> None; anything else -> 422 (§7.7)."""
    meal_type = parse_enum(MealType, raw, field="meal_type")
    if meal_type is MealType.RESCUE:
        raise ValidationError("A recipe cannot be a rescue.", fields={"meal_type": "invalid"})
    return meal_type


def parse_recipe_meal_types(raw) -> tuple[MealType, ...]:
    """The meal types of a filter, comma-separated, each one as parse_recipe_meal_type.
    Without repeats; '' -> nothing, which means no filter (frontend §9.3)."""
    parsed = (parse_recipe_meal_type(part) for part in str(raw or "").split(","))
    return tuple(dict.fromkeys(meal_type for meal_type in parsed if meal_type))


def parse_recipe_extra_meal_types(raw_values, main: MealType | None) -> tuple[MealType, ...]:
    """Other meal types of a recipe, besides its main one (code_conventions.md §11.2.4).

    Marking the main one as well says nothing new, so it is left out. They need a main
    one, which is what an event created from the recipe takes (422 otherwise).
    """
    parsed = dict.fromkeys(meal_type for raw in raw_values or () if (meal_type := parse_recipe_meal_type(raw)))
    parsed.pop(main, None)
    if parsed and main is None:
        raise ValidationError(
            "Choose the main meal type before adding others.", fields={"extra_meal_types": "requires_meal_type"}
        )
    return tuple(parsed)


def parse_recipe_servings(raw) -> int | None:
    """Optional whole number from 1 to 100 (measurement_conventions.md §4.7)."""
    try:
        servings = parse_number(raw, "servings", RECIPE_SERVINGS_RANGE, integer=True)
    except ValidationError as error:
        raise ValidationError("Servings must be a whole number from 1 to 100.", fields=error.fields) from error
    return None if servings is None else int(servings)


def parse_recipe_add_servings(raw) -> float:
    """Required decimal from 0.01 to 100."""
    try:
        servings = parse_number(raw, "servings", RECIPE_ADD_SERVINGS_RANGE)
    except ValidationError as error:
        raise ValidationError("Servings must be a number from 0.01 to 100.", fields=error.fields) from error
    if servings is None:
        raise ValidationError("Choose how many servings to add.", fields={"servings": "required"})
    return servings


def recipe_total_grams(amounts) -> float:
    """The grams of a recipe as written: the sum of its ingredients (§4.7)."""
    return float(sum(float(amount or 0.0) for amount in amounts))


def recipe_scale(
    chosen_servings: float | None, chosen_grams: float | None, recipe_servings: int | None, total_g: float
) -> float:
    """What each ingredient is multiplied by (§4.7): the chosen grams over the
    recipe's total, or the chosen servings over its servings; 1, the whole recipe,
    without either. The server computes it from the recipe (§7.13)."""
    if chosen_grams is not None:
        if total_g <= 0:
            raise ValidationError("This recipe has no grams to share out.", fields={"amount": "invalid"})
        return chosen_grams / total_g
    if chosen_servings is None or recipe_servings is None:
        return 1.0
    return chosen_servings / recipe_servings


def base_recipe_serving_g(total_g: float, recipe_servings: int | None) -> float:
    """One serving of a base recipe offered as a food: its total over its servings,
    or all of it without servings (measurement §4.7)."""
    return total_g / recipe_servings if recipe_servings else total_g


def scaled_recipe_amount(amount: float, factor: float) -> float:
    """Grams of an ingredient for the chosen amount (§4.7), within the limits."""
    if factor == 1.0:
        return amount
    try:
        return parse_amount_grams(amount * factor)
    except ValidationError as error:
        raise ValidationError(
            "With this amount an ingredient would be outside the limit of 100000 g.",
            fields={"amount": "out_of_range"},
        ) from error


def recipe_meal_type_from_event(meal_type: MealType | None) -> MealType | None:
    """Meal type of a recipe saved from a cart event: a rescue leaves it empty."""
    return None if meal_type is MealType.RESCUE else meal_type


@dataclass(frozen=True)
class RecipeRead:
    id: int
    user_id: int  # owner: recipe.users_id, NOT NULL (§3.5)
    origin_root_id: int | None
    name: str
    meal_type: MealType | None  # the main one: what an event created from the recipe takes
    extra_meal_types: tuple[MealType, ...]  # others it is also eaten as; only for search
    notes: str | None
    servings: int | None  # None = the recipe is added whole
    is_published: bool
    created_at: datetime
    updated_at: datetime
    is_favorite: bool  # SQL: in the viewer's favorites
    can_edit: bool  # SQL: owned by the viewer
    is_base: bool = False  # a sauce or dough: one row in the cart (measurement §4.7)


@dataclass(frozen=True)
class RecipeCreate:
    """No is_published: the DB default FALSE makes it personal (§11.4.1)."""

    user_id: int
    origin_root_id: int | None
    name: str
    meal_type: MealType | None
    notes: str | None
    servings: int | None
    extra_meal_types: tuple[MealType, ...] = ()
    is_base: bool = False


@dataclass(frozen=True)
class RecipeUpdate:
    """FULL replacement of the editable fields (the edit form sends all of them):
    None means NULL (§3.4, §7.4). It does not contain users_id, origin_root_id or
    is_published. Its field list IS the update whitelist (§4.6, §7.11)."""

    name: str
    meal_type: MealType | None
    extra_meal_types: tuple[MealType, ...]
    notes: str | None
    servings: int | None
    is_base: bool = False


@dataclass(frozen=True)
class RecipeRequest:
    """Recipe form already parsed and validated (§3.1, §7.11); never reaches persistence."""

    name: str
    meal_type: MealType | None
    extra_meal_types: tuple[MealType, ...]
    notes: str | None
    servings: int | None
    favorite: bool | None  # None = field absent (edit form)
    is_base: bool = False


@dataclass(frozen=True)
class PortionPreparation:
    """Preparation of an ingredient for this meal; it is not written to the recipe."""

    cooking: CookingMethod | None
    conservation: ConservationMethod | None
    final_state: FoodPhysicalState | None


@dataclass(frozen=True)
class RecipeAddRequest:
    """The step before adding a recipe to a meal, already parsed (§3.1, §7.11)."""

    event_id: int | None  # None = a new meal
    plate_id: int | None  # None = new plate; only applies to a recipe with one plate
    servings: float | None  # None = field absent: the recipe has no servings
    preparations: dict[int, PortionPreparation]  # by the recipe portion's id
    # To plate (measurement §4.7): the weighed part that goes on the plate; the rest
    # goes into `leftover_containers` new containers. None = all of it to the meal.
    to_plate: KeepPart | None = None
    leftover_location: StorageLocation = StorageLocation.FRIDGE
    leftover_containers: int = 1
    # In grams instead of servings (§4.7): the ingredients share them out in proportion.
    grams: float | None = None
    # The meal is an eaten one, from the history mode of Food (frontend §9.14).
    eaten: bool = False
