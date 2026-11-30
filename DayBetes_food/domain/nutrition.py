"""Shared nutrition rules for `catalog` and `manual_intake`.

This module imports no psycopg, routes or components. It holds the numeric
limits of every nutrient, the strict numeric parser and the smart-macros
parser, declared once and shared by both entities (conventions
code_conventions.md §3.6, decision 2026-09-25). An entity never imports rules
from another entity's module.
"""

import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Mapping

from DayBetes_food.domain.constants import NutrientEntryMode
from DayBetes_food.errors import ValidationError

# Physical sanity ceilings, not clinical limits (measurement_conventions.md
# §5.3, decision 2026-09-25). Every field admits NULL.
NUTRIENT_FIELDS = (
    "calories_100g",
    "carbs_100g",
    "sugars_100g",
    "fats_100g",
    "saturated_100g",
    "proteins_100g",
    "fiber_100g",
    "caffeine",
    "alcohol",
)
SMART_MACRO_FIELDS = NUTRIENT_FIELDS[:7]

# Density of ethanol (measurement_conventions.md §5.1, decision 2026-09-25):
# OFF declares alcohol in % vol; converting to g/100 g multiplies by this.
ETHANOL_DENSITY_G_PER_ML = 0.789


@dataclass(frozen=True)
class NumericRange:
    minimum: float
    maximum: float
    minimum_exclusive: bool = False


NUTRIENT_LIMITS = {
    "calories_100g": NumericRange(0, 900),
    "carbs_100g": NumericRange(0, 100),
    "sugars_100g": NumericRange(0, 100),
    "fats_100g": NumericRange(0, 100),
    "saturated_100g": NumericRange(0, 100),
    "proteins_100g": NumericRange(0, 100),
    "fiber_100g": NumericRange(0, 100),
    "caffeine": NumericRange(0, 100000),  # mg/100 g
    "alcohol": NumericRange(0, 100),  # g/100 g
}

# Human labels for validation messages (English, latin-1, error §7.1).
_FIELD_LABELS = {
    "calories_100g": "Calories per 100 g",
    "carbs_100g": "Carbs per 100 g",
    "sugars_100g": "Sugars per 100 g",
    "fats_100g": "Fats per 100 g",
    "saturated_100g": "Saturated fat per 100 g",
    "proteins_100g": "Proteins per 100 g",
    "fiber_100g": "Fiber per 100 g",
    "caffeine": "Caffeine",
    "alcohol": "Alcohol",
    "default_portion": "Default serving size",
    "nova": "NOVA",
    "yuka": "Yuka score",
    "cooking_factor": "Cooking factor",
}


def _label(field: str) -> str:
    return _FIELD_LABELS.get(field, field.replace("_", " "))


def _range_message(field: str, limits: NumericRange) -> str:
    minimum = _format_number(limits.minimum)
    maximum = _format_number(limits.maximum)
    if limits.minimum_exclusive:
        return f"{_label(field)} must be greater than {minimum} and at most {maximum}."
    return f"{_label(field)} must be between {minimum} and {maximum}."


def _format_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(float(value))


@dataclass(frozen=True)
class NutrientValues:
    calories_100g: float | None = None
    carbs_100g: float | None = None
    sugars_100g: float | None = None
    fats_100g: float | None = None
    saturated_100g: float | None = None
    proteins_100g: float | None = None
    fiber_100g: float | None = None
    caffeine: float | None = None
    alcohol: float | None = None


def check_number(value, field: str, limits: NumericRange) -> float | None:
    """Finite + range check of an already-parsed value (smart macros, OFF).

    `None` passes. A non-finite value or one outside `limits` raises
    `ValidationError`; it is never silently converted to `None`.
    """
    if value is None:
        return None
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValidationError(f"{_label(field)} must be a number.", fields={field: "invalid"})
    if (
        value < limits.minimum
        or (limits.minimum_exclusive and value == limits.minimum)
        or value > limits.maximum
    ):
        raise ValidationError(_range_message(field, limits), fields={field: "out_of_range"})
    return float(value)


_DECIMAL_TEXT = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def parse_number(raw, field: str, limits: NumericRange, *, integer: bool = False) -> float | None:
    """'' -> None; '12,5' -> 12.5; 'abc'/NaN/Infinity/out of range -> ValidationError.

    Text is never converted to `None` (decision 2026-09-25). With `integer=True`
    a decimal value is rejected, never rounded ('2.5' -> ValidationError)."""
    if raw is None:
        return None
    text = str(raw).strip().replace(",", ".")
    if not text:
        return None
    # Only plain decimals: float() would also take "1_0", "1e3" or "inf".
    if not _DECIMAL_TEXT.fullmatch(text):
        raise ValidationError(f"{_label(field)} must be a number.", fields={field: "invalid"})
    parsed = float(text)
    if parsed == 0:
        parsed = 0.0  # "-0" is stored as 0, never as -0
    if integer and not float(parsed).is_integer():
        raise ValidationError(f"{_label(field)} must be a whole number.", fields={field: "invalid"})
    return check_number(parsed, field, limits)


