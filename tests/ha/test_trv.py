"""Per-TRV behaviour inside a room (specs: valve-command-mapping, trv-setup, crack-point-learning)."""

from dataclasses import replace
from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed, async_mock_service

from custom_components.trv_crack_point.const import DOMAIN

from custom_components.trv_crack_point.core.calibration import RESULT_FOUND, RESULT_NO_FLOW, CalibrationOutcome

from .helpers import (
    A,
    B,
    CLOSING,
    OPENING,
    SELECT,
    TRV,
    fix_demand,
    follow_writes,
    openings,
    pairs,
    set_onboard,
    set_room,
    setup_room,
    tick,
    trv_of,
)


async def test_demand_50_writes_pair(hass: HomeAssistant):
    entry = await setup_room(hass)
    calls = async_mock_service(hass, "number", "set_value")
    fix_demand(entry, 50)
    await hass.async_block_till_done()
    assert pairs(calls) == [(OPENING, 22), (CLOSING, 78)]


async def test_redundant_write_suppressed(hass: HomeAssistant):
    entry = await setup_room(hass, opening=21, closing=79)
    calls = async_mock_service(hass, "number", "set_value")
    fix_demand(entry, 10)  # maps to 21, TRV already at 21/79
    fix_demand(entry, 20)
    await hass.async_block_till_done()
    assert calls == []


async def test_crack_change_reapplies(hass: HomeAssistant):
    entry = await setup_room(hass, opening=22, closing=78)
    calls = async_mock_service(hass, "number", "set_value")
    fix_demand(entry, 50)
    await hass.async_block_till_done()
    assert calls == []
    events = async_capture_events(hass, "logbook_entry")
    c = trv_of(entry)
    c.set_crack_manual(22)
    await hass.async_block_till_done()
    assert pairs(calls) == [(OPENING, 23), (CLOSING, 77)]
    assert "manual" in events[-1].data["message"]
    assert c.learner.history[-1]["cause"] == "manual"


async def test_unavailable_then_available_sends_once(hass: HomeAssistant):
    """Scenario: One TRV drops off the Zigbee network (single TRV part)."""
    entry = await setup_room(hass)
    calls = async_mock_service(hass, "number", "set_value")
    fix_demand(entry, 50)
    await hass.async_block_till_done()
    calls.clear()
    hass.states.async_set(OPENING, "unavailable")
    entry.runtime_data.set_hvac_mode("off")
    await hass.async_block_till_done()
    assert calls == []
    hass.states.async_set(OPENING, "22")
    await hass.async_block_till_done()
    assert pairs(calls) == [(OPENING, 20), (CLOSING, 80)]
    hass.states.async_set(CLOSING, "78")  # unrelated state event: no second write
    await hass.async_block_till_done()
    assert len(calls) == 2


async def test_limit_goes_straight_to_a_lower_opening(hass: HomeAssistant, freezer):
    entry = await setup_room(hass, opening=23, closing=77)
    calls = follow_writes(hass)
    c = trv_of(entry)
    fix_demand(entry, 90)
    await hass.async_block_till_done()
    assert c.applied == 23
    set_onboard(hass, 35.2)
    await hass.async_block_till_done()
    assert c.applied == 22
    await tick(hass, freezer, 30)
    assert c.applied == 22
    assert openings(calls) == [22]
    assert hass.states.get(A.ours("sensor", "learning_status")).state == "limiting"


async def test_restart_restores_crack_point_and_cap(hass: HomeAssistant):
    entry = await setup_room(hass)
    c = trv_of(entry)
    c.set_crack_manual(22)
    c.evaluate(observe=False)
    c.limiter.ceiling = 22
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    c2 = trv_of(entry)
    assert c2 is not c
    assert c2.learner.crack == 22
    assert c2.limiter.ceiling == 22


async def test_recalibrate(hass: HomeAssistant):
    entry = await setup_room(hass)
    entry.runtime_data.options["recalibration_delay_seconds"] = 0
    calls = async_mock_service(hass, "number", "set_value")
    fix_demand(entry, 50)
    await hass.async_block_till_done()
    calls.clear()
    events = async_capture_events(hass, "logbook_entry")
    await hass.services.async_call(
        "button", "press", {"entity_id": A.ours("button", "recalibrate_valve")}, blocking=True
    )
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))  # the way back up is a lift
    await hass.async_block_till_done()
    assert openings(calls) == [100, 0, 23, 22]  # up again from above
    assert any("recalibrated" in e.data["message"] for e in events)


