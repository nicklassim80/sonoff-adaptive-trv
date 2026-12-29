"""specs/valve-range: Automatic widening, Range set by hand, Moves scale with the range."""

from core.mapping import Band, CalmStepper
from core.preheat import Cycle, PreheatModel, PreheatSettings
from core.valverange import KEPT, NO_GAIN, STARTED, STOPPED, RangeSettings, ValveRange

S = RangeSettings()
MIN = 60.0


def run(r: ValveRange, start: int, minutes: int, raw, eligible=True, default=2):
    events = []
    for m in range(start, start + minutes):
        event = r.tick(m * MIN, raw(m), eligible, default, S)
        if event:
            events.append((m, event))
    return events


def test_level_then_trial_then_kept():
    r = ValveRange()
    assert run(r, 0, 31, lambda m: 28.0) == [(30, STARTED)]
    assert r.current(2) == 3 and r.span is None
    assert run(r, 31, 20, lambda m: 28.0 + (m - 30) * 0.05) == [(36, KEPT)]
    assert r.span == 3 and r.current(2) == 3


def test_still_warming_up_does_not_start_a_trial():
    assert run(ValveRange(), 0, 120, lambda m: 25.0 + m * 0.02) == []


def test_no_gain_returns_and_waits_a_week():
    r = ValveRange()
    assert run(r, 0, 61, lambda m: 30.0) == [(30, STARTED), (60, NO_GAIN)]
    assert r.current(2) == 2
    week = 7 * 1440
    assert run(r, 61, week - 5, lambda m: 30.0) == []
    assert run(r, 61 + week - 5, 10, lambda m: 30.0)[0][1] == STARTED


def test_demand_drop_stops_without_delay():
    r = ValveRange()
    run(r, 0, 35, lambda m: 30.0)
    assert r.trial == 3
    assert run(r, 35, 1, lambda m: 30.0, eligible=False) == [(35, STOPPED)]
    assert r.current(2) == 2 and r.next_trial_at is None


def test_gap_and_restart_drop_the_trial():
    r = ValveRange()
    run(r, 0, 35, lambda m: 30.0)
    assert r.tick(200 * MIN, 30.0, True, 2, S) == STOPPED
    r = ValveRange(span=5)
    run(r, 0, 35, lambda m: 30.0)
    assert r.trial == 6
    assert ValveRange.from_dict(r.to_dict()).current(2) == 5


def test_steps_grow_and_stop_at_the_maximum():
    r = ValveRange(span=9)
    run(r, 0, 31, lambda m: 30.0)
    assert r.trial == 12
    assert run(ValveRange(span=30), 0, 120, lambda m: 30.0) == []


def test_manual_range_is_exact_and_stops_trials():
    r = ValveRange(span=6)
    r.set_manual(1)
    assert r.current(2) == 1
    assert run(r, 0, 120, lambda m: 30.0) == []
    r.set_auto(True)
    assert r.current(2) == 2


def test_wide_band_reaches_top_in_three_moves():
    band, s = Band(20, open_span=11), CalmStepper(index=0, last_move_at=0.0)
    out = [s.update(100, band, 3600.0 + i * 1800, 10, 1800) for i in range(3)]
    assert out == [24, 28, 31]
    out = [s.update(0, band, 90000.0 + i * 1800, 10, 1800) for i in range(3)]
    assert out == [27, 23, 19]


def test_every_demand_end_is_reachable_with_narrow_steps():
    band = Band(20, open_span=30)
    s = CalmStepper(index=29, last_move_at=0.0)
    assert s.update(100, band, 1e6, 10, 1800) == 50
    s = CalmStepper(index=1, last_move_at=0.0)
    assert s.update(0, band, 1e6, 10, 1800) == 19


def test_wide_band_rests_as_long_as_a_narrow_one():
    band, s = Band(20, open_span=11), CalmStepper(index=5, last_move_at=0.0)
    for i, d in enumerate([45, 65, 30, 68, 50]):
        assert s.update(d, band, 1e5 + i * 1800, 10, 1800) == 25


def test_range_that_reaches_the_limit_is_taken_back():
    r = ValveRange(span=5)
    assert r.too_hot(0, 4, 2, S)
    assert r.current(2) == 4 and r.next_trial_at == S.retry_s
    assert not r.too_hot(60, 4, 2, S)
    assert run(r, 0, 120, lambda m: 22.0) == []


def test_trial_that_reaches_the_limit_is_dropped_even_with_a_gain():
    r = ValveRange()
    run(r, 0, 31, lambda m: 25.0)
    assert r.trial == 3
    assert r.too_hot(31 * MIN, 2, 2, S)
    assert r.trial is None and r.current(2) == 2 and r.next_trial_at is not None
    assert r.tick(32 * MIN, 26.5, False, 2, S) is None


def test_limit_leaves_default_and_manual_ranges_alone():
    assert not ValveRange().too_hot(0, 1, 2, S)
    r = ValveRange()
    r.set_manual(6)
    assert not r.too_hot(0, 4, 2, S) and r.current(2) == 6


def test_preheat_forgets_slower_cycles_once_there_is_a_new_one():
    st, m = PreheatSettings(), PreheatModel()
    m.add(Cycle(100, 20, 0.4, 20, None), 100, st)
    m.output_changed(200)
    assert m.slope(20, None, st) == (0.4, "mean")
    m.add(Cycle(300, 15, 0.9, 20, None), 300, st)
    assert m.slope(20, None, st) == (0.9, "mean") and m.dead_min(st) == 15
    assert PreheatModel.from_dict(m.to_dict()).slope(20, None, st)[0] == 0.9