def validate_nutrient_relations(values: NutrientValues) -> None:
    """sugars <= carbs and saturated <= fats when both are present (§7.9)."""
    if values.sugars_100g is not None and values.carbs_100g is not None:
        if values.sugars_100g > values.carbs_100g:
            raise ValidationError(
                "Sugars cannot be greater than carbs.", fields={"sugars_100g": "relation"}
            )
    if values.saturated_100g is not None and values.fats_100g is not None:
        if values.saturated_100g > values.fats_100g:
            raise ValidationError(
                "Saturated fat cannot be greater than fats.", fields={"saturated_100g": "relation"}
            )


# What an AI estimate always brings (measurement_conventions.md §5.6): every
# nutrient but the energy, which the server computes.
AI_ESTIMATE_NUTRIENTS = (
    "carbs_100g",
    "sugars_100g",
    "fats_100g",
    "saturated_100g",
    "proteins_100g",
    "fiber_100g",
    "caffeine",
    "alcohol",
)
# Regulation (EU) 1169/2011, annex XIV: kcal per gram (measurement §5.6).
_KCAL_PER_GRAM = {"carbs_100g": 4, "fats_100g": 9, "proteins_100g": 4, "fiber_100g": 2, "alcohol": 7}
# The grams that cannot add up to more than 100 g in 100 g of food.
_MASS_NUTRIENTS = ("carbs_100g", "fats_100g", "proteins_100g", "fiber_100g", "alcohol")


def estimated_kcal_100g(values: NutrientValues) -> float:
    """kcal per 100 g from the macros of a complete estimate, rounded to 0.1."""
    return round(sum(getattr(values, field) * factor for field, factor in _KCAL_PER_GRAM.items()), 1)


def complete_ai_estimate(values: NutrientValues) -> NutrientValues:
    """An AI estimate with every nutrient and its computed energy (§5.6).

    Raises:
        ValidationError: a nutrient is missing, or the macros weigh more than
            the food.
    """
    missing = [field for field in AI_ESTIMATE_NUTRIENTS if getattr(values, field) is None]
    if missing:
        raise ValidationError(
            "An estimate needs every nutrient (a real 0 is fine): missing "
            + ", ".join(_FIELD_LABELS.get(field, field) for field in missing)
            + ".",
            fields={field: "required" for field in missing},
        )
    validate_nutrient_relations(values)
    mass = sum(getattr(values, field) for field in _MASS_NUTRIENTS)
    if mass > 100:
        raise ValidationError(
            f"Carbs, fats, proteins, fiber and alcohol add up to {_display_number(mass)} g per 100 g: "
            "more than the food itself. Check the values.",
            fields={"carbs_100g": "relation"},
        )
    return NutrientValues(**{**values.__dict__, "calories_100g": estimated_kcal_100g(values)})


def with_estimated_kcal(values: NutrientValues) -> NutrientValues:
    """The computed energy of an estimate when every nutrient is there; as it is
    otherwise. For drafts saved before the rule, read again by their forms."""
    if any(getattr(values, field) is None for field in AI_ESTIMATE_NUTRIENTS):
        return values
    return NutrientValues(**{**values.__dict__, "calories_100g": estimated_kcal_100g(values)})


def parse_nutrients(raw: Mapping[str, str | None]) -> NutrientValues:
    """Parse the nine fields from visible form inputs + relations."""
    values = {}
    for field in NUTRIENT_FIELDS:
        values[field] = parse_number(raw.get(field), field, NUTRIENT_LIMITS[field])
    result = NutrientValues(**values)
    validate_nutrient_relations(result)
    return result


# ============================================
# SMART MACROS (same grammar as static/js/smart_macros.js)
# ============================================

