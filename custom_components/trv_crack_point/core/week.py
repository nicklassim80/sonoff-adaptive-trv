"""A room's own schedule: for every weekday the times at which it switches to a preset."""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta

COMFORT = "comfort"
ECO = "eco"
MAX_POINTS = 12  # a day
_TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")

Days = list[list[list[str]]]  # Monday first; each day [["06:30", "comfort"], …] in order


def empty_week() -> Days:
    return [[] for _ in range(7)]


def checked_week(days: object) -> Days:
    """The same week with every day in order; ValueError when it is not a valid week."""
    if not isinstance(days, list) or len(days) != 7:
        raise ValueError("a week has 7 days")
    week = []
    for day in days:
        if not isinstance(day, list) or len(day) > MAX_POINTS:
            raise ValueError(f"a day has at most {MAX_POINTS} times")
        times = {}
        for point in day:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise ValueError("a time needs a preset")
            at, preset = point
            if not isinstance(at, str) or not _TIME.fullmatch(at) or preset not in (COMFORT, ECO):
                raise ValueError(f"not a valid time or preset: {at} {preset}")
            if at in times:
                raise ValueError(f"the same time twice in a day: {at}")
            times[at] = preset
        week.append([[at, times[at]] for at in sorted(times)])
    return week


def _points(days: Days, start: datetime, offsets: range) -> list[tuple[float, str]]:
    """The points as (timestamp, preset) on the days `offsets` away from `start` (local time)."""
    found = []
    for offset in offsets:
        date = start.date() + timedelta(days=offset)
        for at, preset in days[date.weekday()]:
            found.append((datetime.combine(date, time.fromisoformat(at), start.tzinfo).timestamp(), preset))
    return sorted(found)


def last_point(days: Days, now: datetime) -> tuple[float, str] | None:
    """The point that applies at `now`, up to a week old; None for an empty week."""
    return next((p for p in reversed(_points(days, now, range(-7, 1))) if p[0] <= now.timestamp()), None)


def next_point(days: Days, now: datetime) -> tuple[float, str] | None:
    return next((p for p in _points(days, now, range(0, 8)) if p[0] > now.timestamp()), None)
