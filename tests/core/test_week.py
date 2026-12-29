"""specs/away-and-schedule: a room's own week."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from core.week import checked_week, empty_week, last_point, next_point

CPH = ZoneInfo("Europe/Copenhagen")
DAY = [["06:30", "comfort"], ["22:00", "eco"]]


def at(*args) -> datetime:
    return datetime(*args, tzinfo=CPH)


def test_points_around_now():
    week = [DAY] * 7
    now = at(2027, 1, 12, 12, 0)
    assert last_point(week, now) == (at(2027, 1, 12, 6, 30).timestamp(), "comfort")
    assert next_point(week, now) == (at(2027, 1, 12, 22, 0).timestamp(), "eco")
    assert last_point(week, at(2027, 1, 12, 6, 30))[1] == "comfort"
    assert last_point(week, at(2027, 1, 12, 6, 29)) == (at(2027, 1, 11, 22, 0).timestamp(), "eco")


def test_empty_days_go_on_from_the_day_before():
    week = empty_week()
    assert last_point(week, at(2027, 1, 12, 12, 0)) is None and next_point(week, at(2027, 1, 12, 12, 0)) is None
    week[0] = DAY  # Monday only
    sunday = at(2027, 1, 17, 12, 0)
    assert last_point(week, sunday) == (at(2027, 1, 11, 22, 0).timestamp(), "eco")
    assert next_point(week, sunday) == (at(2027, 1, 18, 6, 30).timestamp(), "comfort")
    assert next_point(week, at(2027, 1, 11, 23, 0)) == (at(2027, 1, 18, 6, 30).timestamp(), "comfort")


def test_summer_time():
    week = [DAY] * 7
    night = at(2027, 3, 28, 1, 0)
    when, preset = next_point(week, night)
    assert preset == "comfort" and when - night.timestamp() == 4.5 * 3600  # 02:00 jumps to 03:00


def test_checked():
    week = checked_week([[["22:00", "eco"], ["06:30", "comfort"]]] + [[]] * 6)
    assert week[0] == DAY
    for bad in (
        None, [[]] * 6, [[["6:30", "eco"]]] + [[]] * 6, [[["24:00", "eco"]]] + [[]] * 6,
        [[["06:00", "away"]]] + [[]] * 6, [[["06:00", "eco"], ["06:00", "comfort"]]] + [[]] * 6, [[["06:00"]]] + [[]] * 6,
    ):  # fmt: skip
        with pytest.raises(ValueError):
            checked_week(bad)