# Grammar: a sequence of "<number> [unit] <macro name>" pairs, e.g.
# "120kcal 30 hc 12,5 g azucar 20 proteinas". The number always goes first.
# Pairs are separated by spaces, ",", ";" or "+". Any other text (a name
# before its number, an unknown name, a repeated macro, a number without a
# name) is rejected, never guessed (§7.2). Names are matched exactly after
# normalize_smart_token, so a partial word is never read as another macro.
_MACRO_FAMILIES = (
    ("calories_100g", ("kcal", "kcals", "kca", "caloria", "calorias", "calorie", "calories", "cal", "cals", "energia", "ener", "ene")),
    ("carbs_100g", ("hc", "ch", "hidrato", "hidratos", "hidrato de carbono", "hidratos de carbono", "carbo", "carbos", "carbohidrato", "carbohidratos", "carbohydrate", "carbohydrates", "carb", "carbs")),
    ("sugars_100g", ("az", "azu", "azuc", "azuca", "azucar", "azucare", "azucares", "sugar", "sugars")),
    ("proteins_100g", ("pr", "pro", "prot", "prote", "protein", "protei", "proteina", "proteinas", "proteins")),
    ("fats_100g", ("gr", "gra", "gras", "grasa", "grasas", "fat", "fats", "lipido", "lipidos", "lipid", "lipids")),
    ("saturated_100g", ("sat", "satu", "satur", "satura", "saturada", "saturadas", "grasa saturada", "grasas saturadas", "saturated", "saturated fat", "saturated fats", "st", "gs")),
    ("fiber_100g", ("fb", "fib", "fibr", "fibra", "fibras", "fiber", "fibers", "fibre", "fibres")),
)
_MACRO_ALIASES = {alias: field for field, aliases in _MACRO_FAMILIES for alias in aliases}
# A unit between the number and the name is optional and carries no meaning
# (values are per 100 g). It is only dropped when a name follows it, so
# "30gr" alone keeps its fats reading.
_SMART_UNITS = ("g", "gr", "gramos", "ml")
# Domain limit of the text field (§7.3); the text itself is never stored.
SMART_MACROS_MAX_LENGTH = 500

# [0-9] and explicit whitespace, not \d/\s: they differ between Python and
# JavaScript. The text is normalized first, so names are plain [a-z].
_SMART_SEPARATORS = re.compile(r"[ \t\r\n,;+]*")
_SMART_NUMBER = re.compile(r"[0-9]+(?:[.,][0-9]+)?")
_SMART_NAME = re.compile(r"[ \t\r\n]*([a-z]+(?:[ \t\r\n]+[a-z]+)*)")


def normalize_smart_token(token) -> str:
    """Lower case, NFD, drop combining marks (same as normalizeText in the JS)."""
    text = str(token or "").lower()
    text = unicodedata.normalize("NFD", text)
    return re.sub(r"[\u0300-\u036f]", "", text)


def _smart_error(message: str, code: str) -> ValidationError:
    return ValidationError(message, fields={"smart_macros": code})


def parse_smart_macros(text: str) -> dict[str, float | None]:
    """Parse the smart-macros text; the JS runs the same steps and messages.

    Empty text -> every field None. Text outside the grammar -> ValidationError
    with `fields={"smart_macros": code}`.
    """
    result: dict[str, float | None] = {field: None for field in SMART_MACRO_FIELDS}
    if len(str(text or "")) > SMART_MACROS_MAX_LENGTH:
        raise _smart_error(
            f"Smart macros must be at most {SMART_MACROS_MAX_LENGTH} characters.", "too_long"
        )
    raw = normalize_smart_token(text)
    position = 0
    while True:
        position = _SMART_SEPARATORS.match(raw, position).end()
        if position >= len(raw):
            return result
        number = _SMART_NUMBER.match(raw, position)
        if number is None:
            raise _smart_error(
                "Write each value as a number followed by its macro, e.g. '30 carbs 20 proteins'.",
                "number_first",
            )
        name = _SMART_NAME.match(raw, number.end())
        if name is None:
            raise _smart_error(f"Add the macro name after {number.group(0)}.", "missing_macro")
        words = name.group(1).split()
        if len(words) > 1 and words[0] in _SMART_UNITS:
            words = words[1:]
        label = " ".join(words)
        field = _MACRO_ALIASES.get(label)
        if field is None:
            raise _smart_error(f"Unknown macro '{label}'.", "unknown_macro")
        if result[field] is not None:
            raise _smart_error(f"Macro '{label}' is written more than once.", "duplicate_macro")
        result[field] = float(number.group(0).replace(",", "."))
        position = name.end()


