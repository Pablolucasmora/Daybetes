"""Dataclasses and pure rules for `portion_detail` (conventions §3.1, §3.6).

This module imports no psycopg, routes or components. The SQL-row-to-dataclass
conversion lives in DayBetes_food/database/mappers.py, not here.

A row of `portion_detail` is one amount of a food assigned to a destination.
It has two exclusive arcs, both reinforced with `num_nonnulls(...) = 1`:
origin (`catalog` | `manual_intake`) and destination (`intake_event` |
`recipe` | `fridge`).
"""

import math
from dataclasses import dataclass
from datetime import datetime

from DayBetes_food.domain.constants import (
    PUBLISHED_MACROS_SOURCES,
    WEIGHED_AMOUNT_METHODS,
    AmountInputUnit,
    AmountMethod,
    FractionMethod,
    ConservationMethod,
    CookingMethod,
    FoodCategory,
    FoodPhysicalState,
    LoggingField,
    MacrosSource,
    MASS_SANITY_MAX_G,
    Clear,
    PortionDestination,
    PortionOrigin,
    Ripeness,
)
from DayBetes_food.domain.logging_fields import SHOW_ALL
from DayBetes_food.errors import ValidationError

# Upper sanity bound of a portion amount, shared with intake_event
# (measurement_conventions.md 4.4 / 6.9.2). Same value as the CHECK
# ck_portion_detail_amount_range in database/schema.py.
PORTION_DETAIL_AMOUNT_MAX_G = MASS_SANITY_MAX_G

# Range of offset_minutes (measurement_conventions.md 4.5). Same values as
# intake_plate.offset_minutes: the template cannot accept a range the row
# would reject (4.6.2).
PORTION_DETAIL_OFFSET_MIN_MINUTES = -300
PORTION_DETAIL_OFFSET_MAX_MINUTES = 300

# Closed set per preparation field (decision 2026-09-25, §4.1). The text-to-enum
# conversion already happened at the boundary with parse_enum.
_PREPARATION_ENUMS = {
    "cooking": CookingMethod,
    "conservation": ConservationMethod,
    "final_state": FoodPhysicalState,
    "ripeness": Ripeness,
}


# Ripeness is only given to the fruits of a meal (study_conventions.md §6.3).
RIPENESS_CATEGORY = FoodCategory.FRUITS


def ripeness_applies(destination: PortionDestination, category: str | None) -> bool:
    """Whether a portion can carry a ripeness: a meal portion of a `fruits` food.
    A dish (`manual_intake`) has no category, so never."""
    return destination is PortionDestination.INTAKE_EVENT and category == RIPENESS_CATEGORY.value


# Conservation only matters in foods with starch (study_conventions.md §2.1,
# "Preparación de los alimentos"; call with Serafín Murillo of 2026-12-02):
# cooling changes their starch, not protein or fat. Fruit is kept for the
# starchy ones (banana); a dish (`manual_intake`) has no category and is usually
# a mixed dish kept in a container, so it always carries it.
CONSERVATION_CATEGORIES = frozenset(
    {FoodCategory.CEREALS.value, FoodCategory.TUBERS.value, FoodCategory.LEGUMES.value, FoodCategory.FRUITS.value}
)


# What each food asks for (study_conventions.md §2.1, "Qué se pide en cada
# alimento", decision of the user of 2026-12-12; call with Serafín Murillo of
# 2026-12-02): cooking only changes the glucose in starchy foods, so only they
# ask for it. Foods with no preparation never carry cooking or conservation;
# the rest (protein foods, vegetables, fruit, oils) may have one set by hand.
COOKING_ASKED_CATEGORIES = frozenset(
    {FoodCategory.CEREALS.value, FoodCategory.TUBERS.value, FoodCategory.LEGUMES.value}
)
NO_PREPARATION_CATEGORIES = frozenset(
    {
        FoodCategory.BEVERAGES.value,
        FoodCategory.CONDIMENTS.value,
        FoodCategory.SAUCES.value,
        FoodCategory.SUPPLEMENTS.value,
        FoodCategory.SWEETS.value,
    }
)
# Oil is a condiment, but frying with it may be worth marking: optional.
COOKING_OPTIONAL_SUBTYPES = frozenset({"oil"})


