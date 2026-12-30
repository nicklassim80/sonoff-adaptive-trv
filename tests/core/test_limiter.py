"""specs/valve-command-mapping: Onboard temperature limit."""

from core.limiter import RETRY_S, Limiter, Trend
from core.mapping import Band

LIMIT, MARGIN, SETTLE = 35.0, 2.0, 2700.0
BAND = Band(21, open_span=2)  # closed 20, openings 21-23


def step(lim: Limiter, now: float, raw: float | None, mapped: int = 23, band: Band = BAND, limit: float = LIMIT) -> int:
    return lim.update(now, raw, limit, MARGIN, SETTLE, mapped, band)


def limited_at_22() -> Limiter:
    """Reached the limit slowly, so a lower opening is enough."""
    lim = Limiter()
    step(lim, -3000, 34.6)
    assert step(lim, 600, 35.0) == 22
    return lim


def test_trend_from_coarse_reports():
    t = Trend()
    for now, raw in ((0, 30.0), (900, 30.5), (1800, 31.0)):
        t.add(now, raw)
    assert abs(t.ahead(1800, 1800) - 32.0) < 1e-9
    assert t.ahead(4500, 1800) < 32.0  # no report for 45 min: it rises more slowly than before
    assert t.ahead(1800 + 3600, 1800) == 31.0  # an hour without a change: level
    t.add(5500, 30.5)
    assert t.ahead(5500, 1800) == 30.5  # falling: no more than the last report


def test_one_opening_lower_before_the_limit_when_heading_just_past_it():
    lim = Limiter()
    for now, raw in ((0, 32.0), (900, 32.5), (1800, 33.0), (2700, 33.5), (3600, 34.0)):
        assert step(lim, now, raw) == 23
    assert step(lim, 4500, 34.5) == 22  # 0.5 K per 15 min: about 35 °C in 25 min
    assert lim.too_hot == 23 and lim.ceiling == 22 and not lim.braking
    assert step(lim, 5400, 34.9) == 22 and lim.ceiling == 22  # heat on its way


def test_closes_before_the_limit_when_heading_far_past_it():
    lim = Limiter()
    for now, raw in ((0, 32.0), (600, 32.7)):
        assert step(lim, now, raw) == 23
    assert step(lim, 1200, 33.9) == 20 and lim.ceiling == 22  # 1.2 K per 10 min: about 37 °C in 25 min
    assert step(lim, 9000, 33.0) == 22


def test_dining_room_goes_from_26_to_25():
    """Measured 29 December 2026: 27.0 °C, up 0.5 K in 13 min, limit 28 °C. It closed to 24 % before."""
    lim, band = Limiter(ceiling=26, crack=25, limit=28.0, opening=24, since=-2900.0), Band(25, open_span=2)
    reports = {0: 26.0, 2023: 26.5, 2776: 27.0}
    for now in sorted({*range(0, 4500, 60), *reports}):
        raw = reports[max(t for t in reports if t <= now)]
        opening = step(lim, now, raw, mapped=27, band=band, limit=28.0)
        assert opening == (26 if now <= 2776 else 25)


def test_stays_closed_while_still_rising():
    lim = Limiter()
    for now, raw in ((0, 30.0), (600, 31.0), (1200, 32.6)):
        opening = step(lim, now, raw)
    assert opening == 20
    assert step(lim, 1500, 32.6) == 20  # below the release temperature, but on its way up
    assert step(lim, 3000, 32.2) == 22


def test_slow_approach_goes_to_the_lower_opening_without_closing():
    lim = Limiter()
    step(lim, 0, 34.4)
    step(lim, 2400, 34.7)
    assert step(lim, 4000, 34.9) == 22 and not lim.braking


def test_levelling_off_below_the_limit_is_left_alone():
    lim = Limiter()
    for now, raw in ((0, 32.0), (1800, 32.5), (4200, 33.0), (7800, 33.5), (15_000, 34.0)):
        assert step(lim, now, raw) == 23
    assert lim.ceiling is None


def test_one_direct_move_that_is_remembered():
    lim = limited_at_22()
    assert lim.too_hot == 23
    assert step(lim, 1200, 35.1) == 22  # still climbing from the old opening: no stepping
    for i in range(48):  # settles between the release temperature and the limit
        assert step(lim, 3000 + i * 3600, 34.0) == 22
    assert lim.too_hot is None


def test_brake_half_a_degree_above_the_limit_reopens_straight_to_the_ceiling():
    lim = limited_at_22()
    assert step(lim, 1200, 35.5) == 20
    assert step(lim, 1800, 35.7) == 20 and lim.ceiling == 22
    assert step(lim, 5000, 33.1) == 20
    assert step(lim, 5600, 33.0) == 22


def test_still_hot_after_settling_lowers_the_ceiling():
    lim = limited_at_22()
    assert step(lim, 600 + SETTLE - 60, 35.2) == 22
    assert step(lim, 600 + SETTLE, 35.2) == 20
    assert step(lim, 9000, 33.0) == 21


def test_reaching_the_limit_again_lowers_the_ceiling():
    lim = limited_at_22()
    step(lim, 3000, 34.4)
    assert step(lim, 20_000, 35.0) == 21