def nutrients_from_smart_text(text: str, caffeine_raw, alcohol_raw) -> NutrientValues:
    """Server-side smart macros (decision 2026-09-25): hidden fields are ignored.

    Text outside the grammar -> ValidationError (parse_smart_macros). Every
    value goes through check_number + validate_nutrient_relations.
    """
    parsed = parse_smart_macros(text)
    values: dict[str, float | None] = {}
    for field in SMART_MACRO_FIELDS:
        values[field] = check_number(parsed.get(field), field, NUTRIENT_LIMITS[field])
    values["caffeine"] = parse_number(caffeine_raw, "caffeine", NUTRIENT_LIMITS["caffeine"])
    values["alcohol"] = parse_number(alcohol_raw, "alcohol", NUTRIENT_LIMITS["alcohol"])
    result = NutrientValues(**values)
    validate_nutrient_relations(result)
    return result


# ============================================
# NUTRIENTS TYPED AS THE TOTAL OF ONE SERVING (manual_intake)
# ============================================

# Human labels of the totals (English, latin-1, error §7.1).
_TOTAL_LABELS = {
    "calories_100g": "Total calories",
    "carbs_100g": "Total carbs",
    "sugars_100g": "Total sugars",
    "fats_100g": "Total fats",
    "saturated_100g": "Total saturated fat",
    "proteins_100g": "Total proteins",
    "fiber_100g": "Total fiber",
    "caffeine": "Total caffeine",
    "alcohol": "Total alcohol",
}
_NON_NEGATIVE_DECIMAL = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def _per_100g_label(field: str) -> str:
    label = _label(field)
    return label if label.endswith("per 100 g") else f"{label} per 100 g"


def _display_number(value: float) -> str:
    """Two decimals at most, only for messages; stored values are never rounded."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def parse_nutrient_total(raw, field: str) -> float | None:
    """'' -> None; non-negative finite decimal ('12,5' ok); anything else
    (text, '-1', '1e3', 'NaN') -> ValidationError. No upper bound here: the
    limit is checked on the converted per-100 g value (measurement §5.4)."""
    if raw is None:
        return None
    text = str(raw).strip().replace(",", ".")
    if not text:
        return None
    if not _NON_NEGATIVE_DECIMAL.fullmatch(text):
        raise ValidationError(
            f"{_TOTAL_LABELS[field]} must be a number of 0 or more.", fields={field: "invalid"}
        )
    return float(text)


def nutrients_from_totals(totals: Mapping[str, float | None], weight_g: float) -> NutrientValues:
    """nutrient_100g = total * 100 / weight_g, unrounded (measurement §3, §5.4).

    Each converted value is checked against NUTRIENT_LIMITS; out of range ->
    ValidationError naming the converted value, the total and the weight. It is
    never clipped. Then validate_nutrient_relations."""
    values: dict[str, float | None] = {}
    for field in NUTRIENT_FIELDS:
        total = totals.get(field)
        if total is None:
            values[field] = None
            continue
        converted = total * 100 / weight_g
        limits = NUTRIENT_LIMITS[field]
        if not math.isfinite(converted) or converted > limits.maximum:
            raise ValidationError(
                f"{_per_100g_label(field)} would be {_display_number(converted)} "
                f"({_display_number(total)} in {_display_number(weight_g)} g), above the limit of "
                f"{_format_number(limits.maximum)}. Check the total or the weight.",
                fields={field: "out_of_range"},
            )
        values[field] = check_number(converted, field, limits)
    result = NutrientValues(**values)
    validate_nutrient_relations(result)
    return result


def parse_nutrient_input(
    mode: NutrientEntryMode,
    *,
    weight_g: float | None,
    fields: Mapping[str, str | None],
    smart_text: str | None = None,
) -> NutrientValues:
    """Single entry point for the nutrients of a manual dish (measurement §5.4).

    - smart_text is not None: the seven macros come from the smart-macros text
      (§7.15) and `fields` only carries caffeine/alcohol; otherwise the nine
      come from `fields` (visible inputs).
    - PER_100G: values are per 100 g (nutrients_from_smart_text / parse_nutrients).
    - PORTION_TOTAL: weight_g is required; the totals are converted with
      nutrients_from_totals.
    The entry mode and the original totals are not returned: they are not
    stored."""
    if mode is NutrientEntryMode.PER_100G:
        if smart_text is not None:
            return nutrients_from_smart_text(smart_text, fields.get("caffeine"), fields.get("alcohol"))
        return parse_nutrients(fields)

    if weight_g is None:
        raise ValidationError(
            "Enter the serving weight to type totals.", fields={"default_portion": "required"}
        )
    totals: dict[str, float | None] = {}
    if smart_text is not None:
        totals.update(parse_smart_macros(smart_text))
        for field in ("caffeine", "alcohol"):
            totals[field] = parse_nutrient_total(fields.get(field), field)
    else:
        for field in NUTRIENT_FIELDS:
            totals[field] = parse_nutrient_total(fields.get(field), field)
    return nutrients_from_totals(totals, weight_g)