def cooking_applies(origin: PortionOrigin, category: str | None, subtype: str | None) -> bool:
    """Whether a portion of this food can carry a cooking or a conservation at
    all: not a catalog food with no preparation (a coffee, soy sauce), unless it
    is an oil."""
    if origin is not PortionOrigin.CATALOG or category not in NO_PREPARATION_CATEGORIES:
        return True
    return (subtype or "").strip().lower() in COOKING_OPTIONAL_SUBTYPES


def cooking_asked(origin: PortionOrigin, category: str | None) -> bool:
    """Whether the preparation to confirm asks for the cooking: dishes, starchy
    categories, and a catalog food with no category, as before the levels.
    Sweet corn is a cereal and peas a legume, so no vegetable asks for it."""
    return origin is not PortionOrigin.CATALOG or category is None or category in COOKING_ASKED_CATEGORIES


def conservation_applies(origin: PortionOrigin, category: str | None) -> bool:
    """Whether a portion of this food carries a conservation: any dish, or a
    catalog food of a starchy category or fruit."""
    return origin is PortionOrigin.MANUAL_INTAKE or category in CONSERVATION_CATEGORIES


def parse_amount_grams(value) -> float:
    """Validate a mass in grams before it reaches the database (7.5).

    Rejects NaN/Infinity, non-positive values and anything above the sanity
    ceiling. The CHECK in the database is the last barrier, not the first: a
    constraint violation would surface as a 500 instead of a 422.
    """
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValidationError("amount_not_finite")
    if value <= 0:
        raise ValidationError("amount_not_positive")
    if value > PORTION_DETAIL_AMOUNT_MAX_G:
        raise ValidationError("amount_above_max")
    return float(value)


def group_serving_g(portions: list["PortionDetailRead"]) -> float | None:
    """Grams of one serving of the group, copied when the recipe was added
    (measurement §4.7). Two additions with different servings keep the first one's; None
    when none was copied (no servings, or added before 2026-12-13)."""
    return next((float(p.recipe_group_serving_g) for p in portions if p.recipe_group_serving_g), None)


def amount_to_grams(value: float, unit: AmountInputUnit, serving_grams: float | None) -> float:
    """Convert an amount typed in `unit` to grams (measurement_conventions.md 4.2, 11).

    The single server-side conversion of every amount boundary (decision
    2026-09-22): `lb`/`oz` use the exact factor of the central enum, `portion`
    uses `serving_grams` —the food's serving, which the caller resolves from
    the database, never from a hidden form field (code_conventions.md 7.13)—
    and `g` is identity. `%` is not a mass and is rejected here: it is always
    relative to a total the caller owns. A `portion` unit with no serving
    (`serving_grams is None`) is rejected (H15, decision 2026-09-25). The
    result is not validated; the caller applies `parse_amount_grams` to it.
    """
    unit = AmountInputUnit(unit)
    if unit is AmountInputUnit.PORTION:
        if serving_grams is None:
            raise ValidationError("amount_unit_not_admitted")
        return value * float(serving_grams)
    if unit.grams_factor is None:
        raise ValidationError("amount_unit_not_admitted")
    return value * unit.grams_factor


def validate_preparation_choice(field: str, value):
    """Validate `cooking`/`conservation`/`final_state`/`ripeness` against its enum (T2.2).

    Defence in depth (7.10): persistence cannot accept any string just because
    the live list is used in presentation. `None` is "no value" and passes;
    the `CLEAR` sentinel is an order to empty and is checked before calling.
    """
    if value is None:
        return None
    enum_cls = _PREPARATION_ENUMS[field]
    if not isinstance(value, enum_cls):
        raise ValidationError(f"invalid_{field}")
    return value


