#!/usr/bin/env python3
"""Turns the huge Apple Health export into the small file DayBetes imports
(measurement_conventions.md §14.5). Standard library only, so it runs with the
Python of the Mac. It reads the export and writes one new file; nothing else.

Usage:
    python3 scripts/health/clean_health.py              (the newest export in Downloads)
    python3 scripts/health/clean_health.py export.zip   (that zip, its folder or its XML)

Then upload the daybetes_health_*.json.gz file it names with `Import` in the app.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import zipfile
from calendar import timegm
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from math import sqrt
from statistics import mean, median
from xml.etree.ElementTree import ParseError, iterparse
from zoneinfo import ZoneInfo

FILE_FORMAT = "daybetes-health"
FILE_VERSION = 3
# Goes up when a rule below changes: the app stores it with each import.
RULES_VERSION = "apple_health_v3"

START = "2026-01-01"  # the user has had this watch since January 2026
DEFAULT_ZONE = "Europe/Madrid"  # only if the export names no zone at all
WORKOUT_APPS = ("Bevel",)  # besides the watch
INTERVAL = 900  # seconds
WORKOUT_MIN_MINUTES = 10
EFFORT_MATCH_SECONDS = 180
SLEEP_GAP_SECONDS = 90 * 60
SLEEP_MIN_MINUTES = 15
NIGHT_FROM_HOUR, NIGHT_UNTIL_HOUR = 20, 10
# Night vitals: only while asleep, and not from a night with hardly any data.
NIGHT_MIN_HEART_MINUTES = 30
NIGHT_MIN_HRV = 3
# Beats of a variability reading: pairs further apart than this are noise or a lost beat.
BEAT_MS = (300, 2000)
BEAT_TOLERANCE = 0.2
BEAT_MAX_JUMP = 0.3
BEAT_MIN_PAIRS = 20
WEIGHT_KG = (20, 300)
# A workout left running, or a stop inside a walk: only proposed, the user decides.
STOP_SLOW_MINUTES = 7  # of a walk, this long...
STOP_SLOW_SHARE = 0.6  # ...under this share of its own pace...
STOP_SLOW_MAX_METS = 4  # ...and without the effort of a bike ride
PACE_MIN_STEPS = 60  # a minute, to count as walking
LEAVING_MINUTES = 8  # after strength: walking away this long
CALM_SHARE = 0.6  # of the way from the sleeping pulse to the one of the workout
TAIL_MIN_MINUTES = 10  # what is left over must be at least this

# HKWorkoutActivityType -> WorkoutKind of the app; any other is "other".
WORKOUT_KINDS = {
    "Running": "running",
    "Walking": "walking",
    "Hiking": "hiking",
    "Cycling": "cycling",
    "Swimming": "swimming",
    "TraditionalStrengthTraining": "strength",
    "FunctionalStrengthTraining": "strength",
    "CoreTraining": "strength",
    "HighIntensityIntervalTraining": "hiit",
    "CrossTraining": "hiit",
    "Tennis": "tennis",
    "TableTennis": "table_tennis",
    "Badminton": "racket",
    "Squash": "racket",
    "Pickleball": "racket",
    "PaddleSports": "other",
    "Basketball": "basketball",
    "Soccer": "football",
    "Volleyball": "volleyball",
    "Handball": "team_sport",
    "Rugby": "team_sport",
    "Yoga": "mind_body",
    "Pilates": "mind_body",
    "Flexibility": "mind_body",
    "CardioDance": "dance",
    "SocialDance": "dance",
    "Dance": "dance",
    "UnderwaterDiving": "diving",
}
KILOS = {"kg": 1.0, "g": 0.001, "lb": 0.45359237, "st": 6.35029318}
DISTANCE_METRES = {"km": 1000.0, "m": 1.0, "mi": 1609.344, "yd": 0.9144}


class CleanError(Exception):
    """Something the person can fix: shown without a traceback."""


# --- Finding and reading the export -------------------------------------------


def find_export(folder: Path) -> Path:
    """The newest Apple Health export in `folder` (Safari may have unzipped it)."""
    found = [p for p in folder.iterdir() if p.suffix.lower() == ".zip" and p.stem.lower().startswith(("export", "exporta"))]
    # An emptied folder does not hide the zip next to it.
    found += [
        p
        for p in folder.iterdir()
        if p.is_dir() and p.name.startswith("apple_health_export") and any(_is_main_xml(x.name) for x in p.rglob("*.xml"))
    ]
    if not found:
        raise CleanError(f"No Apple Health export in {folder}. Give its path: clean_health.py <export.zip>")
    return max(found, key=lambda p: p.stat().st_mtime)


def _is_main_xml(name: str) -> bool:
    """export.xml, or its translated name; not the clinical copy nor the routes."""
    path = Path(name)
    return path.suffix == ".xml" and path.stem.lower().startswith("export") and not path.stem.lower().endswith("_cda")


@contextmanager
def open_export(path: Path):
    if path.is_dir():
        inside = sorted((p for p in path.rglob("*.xml") if _is_main_xml(p.name)), key=lambda p: -p.stat().st_size)
        if not inside:
            raise CleanError(f"There is no export.xml in {path}.")
        path = inside[0]
    if path.suffix.lower() == ".zip":
        try:
            archive = zipfile.ZipFile(path)
        except zipfile.BadZipFile as exc:
            raise CleanError(f"{path.name} is not a complete zip. Send it from the iPhone again.") from exc
        with archive:
            inside = sorted((i for i in archive.infolist() if _is_main_xml(i.filename)), key=lambda i: -i.file_size)
            if not inside:
                raise CleanError(f"{path.name} is not an Apple Health export.")
            with archive.open(inside[0]) as stream:
                yield stream
        return
    if not path.is_file():
        raise CleanError(f"{path} does not exist.")
    with path.open("rb") as stream:
        yield stream


_day_epochs: dict[str, int] = {}


def epoch(text: str) -> int:
    """"2026-12-10 13:23:44 +0100" as seconds since 1970."""
    day = text[:10]
    base = _day_epochs.get(day)
    if base is None:
        base = _day_epochs[day] = timegm((int(day[:4]), int(day[5:7]), int(day[8:10]), 0, 0, 0))
    offset = int(text[21:23]) * 3600 + int(text[23:25]) * 60
    if text[20] == "-":
        offset = -offset
    return base + int(text[11:13]) * 3600 + int(text[14:16]) * 60 + int(text[17:19]) - offset


def clean_name(text: str | None) -> str:
    return " ".join((text or "").replace("\xa0", " ").split())


class Source:
    """What one source (a watch or a phone) wrote, already added up."""

    def __init__(self):
        self.heart_minutes = {}  # minute -> [sum, count]
        self.effort = {}  # interval -> [METs x seconds, seconds]
        self.effort_minutes = {}  # minute -> [METs x seconds, seconds]
        self.step_minutes = defaultdict(float)  # minute -> steps
        self.worn = defaultdict(int)  # interval -> bit mask of its minutes with data
        self.steps = defaultdict(float)  # interval -> steps
        self.sleep = []  # (start, end), asleep only
        self.resting, self.vo2 = [], []  # (at, value)
        self.hrv = []  # (at, SDNN, RMSSD or None)

    def add_heart(self, at: int, bpm: float) -> None:
        total = self.heart_minutes.setdefault(at // 60, [0.0, 0])
        total[0] += bpm
        total[1] += 1
        self.worn[at // INTERVAL] |= 1 << (at % INTERVAL // 60)

    def add_effort(self, start: int, end: int, mets: float) -> None:
        end = max(end, start + 1)
        for slot, a, b in _slots(start, end):
            total = self.effort.setdefault(slot, [0.0, 0])
            total[0] += mets * (b - a)
            total[1] += b - a
            for minute in range(a % INTERVAL // 60, (b - 1) % INTERVAL // 60 + 1):
                self.worn[slot] |= 1 << minute
        for minute, a, b in _slots(start, end, 60):
            total = self.effort_minutes.setdefault(minute, [0.0, 0])
            total[0] += mets * (b - a)
            total[1] += b - a

    def add_steps(self, start: int, end: int, count: float) -> None:
        end = max(end, start + 1)
        for slot, a, b in _slots(start, end):
            self.steps[slot] += count * (b - a) / (end - start)
        for minute, a, b in _slots(start, end, 60):
            self.step_minutes[minute] += count * (b - a) / (end - start)


def _slots(start: int, end: int, size: int = INTERVAL):
    """The slots of `size` seconds [start, end) crosses, with the part in each."""
    at = start
    while at < end:
        slot = at // size
        until = min((slot + 1) * size, end)
        yield slot, at, until
        at = until


class Export:
    def __init__(self):
        self.exported_at: int | None = None
        self.sources: dict[str, Source] = defaultdict(Source)
        self.workouts: list[dict] = []
        self.efforts: list[tuple[str, int, float]] = []  # (type, start, value)
        self.zones: list[tuple[int, int, str, str]] = []  # (start, end, zone, source)
        self.weights: dict[int, float] = {}  # at -> kg, of any app and any date
        self.unreadable = 0


def _zone_of(element) -> str | None:
    for entry in element.iter("MetadataEntry"):
        if entry.get("key") == "HKTimeZone":
            return entry.get("value")
    return None


def beat_variability(beats: list[tuple[str, str]]) -> float | None:
    """RMSSD (ms) of one reading, from the hour of each beat: how much the time
    between beats changes from one to the next. None with too few good pairs."""
    moments = []
    for clock, bpm in beats:
        # "12:45:30,13"; some languages add "a. m." after it.
        hour, minute, second = clock.replace(",", ".").split()[0].split(":")
        moments.append((int(hour) * 3600 + int(minute) * 60 + float(second), float(bpm)))
    gaps: list[float | None] = []
    for (before, _), (after, bpm) in zip(moments, moments[1:]):
        gap = (after - before) * 1000
        # A lost beat leaves a gap that does not match its own heart rate.
        fits = BEAT_MS[0] < gap < BEAT_MS[1] and bpm > 0 and abs(gap - 60000 / bpm) < BEAT_TOLERANCE * gap
        gaps.append(gap if fits else None)
    jumps = [b - a for a, b in zip(gaps, gaps[1:]) if a is not None and b is not None and abs(b - a) < BEAT_MAX_JUMP * a]
    return sqrt(mean(j * j for j in jumps)) if len(jumps) >= BEAT_MIN_PAIRS else None


def _read_weight(export: Export, element) -> None:
    kilos = float(element.get("value")) * KILOS[element.get("unit")]
    if not WEIGHT_KG[0] <= kilos <= WEIGHT_KG[1]:
        raise ValueError("not a weight")
    export.weights[epoch(element.get("startDate"))] = round(kilos, 2)


def _read_record(export: Export, element) -> None:
    a = element.attrib
    kind = a["type"].rpartition("Identifier")[2]
    if kind in ("WorkoutEffortScore", "EstimatedWorkoutEffortScore"):
        export.efforts.append((kind, epoch(a["startDate"]), float(a["value"])))
        return
    if kind not in (
        "HeartRate", "PhysicalEffort", "StepCount", "SleepAnalysis", "RestingHeartRate", "HeartRateVariabilitySDNN", "VO2Max",
    ):
        return
    name = clean_name(a.get("sourceName"))
    source = export.sources[name]
    start, end = epoch(a["startDate"]), epoch(a["endDate"])
    if kind == "SleepAnalysis":
        zone = _zone_of(element)
        if zone:
            export.zones.append((start, end, zone, name))
        if "Asleep" in a.get("value", "") and end > start:
            source.sleep.append((start, end))
        return
    value = float(a["value"])
    if kind == "HeartRate":
        source.add_heart(start, value)
    elif kind == "PhysicalEffort":
        source.add_effort(start, end, value)
    elif kind == "StepCount":
        source.add_steps(start, end, value)
    elif kind == "RestingHeartRate":
        source.resting.append((start, value))
    elif kind == "HeartRateVariabilitySDNN":
        beats = [(b.get("time"), b.get("bpm")) for b in element.iter("InstantaneousBeatsPerMinute")]
        try:
            rmssd = beat_variability(beats)
        except (ValueError, AttributeError, IndexError):
            rmssd = None
        source.hrv.append((start, value, rmssd))
    else:
        source.vo2.append((start, value))


def _read_workout(export: Export, element) -> None:
    a = element.attrib
    start, end = epoch(a["startDate"]), epoch(a["endDate"])
    minutes = float(a["duration"]) * {"min": 1.0, "s": 1 / 60, "hr": 60.0}.get(a.get("durationUnit", "min"), 1.0)
    metadata = {m.get("key"): m.get("value") for m in element.findall("MetadataEntry")}
    distance, has_heart = None, False
    for stat in element.findall("WorkoutStatistics"):
        kind = (stat.get("type") or "").rpartition("Identifier")[2]
        if kind == "HeartRate":
            has_heart = True
        elif kind.startswith("Distance") and stat.get("sum") and stat.get("unit") in DISTANCE_METRES:
            distance = (distance or 0.0) + float(stat.get("sum")) * DISTANCE_METRES[stat.get("unit")]
    name = clean_name(a.get("sourceName"))
    if metadata.get("HKTimeZone"):
        export.zones.append((start, end, metadata["HKTimeZone"], name))
    export.workouts.append(
        {
            "kind": WORKOUT_KINDS.get(a["workoutActivityType"].rpartition("ActivityType")[2], "other"),
            "start": start,
            "end": end,
            "active_minutes": round(minutes, 1),
            "name": clean_name(metadata.get("HKWorkoutBrandName"))[:100] or None,
            "distance_m": round(distance) if distance else None,
            "source_name": name,
            "has_heart": has_heart,
        }
    )
    for record in element.findall("Record"):
        if record.get("type", "").endswith("EffortScore"):
            _read_record(export, record)


def read_export(stream) -> Export:
    """One pass over the XML; each element is let go as soon as it is read."""
    export = Export()
    iterator = iterparse(stream, events=("start", "end"))
    depth, root = 0, None
    try:
        for event, element in iterator:
            if event == "start":
                depth += 1
                if root is None:
                    root = element
                    if root.tag != "HealthData":
                        raise CleanError("That file is not an Apple Health export.")
                continue
            depth -= 1
            if depth != 1:
                continue
            if element.tag == "ExportDate":
                export.exported_at = epoch(element.get("value"))
            elif element.get("type") == "HKQuantityTypeIdentifierBodyMass":
                try:
                    _read_weight(export, element)
                except (KeyError, ValueError, IndexError, TypeError):
                    export.unreadable += 1
            elif element.tag in ("Record", "Workout") and element.get("startDate", "") >= START:
                try:
                    (_read_record if element.tag == "Record" else _read_workout)(export, element)
                except (KeyError, ValueError, IndexError, TypeError):
                    export.unreadable += 1
            root.clear()
    except ParseError as exc:
        raise CleanError(f"The export is cut or damaged ({exc}). Export it from the iPhone again.") from exc
    if export.exported_at is None:
        raise CleanError("That file is not an Apple Health export.")
    return export


# --- The rules ------------------------------------------------------------------


def choose_watch(export: Export, wanted: str | None) -> str:
    """The user's watch: the one asked for, or the one with the most heart rate.
    The export also keeps old records of other people's devices."""
    watches = {n: len(s.heart_minutes) for n, s in export.sources.items() if "watch" in n.lower() and s.heart_minutes}
    if wanted:
        match = [n for n in export.sources if n.lower() == clean_name(wanted).lower()]
        if not match:
            raise CleanError(f'There is no "{wanted}". Watches in the export: {", ".join(watches) or "none"}.')
        return match[0]
    if not watches:
        raise CleanError(f"No watch has heart rate since {START}.")
    return max(watches, key=watches.get)


