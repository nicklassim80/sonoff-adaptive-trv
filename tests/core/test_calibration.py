"""specs/crack-point-learning: Active calibration."""

from core.calibration import (
    REASON_NOT_CONFIRMED,
    REASON_STILL_HOT,
    RESULT_ABORTED,
    REFUSE_ROOM_WARM,
    RESULT_CANCELLED,
    RESULT_FOUND,
    RESULT_NO_FLOW,
    Calibration,
    CalibrationSettings,
    refuse_reason,
)

MIN = 60.0
LIMIT = 35.0


def run(cal: Calibration, flow_at: int | None, t: float = 0.0):
    """Simulate: temperature rises 1.5 K per hold once the opening reaches flow_at."""
    temp = 22.0
    openings = []
    outcome = None
    while cal.active:
        if cal.phase == "stepping" and (not openings or openings[-1] != cal.opening):
            openings.append(cal.opening)
        if flow_at is not None and cal.phase == "stepping" and cal.opening >= flow_at:
            temp += 1.5 / 30
        outcome = cal.tick(t, temp, LIMIT)
        t += MIN
    return outcome, openings


def test_successful_calibration():
    outcome, openings = run(Calibration(21, 0.0), flow_at=22)
    assert openings == [19, 20, 21, 22]
    assert outcome.result == RESULT_FOUND and outcome.crack == 22


def test_no_flow_found():
    outcome, openings = run(Calibration(21, 0.0), flow_at=None)
    assert openings == list(range(19, 41))
    assert outcome.result == RESULT_NO_FLOW and outcome.crack is None


def test_check_goes_on_upwards_until_flow():
    """Scenario: Crack point well above the suggestion."""
    outcome, openings = run(Calibration(17, 0.0), flow_at=27)
    assert openings == list(range(15, 28))
    assert outcome.result == RESULT_FOUND and outcome.crack == 27


def test_room_too_warm_to_start():
    assert refuse_reason(21.0, 21.0) == REFUSE_ROOM_WARM
    assert refuse_reason(20.5, 21.0) is None
    assert refuse_reason(None, 21.0) is not None


def test_limit_reached_counts_as_flow():
    cal = Calibration(21, 0.0)
    t = 0.0
    while cal.phase == "settling":
        cal.tick(t, 22.0, LIMIT)
        t += MIN
    cal.step_start = t  # step from 19 to 20 without flow, then reach the limit
    cal.step_start_temp = 22.0
    cal.lows = [22.0]
    assert cal.tick(t + 30 * MIN, 22.0, LIMIT) is None and cal.opening == 20
    outcome = cal.tick(t + 31 * MIN, 35.5, LIMIT)
    assert outcome.result == RESULT_FOUND and outcome.crack == 20


def test_cancel():
    cal = Calibration(21, 0.0)
    cal.tick(0.0, 22.0, LIMIT)
    outcome = cal.cancel()
    assert outcome.result == RESULT_CANCELLED
    assert not cal.active


def test_settle_closes_the_valve():
    cal = Calibration(21, 0.0)
    for i in range(119):
        cal.tick(i * MIN, 30.0 - i * 0.05, LIMIT)
        assert cal.opening == 0 and cal.phase == "settling"


def _settle_minutes(temp_at) -> int:
    cal = Calibration(None, 0.0)
    m = 0
    while cal.phase == "settling":
        cal.tick(m * MIN, temp_at(m), LIMIT)
        m += 1
    return m - 1


def test_cold_radiator_settles_in_20_minutes():
    assert _settle_minutes(lambda m: 19.0) == 20


def test_warm_radiator_settles_when_it_has_cooled():
    minutes = _settle_minutes(lambda m: 19 + 12 * 0.5 ** (m / 15))
    assert 60 <= minutes <= 100


def test_settling_never_takes_longer_than_the_settle_time():
    assert _settle_minutes(lambda m: 30 - 0.02 * m) == 120


def _cool(temp_at, room, limit=26.0, start=None):
    cal = Calibration(start, 0.0)
    for m in range(121):
        outcome = cal.tick(m * MIN, temp_at(m), limit, room=room)
        if cal.phase != "settling":
            return cal, outcome, m
    raise AssertionError("still settling")


def test_hot_radiator_that_is_level_has_not_cooled():
    """Scenario: Hot radiator just closed (a real one: 27.2 C and level, room 18.5 C, limit 26 C)."""
    cal, outcome, minutes = _cool(lambda m: 27.2 if m < 40 else 20 + 7.2 * 0.5 ** ((m - 40) / 12), room=18.5)
    assert outcome is None and cal.phase == "stepping"
    assert minutes > 60 and cal.step_start_temp < 21.5


def test_radiator_that_stays_hot_gives_no_result():
    """Scenario: Radiator never cools."""
    cal, outcome, minutes = _cool(lambda m: 27.0, room=18.5)
    assert minutes == 120
    assert outcome.result == RESULT_ABORTED and outcome.crack is None and outcome.reason == REASON_STILL_HOT