def test_small_swings_at_the_limit_are_one_event():
    lim = limited_at_22()
    assert step(lim, 900, 34.9) == 22
    assert step(lim, 1200, 35.0) == 22


def test_crack_point_too_hot_closes_and_reopens_to_it():
    lim = Limiter()
    step(lim, 0, 30.0, mapped=21)
    assert step(lim, 600, 35.0, mapped=21) == 20
    assert step(lim, 1200, 34.0) == 20
    assert step(lim, 5000, 33.0) == 21


def test_too_cold_at_the_ceiling_opens_one_more():
    lim = limited_at_22()
    assert step(lim, 9000, 32.0) == 22
    assert step(lim, 9000 + RETRY_S - 60, 32.0) == 22
    assert step(lim, 9000 + RETRY_S, 32.0) == 23
    assert lim.ceiling is None


def test_warm_enough_in_between_restarts_the_wait():
    lim = limited_at_22()
    step(lim, 9000, 32.0)
    step(lim, 12_000, 33.5)
    step(lim, 13_000, 32.0)
    assert step(lim, 9000 + RETRY_S, 32.0) == 22


def test_low_demand_does_not_count_as_too_cold():
    lim = limited_at_22()
    for i in range(10):
        assert step(lim, 9000 + i * 3600, 25.0, mapped=21) == 21
    assert lim.ceiling == 22


def test_hot_without_demand_stays_closed_until_cool():
    lim = Limiter()
    assert step(lim, 0, 35.5, mapped=20) == 20
    assert step(lim, 60, 35.0) == 20
    assert step(lim, 120, 33.0) == 23 and lim.ceiling is None


def test_one_degree_above_the_limit_shuts_the_valve():
    lim = limited_at_22()
    step(lim, 1200, 35.5)
    assert step(lim, 1500, 36.0) == 0
    assert step(lim, 3000, 34.0) == 0
    assert step(lim, 5000, 33.0) == 22 and lim.ceiling == 22


def test_leaking_closed_position_takes_the_ceiling_below_it():
    """A valve that became more sensitive: crack point - 1 still heats."""
    lim = Limiter()
    step(lim, 0, 30.0, mapped=21)
    assert step(lim, 600, 35.0, mapped=21) == 20
    assert step(lim, 600 + SETTLE, 35.0, mapped=21) == 0 and lim.ceiling == 19
    assert step(lim, 9000, 33.0, mapped=21) == 19
    assert step(lim, 20_000, 32.0, mapped=21) == 19
    assert step(lim, 20_000 + RETRY_S, 32.0, mapped=21) == 20  # too cold: back up


def test_second_shut_in_a_row_lowers_the_ceiling():
    lim = Limiter()
    step(lim, 0, 30.0, mapped=21)
    for t, ceiling in ((600, 21), (10_000, 20)):
        assert step(lim, t, 35.0, mapped=21) == 20
        assert step(lim, t + 600, 36.0, mapped=21) == 0
        assert step(lim, t + 6000, 33.0, mapped=21) == ceiling
    assert step(lim, 20_000, 35.0, mapped=21) == 18 and lim.ceiling == 19  # 20 % reached the limit too


def test_unknown_temperature_changes_nothing():
    lim = limited_at_22()
    assert step(lim, 50_000, None) == 22
    assert step(lim, 50_060, None, mapped=21) == 21


def test_new_crack_point_or_limit_starts_over():
    lim = limited_at_22()
    assert step(lim, 900, 34.0, mapped=26, band=Band(24, open_span=2)) == 26
    lim = limited_at_22()
    assert step(lim, 900, 34.0, limit=37.0) == 23


def test_wide_range_moves_further():
    band, lim = Band(20, open_span=11), Limiter()
    step(lim, 0, 30.0, mapped=31, band=band)
    assert step(lim, 60, 35.0, mapped=31, band=band) == 28


def test_roundtrip_and_old_state():
    lim = limited_at_22()
    again = Limiter.from_dict(lim.to_dict())
    assert again.to_dict() == lim.to_dict() and step(again, 700, 34.0) == 22
    assert Limiter.from_dict({"cap": 21, "last_step_at": 5.0}) == Limiter()
    assert Limiter.from_dict(None) == Limiter()


def test_replay_of_real_radiators():
    """The model fitted to a dining room TRV: 14 % holds 25.6 °C, 15 % overheats; the old limit moved 71 times a day."""
    steady = {11: 17.0, 12: 25.6, 13: 25.6, 14: 25.6, 15: 40.9}
    band, lim = Band(12, open_span=3), Limiter()
    rad = tip = raw = 22.0
    moves, before, top = [], None, 0.0
    for m in range(2 * 1440):
        if abs(tip - raw) >= 0.5 or m % 60 == 0:
            raw = round(tip, 1)
        opening = lim.update(m * 60.0, raw, 26.0, 2.0, SETTLE, 15, band)
        if before is not None and opening != before:
            moves.append(m)
        before = opening
        rad += (steady[opening] - rad) / 110
        tip += (rad - tip) / 15
        top = max(top, tip)
    assert len(moves) <= 3 and opening == 14 and top < 26.0
