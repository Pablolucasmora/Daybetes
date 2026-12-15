"""Domain dataclasses for intake_event (conventions/code_conventions.md §3.6).

This module imports no psycopg, routes or components. The conversion from a
SQL row to these dataclasses lives in DayBetes_food/database/mappers.py, not here.
"""

from dataclasses import dataclass
from datetime import date, datetime, time

from DayBetes_food.domain.constants import (
    AmountInputUnit,
    InjectionZone,
    MASS_SANITY_MAX_G,
    IntakeEventState,
    MealType,
)
from DayBetes_food.errors import ValidationError


# Maximum length of intake_event.name, equal to the column's VARCHAR(255)
# (database/schema.py). §7.3 requires declaring the maximum length per field
# and rejecting the excess at the boundary instead of truncating it (decision 2026-09-09).
INTAKE_EVENT_NAME_MAX_LENGTH = 255

# Maximum length of intake_event.notes. The column is TEXT (no physical
# limit), so the limit is a domain one: §7.3 requires declaring a maximum
# length per field and rejecting the excess at the boundary with 422, without
# truncating. 500 characters cover a context note for the meal ("ate out,
# estimated portion") without turning the field into unlimited free text
# (decision 2026-09-10, finding 44 of audit/audit_intake_event.md).
INTAKE_EVENT_NOTES_MAX_LENGTH = 500

# Sanity upper bound for ingested_amount (and, although it is not a column,
# for the total_amount computed live and the fraction derived from it, §6.9.1):
# 100000 g = 100 kg, far above any real human meal. It is not a clinical or
# nutritional limit, it only prevents storing a corrupt or tampered value as
# if it were plausible. Equal to the CHECK ck_intake_event_ingested_amount in
# database/schema.py (measurement_conventions.md §6.9.2, decision
# 2026-09-10). It is the mass bound shared with portion_detail, declared once
# in domain/constants.py (§4.7).
INTAKE_EVENT_INGESTED_AMOUNT_MAX_G = MASS_SANITY_MAX_G

# Units accepted for the ingested amount sent when confirming an event:
# absolute grams of the served plate or a percentage of that plate. They are
# the two members of AmountInputUnit (domain/constants.py), the central units
# enum of measurement_conventions.md §11; this only declares which of them
# this particular boundary accepts, without duplicating their codes.
# Any other value is rejected with 422 (§7.7: no silent fallback), because
# interpreting it as grams writes a false and irreversible clinical amount
# (finding 47 of audit/audit_intake_event.md).
INTAKE_EVENT_INGESTED_UNITS = (AmountInputUnit.GRAMS, AmountInputUnit.PERCENT)

# Sanity ceiling of the rough carbs of a meal without detail, in g. Not a
# clinical limit: it only keeps a typo from being stored as plausible. Equal to
# the CHECK ck_intake_event_rough_carbs (study_conventions.md §6.3).
ROUGH_CARBS_MAX_G = 1000.0


@dataclass(frozen=True)
class CartSummary:
    """What the floating cart button says (frontend_conventions.md §14): how
    many meals are planned and, with exactly one, its type and how many rows
    it has (a base recipe counts as one row, as the cart draws it)."""

    meals: int
    meal_type: str | None = None
    items: int = 0


