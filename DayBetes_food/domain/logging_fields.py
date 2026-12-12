"""How much the user logs: mode, field list, groups and presets
(frontend_conventions.md §9.27, code_conventions.md §11.2.21).

The one place that maps each field to its group and says what each preset
ticks. Components ask `LoggingPrefs.shows` whether a field is drawn and
services ask `LoggingPrefs.initial` for the value a new row starts with; none
of them repeats these lists.

This module imports no psycopg, routes or components.
"""

from dataclasses import dataclass
from enum import Enum, unique

from DayBetes_food.domain.constants import LoggingField, LoggingMode, LoggingPreset, sql_in_list
from DayBetes_food.errors import ValidationError


@unique
class LoggingGroup(str, Enum):
    """Group of the Settings list (frontend §9.27). Presentation order only;
    never stored."""

    WHEN = "when"
    MEASURED = "measured"
    QUALITY = "quality"
    CONTEXT = "context"
    EXTRA_NUTRITION = "extra_nutrition"
    PRODUCT = "product"


# Each group and its fields, in the order of the list. Every LoggingField is in
# exactly one group (checked below).
GROUP_FIELDS: dict[LoggingGroup, tuple[LoggingField, ...]] = {
    LoggingGroup.WHEN: (LoggingField.END_TIME, LoggingField.OFFSET, LoggingField.PLATES),
    LoggingGroup.MEASURED: (LoggingField.AMOUNT_METHOD, LoggingField.COOKED_WEIGHT, LoggingField.SERVING_METHOD),
    LoggingGroup.QUALITY: (LoggingField.MACROS_SOURCE, LoggingField.MACROS_CONFIDENCE),
    LoggingGroup.CONTEXT: (LoggingField.EATING_OUT, LoggingField.PREPARATION, LoggingField.RIPENESS, LoggingField.NOTES),
    LoggingGroup.EXTRA_NUTRITION: (
        LoggingField.CAFFEINE_ALCOHOL,
        LoggingField.GLYCEMIC_INDEX,
        LoggingField.NUTRISCORE,
        LoggingField.NOVA,
        LoggingField.YUKA,
        LoggingField.COOKING_FACTOR,
    ),
    LoggingGroup.PRODUCT: (LoggingField.BRAND, LoggingField.ORIGIN, LoggingField.SUBTYPE, LoggingField.BARCODE),
}

FIELD_GROUP: dict[LoggingField, LoggingGroup] = {
    field: group for group, fields in GROUP_FIELDS.items() for field in fields
}
if set(FIELD_GROUP) != set(LoggingField) or sum(map(len, GROUP_FIELDS.values())) != len(LoggingField):
    raise RuntimeError("Every LoggingField must be in exactly one LoggingGroup")

ALL_FIELDS: frozenset[LoggingField] = frozenset(LoggingField)

# What each preset ticks (frontend §9.27). `custom` is not here: it is the list.
PRESET_FIELDS: dict[LoggingPreset, frozenset[LoggingField]] = {
    LoggingPreset.MINIMUM: frozenset(),
    LoggingPreset.NORMAL: frozenset(
        {
            LoggingField.OFFSET,
            LoggingField.PLATES,
            LoggingField.AMOUNT_METHOD,
            LoggingField.COOKED_WEIGHT,
            LoggingField.MACROS_SOURCE,
            LoggingField.EATING_OUT,
            LoggingField.PREPARATION,
            LoggingField.NOTES,
            LoggingField.BRAND,
            LoggingField.ORIGIN,
            LoggingField.CAFFEINE_ALCOHOL,
        }
    ),
    LoggingPreset.ALL: ALL_FIELDS,
}

# CHECK of users.logging_fields (code_conventions.md §11.2.21): a list only with
# `custom`, and only known keys. Built from the enums, like sql_in_list (§4.4).
USERS_LOGGING_FIELDS_CHECK = (
    f"(logging_preset = '{LoggingPreset.CUSTOM.value}') = (logging_fields IS NOT NULL) "
    f"AND (logging_fields IS NULL OR logging_fields <@ ARRAY[{sql_in_list(LoggingField)}]::varchar[])"
)