@pytest.mark.parametrize("routine", ["recalibrate", "stroke"])
@pytest.mark.parametrize("demand", [0, 50, 100])
async def test_time_to_open_and_close_all_the_way(hass: HomeAssistant, monkeypatch, routine, demand):
    """10 s at 100 % and 10 s at 0 %, also when the valve goes back to its closed position or the top."""
    entry = await setup_room(hass)
    c = trv_of(entry)
    calls = async_mock_service(hass, "number", "set_value")
    fix_demand(entry, demand)
    await hass.async_block_till_done()
    calls.clear()
    waits = []

    async def sleep(seconds):
        waits.append((openings(calls)[-1], seconds))

    monkeypatch.setattr("custom_components.trv_crack_point.trv.asyncio.sleep", sleep)
    await (c._recalibrate() if routine == "recalibrate" else c._run_exercise("stroke"))
    assert waits[:2] == [(100, 10), (0, 10)]


async def test_external_sensor_raises_issue_and_gates(hass: HomeAssistant):
    entry = await setup_room(hass)
    c = trv_of(entry)
    hass.states.async_set(SELECT, "external")
    await hass.async_block_till_done()
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, f"external_sensor_{c.key}") is not None
    assert c.status == "gated"
    hass.states.async_set(SELECT, "internal")
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, f"external_sensor_{c.key}") is None


async def test_local_temperature_counts_as_the_internal_sensor(hass: HomeAssistant):
    """Newer TRV models call the internal sensor local_temperature: the limit and learning must work."""
    entry = await setup_room(hass)
    c = trv_of(entry)
    hass.states.async_set(SELECT, "local_temperature")
    await hass.async_block_till_done()
    assert c.reading.usable
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"external_sensor_{c.key}") is None


async def test_raw_onboard_sensor_removes_offset(hass: HomeAssistant):
    await setup_room(hass)
    set_onboard(hass, 26.0, offset=-4.0)  # TRV reports 22.0
    await hass.async_block_till_done()
    assert hass.states.get(TRV).attributes["current_temperature"] == 22.0
    assert float(hass.states.get(A.ours("sensor", "onboard_temperature")).state) == 26.0


async def test_calibrate_by_hand_in_a_warm_room(hass: HomeAssistant, freezer):
    """Scenario: Warm room, started by hand. The valve closes at once and stays closed while the radiator is hot."""
    entry = await setup_room(hass)
    calls = follow_writes(hass)
    fix_demand(entry, 50)
    await tick(hass, freezer, 1)
    set_room(hass, 21.2)
    set_onboard(hass, 27.0)
    await hass.async_block_till_done()
    c = trv_of(entry)
    c.press_calibrate()
    await hass.async_block_till_done()
    assert c.calibration.active and c.applied == 0 and openings(calls)[-1] == 0
    await tick(hass, freezer, 5)
    assert c.calibration.active and c.applied == 0


async def test_automatic_calibration_waits_for_a_cold_room(hass: HomeAssistant):
    """Scenario: Warm room, automatic start."""
    entry = await setup_room(hass, room=21.2, calibrated=False)
    c = trv_of(entry)
    assert c.calibration is None
    set_room(hass, 20.0)
    await hass.async_block_till_done()
    c.evaluate(observe=False)
    assert c.calibration is not None and c.calibration.active


async def test_calibration_runs_and_sets_crack(hass: HomeAssistant, freezer):
    entry = await setup_room(hass)
    c = trv_of(entry)
    calls = follow_writes(hass)
    fix_demand(entry, 50)
    set_onboard(hass, 21.0)
    c.press_calibrate()
    await hass.async_block_till_done()
    assert c.status == "calibrating" and c.applied == 0
    await tick(hass, freezer, 21)  # settle: the radiator is cold
    for _ in range(31):  # hold at 19: no rise
        await tick(hass, freezer, 1)
    assert c.calibration.opening == 20
    for i in range(31):  # hold at 20: rise 1.5 K
        set_onboard(hass, 21.0 + 1.5 * i / 30)
        await tick(hass, freezer, 1)
    assert c.calibration is None
    assert c.learner.crack == 20
    assert c.learner.history[-1]["cause"] == "calibration"
    assert c.applied == 21  # demand 50 with crack 20
    assert calls


