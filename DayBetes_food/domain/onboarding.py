"""The welcome and what it decides (frontend_conventions.md §9.28,
code_conventions.md §11.2.23): the starting level, how the user takes insulin
and whether new foods are reviewed before use. Pure rules, no database."""

from dataclasses import dataclass

from DayBetes_food.domain.constants import InsulinMethod, LoggingMode, LoggingPreset, WelcomeLevel, parse_enum
from DayBetes_food.domain.logging_fields import LoggingPrefs, prefs_for_preset
from DayBetes_food.errors import ValidationError

_LEVEL_PREFS = {
    WelcomeLevel.QUICK: (LoggingMode.QUICK, LoggingPreset.MINIMUM),
    WelcomeLevel.MEALS_BASIC: (LoggingMode.MEALS, LoggingPreset.MINIMUM),
    WelcomeLevel.MEALS_FULL: (LoggingMode.MEALS, LoggingPreset.ALL),
}

# Skipping the welcome: the lightest way in (decision of the user, 2026-12-12).
SKIPPED_LEVEL = WelcomeLevel.QUICK


@dataclass(frozen=True)
class Onboarding:
    """What the welcome left in the account. `None` is "not said"."""

    welcomed: bool
    insulin_method: InsulinMethod | None
    food_review: bool | None


@dataclass(frozen=True)
class WelcomeAnswers:
    """Every answer may be left empty (decision of the user, 2026-12-12): an
    empty level is the lightest one, as skipping; the others stay "not said"."""

    level: WelcomeLevel | None = None
    insulin_method: InsulinMethod | None = None
    food_review: bool | None = None

    @property
    def prefs(self) -> LoggingPrefs:
        return prefs_for_level(self.level or SKIPPED_LEVEL)


def prefs_for_level(level: WelcomeLevel) -> LoggingPrefs:
    mode, preset = _LEVEL_PREFS[level]
    return prefs_for_preset(mode, preset)


def default_food_review(prefs: LoggingPrefs) -> bool:
    """Whether new foods are reviewed when the user has not said: only with
    meals and a list richer than the minimum ("Meals full", and the normal or
    custom lists). Quick and Meals basic use them at once."""
    return prefs.mode is LoggingMode.MEALS and prefs.preset is not LoggingPreset.MINIMUM


def reviews_new_foods(food_review: bool | None, prefs: LoggingPrefs) -> bool:
    """The rule in force: what the user said, else the level's default."""
    return default_food_review(prefs) if food_review is None else food_review


def takes_insulin(method: InsulinMethod | None) -> bool:
    """`none` turns off what the app does on its own with insulin; not said is pens."""
    return method is not InsulinMethod.NONE


def parse_yes_no(raw: str, field: str) -> bool:
    value = (raw or "").strip().lower()
    if value in ("yes", "true"):
        return True
    if value in ("no", "false"):
        return False
    raise ValidationError("Choose yes or no.", fields={field: "required"})


def parse_welcome_answers(level: str, insulin_method: str, food_review: str) -> WelcomeAnswers:
    """The answers of the welcome; an empty one is "not said", an unknown one an error."""
    return WelcomeAnswers(
        parse_enum(WelcomeLevel, level, field="level"),
        parse_enum(InsulinMethod, insulin_method, field="insulin_method"),
        parse_yes_no(food_review, "food_review") if (food_review or "").strip() else None,
    )