def zone_changes(export: Export, watch: str, covered_from: int) -> list[dict]:
    """Where the person was. Sleep and workouts of the watch name their zone, so a
    change is somewhere between the last thing in one zone and the first in the
    next: halfway, with both ends kept so the app can say it is not exact."""
    seen = sorted((s, e, z) for s, e, z, name in export.zones if name == watch)
    if not seen:
        return [{"at": covered_from, "zone": DEFAULT_ZONE, "after": None, "before": None}]
    changes = [{"at": covered_from, "zone": seen[0][2], "after": None, "before": None}]
    last_end = seen[0][1]
    for start, end, zone in seen[1:]:
        if zone != changes[-1]["zone"]:
            after = min(last_end, start)
            half = (after + start) // 2 // INTERVAL * INTERVAL
            changes.append({"at": max(half, after), "zone": zone, "after": after, "before": start})
        last_end = max(last_end, end)
    return changes


class Clock:
    """Local time of an instant, in the zone the person was in."""

    def __init__(self, changes: list[dict]):
        self._changes = [(c["at"], ZoneInfo(c["zone"])) for c in changes]

    def local(self, at: int) -> datetime:
        zone = self._changes[0][1]
        for since, name in self._changes:
            if since <= at:
                zone = name
        return datetime.fromtimestamp(at, zone)


