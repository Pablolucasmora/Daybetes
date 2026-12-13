"""Dataclasses and pure rules of the study logs (study_conventions.md §2.2 K–Q and
§6.3, code_conventions.md §11.2.15; decision of the user of 2026-12-02).

Eight logs, each its own table: periods, context events, the morning check-in,
weight, medication, sensor changes, glucometer readings and general notes. They
belong to one user, are edited or deleted for good, and nothing else points at
them.

This module imports no psycopg, routes or components. The SQL-row-to-dataclass
conversion lives in DayBetes_food/database/mappers.py.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from DayBetes_food.domain.constants import (
    FeverStatus,
    GlucometerReason,
    IllnessTrend,
    IllnessType,
    LoggedShare,
    MedicationRoute,
    NotLoggedReason,
    PeriodKind,
    SensorArm,
    parse_enum,
)
from DayBetes_food.domain.nutrition import NumericRange, parse_number
from DayBetes_food.errors import ValidationError

# Lengths (= the VARCHAR / CHECK of each column).
NOTE_MAX_LENGTH = 1000
STUDY_NOTE_MAX_LENGTH = 2000
MEDICATION_NAME_MAX_LENGTH = 100
MEDICATION_DOSE_MAX_LENGTH = 100

# Ranges. Glucose in mg/dL, the canonical unit (measurement §14): the Accu-Chek
# shows readings from 10 to 600. Weight in kg with two decimals.
GLUCOSE_MG_DL_RANGE = NumericRange(10, 600)
WEIGHT_KG_RANGE = NumericRange(20, 300)
SCALE_0_4_RANGE = NumericRange(0, 4)

# A CGM sensor lasts the days of its brand from the moment it is put on; one
# without a brand (logged before brands, 2026-12-03), 15 (frontend §9.18, §9.23).
SENSOR_LIFE_DAYS = 15
SENSOR_LIFE_DAYS_RANGE = NumericRange(1, 30)
SENSOR_BRAND_NAME_MAX_LENGTH = 100  # = VARCHAR(100)
# The kind of a period or a context event: a built-in one (PeriodKind,
# ContextEventKind, stored as its value) or the user's own words (2026-12-03).
LOG_KIND_MAX_LENGTH = 30  # = VARCHAR(30)
# The study's day starts at 6:00 local: from then on, the menu opens the morning
# check-in by itself while it is missing (frontend §9.18).
CHECK_IN_START_HOUR = 6

# A context event lasts some hours (study §2.2 K): a day and a half at most.
CONTEXT_EVENT_MAX_HOURS = 36
# A typed time may be a little ahead of the server's clock.
FUTURE_MARGIN = timedelta(minutes=5)


# --- Parsing (code_conventions.md §7) -------------------------------------------


def parse_note(raw, *, field: str = "note", max_length: int = NOTE_MAX_LENGTH, required: bool = False) -> str | None:
    """Free text: trimmed, line breaks kept. Empty is None unless required."""
    text = str(raw or "").replace("\r\n", "\n").strip()
    if not text:
        if required:
            raise ValidationError("Write something.", fields={field: "required"})
        return None
    if len(text) > max_length:
        raise ValidationError(f"Keep it to {max_length} characters.", fields={field: "too_long"})
    return text


def parse_local_moment(hour, day, *, field: str, now_local: datetime) -> datetime:
    """Local naive moment of a form, `HH:MM` and `YYYY-MM-DD` (§7.8), not in the
    future. The caller converts it to UTC with the common helper (§10.4)."""
    try:
        moment = datetime.combine(
            datetime.strptime(str(day or "").strip(), "%Y-%m-%d").date(),
            datetime.strptime(str(hour or "").strip(), "%H:%M").time(),
        )
    except ValueError as exc:
        raise ValidationError("Choose a valid date and time.", fields={field: "invalid"}) from exc
    if moment > now_local.replace(tzinfo=None) + FUTURE_MARGIN:
        raise ValidationError("That time has not come yet.", fields={field: "future"})
    return moment


def parse_day(raw, *, field: str, required: bool = True) -> date | None:
    text = str(raw or "").strip()
    if not text:
        if required:
            raise ValidationError("Choose a date.", fields={field: "required"})
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError("Choose a valid date.", fields={field: "invalid"}) from exc


def _required_enum(enum_cls, raw, field: str, message: str):
    value = parse_enum(enum_cls, raw, field=field)
    if value is None:
        raise ValidationError(message, fields={field: "required"})
    return value


def _scale_0_4(raw, field: str, question: str) -> int:
    try:
        value = parse_number(raw, field, SCALE_0_4_RANGE, integer=True)
    except ValidationError as error:
        raise ValidationError(f"{question}: choose from 0 to 4.", fields=error.fields) from error
    if value is None:
        raise ValidationError(f"{question}: choose from 0 to 4.", fields={field: "required"})
    return int(value)


def parse_log_kind(raw, message: str) -> str:
    """The kind of a period or a context event: a built-in value or the
    user's own words, trimmed with single spaces."""
    text = " ".join(str(raw or "").split())
    if not text:
        raise ValidationError(message, fields={"kind": "required"})
    if len(text) > LOG_KIND_MAX_LENGTH:
        raise ValidationError(
            f"The kind is {LOG_KIND_MAX_LENGTH} characters at most.", fields={"kind": "too_long"}
        )
    return text