@dataclass(frozen=True)
class PortionSourceRead:
    """The food a portion points to, read through the JOIN of its origin arc.

    Lives here, and not inside PortionDetailRead as loose keys, because these
    columns belong to catalog/manual_intake: the portion row does not store a
    single nutritional value (finding 1, still open).
    """
    name: str | None
    unit_g: float | None           # catalog.default_portion | manual_intake.default_portion; None = no serving
    category: str | None
    subtype: str | None
    # manual_intake only (§11.2.3); always False for catalog. A quick add
    # cannot be reused, so it cannot go into a recipe.
    is_quick_add: bool
    cooking_factor: float | None  # catalog only; None for manual_intake
    # The food's U1, read live (measurement §6.11, study §6.3): the portion
    # does not store a copy. None = not given.
    macros_source: MacrosSource | None
    calories_100g: float | None
    carbs_100g: float | None
    sugars_100g: float | None
    fats_100g: float | None
    saturated_100g: float | None
    proteins_100g: float | None
    fiber_100g: float | None
    caffeine: float | None = None  # mg/100 g
    alcohol: float | None = None  # g/100 g


def has_no_macros(carbs, fats, proteins) -> bool:
    """A food without macros, such as water: carbs, fat and protein known and 0
    (measurement §6.6). An unknown one (None) makes it a normal food. It asks for
    no preparation and shows only its amount (frontend §9.15)."""
    return all(value is not None and float(value) == 0.0 for value in (carbs, fats, proteins))


def source_has_no_macros(source: PortionSourceRead) -> bool:
    """`has_no_macros` of the food a portion points to. A source without these
    values (a quick add's partial read) is a normal food."""
    return has_no_macros(*(getattr(source, f"{macro}_100g", None) for macro in ("carbs", "fats", "proteins")))


@dataclass(frozen=True)
class PortionDetailRead:
    id: int
    origin: PortionOrigin
    origin_id: int
    destination: PortionDestination
    destination_id: int
    plate_id: int | None
    recipe_plate_id: int | None
    amount: float
    cooking: CookingMethod | None
    conservation: ConservationMethod | None
    final_state: FoodPhysicalState | None
    ripeness: Ripeness | None       # fruits of a meal only; None = not given (study §6.3)
    amount_method: AmountMethod | None  # U2; None = not given (study §6.3)
    is_cooked_weight: bool
    offset_minutes: int | None
    eaten_at: datetime | None      # exact time the offset was written as; None = minutes (measurement §4.5.1)
    source_fridge_id: int | None   # the container it was taken from (measurement §4.8.4)
    created_at: datetime
    updated_at: datetime
    source: PortionSourceRead
    # How the fraction that split its amount was obtained (study §6.3); None = never split.
    split_method: FractionMethod | None = None
    # Name of the base recipe it came with, a copy (measurement §4.7); None = not from one.
    recipe_group: str | None = None
    # Grams of one serving of that recipe, copied with its name; None = no servings.
    recipe_group_serving_g: float | None = None


def check_cooked_weight(origin: PortionOrigin, cooking_factor: float | None, value: bool, *, current: bool = False) -> None:
    """Whether a portion of this food can be marked as weighed cooked
    (`is_cooked_weight`). Unmarking is always allowed.

    - A dish (`manual_intake`) has no cooking factor, so its portions are never
      cooked-weighed (measurement_conventions.md §5.2).
    - A catalog food without a factor cannot be marked either (decision
      2026-09-24 / R4), but a portion that already had it (`current`) keeps it
      to be unmarked.

    Raises:
        ValidationError: the portion cannot be weighed cooked.
    """
    if not value or current:
        return
    if origin is PortionOrigin.MANUAL_INTAKE:
        raise ValidationError("Cooked weight only applies to catalog foods.")
    if origin is PortionOrigin.CATALOG and cooking_factor is None:
        raise ValidationError("This food has no cooking factor, so it cannot be weighed cooked.")


@dataclass(frozen=True)
class PortionDetailCreate:
    origin: PortionOrigin
    origin_id: int
    destination: PortionDestination
    destination_id: int
    amount: float
    plate_id: int | None = None
    recipe_plate_id: int | None = None
    cooking: CookingMethod | None = None
    conservation: ConservationMethod | None = None
    final_state: FoodPhysicalState | None = None
    ripeness: Ripeness | None = None
    amount_method: AmountMethod | None = None
    is_cooked_weight: bool = False
    offset_minutes: int | None = None
    # Exact time the offset was written as (measurement §4.5.1). None with an
    # offset given: minutes. Both None: inherited from the plate.
    eaten_at: datetime | None = None
    source_fridge_id: int | None = None
    split_method: FractionMethod | None = None
    # Meal portions only: the base recipe it came with (measurement §4.7).
    recipe_group: str | None = None
    # And the grams of one of its servings, when it has them (§4.7).
    recipe_group_serving_g: float | None = None