async def test_learning_switch_cancels_calibration(hass: HomeAssistant):
    entry = await setup_room(hass)
    c = trv_of(entry)
    c.press_calibrate()
    assert c.calibration is not None
    await hass.services.async_call("switch", "turn_off", {"entity_id": A.ours("switch", "learning")}, blocking=True)
    assert c.calibration is None and c.learner.crack == 21
    assert c.status == "idle"


async def test_limit_number_updates_without_reload(hass: HomeAssistant):
    entry = await setup_room(hass)
    c = trv_of(entry)
    await hass.services.async_call(
        "number", "set_value", {"entity_id": A.ours("number", "onboard_temperature_limit"), "value": 32}, blocking=True
    )
    await hass.async_block_till_done()
    assert trv_of(entry) is c
    assert c.limit == 32.0
    assert entry.options["trvs"][0]["onboard_limit"] == 32.0


# ---- Automatic crack point calibration


async def _hold(hass, freezer, rise_k: float, base: float = 21.0) -> None:
    for i in range(31):
        set_onboard(hass, base + rise_k * i / 30)
        await tick(hass, freezer, 1)


async def test_new_trv_searches_crack_point_by_itself(hass: HomeAssistant, freezer):
    """Scenario: Crack point left empty - a search starts once the room is below target."""
    set_room(hass, 21.2)
    entry = await setup_room(hass, calibrated=False, room=21.2)
    c = trv_of(entry)
    follow_writes(hass)
    set_onboard(hass, 21.0)
    await tick(hass, freezer, 5)
    assert c.calibration is None and c.gate_reason == "waiting for crack point calibration"

    set_room(hass, 20.5)
    await tick(hass, freezer, 1)
    assert c.status == "calibrating" and c.calibration.search and c.applied == 0
    await tick(hass, freezer, 21)  # settle: the radiator is cold
    assert c.applied == 5
    openings_seen = []
    while c.calibration.opening < 13:  # no flow: one step per 30 minutes
        openings_seen.append(c.calibration.opening)
        await tick(hass, freezer, 1)
        assert len(openings_seen) < 300
    # The test clock may end a lift only with the next minute.
    assert all(openings_seen.count(o) in (30, 31) for o in range(6, 13))
    await _hold(hass, freezer, 1.5)
    assert c.calibration is None
    assert c.learner.calibrated and c.learner.crack == 13 and c.learner.bounds == (10, 16)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert trv_of(entry).learner.calibrated and trv_of(entry).learner.crack == 13


async def test_suggested_crack_point_is_checked_and_corrected(hass: HomeAssistant, freezer):
    """Scenario: Crack point entered - used at once, then checked around the suggestion."""
    entry = await setup_room(hass, calibrated=False, cracks={A: 22}, room=21.2)
    c = trv_of(entry)
    follow_writes(hass)
    set_onboard(hass, 21.0)
    await tick(hass, freezer, 5)
    assert c.learner.crack == 22 and c.calibration is None and not c.learner.calibrated

    set_room(hass, 20.5)
    await tick(hass, freezer, 1)
    assert not c.calibration.search and c.calibration_auto and c.applied == 0
    await tick(hass, freezer, 21)  # settle: the radiator is cold
    assert c.applied == 20
    await _hold(hass, freezer, 0.0)  # 20: no flow
    await _hold(hass, freezer, 1.5)  # 21: flow
    assert c.learner.calibrated and c.learner.crack == 21 and not c.learner.suggested


async def test_low_suggestion_goes_on_upwards(hass: HomeAssistant, freezer):
    """Scenario: Suggested crack point too low. It also survives a restart as a suggestion."""
    entry = await setup_room(hass, calibrated=False, cracks={A: 22}, room=21.2)
    follow_writes(hass)
    set_onboard(hass, 21.0)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    c = trv_of(entry)
    assert c.learner.suggested

    set_room(hass, 20.5)
    await tick(hass, freezer, 22)
    for _ in range(7):  # 20 to 26: no flow, and no new start from 5 %
        await _hold(hass, freezer, 0.0)
    assert c.calibration.opening == 27 and not c.calibration.search
    await _hold(hass, freezer, 1.5)
    assert c.calibration is None and c.learner.calibrated and c.learner.crack == 27


