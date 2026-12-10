"""specs/valve-exercise: planning."""

from datetime import datetime, timedelta

from core.exercise import DAILY, STROKE, ExercisePlanner, ExerciseSettings

S = ExerciseSettings()


def ts(dt: datetime) -> float:
    return dt.timestamp()


def walk(p, start, end, outdoor, busy=lambda dt: False):
    """Tick every minute; return [(time, kind)]."""
    out = []
    t = start
    while t <= end:
        kind = p.due(t, ts(t), outdoor, S, busy(t))
        if kind:
            p.done(kind, ts(t))
            out.append((t, kind))
        t += timedelta(minutes=1)
    return out


def test_first_of_month_stroke_at_nine_when_cold():
    p = ExercisePlanner()
    runs = walk(p, datetime(2027, 3, 1, 8, 0), datetime(2027, 3, 1, 23, 0), 4.0)
    assert runs == [(datetime(2027, 3, 1, 9, 0), STROKE)]


def test_mild_first_skips_month():
    p = ExercisePlanner()
    runs = walk(p, datetime(2027, 4, 1, 8, 0), datetime(2027, 4, 2, 23, 0), 12.0)
    assert runs == [] and p.skipped_month == "2027-04"


def test_daily_move_when_cold_once():
    p = ExercisePlanner()
    runs = walk(p, datetime(2027, 3, 5, 0, 0), datetime(2027, 3, 5, 23, 59), 4.0)
    assert runs == [(datetime(2027, 3, 5, 9, 0), DAILY)]


def test_daily_skipped_if_at_top_recently():
    p = ExercisePlanner()
    p.at_top(ts(datetime(2027, 3, 5, 6, 0)))
    assert walk(p, datetime(2027, 3, 5, 8, 0), datetime(2027, 3, 5, 23, 0), 4.0) == []


def test_daily_skipped_when_mild_or_no_outdoor():
    assert walk(ExercisePlanner(), datetime(2027, 3, 5, 8), datetime(2027, 3, 5, 12), 12.0) == []
    assert walk(ExercisePlanner(), datetime(2027, 3, 5, 8), datetime(2027, 3, 5, 12), None) == []


def test_stroke_counts_as_daily():
    p = ExercisePlanner()
    runs = walk(p, datetime(2027, 3, 1, 8), datetime(2027, 3, 2, 8, 59), 4.0)
    assert [k for _, k in runs] == [STROKE]


def test_offline_on_first_runs_when_back_next_day():
    p = ExercisePlanner()
    back = datetime(2027, 3, 2, 12, 0)
    runs = walk(p, datetime(2027, 3, 1, 8), datetime(2027, 3, 2, 13), 4.0, busy=lambda dt: dt < back)
    assert runs == [(back, STROKE)]


def test_busy_daily_runs_later_same_day_or_is_dropped():
    p = ExercisePlanner()
    free = datetime(2027, 3, 5, 11, 0)
    runs = walk(p, datetime(2027, 3, 5, 8), datetime(2027, 3, 5, 12), 4.0, busy=lambda dt: dt < free)
    assert runs == [(free, DAILY)]
    p2 = ExercisePlanner()
    runs = walk(p2, datetime(2027, 3, 5, 8), datetime(2027, 3, 6, 8), 4.0, busy=lambda dt: dt.day == 5)
    assert runs == []


def test_roundtrip():
    p = ExercisePlanner(stroke_pending=True, last_top_at=5.0)
    again = ExercisePlanner.from_dict(p.to_dict())
    assert again.stroke_pending and again.last_top_at == 5.0
