"""Domain enums (conventions/code_conventions.md §3.6 and §4.1).

This module imports no psycopg, routes or components. Each concept has a
single enum here; no parallel lists of the same concept are created in
routes/, components/, crud.py or schema.py.
"""

import re
from enum import Enum, unique

from DayBetes_food.errors import MalformedRequestError, ValidationError


@unique
class InsulinType(str, Enum):
    RAPID = "rapid"
    BASAL = "basal"


@unique
class InjectionZone(str, Enum):
    RIGHT_ARM = "right_arm"
    LEFT_ARM = "left_arm"
    RIGHT_THIGH = "right_thigh"
    LEFT_THIGH = "left_thigh"
    ABDOMEN = "abdomen"
    RIGHT_GLUTEUS = "right_gluteus"
    LEFT_GLUTEUS = "left_gluteus"


@unique
class MealType(str, Enum):
    BREAKFAST = "breakfast"
    BRUNCH = "brunch"
    LUNCH = "lunch"
    AFTERNOON_SNACK = "afternoon_snack"
    DINNER = "dinner"
    SNACK = "snack"
    RESCUE = "rescue"
    # Fuel taken for exercise, whatever the glucose (study_conventions.md §N).
    # Always chosen by hand, like snack and rescue: never by the schedule.
    EXERCISE = "exercise"
    # Something drunk on its own (a beer, a coffee), logged at the moment; also
    # chosen by hand, never by the schedule (study_conventions.md §6, N).
    DRINK = "drink"


# Taken on their own, not a main meal of the day: the glucose chart draws them on
# its strip, and they do not end the window of a meal (measurement §14.4).
SMALL_TAKES = frozenset({MealType.RESCUE, MealType.EXERCISE, MealType.SNACK, MealType.DRINK})


@unique
class IntakeEventState(str, Enum):
    PLANNED = "planned"
    CONSUMED = "consumed"


@unique
class AmountInputUnit(str, Enum):
    """Amount input units the interface can emit.

    It is the central units enum required by measurement_conventions.md §11:
    the internal code of a closed unit lives here and is not written as free
    text in routes or components. The values are the stable codes of §4.2 of
    that same document.

    `lb` and `oz` carry their exact factor to grams in the enum itself and are
    the only source of that number (decision 2026-09-22). `portion` has no
    constant factor: its factor is the food's `unit_g` and is resolved at run
    time. `percent` is not a mass: it is interpreted against the total and is
    not accepted on the amount route.

    None of these units is persisted: they decide how the received amount is
    interpreted before converting it to the canonical unit (grams).
    """

    def __new__(cls, code, grams_factor=None):
        obj = str.__new__(cls, code)
        obj._value_ = code
        obj.grams_factor = grams_factor
        return obj

    GRAMS = ("g", 1.0)
    PERCENT = ("%", None)
    PORTION = ("portion", None)
    LB = ("lb", 453.59237)
    OZ = ("oz", 28.349523125)


@unique
class FoodEntryType(str, Enum):
    """Kind of entry of the Food list, as it travels in the URL of the Food
    routes: a food, a dish or a recipe. Only the first two can be the origin
    of a portion (PortionOrigin)."""
    CATALOG = "catalog"
    MANUAL_INTAKE = "manual_intake"
    RECIPE = "recipe"


@unique
class CreationResult(str, Enum):
    """Outcome of an insert that can find an equivalent row (§6.2)."""
    CREATED = "created"
    ALREADY_EXISTED = "already_existed"


@unique
class PortionOrigin(str, Enum):
    """Where the food of a portion comes from (`portion_detail` origin arc)."""
    CATALOG = "catalog"
    MANUAL_INTAKE = "manual_intake"


@unique
class PortionDestination(str, Enum):
    """Where a portion is assigned (`portion_detail` destination arc).

    FRIDGE has no writer yet: the enum describes the model, not the interface
    (decision 2026-09-22).
    """
    INTAKE_EVENT = "intake_event"
    RECIPE = "recipe"
    FRIDGE = "fridge"


# Sanity ceiling for every mass in grams shared by more than one table
# (measurement_conventions.md 6.9.2): 100000 g = 100 kg. It is not a clinical
# limit, only a ceiling so a corrupt or manipulated value is not stored as if
# it were plausible. Declared once (4.7) and reused by `intake_event` and
# `portion_detail`.
MASS_SANITY_MAX_G = 100000