def _yes_no(raw, field: str, question: str) -> bool:
    text = str(raw or "").strip().lower()
    if text not in ("yes", "no"):
        raise ValidationError(f"{question}: yes or no.", fields={field: "required"})
    return text == "yes"


# --- Values of each log ---------------------------------------------------------


@dataclass(frozen=True)
class PeriodValues:
    kind: str  # a PeriodKind value or the user's own words
    started_on: date
    ended_on: date | None  # None while it lasts
    illness_type: IllnessType | None  # only in an illness
    fever: FeverStatus | None  # only in an illness; None = not given
    note: str | None


def parse_period(kind, started_on, ended_on, illness_type, fever, note) -> PeriodValues:
    parsed_kind = parse_log_kind(kind, "Choose or write the kind of period.")
    start = parse_day(started_on, field="started_on")
    end = parse_day(ended_on, field="ended_on", required=False)
    if end is not None and end < start:
        raise ValidationError("The end cannot be before the start.", fields={"ended_on": "before_start"})
    is_illness = parsed_kind == PeriodKind.ILLNESS.value
    return PeriodValues(
        kind=parsed_kind,
        started_on=start,
        ended_on=end,
        illness_type=parse_enum(IllnessType, illness_type, field="illness_type") if is_illness else None,
        fever=parse_enum(FeverStatus, fever, field="fever") if is_illness else None,
        note=parse_note(note),
    )


@dataclass(frozen=True)
class ContextEventValues:
    kind: str  # a ContextEventKind value or the user's own words
    started_at: datetime  # local naive until the route converts it
    ended_at: datetime
    stress: int | None  # 0-4, optional
    note: str | None


def parse_context_event(kind, start_hour, start_date, end_hour, end_date, stress, note, *, now_local) -> ContextEventValues:
    parsed_kind = parse_log_kind(kind, "Choose or write what it was.")
    start = parse_local_moment(start_hour, start_date, field="started_at", now_local=now_local)
    # The end may still be ahead: an exam logged when it starts.
    try:
        end = datetime.combine(
            datetime.strptime(str(end_date or start_date or "").strip(), "%Y-%m-%d").date(),
            datetime.strptime(str(end_hour or "").strip(), "%H:%M").time(),
        )
    except ValueError as exc:
        raise ValidationError("Choose when it ended.", fields={"ended_at": "invalid"}) from exc
    if end <= start:
        raise ValidationError("The end must be after the start.", fields={"ended_at": "before_start"})
    if end - start > timedelta(hours=CONTEXT_EVENT_MAX_HOURS):
        raise ValidationError(
            f"A context event lasts {CONTEXT_EVENT_MAX_HOURS} h at most: use a period for longer.",
            fields={"ended_at": "too_long"},
        )
    stress_value = None
    if str(stress or "").strip():
        stress_value = _scale_0_4(stress, "stress", "Stress")
    return ContextEventValues(kind=parsed_kind, started_at=start, ended_at=end, stress=stress_value, note=parse_note(note))


@dataclass(frozen=True)
class DailyLogValues:
    """The morning check-in (study §2.2 O, decisions of the user of 2026-12-02
    and 2026-12-13): filled in the morning of `log_date`. The sleep is that of
    the night that ends on it; the rest, of the day before. What was not touched
    has no answer (None)."""

    log_date: date
    sleep_quality: int | None  # 0 very bad - 4 very good
    stress: int | None  # 0 none - 4 very high
    woke_by_diabetes: bool
    usual_day: bool | None
    moments: tuple[str, ...] | None  # hour contexts without hours, kinds like context_event.kind
    illness_trend: IllnessTrend | None
    logged: LoggedShare | None
    not_logged_reason: NotLoggedReason | None
    note: str | None