@dataclass(frozen=True)
class PortionDetailUpdate:
    """Partial update. None = leave as is; CLEAR = write NULL (7.4)."""
    cooking: CookingMethod | None | Clear = None
    conservation: ConservationMethod | None | Clear = None
    final_state: FoodPhysicalState | None | Clear = None
    ripeness: Ripeness | None | Clear = None


# ============================================
# Amounts and event metrics over portions
# ============================================

# Macro of the food and the event coverage metric it feeds (measurement_conventions.md §6.6).
MACRO_COVERAGE_KEYS = (
    ("carbs", "carbs_coverage"),
    ("sugars", "sugars_coverage"),
    ("fats", "fats_coverage"),
    ("saturated", "saturated_coverage"),
    ("proteins", "proteins_coverage"),
    ("fiber", "fiber_coverage"),
)


def parse_source_macro(portion, macro_key: str):
    return getattr(portion.source, f"{macro_key}_100g")


def portion_intake_amount(portion) -> float:
    """Amount of a portion in grams (measurement_conventions.md 4.4).

    `portion_detail` has a single amount column since decision 2026-09-18.
    """
    return float(portion.amount)


def raw_amount(amount: float, origin: PortionOrigin, is_cooked_weight: bool, cooking_factor: float | None) -> float:
    """Amount used to compute macros (measurement_conventions.md 5.2).

    catalog macros are expressed per 100 g of RAW food, so a weight taken
    already cooked is converted back with cooking_factor = cooked/raw. The
    conversion is never persisted: `amount` keeps what the user weighed
    (decision 2026-09-18). Only catalog origins; manual_intake has no factor.
    """
    amount = float(amount)
    if not is_cooked_weight or origin is not PortionOrigin.CATALOG:
        return amount
    if cooking_factor is None:
        # Defence of the calculation for inherited portions (decisions
        # 2026-09-24 / 2026-09-25), not a default value.
        return amount
    return amount / cooking_factor if cooking_factor > 0 else amount


def portion_macro_amount(portion) -> float:
    """`raw_amount` of a stored portion."""
    return raw_amount(portion.amount, portion.origin, portion.is_cooked_weight, portion.source.cooking_factor)


# Relative margin of a portion's carbs, by how its amount and its macros were
# obtained (decision of the user of 2026-11-22, frontend_conventions.md §9.11):
# the two add up. An amount not given counts as the widest; macros not given as a
# table's, since `macros_source` NULL never means estimated (measurement §6.11).
AMOUNT_MARGIN = {
    AmountMethod.KITCHEN_SCALE: 0.05,
    AmountMethod.POCKET_SCALE: 0.05,
    AmountMethod.PACKAGE: 0.05,
    AmountMethod.USUAL_AMOUNT: 0.15,
    AmountMethod.HOUSEHOLD: 0.30,
    AmountMethod.EYEBALL: 0.30,
    AmountMethod.AI_ESTIMATE: 0.30,
}
MACROS_MARGIN = {
    MacrosSource.LABEL: 0.05,
    MacrosSource.OFFICIAL: 0.05,
    MacrosSource.REFERENCE_DB: 0.15,
    MacrosSource.INGREDIENTS: 0.15,
    MacrosSource.OPEN_FOOD_FACTS: 0.15,
    MacrosSource.AI_ESTIMATE: 0.30,
    MacrosSource.OWN_ESTIMATE: 0.30,
}
UNKNOWN_AMOUNT_MARGIN = 0.30
UNKNOWN_MACROS_MARGIN = 0.15
# A portion within this margin is "measured" (a green dot); wider is estimated.
MEASURED_MARGIN_MAX = 0.20


def portion_carbs_margin(portion) -> float:
    """Relative margin of a portion's carbs: its amount's plus its macros'."""
    amount = AMOUNT_MARGIN.get(portion.amount_method, UNKNOWN_AMOUNT_MARGIN)
    macros = MACROS_MARGIN.get(portion.source.macros_source, UNKNOWN_MACROS_MARGIN)
    return amount + macros