@unique
class SystemTag(str, Enum):
    """Tags every user has, identified by `tags.system_key` and never renamed
    or deleted (code_conventions.md §11.2.8). Each one has a tab of the quick
    log pop-up and the meal type of the same name (frontend_conventions.md §9.6)."""
    RESCUE = "rescue"
    EXERCISE = "exercise"
    DRINKS = "drinks"


@unique
class FoodCategory(str, Enum):
    MEAT = "meat"
    FISH = "fish"
    DAIRY = "dairy"
    EGGS = "eggs"
    PROCESSED_MEAT = "processed_meat"
    LEGUMES = "legumes"
    TUBERS = "tubers"
    NUTS = "nuts"
    VEGETABLES = "vegetables"
    FRUITS = "fruits"
    CEREALS = "cereals"
    OILS_AND_FATS = "oils_and_fats"
    SWEETS = "sweets"
    BEVERAGES = "beverages"
    SAUCES = "sauces"
    CONDIMENTS = "condiments"
    SUPPLEMENTS = "supplements"


@unique
class Nutriscore(str, Enum):
    # Stored codes are upper-case (4.2: keep existing codes).
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    E = "E"


@unique
class PrefillSource(str, Enum):
    # Where the create form of a catalog food got its first values (§12.1).
    OPEN_FOOD_FACTS = "off"
    CIQUAL = "ciqual"


