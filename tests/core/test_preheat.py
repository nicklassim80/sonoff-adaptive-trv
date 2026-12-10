"""specs/room-preheat: learning and prediction."""

from core.preheat import Cycle, CycleTracker, PreheatModel, PreheatPlan, PreheatSettings

S = PreheatSettings()
MIN = 60.0


def feed_series(tr, temps, target=21.0, demand=100.0, outdoor=None, valid=True, limited=False, t0=0.0):
    """temps sampled every 5 min."""
    result = None
    t = t0
    for temp in temps:
        r = tr.feed(t, temp, target, outdoor, demand, valid, limited, S)
        result = r or result
        t += 5 * MIN
    return result, t


def test_learned_from_preheat():
    tr = CycleTracker()
    # 18.0 -> 18.2 after 20 min, then linear to 21.0 80 minutes later
    temps = [18.0, 18.05, 18.1, 18.15, 18.2] + [18.2 + 2.8 * i / 16 for i in range(1, 17)]
    cycle, _ = feed_series(tr, temps)
    assert cycle is not None
    assert round(cycle.dead_min) == 20
    assert round(cycle.slope, 1) == 2.1


def test_partial_demand_not_learned():
    tr = CycleTracker()
    cycle, _ = feed_series(tr, [20.5 + 0.05 * i for i in range(10)], demand=50.0)
    assert cycle is None and not tr.active


def test_invalid_cycle_discarded():
    tr = CycleTracker()
    temps = [18.0, 18.3, 18.6, 18.9, 19.2, 19.5, 21.0]
    tr.feed(0, 18.0, 21.0, None, 100.0, True, False, S)
    cycle, _ = feed_series(tr, temps[1:], valid=False, t0=5 * MIN)
    assert cycle is None


def test_target_lowered_discards():
    tr = CycleTracker()
    feed_series(tr, [18.0, 18.3, 18.6, 18.9])
    assert tr.feed(20 * MIN, 19.0, 19.5, None, 100.0, True, False, S) is None
    assert not tr.active


def test_limited_cycle_kept_and_flagged():
    tr = CycleTracker()
    temps = [18.0, 18.3, 18.6, 18.9, 19.2, 19.5, 19.8, 20.1, 21.0]
    cycle, _ = feed_series(tr, temps, limited=True)
    assert cycle is not None and cycle.limited


def test_short_cycle_discarded():
    tr = CycleTracker()
    tr.feed(0.0, 20.0, 21.0, None, 100.0, True, False, S)
    tr.feed(60.0, 20.3, 21.0, None, 100.0, True, False, S)  # dead time ends
    assert tr.feed(180.0, 21.0, 21.0, None, 100.0, True, False, S) is None  # 2 min after it


def test_prediction():
    m = PreheatModel([Cycle(0, 20.0, 2.0, 19.0, None)])
    # 3 K to go, less 0.2 K risen in the dead time and 0.2 K handover band: 2.6 K at 2 K/h = 78 min
    assert abs(m.anticipation_min(18.0, 21.0, None, S) - (20 + 78 + 5)) < 1e-9


def test_prediction_bounds():
    m = PreheatModel([Cycle(0, 20.0, 0.2, 19.0, None)])
    assert m.anticipation_min(16.0, 21.0, None, S) == 360
    assert PreheatModel().anticipation_min(21.0, 21.0, None, S) == 20  # default dead 15 + margin 5


def _cycles(pairs):
    # (outdoor, slope) with room 20
    return [Cycle(float(i), 15.0, s, 20.0, o) for i, (o, s) in enumerate(pairs)]


def test_outdoor_fit_colder_is_slower():
    m = PreheatModel(_cycles([(0, 1.0), (2, 1.2), (4, 1.4), (6, 1.6), (8, 1.8), (10, 2.0)]))
    cold, src = m.slope(20.0, -5.0, S)
    mild, _ = m.slope(20.0, 5.0, S)
    assert src == "fit" and cold < mild
    assert m.anticipation_min(18.0, 21.0, -5.0, S) > m.anticipation_min(18.0, 21.0, 5.0, S)


def test_too_little_spread_uses_mean():
    m = PreheatModel(_cycles([(4, 1.0), (5, 1.5), (6, 2.0), (4.5, 1.0), (5.5, 1.5), (5, 2.0), (4, 1.0), (6, 2.0)]))
    slope, src = m.slope(20.0, 5.0, S)
    assert src == "mean" and abs(slope - 1.5) < 1e-9


def test_no_outdoor_uses_mean():
    m = PreheatModel(_cycles([(0, 1.0), (10, 2.0)]))
    assert m.slope(20.0, None, S) == (1.5, "mean")


def test_retention():
    m = PreheatModel()
    m.add(Cycle(0.0, 10, 1.0, 20, None), 0.0, S)
    m.add(Cycle(31 * 86400.0, 10, 1.0, 20, None), 31 * 86400.0, S)
    assert len(m.cycles) == 1


def test_plan_start_and_withdraw():
    p = PreheatPlan()
    slot = 10_000.0
    assert not p.should_start(slot - 61 * MIN, slot, 60)
    assert p.should_start(slot - 60 * MIN, slot, 60)
    now = slot - 60 * MIN
    p.start(now, slot, 21.0)
    assert not p.should_withdraw(now, slot, 50, S)  # could start 10 min later: keep
    assert p.should_withdraw(now, slot, 44, S)  # 16 min later: withdraw
    later = now + 30 * MIN  # on track: 30 min left, 30 min predicted
    assert not p.should_withdraw(later, slot, 30, S)


def test_roundtrip():
    m = PreheatModel([Cycle(1.0, 12.0, 1.5, 20.0, 3.0, True)])
    assert PreheatModel.from_dict(m.to_dict()).cycles == m.cycles