async def test_search_no_flow_raises_issue_and_waits(hass: HomeAssistant, freezer):
    entry = await setup_room(hass, calibrated=False)
    c = trv_of(entry)
    follow_writes(hass)
    set_onboard(hass, 21.0)
    from custom_components.trv_crack_point.core.calibration import CalibrationSettings

    c.calibration = None
    c._calibration_settings = lambda: CalibrationSettings(search_start=38, search_max=39, settle_time_s=60)
    await tick(hass, freezer, 1)
    assert c.calibration is not None and c.calibration.search
    for _ in range(5):
        await _hold(hass, freezer, 0.0)
    assert c.calibration is None and not c.learner.calibrated
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"calibration_no_flow_{c.key}") is not None
    retry = c.auto_retry_at
    left_min = int((retry - entry.runtime_data._now()) / 60)
    assert left_min > 20 * 60  # about 24 h after the search ended
    await tick(hass, freezer, left_min - 1)
    assert c.calibration is None  # waits 24 h before searching again
    await tick(hass, freezer, 3)
    assert c.calibration is not None


async def test_manual_crack_point_cancels_search_and_counts_as_calibrated(hass: HomeAssistant, freezer):
    entry = await setup_room(hass, calibrated=False)
    c = trv_of(entry)
    set_onboard(hass, 21.0)
    await tick(hass, freezer, 1)
    assert c.calibration is not None
    c.set_crack_manual(24)
    assert c.calibration is None and c.learner.calibrated and c.learner.bounds == (21, 27)


async def test_calibration_waits_for_the_valve_and_gives_up(hass: HomeAssistant, freezer):
    """Scenarios: TRV slow to answer; TRV does not answer."""
    entry = await setup_room(hass)
    c = trv_of(entry)
    async_mock_service(hass, "number", "set_value")  # commands never arrive
    set_onboard(hass, 21.0)
    c.press_calibrate()
    for _ in range(25):  # long enough for a steady temperature to look cooled
        await tick(hass, freezer, 1)
    assert c.calibration.phase == "settling"
    assert c.calibration_note == "waiting for the TRV to confirm 0 %"
    issue = f"valve_not_confirmed_{c.key}"
    for _ in range(8):
        await tick(hass, freezer, 1)
    assert c.calibration is None and c.learner.crack == 21
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue) is not None

    follow_writes(hass)
    c.press_calibrate()
    await hass.async_block_till_done()
    for _ in range(3):
        await tick(hass, freezer, 1)
    assert c.calibration_note == "running" and c.calibration.waiting_since is None
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue) is None


async def test_open_window_detection_is_kept_off(hass: HomeAssistant, freezer):
    """Scenario: Window detection on."""
    entry = await setup_room(hass, (A, B))
    calls = async_mock_service(hass, "switch", "turn_off")
    hass.states.async_set(A.window, "on")
    hass.states.async_set(B.window, "off")
    await tick(hass, freezer, 2)
    assert [c.data["entity_id"] for c in calls] == [A.window]  # once, and only where it is on
    await tick(hass, freezer, 5)
    assert len(calls) == 2  # still on: tried again after the retry time
    hass.states.async_set(A.window, "off")
    await tick(hass, freezer, 10)
    assert len(calls) == 2
    assert trv_of(entry, B)._window_off_at is None


async def test_changed_offset_is_no_rise(hass: HomeAssistant, freezer):
    follow_writes(hass)
    entry = await setup_room(hass, calibrated=False, cracks={A: 18}, onboard=21.0)
    follow_writes(hass)  # again: the number platform registered its own service meanwhile
    c = trv_of(entry)
    await tick(hass, freezer, 22)
    assert c.applied == 16 and c.calibration.lows == [21.0]
    await tick(hass, freezer, 60)
    assert c.applied == 18 and c.calibration.lows == [21.0] * 3  # earlier steps are remembered
    c.reading = type(c.reading)(raw=21.0, offset=-12.0, external=False)  # was read with another offset
    c.read_onboard()
    assert c.calibration.lows == []