@unique
class AssistantRole(str, Enum):
    """Author of a stored message of the assistant (code_conventions.md §11.2.9):
    roles of the Claude API. A `user` row is what the user sent or the results
    of the tools; an `assistant` row is one answer of the model; a `system` row
    only changes the effort from there on (§8.12, "Modo rápido")."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


@unique
class AssistantTurnStatus(str, Enum):
    """State of one message to the assistant answered in the background
    (code_conventions.md §8.12, "Turno en segundo plano", decision 2026-11-21)."""
    QUEUED = "queued"     # accepted, waiting for a thread
    RUNNING = "running"   # the model is answering
    DONE = "done"         # stored; the conversation shows it
    FAILED = "failed"     # nothing stored by the first call; the message can be sent again


# The states of a turn that is still being answered: one at a time per user.
ASSISTANT_TURN_PENDING = frozenset({AssistantTurnStatus.QUEUED, AssistantTurnStatus.RUNNING})


@unique
class AssistantDraftSource(str, Enum):
    """Where the assistant takes a new food from: it never creates it, it opens
    the create form prefilled (code_conventions.md §8.12, "Alimentos nuevos")."""
    CIQUAL = "ciqual"
    OPEN_FOOD_FACTS = "open_food_facts"
    LABEL = "label"
    ESTIMATE = "estimate"  # the assistant's estimate, when the user asks for it


@unique
class FoodPhysicalState(str, Enum):
    # catalog.initial_state AND portion_detail.final_state.
    SOLID = "solid"
    MASHED_CREAMY = "mashed/creamy"
    LIQUID = "liquid"
    GEL = "gel"


@unique
class CookingMethod(str, Enum):
    STEAM = "steam"
    BOILED_AL_DENTE = "boiled-al-dente"
    BOILED_SOFT = "boiled-soft"
    FRIED = "fried"
    RAW = "raw"
    OVEN = "oven"
    AIRFRYER = "airfryer"
    TOASTER = "toaster"
    GRIDDLE = "griddle"


@unique
class ConservationMethod(str, Enum):
    FRESHLY_MADE = "freshly-made"
    FRIDGE = "fridge"
    FREEZER = "freezer"
    PRE_COOKED = "pre-cooked"


@unique
class Ripeness(str, Enum):
    """Ripeness of a fruit seen by eye when eating it (study_conventions.md §6.3).
    Only on meal portions of a `fruits` food; NULL is "not given", never `ripe`."""

    UNRIPE = "unripe"
    RIPE = "ripe"
    OVERRIPE = "overripe"


@unique
class MacrosSource(str, Enum):
    """U1: where the macros of a food come from (study_conventions.md §6.3).
    A fact of the food (`catalog`, `manual_intake`); NULL is "not given",
    never "estimated"."""

    LABEL = "label"
    OFFICIAL = "official"
    OPEN_FOOD_FACTS = "open_food_facts"
    REFERENCE_DB = "reference_db"
    INGREDIENTS = "ingredients"
    AI_ESTIMATE = "ai_estimate"
    OWN_ESTIMATE = "own_estimate"


@unique
class EstimateBasis(str, Enum):
    """U1b: what an AI estimate of a quick add was made from (study_conventions.md
    §6.3, code §8.12 "Referencias de estimación"), from less to more precise;
    NULL is "not recorded"."""

    WHOLE_DISH = "whole_dish"
    INGREDIENTS = "ingredients"
    USER_CORRECTED = "user_corrected"


# Rank of each basis: the reference of a group is its highest one.
ESTIMATE_BASIS_RANK = {EstimateBasis.WHOLE_DISH: 0, EstimateBasis.INGREDIENTS: 1, EstimateBasis.USER_CORRECTED: 2}


# U1 prefilled by the source of the create form (study §6.3): the user reviews it.
PREFILL_MACROS_SOURCE = {
    PrefillSource.OPEN_FOOD_FACTS: MacrosSource.OPEN_FOOD_FACTS,
    PrefillSource.CIQUAL: MacrosSource.REFERENCE_DB,
}


# Published by whoever makes or sells the food: the macros that
# quality_confidence counts (measurement_conventions.md §6.5).
PUBLISHED_MACROS_SOURCES = frozenset(
    {MacrosSource.LABEL, MacrosSource.OFFICIAL, MacrosSource.OPEN_FOOD_FACTS}
)


@unique
class AmountMethod(str, Enum):
    """U2: how the amount of a portion was obtained (study_conventions.md §6.3).
    On each portion, with a default on the food; NULL is "not given"."""

    KITCHEN_SCALE = "kitchen_scale"
    POCKET_SCALE = "pocket_scale"
    PACKAGE = "package"
    USUAL_AMOUNT = "usual_amount"
    HOUSEHOLD = "household"
    EYEBALL = "eyeball"
    AI_ESTIMATE = "ai_estimate"


@unique
class ServingMethod(str, Enum):
    """What a food's serving (`default_portion`) is, as U2 codes (study_conventions.md
    §6.3, decision 2026-11-21): the `amount_method` that the + of its row gives
    the portion (measurement_conventions.md §6.11). None = not said: `usual_amount`."""

    PACKAGE = AmountMethod.PACKAGE.value
    USUAL_AMOUNT = AmountMethod.USUAL_AMOUNT.value


# Measured amounts: the ones amount_confidence counts (measurement_conventions.md §6.4).
WEIGHED_AMOUNT_METHODS = frozenset(
    {AmountMethod.KITCHEN_SCALE, AmountMethod.POCKET_SCALE, AmountMethod.PACKAGE}
)


@unique
class FractionMethod(str, Enum):
    """How a fraction that split an amount was obtained (study_conventions.md
    §6.3, decision 2026-11-21): what was eaten of a plate, and the splits between
    a plate and the fridge. The amount it splits keeps its own `amount_method`."""

    EYEBALL = "eyeball"   # estimated by eye, even when typed from a weighed total
    WEIGHED = "weighed"   # both sides of the split weighed


@unique
class StorageLocation(str, Enum):
    """Where a container (`fridge`) is kept (measurement_conventions.md 4.8).

    Not `ConservationMethod`: that one describes a portion, this one a
    container. There is no pantry at room temperature (decision 2026-11-07).
    """
    FRIDGE = "fridge"
    FREEZER = "freezer"


@unique
class KeepPartMode(str, Enum):
    """How the part of an ingredient that stays on the plate is given, when the rest
    goes to the fridge after cooking (measurement_conventions.md §4.8.5)."""
    PERCENT = "percent"   # % of the ingredient that stays on the plate
    WEIGHED = "weighed"   # the cooked total and what was plated, both weighed


@unique
class MenuSection(str, Enum):
    """Section of a dish read from a restaurant menu (code_conventions.md §11.2.12)."""
    STARTER = "starter"
    MAIN = "main"
    SIDE = "side"
    DESSERT = "dessert"
    DRINK = "drink"
    OTHER = "other"


@unique
class FridgeCloseReason(str, Enum):
    """Why a container left the fridge (code_conventions.md §11.2.6). An emptied one
    reopens if what was taken from it goes back; a discarded one never does."""
    EMPTIED = "emptied"
    DISCARDED = "discarded"


@unique
class PenFormat(str, Enum):
    """How an insulin pen comes (measurement_conventions.md §8.4)."""
    PREFILLED_PEN = "prefilled_pen"
    CARTRIDGE = "cartridge"


@unique
class PenCloseReason(str, Enum):
    """Why an insulin pen stopped being used (code_conventions.md §11.2.7). It is
    worked out when the pen is closed, never asked (measurement §8.4)."""
    EMPTY = "empty"
    EXPIRED = "expired"
    DISCARDED = "discarded"


@unique
class GlycemicIndex(str, Enum):
    """Declared absorption speed of a manual dish (measurement_conventions.md
    §5.5). Not a measured GI. Existing codes kept (§4.2); `none` added."""

    NONE = "none"  # no absorption (no carbs)
    LOW = "low"  # slow
    MEDIUM = "medium"
    HIGH = "high"  # fast


@unique
class HistoryChart(str, Enum):
    """Chart of the history's day, chosen by the user and kept in their account
    (frontend_conventions.md §9.14). The first is the default."""

    BARS = "bars"
    RING = "ring"
    STACKED = "stacked"


@unique
class LabelMode(str, Enum):
    """How the user fills the nutrition label of the food forms by default,
    kept in their account (frontend_conventions.md §9.1): field by field, or
    typed at once (smart macros). The first is the default."""

    FIELDS = "fields"
    TYPE = "type"


@unique
class LoggingMode(str, Enum):
    """How much the user logs, kept in their account (frontend_conventions.md
    §9.27): `quick` is Food without cart and no field list; `meals` is Food
    with the cart and the list of fields. The default is `meals`."""

    QUICK = "quick"
    MEALS = "meals"


@unique
class InsulinMethod(str, Enum):
    """How the user takes insulin, answered in the welcome (frontend_conventions.md
    §9.28, code_conventions.md §11.2.23). Not said (`NULL`) is treated as pens,
    as the app always did."""

    PENS = "pens"
    PUMP = "pump"
    NONE = "none"


class WelcomeLevel(str, Enum):
    """The starting level offered in the welcome (frontend_conventions.md §9.28).
    Not stored: each one is a mode and a preset of the field list."""

    QUICK = "quick"
    MEALS_BASIC = "meals_basic"
    MEALS_FULL = "meals_full"


class LoggingPreset(str, Enum):
    """Shortcut that ticks the field list at once (frontend §9.27). With a
    preset only its name is stored; `custom` stores the ticked fields."""

    MINIMUM = "minimum"
    NORMAL = "normal"
    ALL = "all"
    CUSTOM = "custom"


@unique
class LoggingField(str, Enum):
    """Key of a field the user can show or hide in the `meals` mode (frontend
    §9.27). Stored in `users.logging_fields`: removing one needs a migration
    (code_conventions.md §11.2.21). Groups and presets live in
    domain/logging_fields.py."""

    END_TIME = "end_time"
    OFFSET = "offset"
    PLATES = "plates"
    AMOUNT_METHOD = "amount_method"
    COOKED_WEIGHT = "cooked_weight"
    SERVING_METHOD = "serving_method"
    MACROS_SOURCE = "macros_source"
    MACROS_CONFIDENCE = "macros_confidence"
    EATING_OUT = "eating_out"
    PREPARATION = "preparation"
    RIPENESS = "ripeness"
    NOTES = "notes"
    CAFFEINE_ALCOHOL = "caffeine_alcohol"
    GLYCEMIC_INDEX = "glycemic_index"
    NUTRISCORE = "nutriscore"
    NOVA = "nova"
    YUKA = "yuka"
    COOKING_FACTOR = "cooking_factor"
    BRAND = "brand"
    ORIGIN = "origin"
    SUBTYPE = "subtype"
    BARCODE = "barcode"


@unique
class NutrientEntryMode(str, Enum):
    """How the user typed the nutrients of a manual dish (measurement §5.4).
    Transport only: never persisted."""

    PER_100G = "per_100g"
    PORTION_TOTAL = "portion_total"




@unique
class StudyLogKind(str, Enum):
    """The study logs, as their routes and pop-ups name them (code §11.2.15).
    Technical (§4.6): it names a table, it is never stored."""

    GLUCOMETER = "glucometer"
    DAILY = "daily"
    CONTEXT = "context"
    PERIOD = "period"
    MEDICATION = "medication"
    WEIGHT = "weight"
    SENSOR = "sensor"
    NOTE = "note"

# Study logs (study_conventions.md §2.2 K–Q and §6.3, decision of the user of
# 2026-12-02). Each one is its own table; code_conventions.md §11.2.15.
@unique
class PeriodKind(str, Enum):
    """A stretch of days that is not normal life (study §2.2 K)."""

    EXAMS = "exams"
    HOLIDAYS = "holidays"
    ILLNESS = "illness"
    TRAVEL = "travel"
    ROUTINE_CHANGE = "routine_change"
    TREATMENT_CHANGE = "treatment_change"
    OTHER = "other"


@unique
class IllnessType(str, Enum):
    """Kind of illness of an `illness` period (study §2.2 G)."""

    RESPIRATORY = "respiratory"
    GASTROINTESTINAL = "gastrointestinal"
    LOCAL_INFECTION = "local_infection"
    OTHER = "other"


@unique
class FeverStatus(str, Enum):
    """Fever of an illness (study §2.2 G): "not measured" is not "no"."""

    YES = "yes"
    NO = "no"
    NOT_MEASURED = "not_measured"


@unique
class ContextEventKind(str, Enum):
    """A situation of some hours (study §2.2 K): stress, social or relaxation."""

    EXAM = "exam"
    INTERVIEW = "interview"
    PRESENTATION = "presentation"
    COMPETITION = "competition"
    OTHER_STRESS = "other_stress"
    NIGHT_OUT = "night_out"
    RELAXATION = "relaxation"


@unique
class MedicationRoute(str, Enum):
    """How a medication or supplement was taken (study §2.2 Q)."""

    ORAL = "oral"
    TOPICAL = "topical"
    INHALED = "inhaled"
    INJECTED = "injected"  # any injection other than insulin
    OTHER = "other"


@unique
class SensorArm(str, Enum):
    """Arm a new glucose sensor went on (study §2.2 M)."""

    LEFT = "left"
    RIGHT = "right"


@unique
class IllnessTrend(str, Enum):
    """How an open illness went yesterday, asked by the morning check-in
    (study §2.2 O, 2026-12-13). `over` closes it the day before."""

    SAME = "same"
    BETTER = "better"
    WORSE = "worse"
    OVER = "over"


@unique
class LoggedShare(str, Enum):
    """How much of yesterday's food and doses got logged (study §2.2 O)."""

    ALL = "all"
    MOST = "most"
    SOME = "some"
    NONE = "none"