def _optional_scale(raw, field: str, question: str) -> int | None:
    return _scale_0_4(raw, field, question) if str(raw or "").strip() else None


def _optional_yes_no(raw, field: str, question: str) -> bool | None:
    return _yes_no(raw, field, question) if str(raw or "").strip() else None


def parse_moments(raw_kinds) -> tuple[str, ...] | None:
    """The hour contexts marked without hours: each a kind (parse_log_kind),
    once, in the order given; none = None."""
    kinds: list[str] = []
    for raw in raw_kinds or ():
        if not str(raw or "").strip():
            continue
        kind = parse_log_kind(raw, "Choose or write what it was.")
        if kind not in kinds:
            kinds.append(kind)
    return tuple(kinds) or None


def parse_daily_log(
    log_date,
    sleep_quality,
    stress,
    woke,
    usual_day,
    moments,
    illness_trend,
    logged,
    not_logged_reason,
    note,
    *,
    today: date,
) -> DailyLogValues:
    """Every answer may be left empty but the woke switch, which is on or off.
    The reason for not logging only goes with something left unlogged."""
    day = parse_day(log_date, field="log_date")
    if day > today:
        raise ValidationError("That day has not come yet.", fields={"log_date": "future"})
    logged_value = parse_enum(LoggedShare, logged, field="logged")
    reason = parse_enum(NotLoggedReason, not_logged_reason, field="not_logged_reason")
    if logged_value in (None, LoggedShare.ALL):
        reason = None
    parsed_moments = parse_moments(moments)
    usual = _optional_yes_no(usual_day, "usual_day", "A usual day")
    if parsed_moments:
        usual = False
    return DailyLogValues(
        log_date=day,
        sleep_quality=_optional_scale(sleep_quality, "sleep_quality", "Sleep"),
        stress=_optional_scale(stress, "stress", "Stress"),
        woke_by_diabetes=_optional_yes_no(woke, "woke", "Woke up") or False,
        usual_day=usual,
        moments=parsed_moments,
        illness_trend=parse_enum(IllnessTrend, illness_trend, field="illness_trend"),
        logged=logged_value,
        not_logged_reason=reason,
        note=parse_note(note),
    )


@dataclass(frozen=True)
class WeightValues:
    measured_at: datetime
    weight_kg: float
    note: str | None


def parse_weight(raw_weight, hour, day, note, *, now_local) -> WeightValues:
    try:
        weight = parse_number(raw_weight, "weight_kg", WEIGHT_KG_RANGE)
    except ValidationError as error:
        raise ValidationError("The weight must be between 20 and 300 kg.", fields=error.fields) from error
    if weight is None:
        raise ValidationError("Write the weight.", fields={"weight_kg": "required"})
    return WeightValues(
        measured_at=parse_local_moment(hour, day, field="measured_at", now_local=now_local),
        weight_kg=round(weight, 2),
        note=parse_note(note),
    )


@dataclass(frozen=True)
class MedicationValues:
    name: str
    route: MedicationRoute
    taken_at: datetime
    dose: str | None
    note: str | None


def parse_medication_name(raw) -> str:
    name = " ".join(str(raw or "").split())
    if not name:
        raise ValidationError("Write what you took.", fields={"name": "required"})
    if len(name) > MEDICATION_NAME_MAX_LENGTH:
        raise ValidationError(
            f"The name must be {MEDICATION_NAME_MAX_LENGTH} characters or fewer.", fields={"name": "too_long"}
        )
    return name


def parse_medication(name, route, hour, day, dose, note, *, now_local) -> MedicationValues:
    dose_text = " ".join(str(dose or "").split()) or None
    if dose_text is not None and len(dose_text) > MEDICATION_DOSE_MAX_LENGTH:
        raise ValidationError(
            f"The dose must be {MEDICATION_DOSE_MAX_LENGTH} characters or fewer.", fields={"dose": "too_long"}
        )
    return MedicationValues(
        name=parse_medication_name(name),
        route=_required_enum(MedicationRoute, route, "route", "Choose how you took it."),
        taken_at=parse_local_moment(hour, day, field="taken_at", now_local=now_local),
        dose=dose_text,
        note=parse_note(note),
    )


@dataclass(frozen=True)
class SensorChangeValues:
    changed_at: datetime
    arm: SensorArm
    note: str | None
    sensor_brand_id: int | None = None  # None = no brand (15 days)


