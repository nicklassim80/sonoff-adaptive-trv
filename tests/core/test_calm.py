"""specs/valve-command-mapping: Calm opening changes, Valve move count."""

from core.mapping import Band, CalmStepper, MoveCounter

B = Band(21, open_span=2)
H = 10.0
MIN30 = 30 * 60.0


def at(index, moved_at=0.0):
    return CalmStepper(index=index, last_move_at=moved_at)


def test_wobble_on_boundary_stays():
    s = at(1)
    for i, d in enumerate([60, 72, 65, 70, 61, 72] * 3):
        assert s.update(d, B, 3600.0 + i * 300, H, MIN30) == 22


def test_clearly_higher_moves_up():
    s = at(1, moved_at=0.0)
    assert s.update(78, B, 40 * 60.0, H, MIN30) == 23


def test_minimum_time_between_moves():
    s = at(1, moved_at=0.0)
    assert s.update(10, B, 10 * 60.0, H, MIN30) == 22
    assert s.update(10, B, 29 * 60.0, H, MIN30) == 22
    assert s.update(10, B, 30 * 60.0, H, MIN30) == 21


def test_one_step_at_a_time():
    s = at(0, moved_at=0.0)
    assert s.update(95, B, 3600.0, H, MIN30) == 22
    assert s.update(95, B, 3600.0 + 10 * 60, H, MIN30) == 22
    assert s.update(95, B, 3600.0 + 30 * 60, H, MIN30) == 23


def test_bypass_moves_right_away():
    s = at(-1, moved_at=0.0)
    assert s.update(100, B, 5 * 60.0, H, MIN30, bypass=True) == 23
    assert s.update(0, B, 6 * 60.0, H, MIN30, bypass=True) == 20


def test_close_only_at_zero_demand():
    s = at(0)
    assert s.update(2, B, 7200.0, H, MIN30) == 21
    assert s.update(0, B, 7200.0, H, MIN30) == 20


def test_crack_change_moves_with_band():
    s = at(1)
    assert s.update(50, Band(22, open_span=2), 100.0, H, MIN30) == 23


def test_move_counter():
    c = MoveCounter()
    c.record("2026-12-10", "regulation")
    c.record("2026-12-10", "regulation")
    c.record("2026-12-10", "limit")
    c.record("2026-12-11", "exercise")
    s = c.summary("2026-12-11")
    assert s["today"] == 1 and s["yesterday"] == 3
    assert s["yesterday_by_cause"] == {"regulation": 2, "limit": 1}