@unique
class NotLoggedReason(str, Enum):
    """Why not everything got logged (optional, study §2.2 O)."""

    AWAY = "away"
    NO_TIME = "no_time"
    TIRED = "tired"
    NOT_IN_MOOD = "not_in_mood"


@unique
class GlucometerReason(str, Enum):
    """Why a finger-prick reading was taken (study §2.2 M, §6.3)."""

    MORNING = "morning"
    LOW = "low"
    HIGH = "high"
    OTHER = "other"


@unique
class CgmReadingKind(str, Enum):
    """Kind of a sensor reading imported from LibreView (measurement §14.3)."""

    HISTORIC = "historic"  # Record Type 0, every 15 min
    SCAN = "scan"  # Record Type 1


@unique
class PenDoseStatus(str, Enum):
    """How sure a pen injection is (study §4.2, code §11.2.17)."""

    SURE = "sure"
    DOUBTFUL = "doubtful"  # the purge rules cannot tell; it still counts
    POSSIBLE_CHECK = "possible_check"  # lone <= 0.5 U: counts only once confirmed


@unique
class WorkoutKind(str, Enum):
    """Kind of a workout (measurement §14.5). The script that cleans the export
    (scripts/health/clean_health.py) writes these same values."""

    RUNNING = "running"
    WALKING = "walking"
    HIKING = "hiking"
    CYCLING = "cycling"
    SWIMMING = "swimming"
    STRENGTH = "strength"
    HIIT = "hiit"
    TENNIS = "tennis"
    PADEL = "padel"  # never from the watch, which has no padel: written by hand
    TABLE_TENNIS = "table_tennis"
    RACKET = "racket"  # any other
    FOOTBALL = "football"
    BASKETBALL = "basketball"
    VOLLEYBALL = "volleyball"
    TEAM_SPORT = "team_sport"  # any other
    MIND_BODY = "mind_body"
    DANCE = "dance"
    DIVING = "diving"
    CHORES = "chores"  # never from the watch: what an active stretch often was
    OTHER = "other"