@dataclass(frozen=True)
class IntakeEventRead:
    """Full read model of a meal event.

    meal_time, created_at, updated_at and deleted_at are aware datetimes in UTC
    (TIMESTAMPTZ columns). timezone_at_event stores the zone in which the user
    entered meal_time, as in insulin_injections.
    A non-NULL deleted_at means an archived event (§11.3); it can only happen
    in the 'consumed' state (decision 2026-09-08).
    ingested_amount is the event's only snapshot of total amount: it is
    computed once in confirm_intake_event and equals the sum of
    portion_detail.amount after scaling them by the fraction actually
    consumed. There is no total_amount column: it is computed live with
    SUM(amount) when needed (decision 2026-09-10,
    measurement_conventions.md §4.4/§6.9.1).
    amount_confidence is a snapshot of the portions' own data. There are no
    quality_confidence or *_coverage columns: they depend on the food, so
    they are computed live from the portions (measurement_conventions.md
    §6.9.4).
    """
    id: int
    user_id: int
    state: IntakeEventState
    meal_type: MealType | None
    name: str | None
    meal_time: datetime | None
    timezone_at_event: str
    eating_out: bool | None  # None = not said: hidden when the meal was made (frontend §9.27)
    insulin_dose: bool
    injection_zone: InjectionZone | None
    ingested_amount: float | None
    amount_confidence: float | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    # Draft of the meal's bolus while it is planned, copied to the automatic
    # injection on confirm, like injection_zone (measurement §8.2, §8.4).
    insulin_pen_id: int | None = None
    insulin_units: float | None = None
    # When the meal was finished; None = not recorded (study §6.3).
    ended_at: datetime | None = None
    # Meal without detail and its rough fields; None = not given (study §6.3).
    is_rough: bool = False
    rough_carbs: float | None = None
    rough_high_fat: bool | None = None
    rough_high_protein: bool | None = None
    # When a rough meal got its foods and became normal (study §6.3).
    rough_detailed_at: datetime | None = None
    # Logged by the iPhone shortcut and not accepted yet (frontend §9.16).
    needs_review: bool = False


def carries_injection(event: IntakeEventRead) -> bool:
    """Whether a planned meal has the details of an injection in its draft, not just
    its `Insulin` box ticked: a dose or a zone the user gave (measurement §8.2)."""
    return event.insulin_dose and (event.insulin_units is not None or event.injection_zone is not None)


# What the bolt logs as these types is a meal of its own, so it never asks for a
# meal of the cart waiting with its injection (frontend §9.6).
TYPES_APART_FROM_WAITING_MEALS = (MealType.RESCUE, MealType.EXERCISE)
# The answer of the bolt that does not go to a waiting meal (frontend §9.6).
SEPARATE_MEAL_VALUE = "separate"


@dataclass(frozen=True)
class IntakeEventCreate:
    """Payload to create an event. The user_id comes from the authenticated context."""
    user_id: int
    state: IntakeEventState = IntakeEventState.PLANNED
    meal_type: MealType | None = None
    name: str | None = None
    meal_time: datetime | None = None
    # `Eating out` starts at "no" when the user shows it and at None ("not
    # said") when it is hidden: LoggingPrefs.initial (frontend §9.27).
    eating_out: bool | None = False


@dataclass(frozen=True)
class RoughMealCreate:
    """Payload of a meal without detail (study_conventions.md §6.3). It is born
    consumed, with no plates or portions. None = not given."""
    user_id: int
    meal_time: datetime
    meal_type: MealType | None
    rough_carbs: float | None
    rough_high_fat: bool | None
    rough_high_protein: bool | None
    insulin: bool
    timezone_at_event: str | None = None  # IANA; None = the one of the request

    def __post_init__(self):
        carbs = self.rough_carbs
        if carbs is not None and not (0 <= carbs <= ROUGH_CARBS_MAX_G):
            raise ValidationError("rough_carbs_out_of_range")


@dataclass(frozen=True)
class IntakeEventUpdate:
    """Payload to update an active event (§3.1). Editable fields only.

    All of them are optional: a field set to None means "leave untouched", like
    the `dict` it replaces (behaviour of `_build_update_query`). It cannot set
    `name` to NULL explicitly; `update_intake_event_name` still exists for
    that.
    """
    meal_type: MealType | None = None
    name: str | None = None
    meal_time: datetime | None = None
    timezone_at_event: str | None = None
    eating_out: bool | None = None
    insulin_dose: bool | None = None
    injection_zone: InjectionZone | None = None
    ingested_amount: float | None = None
    amount_confidence: float | None = None
    notes: str | None = None


def parse_meal_hour(raw) -> time:
    """Local time of a meal typed as `HH:MM` (code_conventions.md §7.4, §10.4),
    in the cart or by the assistant.

    Raises:
        ValidationError: it is not a valid `HH:MM` time.
    """
    try:
        return datetime.strptime(str(raw or "").strip(), "%H:%M").time()
    except ValueError as error:
        raise ValidationError("The meal time is not valid.") from error


def parse_meal_date(raw) -> date | None:
    """Local date of a meal typed as `YYYY-MM-DD`; empty is None (the meal keeps
    its own day).

    Raises:
        ValidationError: it is not a valid date.
    """
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as error:
        raise ValidationError("The meal date is not valid.") from error
