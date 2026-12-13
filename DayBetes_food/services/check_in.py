"""The morning check-in (study_conventions.md §2.2 O, code_conventions.md
§11.2.15, frontend_conventions.md §9.22; decision of the user of 2026-12-13).

`load_check_in_context` gathers what the clock asks about: the periods still
going on, the most used contexts, the hour contexts already logged, the dose or
meal of the night and whether the finger check is due. `save_check_in` writes
the check-in and, in the same transaction, the periods it starts and the ends
it moves.
"""

from dataclasses import replace
from datetime import date, datetime, time, timedelta

from DayBetes_food.database.queries.health import list_sleep_of_days
from DayBetes_food.database.queries.study_log import (
    count_day_kinds,
    count_hour_kinds,
    create_study_log,
    first_night_activity,
    get_current_sensor,
    has_glucometer_reading,
    list_carried_periods,
    list_context_kinds_between,
    set_period_end,
    update_study_log,
)
from DayBetes_food.domain.check_in import (
    DAY_KINDS,
    HOUR_KEYS,
    NIGHT_FALLBACK_END_HOUR,
    USAGE_DAYS,
    CheckInContext,
    NightWake,
    PeriodAnswers,
    day_was_unusual,
    finger_check_due,
    hour_key,
    rank_keys,
)
from DayBetes_food.domain.constants import GlucometerReason, SleepKind, StudyLogKind
from DayBetes_food.domain.study_log import DailyLogValues, PeriodValues, sensor_timing
from DayBetes_food.time_utils import local_naive_to_utc_aware, to_local


def _day_start(day: date) -> datetime:
    return local_naive_to_utc_aware(datetime.combine(day, time.min))


def _night_window(connection, user_id: int, log_date: date) -> tuple[datetime, datetime]:
    """The night that ends on the morning of `log_date`: the watch's, else
    from midnight to NIGHT_FALLBACK_END_HOUR."""
    nights = [s for s in list_sleep_of_days(connection, user_id, log_date, log_date) if s.kind is SleepKind.NIGHT]
    if nights:
        return nights[0].started_at, nights[-1].ended_at
    start = _day_start(log_date)
    return start, start + timedelta(hours=NIGHT_FALLBACK_END_HOUR)


def load_check_in_context(connection, user_id: int, now_local: datetime) -> CheckInContext:
    log_date = now_local.date()
    yesterday = log_date - timedelta(days=1)
    since_day = log_date - timedelta(days=USAGE_DAYS)

    hour_counts: dict[str, int] = {}
    for kind, count in count_hour_kinds(connection, user_id, since_day, _day_start(since_day)).items():
        key = hour_key(kind)
        hour_counts[key] = hour_counts.get(key, 0) + count

    night = first_night_activity(connection, user_id, *_night_window(connection, user_id, log_date))
    wake = NightWake(to_local(night[0]), night[1], night[2]) if night else None

    sensor = get_current_sensor(connection, user_id)
    sensor_day = None
    if sensor is not None:
        timing = sensor_timing(to_local(sensor.row.values.changed_at), now_local, sensor.life_days)
        sensor_day = None if timing.expired else timing.days_in + 1
    morning_reading = has_glucometer_reading(
        connection, user_id, _day_start(log_date), _day_start(log_date + timedelta(days=1)), GlucometerReason.MORNING
    )
    return CheckInContext(
        log_date=log_date,
        carried=tuple(list_carried_periods(connection, user_id, log_date)),
        day_keys=rank_keys(DAY_KINDS, count_day_kinds(connection, user_id, since_day)),
        hour_keys=rank_keys(HOUR_KEYS, hour_counts),
        logged_moments=tuple(list_context_kinds_between(connection, user_id, _day_start(yesterday), _day_start(log_date))),
        wake=wake,
        finger_check=finger_check_due(sensor_day, morning_reading),
    )


def save_check_in(
    connection, user_id: int, values: DailyLogValues, answers: PeriodAnswers, timezone_name: str, *, log_id: int | None = None
) -> None:
    """One transaction: the check-in (new, or `log_id` corrected) and, for a
    new one, the periods it starts (from the day before) and the ends it moves.
    A correction only changes the check-in's own answers (§11.2.15)."""
    if log_id is not None:
        update_study_log(connection, user_id, StudyLogKind.DAILY, log_id, values)
        return
    yesterday = values.log_date - timedelta(days=1)
    carried = list_carried_periods(connection, user_id, values.log_date)
    if day_was_unusual(carried, answers, values.moments):
        values = replace(values, usual_day=False)
    try:
        create_study_log(connection, user_id, StudyLogKind.DAILY, values, timezone_name, commit=False)
        for end in answers.ends:
            set_period_end(connection, user_id, end.period_id, end.ended_on, commit=False)
        for period in answers.new:
            create_study_log(
                connection,
                user_id,
                StudyLogKind.PERIOD,
                PeriodValues(
                    kind=period.kind,
                    started_on=yesterday,
                    ended_on=period.until,
                    illness_type=period.illness_type,
                    fever=None,
                    note=None,
                ),
                timezone_name,
                commit=False,
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