async def test_calibration_goes_on_after_a_restart(hass: HomeAssistant, freezer):
    """Scenario: Short restart, with the TRV's states back a little later."""
    calls = follow_writes(hass)
    entry = await setup_room(hass, calibrated=False, cracks={A: 18}, onboard=21.0)
    assert trv_of(entry).calibration is not None
    assert openings(calls) == [0]  # closed at once, never opened first
    await tick(hass, freezer, 22)
    assert trv_of(entry).applied == 16
    await tick(hass, freezer, 10)
    began = trv_of(entry).calibration.step_start
    calls.clear()
    events = async_capture_events(hass, "logbook_entry")

    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.states.async_set(OPENING, "unavailable")
    hass.states.async_set(CLOSING, "unavailable")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    c = trv_of(entry)
    await tick(hass, freezer, 3)
    assert c.calibration is not None and c.calibration_note == "waiting for the TRV after a restart"
    hass.states.async_set(OPENING, "16")
    hass.states.async_set(CLOSING, "84")
    await tick(hass, freezer, 1)
    assert c.calibration.opening == 16 and c.calibration.step_start == began and c.calibration_note == "running"
    assert openings(calls) == []  # the valve was left alone
    while c._now() - began < 29 * 60:
        await tick(hass, freezer, 1)
    assert c.applied == 16
    await tick(hass, freezer, 1)  # 30 minutes after the hold began, before the restart
    assert c.applied == 17
    steps = [e.data for e in events if "no flow at 16 %" in e.data["message"]]
    assert "(onboard 21.0 → 21.0 °C)" in steps[0]["message"]
    assert len(steps) == 1 and steps[0]["entity_id"] == A.ours("sensor", "learning_status")


async def test_stop_stores_when_the_calibration_last_ran(hass: HomeAssistant, freezer, hass_storage):
    """Scenario: Short restart, long after the calibration's last step."""
    from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE, EVENT_HOMEASSISTANT_STOP
    from homeassistant.core import CoreState

    follow_writes(hass)
    entry = await setup_room(hass, calibrated=False, cracks={A: 18}, onboard=21.0)
    c = trv_of(entry)
    await tick(hass, freezer, 22)
    assert c.applied == 16
    await tick(hass, freezer, 20)  # nothing to store in this time
    stored = lambda: next(d["data"]["calibration"] for d in hass_storage.values() if "calibration" in d["data"])  # noqa: E731
    assert c._now() - stored()["last_tick"] > 15 * 60
    hass.set_state(CoreState.stopping)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    hass.set_state(CoreState.final_write)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    assert c._now() - stored()["last_tick"] <= 60


# ---- After a calibration


async def test_first_trv_done_takes_the_room_to_eco(hass: HomeAssistant):
    """Scenarios: One of two TRVs done; User changes the preset meanwhile; Last TRV done."""
    entry = await setup_room(hass, (A, B), room=19.0)
    follow_writes(hass)
    room, a, b = entry.runtime_data, trv_of(entry, A), trv_of(entry, B)
    assert room.preset == "comfort"
    a._start_calibration(auto=True)
    b._start_calibration(auto=True)
    a._finish_calibration(CalibrationOutcome(RESULT_FOUND, 20))
    assert room.preset == "eco" and room.target == 20.0
    fix_demand(entry, 100)
    assert a.applied == 20  # its crack point, not the top of its band, while B still calibrates
    assert b.applied == 0

    assert room._as_dict()["eco_after_calibration"]
    room.set_preset("comfort")
    b._finish_calibration(CalibrationOutcome(RESULT_FOUND, 24))
    assert room.preset == "comfort"  # the user's choice stays
    fix_demand(entry, 100)
    assert a.applied == 22 and b.applied == 26

    a._start_calibration(auto=False)  # a new round
    a._finish_calibration(CalibrationOutcome(RESULT_FOUND, 20))
    assert room.preset == "eco"


async def test_eco_after_calibration_never_heats_more(hass: HomeAssistant):
    entry = await setup_room(hass, room=17.0)
    room, c = entry.runtime_data, trv_of(entry)
    room.set_preset("away")
    c._start_calibration(auto=True)
    c._finish_calibration(CalibrationOutcome(RESULT_FOUND, 20))
    assert room.preset == "away"
    room.set_preset("comfort")
    c._start_calibration(auto=True)
    c._finish_calibration(CalibrationOutcome(RESULT_NO_FLOW))
    assert room.preset == "comfort"  # nothing found: nothing changes


