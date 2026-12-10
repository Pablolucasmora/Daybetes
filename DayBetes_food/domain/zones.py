"""Where the user was at each moment (measurement_conventions.md §14.6).

LibreView writes the phone's local time without its zone. The watch names the
zone of each night and workout, so the changes of zone are known, and with them
the instant of a local time. Pure rules; no database.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

_PAST = datetime(1900, 1, 1, tzinfo=timezone.utc)
_FUTURE = datetime(2200, 1, 1, tzinfo=timezone.utc)
# No zone is further from UTC than this.
_MAX_OFFSET = timedelta(hours=15)


@dataclass(frozen=True)
class ZoneChange:
    """From `changed_at` the user was in `timezone`. The true moment lies between
    `earliest_at` and `latest_at`; the first change of all has neither."""

    changed_at: datetime  # aware
    timezone: str
    earliest_at: datetime | None = None
    latest_at: datetime | None = None
    is_confirmed: bool = False  # the user gave the hour
    id: int | None = None


@lru_cache(maxsize=64)
def _zone(name: str) -> ZoneInfo:
    return ZoneInfo(name)


class ZoneTimeline:
    """The zone of every moment: the known changes up to `covered_until` and,
    after it or with none known, `fallback` (the zone of the request)."""

    def __init__(self, fallback: str, changes: list[ZoneChange] | None = None, covered_until: datetime | None = None):
        ordered = sorted(changes or [], key=lambda c: c.changed_at)
        segments: list[tuple[datetime, str]] = []
        for change in ordered:
            # Before the first known change, its same zone.
            since = change.changed_at if segments else _PAST
            if not segments or segments[-1][1] != change.timezone:
                segments.append((since, change.timezone))
        if not segments:
            segments.append((_PAST, fallback))
        elif covered_until is not None and covered_until > segments[-1][0] and segments[-1][1] != fallback:
            segments.append((covered_until, fallback))
        ends = [since for since, _ in segments[1:]] + [_FUTURE]
        self._segments = [(since, until, name) for (since, name), until in zip(segments, ends)]

    def zone_at(self, moment: datetime) -> str:
        """The zone the user was in at that (aware) moment."""
        for since, _until, name in reversed(self._segments):
            if since <= moment:
                return name
        return self._segments[0][2]

    def zone_of_day(self, day: date) -> str:
        """The zone of a day: the one the user was in at noon."""
        noon = datetime.combine(day, time(12))
        resolved = self.instant(noon)
        return resolved[1] if resolved else self.zone_at(noon.replace(tzinfo=timezone.utc))

    def instant(self, local: datetime) -> tuple[datetime, str] | None:
        """(instant in UTC, zone) of a naive local time, or None when it happened
        twice or never: a clock change, or a trip that repeats or skips it."""
        as_utc = local.replace(tzinfo=timezone.utc)
        found: tuple[datetime, str] | None = None
        for since, until, name in self._segments:
            if as_utc < since - _MAX_OFFSET or as_utc > until + _MAX_OFFSET:
                continue
            zone = _zone(name)
            first = local.replace(tzinfo=zone, fold=0)
            second = local.replace(tzinfo=zone, fold=1)
            at = first.astimezone(timezone.utc)
            if first.utcoffset() != second.utcoffset():
                if since <= at < until or since <= second.astimezone(timezone.utc) < until:
                    return None
                continue
            if since <= at < until:
                if found is not None:
                    return None
                found = (at, name)
        return found


def keep_confirmed(new: list[ZoneChange], old: list[ZoneChange]) -> list[ZoneChange]:
    """The changes of an import, with the hour the user already gave to the ones
    that are still there (same zone, and the hour still possible)."""
    confirmed = [c for c in old if c.is_confirmed]
    result = []
    for change in new:
        same = next(
            (
                c
                for c in confirmed
                if c.timezone == change.timezone
                and change.earliest_at is not None
                and change.latest_at is not None
                and change.earliest_at <= c.changed_at <= change.latest_at
            ),
            None,
        )
        if same is not None:
            change = ZoneChange(same.changed_at, change.timezone, change.earliest_at, change.latest_at, True)
        result.append(change)
    return result