@unique
class WorkoutOrigin(str, Enum):
    """Who wrote a workout (code §11.2.18)."""

    IMPORTED = "imported"
    NAMED = "named"  # an active stretch the user gave a name
    MANUAL = "manual"  # without the watch


@unique
class WorkoutSource(str, Enum):
    """Where an imported workout was recorded."""

    WATCH = "watch"
    BEVEL = "bevel"


@unique
class StopAnswer(str, Enum):
    """What the user said of a stop found inside a workout (measurement §14.5)."""

    ACCEPTED = "accepted"  # it was not the workout: trimmed, or a pause
    REJECTED = "rejected"  # it was: nothing changes


@unique
class MealGuessAnswer(str, Enum):
    """What the user said of a probable meal (study §4.6)."""

    MEAL = "meal"  # the dose was a meal
    NOT_MEAL = "not_meal"  # it was not
    MISSED = "missed"  # a meal the app had not seen, added by the user


@unique
class SleepKind(str, Enum):
    """A night or a nap (measurement §14.5)."""

    NIGHT = "night"
    NAP = "nap"


NOVA_MIN, NOVA_MAX = 1, 4
YUKA_MIN, YUKA_MAX = 0, 100


def parse_enum(enum_cls, raw, *, field: str, normalize=None):
    """Boundary conversion of a closed value (4.3, 7.7). '' -> None; unknown -> ValidationError."""
    text = (raw or "").strip()
    if normalize:
        text = normalize(text)
    if not text:
        return None
    try:
        return enum_cls(text)
    except ValueError as exc:
        raise ValidationError(f"Invalid {field.replace('_', ' ')}.", fields={field: "invalid"}) from exc