def test_rising_after_closing_has_not_cooled():
    cal, _, minutes = _cool(lambda m: min(19 + 0.02 * m, 19.8), room=18.5)
    assert minutes == 60


# ---- Search calibration (no crack point known)


def test_search_starts_low_without_expected():
    cal = Calibration(None, 0.0)
    assert cal.search
    assert (cal.start_opening, cal.max_opening) == (5, 40)


def test_search_finds_crack_point():
    outcome, openings = run(Calibration(None, 0.0), flow_at=18)
    assert openings == list(range(5, 19))
    assert outcome.result == RESULT_FOUND and outcome.crack == 18


def test_search_goes_lower_when_water_already_flows_at_the_start():
    outcome, openings = run(Calibration(None, 0.0), flow_at=3)
    assert openings == [5, 1, 2, 3]
    assert outcome.result == RESULT_FOUND and outcome.crack == 3


def test_crack_point_exactly_at_the_search_start():
    outcome, openings = run(Calibration(None, 0.0), flow_at=5)
    assert openings == [5, 1, 2, 3, 4]
    assert outcome.result == RESULT_FOUND and outcome.crack == 5


def test_very_low_crack_point_ends():
    outcome, openings = run(Calibration(None, 0.0), flow_at=0)
    assert openings == [5, 1]
    assert outcome.result == RESULT_FOUND and outcome.crack == 1


def test_suggestion_far_too_high_goes_down_to_the_crack_point():
    outcome, _ = run(Calibration(21, 0.0), flow_at=7)
    assert outcome.result == RESULT_FOUND and outcome.crack == 7


def test_limit_at_the_start_opening_closes_the_valve():
    cal = Calibration(None, 0.0)
    cal.tick(120 * MIN, 22.0, LIMIT)
    assert cal.opening == 5
    assert cal.tick(125 * MIN, 35.5, LIMIT) is None
    assert cal.opening == 0 and cal.start_opening == 1


def test_search_no_flow_up_to_max():
    outcome, openings = run(Calibration(None, 0.0, CalibrationSettings(search_start=30, search_max=33)), flow_at=None)
    assert openings == [30, 31, 32, 33]
    assert outcome.result == RESULT_NO_FLOW


def test_check_is_not_a_search():
    assert not Calibration(21, 0.0).search


def test_cooling_waits_for_the_valve():
    """Scenario: TRV slow to answer."""
    cal = Calibration(21, 0.0)
    for m in range(25):  # steady temperature, but the valve is not confirmed closed
        assert cal.tick(m * MIN, 22.0, LIMIT, in_place=False) is None
    assert cal.phase == "settling" and cal.waiting_since == 0
    for m in range(25, 45):  # confirmed: the 20 minutes start now
        cal.tick(m * MIN, 22.0, LIMIT)
        assert cal.phase == "settling" and cal.waiting_since is None
    cal.tick(45 * MIN, 22.0, LIMIT)
    assert cal.phase == "stepping" and cal.opening == 19


def test_hold_starts_over_when_the_valve_was_elsewhere():
    cal = Calibration(21, 0.0)
    for m in range(21):
        cal.tick(m * MIN, 22.0, LIMIT)
    assert cal.opening == 19
    for m in range(21, 40):
        cal.tick(m * MIN, 22.0, LIMIT)
    cal.tick(40 * MIN, 24.0, LIMIT, in_place=False)  # a rise with the valve elsewhere is no flow at 19
    for m in range(41, 72):
        assert cal.tick(m * MIN, 24.0, LIMIT) is None
    assert cal.opening == 20


def test_unconfirmed_valve_aborts():
    """Scenario: TRV does not answer."""
    cal = Calibration(21, 0.0)
    outcome = None
    m = 0
    while outcome is None:
        outcome = cal.tick(m * MIN, 22.0, LIMIT, in_place=False)
        m += 1
    assert m == 31 and outcome.result == RESULT_ABORTED and outcome.reason == REASON_NOT_CONFIRMED


def test_limit_while_the_valve_is_unconfirmed_aborts_without_a_result():
    cal = Calibration(21, 0.0)
    for m in range(21):
        cal.tick(m * MIN, 22.0, LIMIT)
    outcome = cal.tick(21 * MIN, LIMIT, LIMIT, in_place=False)
    assert outcome.result == RESULT_ABORTED and outcome.crack is None


def _to_stepping(cal, opening, t=0.0, temp=22.0):
    while not (cal.phase == "stepping" and cal.opening == opening):
        cal.tick(t, temp, LIMIT)
        t += MIN
    return t


def _restart(cal):
    import json

    return Calibration.from_dict(json.loads(json.dumps(cal.to_dict())))


