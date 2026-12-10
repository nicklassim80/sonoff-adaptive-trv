"""specs/valve-command-mapping: Onboard temperature limit."""

from core.limiter import Limiter
from core.mapping import Band, apply_cap, map_demand

LIMIT = 35.0
MARGIN = 2.0
STEP = 600.0  # 10 min
BAND = Band(21)


def step(lim: Limiter, now: float, raw: float | None, demand: float = 90):
    mapped = map_demand(demand, BAND)
    cap = lim.update(now, raw, LIMIT, MARGIN, STEP, mapped, BAND.closed)
    return apply_cap(mapped, cap)


def test_limit_reached_while_heating():
    lim = Limiter()
    assert step(lim, 0, 34.0) == 23
    assert step(lim, 60, 35.2) == 22  # immediate first drop
    assert step(lim, 300, 35.3) == 22  # within the interval
    assert step(lim, 660, 35.1) == 21  # one interval later


def test_limit_holds_valve_closed():
    lim = Limiter()
    t = 0
    applied = None
    for _ in range(10):
        applied = step(lim, t, 36.0)
        t += STEP
    assert applied == BAND.closed
    # Demand changes do not reopen while hot
    assert step(lim, t, 36.0, demand=100) == BAND.closed


def test_release():
    lim = Limiter(cap=21, last_step_at=0)
    assert step(lim, 10_000, 33.0) == 21  # release zone just entered
    assert step(lim, 10_000 + STEP, 33.0) == 22  # after one interval
    assert step(lim, 10_000 + 2 * STEP, 32.5) == 23  # no longer limiting
    assert lim.cap is None


def test_between_release_and_limit_holds():
    lim = Limiter(cap=21, last_step_at=0)
    for t in range(0, 10 * int(STEP), 60):
        assert step(lim, 10_000 + t, 34.0) == 21


def test_unavailable_freezes_cap():
    lim = Limiter(cap=22, last_step_at=0)
    assert step(lim, 10_000, None) == 22
    assert lim.cap == 22


def test_no_demand_hot_pins_closed_then_releases():
    lim = Limiter()
    assert step(lim, 0, 36.0, demand=0) == BAND.closed
    assert lim.cap == BAND.closed
    # Cooling down with no demand clears the cap after one interval
    step(lim, 100, 32.0, demand=0)
    step(lim, 100 + STEP, 32.0, demand=0)
    assert lim.cap is None


def test_is_limiting():
    lim = Limiter(cap=21)
    assert lim.is_limiting(23)
    assert not lim.is_limiting(20)


def test_roundtrip():
    lim = Limiter(cap=21, last_step_at=5.0)
    again = Limiter.from_dict(lim.to_dict())
    assert again.cap == 21 and again.last_step_at == 5.0
