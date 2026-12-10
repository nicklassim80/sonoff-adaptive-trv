"""specs/crack-point-learning: Learning gating."""

from dataclasses import replace

import pytest

from core import gating
from core.gating import GateInputs, gate
from core.learner import Learner, Sample

OK = GateInputs(
    learning_on=True,
    thermostat_heating=True,
    room=20.5,
    target=21.0,
    raw=24.0,
    external_sensor=False,
    limiting=False,
    heat_source_on=None,
    calibrating=False,
    recalibrating=False,
)


def test_all_ok():
    assert gate(OK) == (True, None)


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"learning_on": False}, gating.LEARNING_OFF),
        ({"thermostat_heating": False}, gating.THERMOSTAT_NOT_HEATING),
        ({"target": None}, gating.TEMPS_UNAVAILABLE),
        ({"raw": None}, gating.ONBOARD_UNAVAILABLE),
        ({"external_sensor": True}, gating.EXTERNAL_SENSOR),
        ({"limiting": True}, gating.LIMITING),
        ({"heat_source_on": False}, gating.HEAT_SOURCE_OFF),
        ({"calibrating": True}, gating.CALIBRATING),
        ({"recalibrating": True}, gating.RECALIBRATING),
    ],
)
def test_each_condition_gates(change, reason):
    assert gate(replace(OK, **change)) == (False, reason)


def test_heat_source_on_is_ok():
    assert gate(replace(OK, heat_source_on=True)) == (True, None)


def test_limit_capping_valve_discards_hold():
    """Scenario: Limit capping the valve -> that hold produces no evidence."""
    learner = Learner(21)
    t = 0.0
    for i in range(10):
        learner.observe(Sample(t, 20, 20, 22.0, 0.0, 20.4, 21.0, True))
        t += 60
    events = []
    for i in range(40):
        ok, reason = gate(replace(OK, limiting=(i == 5)))
        events += learner.observe(Sample(t, 21, 20, 22.0, 0.0, 20.4, 21.0, ok, reason))
        t += 60
    assert learner.dead_count == 0
    assert all(e.data.get("result") != "no_flow" for e in events if e.kind == "hold_judged")


def test_uncalibrated_gates_learning():
    from core.gating import UNCALIBRATED, GateInputs, gate

    ok, reason = gate(
        GateInputs(
            learning_on=True, thermostat_heating=True, room=20.0, target=21.0, raw=22.0,
            external_sensor=False, limiting=False, heat_source_on=None, calibrating=False,
            recalibrating=False, calibrated=False,
        )
    )
    assert not ok and reason == UNCALIBRATED