def clean_workouts(export: Export, watch: str) -> tuple[list[dict], int]:
    """The workouts, each once, and how many copies or short ones were left out."""
    ours = [w for w in export.workouts if w["source_name"] == watch or w["source_name"] in WORKOUT_APPS]
    long_enough = [w for w in ours if w["active_minutes"] >= WORKOUT_MIN_MINUTES and w["end"] > w["start"]]
    kept: list[dict] = []

    def fill(winner: dict, other: dict) -> None:
        for key in ("name", "distance_m"):
            if winner[key] is None and winner["kind"] == other["kind"]:
                winner[key] = other[key]

    # Same start: the shorter one; the other was left running.
    for workout in sorted(long_enough, key=lambda w: (w["start"], w["end"])):
        if kept and kept[-1]["start"] == workout["start"]:
            fill(kept[-1], workout)
            continue
        kept.append(workout)
    # Two that share more than half of the shorter one: the one with heart rate.
    result: list[dict] = []
    for workout in kept:
        previous = result[-1] if result else None
        if previous is not None:
            shared = min(previous["end"], workout["end"]) - workout["start"]
            shorter = min(previous["end"] - previous["start"], workout["end"] - workout["start"])
            if shared > shorter / 2:
                better = max(previous, workout, key=lambda w: (w["has_heart"], w["source_name"] == watch))
                fill(better, workout if better is previous else previous)
                result[-1] = better
                continue
        result.append(workout)
    heart = export.sources[watch].heart_minutes
    rows = []
    for workout in result:
        scores = {}
        for kind, at, value in export.efforts:
            if abs(at - workout["start"]) <= EFFORT_MATCH_SECONDS and 1 <= round(value) <= 10:
                scores[kind] = round(value)  # the last one wins: it may have been corrected
        first = workout["start"] // 60
        minutes = [[m - first, round(heart[m][0] / heart[m][1])] for m in range(first, (workout["end"] - 1) // 60 + 1) if m in heart]
        rows.append(
            {
                "kind": workout["kind"],
                "start": workout["start"],
                "end": workout["end"],
                "active_minutes": workout["active_minutes"],
                "name": workout["name"],
                "distance_m": workout["distance_m"],
                "effort_user": scores.get("WorkoutEffortScore"),
                "effort_watch": scores.get("EstimatedWorkoutEffortScore"),
                "source": "watch" if workout["source_name"] == watch else "bevel",
                "heart": minutes,
            }
        )
    return rows, len(ours) - len(rows)


def clean_sleep(source: Source, clock: Clock) -> list[dict]:
    """Pieces less than 90 min apart are one session. A night starts between 20:00
    and 10:00 and belongs to the day of waking up; the longest of a day is its
    night and the rest are naps."""
    sessions: list[list[tuple[int, int]]] = []
    for start, end in sorted(source.sleep):
        if sessions and start - max(e for _, e in sessions[-1]) < SLEEP_GAP_SECONDS:
            sessions[-1].append((start, end))
        else:
            sessions.append([(start, end)])
    rows = []
    for pieces in sessions:
        asleep, until = 0, pieces[0][0]
        for start, end in pieces:  # pieces may overlap
            asleep += max(0, end - max(start, until))
            until = max(until, end)
        if asleep < SLEEP_MIN_MINUTES * 60:
            continue
        hour = clock.local(pieces[0][0]).hour
        rows.append(
            {
                "kind": "night" if hour >= NIGHT_FROM_HOUR or hour < NIGHT_UNTIL_HOUR else "nap",
                "start": pieces[0][0],
                "end": until,
                "asleep_minutes": round(asleep / 60),
                "day": clock.local(until).date().isoformat(),
            }
        )
    longest: dict[str, dict] = {}
    for row in rows:
        if row["kind"] == "night" and row["asleep_minutes"] > longest.get(row["day"], {"asleep_minutes": -1})["asleep_minutes"]:
            longest[row["day"]] = row
    for row in rows:
        if row["kind"] == "night" and longest[row["day"]] is not row:
            row["kind"] = "nap"
    return rows


def clean_intervals(export: Export, watch: str) -> list[list]:
    """Every quarter of an hour with data: [start, bpm, METs, steps, minutes]."""
    source = export.sources[watch]
    heart: dict[int, list] = {}
    for minute, (total, count) in source.heart_minutes.items():
        slot = heart.setdefault(minute * 60 // INTERVAL, [0.0, 0])
        slot[0] += total
        slot[1] += count
    phones = [s for n, s in export.sources.items() if "watch" not in n.lower() and s.steps]
    phone = max(phones, key=lambda s: sum(s.steps.values())).steps if phones else {}
    rows = []
    for slot in sorted(set(source.worn) | set(source.steps) | set(phone)):
        bpm = round(heart[slot][0] / heart[slot][1]) if slot in heart else None
        mets = source.effort.get(slot)
        # The watch and the phone count the same steps: never both.
        steps = source.steps.get(slot) if slot in heart or slot in source.steps else phone.get(slot)
        if steps is None and slot in heart:
            steps = 0
        rows.append(
            [
                slot * INTERVAL,
                bpm,
                round(mets[0] / mets[1], 2) if mets else None,
                round(steps) if steps is not None else None,
                bin(source.worn.get(slot, 0)).count("1"),
            ]
        )
    return rows


def _runs(flags: list[bool]) -> list[tuple[int, int]]:
    """The stretches [first, last) of True."""
    runs, first = [], None
    for index, flag in enumerate([*flags, False]):
        if flag and first is None:
            first = index
        elif not flag and first is not None:
            runs.append((first, index))
            first = None
    return runs


def _smooth(values: list[float]) -> list[float]:
    """Each minute with the two on each side."""
    return [mean(values[max(0, i - 2) : i + 3]) for i in range(len(values))]


def _walk_stops(first: int, steps: list[float], source: Source) -> list[tuple[int, int]]:
    """Where a walk was not one: far below its own pace for a while. A slow start is not a stop."""
    paced = [s for s in steps if s >= PACE_MIN_STEPS]
    if not paced:
        return []
    limit = STOP_SLOW_SHARE * median(paced)
    stops = []
    for a, b in _runs([s < limit for s in _smooth(steps)]):
        effort = [source.effort_minutes[m] for m in range(first + a, first + b) if m in source.effort_minutes]
        mets = mean(total / seconds for total, seconds in effort) if effort else 0
        if a > 0 and b - a >= STOP_SLOW_MINUTES and mets < STOP_SLOW_MAX_METS:
            stops.append((a, len(steps) if b >= len(steps) - 1 else b))
    return stops


def _left_running(kind: str, first: int, steps: list[float], source: Source, sleep_bpm: float | None) -> int | None:
    """The minute a workout really ended, when it was left running: after
    strength, the user walks away; in any, the pulse goes down and stays there."""
    length, ends = len(steps), []
    if kind == "strength":
        half = length // 2
        away = [a for a, b in _runs([s >= PACE_MIN_STEPS for s in _smooth(steps)][half:]) if b - a >= LEAVING_MINUTES]
        if away:
            ends.append(half + away[0])
    beats = {m: t / n for m in range(length) if (first + m) in source.heart_minutes for t, n in [source.heart_minutes[first + m]]}
    if sleep_bpm is not None and len(beats) >= TAIL_MIN_MINUTES:
        limit = sleep_bpm + CALM_SHARE * (median(beats.values()) - sleep_bpm)
        end = length
        while end >= 5:
            block = [beats[m] for m in range(end - 5, end) if m in beats]
            if block and mean(block) >= limit:
                break
            end -= 5
        if any(m in beats for m in range(end, length)):
            ends.append(end)
    ends = [end for end in ends if end > 0 and length - end >= TAIL_MIN_MINUTES]
    return min(ends) if ends else None


def find_stops(workout: dict, source: Source, sleep_bpm: float | None) -> list[list[int]]:
    """The stretches [start, end] in which the workout was probably not going on.
    One that reaches its end means it was left running."""
    start, end = workout["start"], workout["end"]
    first = start // 60
    steps = [source.step_minutes.get(m, 0.0) for m in range(first, end // 60)]
    if workout["kind"] == "walking":
        stops = _walk_stops(first, steps, source)
    else:
        last = _left_running(workout["kind"], first, steps, source, sleep_bpm)
        stops = [] if last is None else [(last, len(steps))]
    return [[(first + a) * 60, end if b == len(steps) else (first + b) * 60] for a, b in stops]


def clean_days(source: Source, clock: Clock, sleep: list[dict]) -> list[dict]:
    """One row for every day with any value. The night ones belong to the day of
    waking up and count only the minutes asleep, so going to bed late does not
    mix in the evening."""
    found: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for key, values in (("resting", source.resting), ("vo2", source.vo2)):
        for at, value in values:
            found[clock.local(at).date().isoformat()][key].append(value)
    for night in sleep:
        if night["kind"] != "night":
            continue
        asleep: set[int] = set()
        for start, end in source.sleep:
            if start < night["end"] and end > night["start"]:
                asleep.update(range(start // 60, (end - 1) // 60 + 1))
        beats = [source.heart_minutes[m][0] / source.heart_minutes[m][1] for m in asleep if m in source.heart_minutes]
        readings = [(sdnn, rmssd) for at, sdnn, rmssd in source.hrv if at // 60 in asleep]
        row = found[night["day"]]
        if len(beats) >= NIGHT_MIN_HEART_MINUTES:
            row["sleep_bpm"] = beats
        for key, values in (("sdnn", [s for s, _ in readings]), ("rmssd", [r for _, r in readings if r is not None])):
            if len(values) >= NIGHT_MIN_HRV:
                row[key] = values

    def middle(values: list[float], digits: int | None = None):
        return round(median(values), digits) if values else None

    return [
        {
            "day": day,
            "resting_bpm": middle(v["resting"]),
            "sleep_bpm": middle(v["sleep_bpm"]),
            "night_sdnn_ms": middle(v["sdnn"]),
            "night_rmssd_ms": middle(v["rmssd"]),
            "vo2_max": middle(v["vo2"], 1),
        }
        for day, v in sorted(found.items())
        if any(v.values())
    ]


def build(export: Export, watch: str) -> tuple[dict, int]:
    source = export.sources[watch]
    covered_from = timegm((int(START[:4]), int(START[5:7]), int(START[8:10]), 0, 0, 0))
    changes = zone_changes(export, watch, covered_from)
    clock = Clock(changes)
    workouts, left_out = clean_workouts(export, watch)
    sleep = clean_sleep(source, clock)
    days = clean_days(source, clock, sleep)
    nights = [day["sleep_bpm"] for day in days if day["sleep_bpm"] is not None]
    for workout in workouts:
        workout["stops"] = find_stops(workout, source, median(nights) if nights else None)
    # The name of the watch carries the name of its owner: it is not written.
    return {
        "format": FILE_FORMAT,
        "version": FILE_VERSION,
        "rules_version": RULES_VERSION,
        "exported_at": export.exported_at,
        "covered_from": covered_from,
        "zones": changes,
        "workouts": workouts,
        "sleep": sleep,
        "intervals": clean_intervals(export, watch),
        "days": days,
        "weights": [[at, kilos] for at, kilos in sorted(export.weights.items())],
    }, left_out


def write_file(data: dict, folder: Path) -> Path:
    day = datetime.fromtimestamp(data["exported_at"], timezone.utc).date().isoformat()
    path = folder / f"daybetes_health_{day}.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, separators=(",", ":"))
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Turns an Apple Health export into the small file DayBetes imports.")
    parser.add_argument("export", nargs="?", type=Path, help="export.zip, its folder or its XML; the newest in Downloads if left out")
    parser.add_argument("--watch", help="name of your watch, if it picks the wrong one")
    parser.add_argument("--output", type=Path, help="folder for the result; next to the export if left out")
    args = parser.parse_args()
    try:
        source = args.export.expanduser() if args.export else find_export(Path.home() / "Downloads")
        print(f"Reading {source} (up to a couple of minutes)...", flush=True)
        with open_export(source) as stream:
            export = read_export(stream)
        watch = choose_watch(export, args.watch)
        data, left_out = build(export, watch)
        path = write_file(data, args.output.expanduser() if args.output else source.resolve().parent)
    except CleanError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    clock = Clock(data["zones"])
    nights = sum(1 for s in data["sleep"] if s["kind"] == "night")
    print(f"\nWatch:     {watch}")
    print(f"Exported:  {clock.local(data['exported_at']):%d %b %Y, %H:%M}")
    print(f"Workouts:  {len(data['workouts'])} ({left_out} copies or under {WORKOUT_MIN_MINUTES} min left out)")
    print(f"Sleep:     {nights} nights, {len(data['sleep']) - nights} naps")
    print(f"Body:      {len(data['intervals']):,} quarters of an hour, {len(data['days'])} days")
    print(f"Weight:    {len(data['weights'])} weights")
    for change in data["zones"][1:]:
        print(f"Time zone: {change['zone']} from about {clock.local(change['at']):%d %b %Y, %H:%M}")
    doubtful = [w for w in data["workouts"] if w["stops"]]
    if doubtful:
        print(f"To check:  {len(doubtful)} workouts that may have been left running or had a stop. The app asks inside each one:")
        for workout in doubtful:
            print(f"             {clock.local(workout['start']):%d %b %Y, %H:%M}  {workout['name'] or workout['kind']}")
    if export.unreadable:
        print(f"Skipped:   {export.unreadable} records that could not be read")
    print(f"\nDone. Upload this file with Import in DayBetes:\n  {path}  ({path.stat().st_size / 1024:,.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