def test_short_restart_keeps_the_clock():
    cal = Calibration(18, 0.0)
    t = _to_stepping(cal, 17)
    began = cal.step_start
    for _ in range(20):
        cal.tick(t, 22.0, LIMIT)
        t += MIN
    cal = _restart(cal)
    assert cal.resume(t + 5 * MIN) and cal.step_start == began and cal.opening == 17
    assert cal.tick(began + 29 * MIN, 23.2, LIMIT) is None
    assert cal.tick(began + 34 * MIN, 23.2, LIMIT).crack == 17


def test_short_restart_while_cooling():
    cal = Calibration(18, 0.0)
    for i in range(15):
        cal.tick(i * MIN, 22.0, LIMIT)
    cal = _restart(cal)
    assert cal.resume(18 * MIN)
    cal.tick(20 * MIN, 22.0, LIMIT)
    assert cal.phase == "stepping" and cal.opening == 16


def test_long_outage_cools_and_goes_on_where_it_was():
    cal = Calibration(18, 0.0)
    t = _to_stepping(cal, 18) + 120 * MIN
    cal = _restart(cal)
    assert not cal.resume(t) and cal.opening == 0
    outcome, openings = run(cal, flow_at=18, t=t)
    assert openings == [18] and outcome.crack == 18  # 17 was dry before the outage


def test_nothing_to_resume():
    assert Calibration.from_dict(None) is None
    cal = Calibration(18, 0.0)
    cal.cancel()
    assert Calibration.from_dict(cal.to_dict()) is None


def _step(cal, t, temps):
    """One reading per minute; returns the outcome and the next minute."""
    outcome = None
    for temp in temps:
        outcome = cal.tick(t, temp, LIMIT)
        t += MIN
    return outcome, t


def test_slow_heating_over_several_steps_is_flow():
    """Scenario: Slow heating (a real radiator: 20.0 at 18 %, 20.4 at 19 %, 21.1 at 20 %)."""
    cal = Calibration(19, 0.0)
    t = _to_stepping(cal, 18, temp=20.0)
    outcome, t = _step(cal, t, [20.0] * 30)
    assert outcome is None and cal.opening == 19
    outcome, t = _step(cal, t, [20.4] * 30)
    assert outcome is None and cal.opening == 20
    outcome, t = _step(cal, t, [20.5] * 14 + [21.1] * 6)
    assert outcome.result == RESULT_FOUND and outcome.crack == 20


def test_slow_drift_is_no_flow():
    cal = Calibration(None, 0.0)
    t = _to_stepping(cal, 5, temp=20.0)
    _step(cal, t, [20.0 + 0.01 * m for m in range(300)])  # 0.3 K per step
    assert cal.active and cal.opening >= 14


def test_one_odd_reading_is_no_flow():
    cal = Calibration(18, 0.0)
    t = _to_stepping(cal, 17)
    outcome, _ = _step(cal, t, [22.0] * 5 + [24.0] + [22.0] * 5)
    assert outcome is None and cal.opening == 17


def test_calibration_stored_by_an_older_version():
    cal = Calibration(18, 0.0)
    t = _to_stepping(cal, 17)
    data = cal.to_dict()
    del data["lows"]
    cal = Calibration.from_dict(data)
    assert cal.resume(t) and cal.lows == [22.0]
    outcome, _ = _step(cal, t, [23.2] * 6)
    assert outcome.crack == 17


# ---- Two real radiators of one room, replayed: (minutes after opening to the first step, onboard temperature)

SLOW_RADIATOR = [(0, 20.0), (30, 20.1), (60, 20.0), (84, 20.4), (90, 20.5), (104, 21.0), (111, 21.1)]
FAST_RADIATOR = [
    (0, 19.7), (20, 19.6), (60, 19.3), (90, 19.0), (111, 18.8), (117, 19.3), (120, 19.8),
    (122, 20.1), (126, 20.8), (129, 21.3), (131, 21.8), (133, 22.3),
]  # fmt: skip


def _replay(expected, readings, shift=0.0):
    cal = Calibration(expected, 0.0)
    t = _to_stepping(cal, expected - 2, temp=readings[0][1])
    m = 0
    while cal.active:
        temp = [value for at, value in readings if at + shift <= m or at == 0][-1]
        cal.tick(t + m * MIN, temp, 26.0, room=19.4)
        m += 1
    return cal.outcome


def test_replay_slow_radiator():
    outcome = _replay(19, SLOW_RADIATOR)
    assert outcome.result == RESULT_FOUND and outcome.crack == 20


def test_replay_fast_radiator_is_not_blamed_on_the_next_opening():
    """Scenario: Rise at the end of a hold. It rose from 19 %, also with readings a few minutes later."""
    for shift in (0.0, 1.0, 2.0):
        outcome = _replay(18, FAST_RADIATOR, shift)
        assert outcome.result == RESULT_FOUND and outcome.crack == 19