def carbs_range(portions) -> tuple[float, float]:
    """The meal's carbs as a range (low, high): each portion's carbs give or take
    its margin, never below 0."""
    low = high = 0.0
    for portion in portions:
        carbs = portion_carbs(portion)
        margin = carbs * portion_carbs_margin(portion)
        low += max(0.0, carbs - margin)
        high += carbs + margin
    return low, high


def portion_carbs(portion) -> float:
    """Carbohydrates of a stored portion in grams; 0 when its food has none given."""
    per_100 = parse_source_macro(portion, "carbs")
    return 0.0 if per_100 is None else portion_macro_amount(portion) * float(per_100) / 100.0


def calculate_macro_summary_metrics(portions) -> dict:
    total_amount = sum(portion_intake_amount(p) for p in portions)
    amount_confidence_num = 0.0
    quality_confidence_num = 0.0
    for portion in portions:
        amount = portion_intake_amount(portion)
        # Only a scale or the package weight count as measured (measurement
        # §6.4); NULL ("not given") counts as not measured, said explicitly.
        amount_confidence_num += amount * (1.0 if portion.amount_method in WEIGHED_AMOUNT_METHODS else 0.0)
        # The food's U1, read live: published macros count (measurement §6.5, §6.11).
        quality_confidence_num += amount * (
            1.0 if portion.source.macros_source in PUBLISHED_MACROS_SOURCES else 0.0
        )

    metrics = {
        "amount_confidence": (amount_confidence_num / total_amount) if total_amount > 0 else 0.0,
        "quality_confidence": (quality_confidence_num / total_amount) if total_amount > 0 else 0.0,
    }

    for macro_key, coverage_key in MACRO_COVERAGE_KEYS:
        known_amount = 0.0
        for portion in portions:
            amount = portion_intake_amount(portion)
            if parse_source_macro(portion, macro_key) is not None:
                known_amount += amount
        metrics[coverage_key] = (known_amount / total_amount) if total_amount > 0 else 0.0

    return metrics


def default_final_state(item) -> FoodPhysicalState | None:
    """The final state a new portion of a food is born with when nobody chose one:
    the food's initial state (measurement_conventions.md §6.11, decision of the user
    of 2026-11-13). A dish (`manual_intake`) has none."""
    return getattr(item, "initial_state", None)


def portion_defaults(item, prefs=None) -> dict:
    """measurement_conventions.md §6.11: a new portion of a catalog food or a dish
    is born with the food's default_amount_method and, unless the user chose one,
    its initial state as final state, written when the portion is created (§7.14).
    macros_source is not copied: the portion reads the food's live. Every path
    that creates a portion from a food without a `Final state` control uses it;
    a copy of another portion keeps that portion's values instead.

    `prefs` (the user's LoggingPrefs, frontend §9.27): a field left out of the
    list is born empty instead. None keeps both, as a recipe does."""
    prefs = prefs or SHOW_ALL
    return {
        "amount_method": prefs.initial(LoggingField.AMOUNT_METHOD, item.default_amount_method),
        "final_state": prefs.initial(LoggingField.PREPARATION, default_final_state(item)),
    }


def one_click_portion_defaults(item, prefs=None) -> dict:
    """`portion_defaults` for the + of a food's row (measurement_conventions.md
    §6.11, decision 2026-11-21). With a serving the portion is one serving, so its
    amount method is what the serving is (`serving_method`; not said is
    `usual_amount`). Without one it is 100 g and the food's default applies."""
    defaults = portion_defaults(item, prefs)
    if item.default_portion is not None and (prefs or SHOW_ALL).shows(LoggingField.AMOUNT_METHOD):
        serving = item.serving_method
        defaults["amount_method"] = AmountMethod(serving.value) if serving is not None else AmountMethod.USUAL_AMOUNT
    return defaults