def parse_sensor_change(arm, hour, day, note, *, now_local, brand=None) -> SensorChangeValues:
    brand_id = None
    if brand not in (None, ""):
        try:
            brand_id = int(brand)
        except (TypeError, ValueError) as error:
            raise ValidationError("Choose the sensor brand.", fields={"sensor_brand_id": "invalid"}) from error
    return SensorChangeValues(
        changed_at=parse_local_moment(hour, day, field="changed_at", now_local=now_local),
        arm=_required_enum(SensorArm, arm, "arm", "Choose the arm."),
        note=parse_note(note),
        sensor_brand_id=brand_id,
    )


@dataclass(frozen=True)
class SensorBrand:
    """A sensor as the user uses it: its name and the days it lasts
    (code_conventions.md §11.2.16)."""

    id: int
    name: str
    life_days: int


def parse_sensor_brand(name, life_days) -> tuple[str, int]:
    """(name, life days) of a new brand, normalized like an insulin brand."""
    text = " ".join(str(name or "").split())
    if not text:
        raise ValidationError("Give the brand a name.", fields={"name": "required"})
    if len(text) > SENSOR_BRAND_NAME_MAX_LENGTH:
        raise ValidationError(
            f"The name must be {SENSOR_BRAND_NAME_MAX_LENGTH} characters or fewer.", fields={"name": "too_long"}
        )
    try:
        days = parse_number(life_days, "life_days", SENSOR_LIFE_DAYS_RANGE, integer=True)
    except ValidationError as error:
        raise ValidationError("The days must be a whole number from 1 to 30.", fields=error.fields) from error
    if days is None:
        raise ValidationError("Write how many days it lasts.", fields={"life_days": "required"})
    return text, int(days)


@dataclass(frozen=True)
class GlucometerValues:
    measured_at: datetime
    glucose_mg_dl: int
    reason: GlucometerReason | None  # None = not given
    note: str | None


def parse_glucometer(glucose, reason, hour, day, note, *, now_local) -> GlucometerValues:
    try:
        value = parse_number(glucose, "glucose_mg_dl", GLUCOSE_MG_DL_RANGE, integer=True)
    except ValidationError as error:
        raise ValidationError("The glucose must be a whole number from 10 to 600 mg/dL.", fields=error.fields) from error
    if value is None:
        raise ValidationError("Write the glucose.", fields={"glucose_mg_dl": "required"})
    return GlucometerValues(
        measured_at=parse_local_moment(hour, day, field="measured_at", now_local=now_local),
        glucose_mg_dl=int(value),
        reason=parse_enum(GlucometerReason, reason, field="reason"),
        note=parse_note(note),
    )


@dataclass(frozen=True)
class StudyNoteValues:
    noted_at: datetime
    body: str


def parse_study_note(body, hour, day, *, now_local) -> StudyNoteValues:
    return StudyNoteValues(
        noted_at=parse_local_moment(hour, day, field="noted_at", now_local=now_local),
        body=parse_note(body, field="body", max_length=STUDY_NOTE_MAX_LENGTH, required=True),
    )


# --- Derived states ---------------------------------------------------------------


@dataclass(frozen=True)
class SensorTiming:
    """Where the current sensor is in its life, in local calendar days (§10.4),
    like a pen or a container of the fridge."""

    days_in: int
    days_left: int  # 0 = it ends today
    ends_at: datetime  # local
    expired: bool


def sensor_timing(changed_local: datetime, now_local: datetime, life_days: int = SENSOR_LIFE_DAYS) -> SensorTiming:
    """`changed_local` is when the sensor was put on, both in local time;
    `life_days`, those of its brand."""
    ends_at = changed_local + timedelta(days=life_days)
    return SensorTiming(
        days_in=(now_local.date() - changed_local.date()).days,
        days_left=(ends_at.date() - now_local.date()).days,
        ends_at=ends_at,
        expired=now_local >= ends_at,
    )


def check_in_due(now_local: datetime, check_in_done: bool) -> bool:
    """Whether the menu should open the morning check-in by itself."""
    return not check_in_done and now_local.hour >= CHECK_IN_START_HOUR


# --- Rows read back ---------------------------------------------------------------


@dataclass(frozen=True)
class StudyLogRow:
    """One stored log of any kind, as the list and its pop-ups read it. `values`
    holds the parsed values of its kind with aware instants; `at` orders the
    list: its moment, or the start of its day for a period or a check-in."""

    kind: str  # StudyLogKind value
    id: int
    at: datetime
    timezone_at_event: str
    values: object
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class CurrentSensor:
    """The sensor worn now (its last change) and its brand, if it has one."""

    row: StudyLogRow
    brand: SensorBrand | None

    @property
    def life_days(self) -> int:
        return self.brand.life_days if self.brand else SENSOR_LIFE_DAYS