async def test_cold_trv_above_its_crack_point_raises_it_only_while_another_is_hot(hass: HomeAssistant, freezer):
    """Scenarios: Cold two openings above the crack point; Heating off."""
    first = await setup_room(hass, (A,), room=20.0, onboard=20.5)
    second = await setup_room(hass, (B,), room=20.0, name="Bedroom", onboard=20.5)
    follow_writes(hass)
    cold = trv_of(first)
    cold.learner.settings = replace(cold.learner.settings, resting_override_k=0.5)
    fix_demand(first, 100)
    await hass.async_block_till_done()
    assert cold.applied > cold.learner.crack == 21

    await tick(hass, freezer, 70)
    assert cold.learner.dead_count == 0  # everything is cold: the heating may be off

    set_onboard(hass, 25.0, trv=B)
    await tick(hass, freezer, 60)
    assert trv_of(second, B).reading.raw == 25.0
    assert cold.learner.dead_count == 1
    await tick(hass, freezer, 125)
    assert cold.learner.crack == 22
    assert cold.learner.history[-1]["cause"] == "no flow"


async def _seconds(hass: HomeAssistant, freezer, seconds: int) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


async def _closed(hass: HomeAssistant, freezer, entry) -> None:
    """Open and close the valve once, so that it really is closed."""
    for demand in (50, 0):
        fix_demand(entry, demand)
        await _seconds(hass, freezer, 11)


async def test_lift_out_of_the_closed_position(hass: HomeAssistant, freezer):
    """Scenario: Closed valve starts to heat. Up to the top of the band and straight down to its position."""
    entry = await setup_room(hass)
    calls = follow_writes(hass)
    await _closed(hass, freezer, entry)
    calls.clear()
    fix_demand(entry, 10)
    await hass.async_block_till_done()
    assert openings(calls) == [23] and trv_of(entry).applied == 21
    trv_of(entry).evaluate(observe=False)  # nothing else is sent meanwhile
    await _seconds(hass, freezer, 1)
    assert openings(calls) == [23]  # the motor is on its way up
    await _seconds(hass, freezer, 1)
    assert openings(calls) == [23, 21]
    fix_demand(entry, 50)  # already open: straight there
    await _seconds(hass, freezer, 11)
    assert openings(calls) == [23, 21, 22]
    fix_demand(entry, 0)
    fix_demand(entry, 100)  # the top itself needs no second move
    await _seconds(hass, freezer, 11)
    assert openings(calls)[-1] == 23


async def test_lift_ends_where_the_valve_is_wanted_now(hass: HomeAssistant, freezer):
    """Scenario: Heating stops during the lift."""
    entry = await setup_room(hass)
    calls = follow_writes(hass)
    await _closed(hass, freezer, entry)
    calls.clear()
    fix_demand(entry, 10)
    await hass.async_block_till_done()
    fix_demand(entry, 0)
    await hass.async_block_till_done()
    assert openings(calls) == [23]
    await _seconds(hass, freezer, 11)
    assert openings(calls) == [23, 20]


async def test_unload_during_a_lift_leaves_the_valve_in_position(hass: HomeAssistant, freezer):
    entry = await setup_room(hass)
    calls = follow_writes(hass)
    await _closed(hass, freezer, entry)
    fix_demand(entry, 10)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert openings(calls)[-2:] == [23, 21]


async def test_calibration_reaches_every_step_from_above(hass: HomeAssistant, freezer):
    """Scenario: Step up in a calibration. 2 % above the step first, also for the start opening."""
    entry = await setup_room(hass, room=20.0)
    calls = follow_writes(hass)
    set_onboard(hass, 20.5)
    trv_of(entry).press_calibrate()
    await hass.async_block_till_done()
    calls.clear()
    while trv_of(entry).calibration.opening < 20:
        await tick(hass, freezer, 1)
    await _seconds(hass, freezer, 11)
    assert openings(calls) == [21, 19, 22, 20]


async def test_default_range(hass: HomeAssistant, freezer):
    """Scenario: Default band. A new TRV opens to 1 % above its crack point."""
    entry = await setup_room(hass)
    calls = follow_writes(hass)
    c = trv_of(entry)
    assert c.valve_range == 1 and hass.states.get(A.ours("number", "valve_range")).state == "1"
    calls.clear()
    seen = []
    for demand in (100, 0, 10, 49, 60, 100):
        fix_demand(entry, demand)
        await tick(hass, freezer, 31)
        seen.append(c.applied)
    assert seen == [22, 20, 21, 21, 22, 22]
    assert openings(calls)[1:4] == [20, 22, 21]  # out of closed through the top, which is 1 % above