def combine_split_methods(*methods: FractionMethod | None) -> FractionMethod | None:
    """The split method of an amount that went through several splits, or that
    joins amounts from several (study_conventions.md §6.3): the least precise
    one. Any split by eye makes it `eyeball`; otherwise any weighed one makes it
    `weighed`; never split is None."""
    present = {method for method in methods if method is not None}
    if FractionMethod.EYEBALL in present:
        return FractionMethod.EYEBALL
    if FractionMethod.WEIGHED in present:
        return FractionMethod.WEIGHED
    return None


# Preparation to confirm (frontend_conventions.md §7.1, decision of the user of
# 2026-11-24): the fields offered on a cart row or a food page, and how many
# values each one offers. Texture and ripeness are changed in `Adjust`.
PREPARATION_TO_CONFIRM_FIELDS = ("cooking", "conservation")
PREPARATION_TO_CONFIRM_OPTIONS = 2
# Days of confirmed meals read for the usual preparation of a food.
USUAL_PREPARATION_DAYS = 90


@dataclass(frozen=True)
class PreparationCount:
    """How often a value was set for a field at one level of the suggestions, and
    when last (frontend_conventions.md §7.1)."""
    level: str
    key: str
    field: str
    value: str
    times: int
    last_at: datetime


@dataclass(frozen=True)
class PreparationFood:
    """A food whose preparation is suggested: its origin and what the fallback
    levels group it by (subtype of the same table, catalog category)."""
    origin: PortionOrigin
    origin_id: int
    subtype: str | None
    category: str | None


def preparation_levels(food: PreparationFood) -> list[tuple[str, str]]:
    """The (level, key) the suggestions of a food are read from, the most
    concrete first (§7.1): the food itself, its subtype and, for a catalog
    food, its category. A dish without subtype keeps only the first."""
    if food.origin is PortionOrigin.CATALOG:
        levels = [("catalog", str(food.origin_id)), ("catalog_subtype", food.subtype), ("category", food.category)]
    else:
        levels = [("manual_intake", str(food.origin_id)), ("manual_intake_subtype", food.subtype)]
    return [(level, key) for level, key in levels if key]


def rank_preparation_options(
    counts: dict[tuple[str, str, str], list[tuple[str, int, datetime]]],
    levels: list[tuple[str, str]],
    field: str,
) -> tuple[str, ...]:
    """The values offered for one field (§7.1): level by level, the most
    frequent first and, on a tie, the most recent; completed up to
    PREPARATION_TO_CONFIRM_OPTIONS without repeats. `counts` maps
    (level, key, field) to (value, times, last time)."""
    chosen: list[str] = []
    for level, key in levels:
        ranked = sorted(counts.get((level, key, field), ()), key=lambda row: (row[1], row[2]), reverse=True)
        for value, _times, _last in ranked:
            if value not in chosen:
                chosen.append(value)
            if len(chosen) == PREPARATION_TO_CONFIRM_OPTIONS:
                return tuple(chosen)
    return tuple(chosen)


def missing_preparation_fields(portion) -> tuple[str, ...]:
    """The fields of the preparation to confirm that a meal row still lacks
    (§7.1); none for a quick add, which has no food to suggest from."""
    if portion.destination is not PortionDestination.INTAKE_EVENT or portion.source.is_quick_add:
        return ()
    fields = preparation_to_confirm_fields(portion.origin, portion.source.category)
    return tuple(name for name in fields if getattr(portion, name) is None)


def missing_recipe_preparation_fields(portion) -> tuple[str, ...]:
    """The same fields an ingredient of a recipe still lacks, so its page offers
    them too (frontend_conventions.md §9.7)."""
    if portion.destination is not PortionDestination.RECIPE or portion.source.is_quick_add:
        return ()
    fields = preparation_to_confirm_fields(portion.origin, portion.source.category)
    return tuple(name for name in fields if getattr(portion, name) is None)


def preparation_to_confirm_fields(origin: PortionOrigin, category: str | None) -> tuple[str, ...]:
    """The fields of the preparation to confirm that a food asks for: cooking
    where it is asked (`cooking_asked`), conservation where it applies
    (`conservation_applies`). A fruit asks for its conservation only."""
    asked = {
        "cooking": cooking_asked(origin, category),
        "conservation": conservation_applies(origin, category),
    }
    return tuple(name for name in PREPARATION_TO_CONFIRM_FIELDS if asked[name])
