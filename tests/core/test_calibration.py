"""specs/crack-point-learning: Active calibration."""

from core.calibration import (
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
    assert openings == [19, 20, 21, 22, 23, 24]
    assert outcome.result == RESULT_NO_FLOW and outcome.crack is None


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
    outcome = cal.tick(t + MIN, 35.5, LIMIT)
    assert outcome.result == RESULT_FOUND and outcome.crack == 19


def test_cancel():
    cal = Calibration(21, 0.0)
    cal.tick(0.0, 22.0, LIMIT)
    outcome = cal.cancel()
    assert outcome.result == RESULT_CANCELLED
    assert not cal.active


def test_settle_holds_start_opening():
    cal = Calibration(21, 0.0)
    for i in range(119):
        cal.tick(i * MIN, 30.0 - i * 0.05, LIMIT)
        assert cal.opening == 19 and cal.phase == "settling"


# ---- Search calibration (no crack point known)


def test_search_starts_low_without_expected():
    cal = Calibration(None, 0.0)
    assert cal.search
    assert (cal.start_opening, cal.max_opening) == (10, 40)


def test_search_finds_crack_point():
    outcome, openings = run(Calibration(None, 0.0), flow_at=18)
    assert openings == list(range(10, 19))
    assert outcome.result == RESULT_FOUND and outcome.crack == 18


def test_search_no_flow_up_to_max():
    outcome, openings = run(Calibration(None, 0.0, CalibrationSettings(search_start=30, search_max=33)), flow_at=None)
    assert openings == [30, 31, 32, 33]
    assert outcome.result == RESULT_NO_FLOW


def test_check_is_not_a_search():
    assert not Calibration(21, 0.0).search