# Fields the study needs from everyone: always visible, ticked or not. Empty today.
REQUIRED_FIELDS: frozenset[LoggingField] = frozenset()


# Fields whose rows are born with a value nobody said: every plate and portion
# starts at offset 0, "with the meal" (measurement_conventions.md §4.6.1).
_BORN_WITH = {LoggingField.OFFSET: 0}


def _has_value(field: LoggingField, value) -> bool:
    """A field "already has a value" unless it is None, blank text or the value
    its rows are born with. False and 0 are values otherwise: they were saved."""
    if value is None:
        return False
    if field in _BORN_WITH and value == _BORN_WITH[field]:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


@dataclass(frozen=True)
class LoggingPrefs:
    """The user's mode and field list. `fields` is set only with `custom`."""

    mode: LoggingMode = LoggingMode.MEALS
    preset: LoggingPreset = LoggingPreset.ALL
    fields: frozenset[LoggingField] | None = None

    def __post_init__(self):
        if (self.preset is LoggingPreset.CUSTOM) != (self.fields is not None):
            raise ValidationError("A field list goes only with the custom preset.")

    @property
    def ticked(self) -> frozenset[LoggingField]:
        """What the Settings list shows ticked, whatever the mode."""
        if self.preset is LoggingPreset.CUSTOM:
            return frozenset(self.fields or ())
        return PRESET_FIELDS[self.preset]

    @property
    def visible(self) -> frozenset[LoggingField]:
        """What is drawn: the list in `meals`, nothing extra in `quick`, plus
        the fields the study requires."""
        base = self.ticked if self.mode is LoggingMode.MEALS else frozenset()
        return base | REQUIRED_FIELDS

    def shows(self, field: LoggingField, value=None) -> bool:
        """Whether a field is drawn: visible, or it already has a value, so
        hiding a field never hides what was logged (frontend §9.27)."""
        return field in self.visible or _has_value(field, value)

    def initial(self, field: LoggingField, default):
        """The value a new row starts with: the usual default when the field
        is visible, None ("not said") when it is hidden (frontend §9.27)."""
        return default if field in self.visible else None

    @property
    def folds(self) -> bool:
        """Whether hidden fields go into `More detail`: only in `meals`. In
        `quick` what is drawn is all there is (frontend §9.27)."""
        return self.mode is LoggingMode.MEALS

    def hidden(self, fields) -> tuple[LoggingField, ...]:
        """The given fields that are not visible, in their order: what goes in
        `More detail`."""
        return tuple(field for field in fields if field not in self.visible)


# The interface before §9.27: what a caller that does not know the user gets.
SHOW_ALL = LoggingPrefs()


def prefs_for_preset(mode: LoggingMode, preset: LoggingPreset) -> LoggingPrefs:
    """Choosing a shortcut: only its name is kept (code §11.2.21)."""
    if preset is LoggingPreset.CUSTOM:
        raise ValidationError("Choose the fields one by one for a custom list.")
    return LoggingPrefs(mode=mode, preset=preset)


def prefs_with_field(prefs: LoggingPrefs, field: LoggingField, ticked: bool) -> LoggingPrefs:
    """Ticking or unticking one field. The result is the preset whose list it
    matches, if any, so ticking back to a shortcut's list shows that shortcut;
    otherwise `custom` with the list."""
    fields = set(prefs.ticked)
    if ticked:
        fields.add(field)
    else:
        fields.discard(field)
    chosen = frozenset(fields)
    for preset, preset_fields in PRESET_FIELDS.items():
        if chosen == preset_fields:
            return LoggingPrefs(mode=prefs.mode, preset=preset)
    return LoggingPrefs(mode=prefs.mode, preset=LoggingPreset.CUSTOM, fields=chosen)
