"""Which meal each rapid dose belongs to (study_conventions.md §4.7). Nothing of
it is stored: it is worked out again at every read (code_conventions.md §11.2.20)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

# 60 min or less to a meal, before or after: the bolus of that meal.
BOLUS_WINDOW = timedelta(minutes=60)
# A dose without a meal that close belongs to the last one of these hours.
LATE_DOSE_WINDOW = timedelta(hours=6)
# A late dose over this glucose is a correction.
CORRECTION_OVER = 140


@dataclass(frozen=True)
class MealDose:
    """The meal of a dose and what the dose was for it."""

    meal_id: int
    minutes: int  # from the meal to the dose; negative before it
    is_late: bool
    is_correction: bool  # late, over CORRECTION_OVER and not logged for this meal


def likely_meal(at: datetime, meals: list[tuple[int, datetime]]) -> int | None:
    """The meal proposed when logging a dose: the nearest within BOLUS_WINDOW.
    A later dose may be a correction as well, so nothing is proposed for it."""
    near = [meal for meal in meals if abs(at - meal[1]) <= BOLUS_WINDOW]
    return min(near, key=lambda meal: abs(at - meal[1]))[0] if near else None


def meal_of_dose(
    at: datetime, glucose: int | None, meals: list[tuple[int, datetime]], linked_id: int | None = None
) -> MealDose | None:
    """The meal of a dose at `at`, from `(id, time)` of the meals around it; None
    when none is near. `linked_id`: the meal the user logged the dose with, which
    wins over any rule."""
    chosen = next((meal for meal in meals if meal[0] == linked_id), None) if linked_id is not None else None
    is_linked = chosen is not None
    if chosen is None:
        near = [meal for meal in meals if abs(at - meal[1]) <= BOLUS_WINDOW]
        before = [meal for meal in meals if timedelta(0) <= at - meal[1] <= LATE_DOSE_WINDOW]
        if near:
            chosen = min(near, key=lambda meal: abs(at - meal[1]))
        elif before:
            chosen = max(before, key=lambda meal: meal[1])
    if chosen is None:
        return None
    gap = at - chosen[1]
    is_late = gap > BOLUS_WINDOW
    return MealDose(
        meal_id=chosen[0],
        minutes=round(gap.total_seconds() / 60),
        is_late=is_late,
        is_correction=is_late and not is_linked and glucose is not None and glucose > CORRECTION_OVER,
    )