_ID_TEXT = re.compile(r"[0-9]{1,10}")


def parse_optional_id(raw, label: str) -> int | None:
    """An id from a form or a query string (§7.8). Empty is None; anything malformed
    is a 422, never silently "no id". An id in the URL path is a PathId."""
    text = str(raw or "").strip()
    if not text:
        return None
    if not _ID_TEXT.fullmatch(text):
        raise ValidationError(f"Invalid {label}.", fields={label: "invalid"})
    return int(text)


class PathId(int):
    """An id in the URL path (§7.8), as the type of the route parameter
    (`entry_id: PathId`): FastHTML builds it from the path segment.

    Only ASCII digits, like parse_optional_id. With `int`, FastHTML used `int()`,
    which takes other Unicode digits (`٨`, `８`) and underscores (`1_7`), and
    answered a malformed id with a bare 404. A malformed id is a 400 through the
    global boundary (error_conventions.md §3.1); a valid one with nothing visible
    stays a 404 from the route.
    """

    def __new__(cls, raw):
        text = str(raw)
        if not _ID_TEXT.fullmatch(text):
            raise MalformedRequestError("Invalid id in the URL path.")
        return super().__new__(cls, int(text))


class Clear:
    """Sentinel for a partial update: "present but empty", write NULL (7.4).

    A field left out of the payload is `None` ("do not touch"); an explicit
    clearing is the `CLEAR` singleton. The two states cannot share a value.
    """

    def __repr__(self) -> str:
        return "CLEAR"


CLEAR = Clear()


def sql_in_list(enum_cls) -> str:
    """List of the enum's values for a CHECK: "'rapid', 'basal'".

    The values are code constants, not request data: the parametrization rule
    of code_conventions.md 11.9 refers to dynamic values. Generating it here
    guarantees that the CHECK always matches the enum (4.4).
    """
    return ", ".join(f"'{member.value}'" for member in enum_cls)
