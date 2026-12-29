"""Auto, manual and off on the TRV itself, and the room's child lock."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_capture_events

from .helpers import A, B, fix_demand, follow_device, setup_room, tick, trv_of, turn, window_on


def degrees(hass: HomeAssistant, trv=A) -> tuple[int, int]:
    return tuple(round(float(hass.states.get(e).state)) for e in (trv.opening, trv.closing))


async def auto_room(hass: HomeAssistant, freezer, trvs=(A, B)):
    entry = await setup_room(hass, trvs)
    calls = follow_device(hass)  # after the setup: our own platforms register the same services
    await tick(hass, freezer, 7)  # the first try found no TRV; the next one comes after the retry interval
    return entry, entry.runtime_data, calls


async def test_new_trv_goes_to_auto_with_a_low_plan(hass: HomeAssistant, freezer):
    """Scenarios: New TRV; Valve closed in auto."""
    entry, room, (valve, climate, _) = await auto_room(hass, freezer, (A,))
    assert hass.states.get(A.climate).state == "auto"
    assert all(hass.states.get(e).state == "00:00/7 07:00/7 10:00/7 23:00/7" for e in A.plan)
    assert not [c for c in climate if c.service == "set_temperature"]
    for demand, opening in ((0, 20), (100, 23)):
        fix_demand(entry, demand)
        await hass.async_block_till_done()
        assert trv_of(entry).applied == opening and degrees(hass) == (23, 100 - opening)
    valve.clear()
    fix_demand(entry, 0)
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in valve] == [A.closing]  # one write per move
    room.set_preset("eco")
    await tick(hass, freezer, 6)
    assert hass.states.get(A.climate).state == "auto" and trv_of(entry).hand is None


async def test_plan_not_taken_keeps_the_pair(hass: HomeAssistant, freezer):
    """The TRV still shows a plan temperature it could open for: both degrees stay the same opening."""
    entry = await setup_room(hass, (A,))
    follow_device(hass)

    async def refuse(call):
        pass

    hass.services.async_register("text", "set_value", refuse)
    await tick(hass, freezer, 8)
    fix_demand(entry, 0)
    await hass.async_block_till_done()
    assert hass.states.get(A.climate).state == "auto" and degrees(hass) == (20, 80)


async def test_manual_follows_the_trv_until_auto(hass: HomeAssistant, freezer):
    """Scenarios: Button pressed; Back to auto."""
    entry, room, _ = await auto_room(hass, freezer)
    events = async_capture_events(hass, "logbook_entry")
    fix_demand(entry, 0)
    await hass.async_block_till_done()
    turn(hass, A, "heat", 28.0, "heating")
    await hass.async_block_till_done()
    a, b = trv_of(entry, A), trv_of(entry, B)
    assert a.hand == "manual" and degrees(hass) == (23, 100) and a.applied == 23
    assert b.hand is None and room.hvac_mode == "heat" and room.target == 21.0
    assert any("manual on the TRV" in e.data["message"] for e in events)
    turn(hass, A, "heat", 15.0)
    await tick(hass, freezer, 10)
    assert a.hand == "manual" and a.applied == 0 and degrees(hass) == (23, 100)
    fix_demand(entry, 100)
    await tick(hass, freezer, 10)
    assert degrees(hass) == (23, 100) and degrees(hass, B) == (23, 77)  # only B follows the room
    turn(hass, A, "auto", 7.0)
    await tick(hass, freezer, 1)
    assert a.hand is None and a.applied == 23 and degrees(hass) == (23, 77)


async def test_trv_away_for_a_while_changes_nothing(hass: HomeAssistant, freezer):
    entry, room, (valve, _, _) = await auto_room(hass, freezer, (A,))
    before, state = degrees(hass), hass.states.get(A.climate)
    valve.clear()
    hass.states.async_set(A.climate, "unavailable")
    await tick(hass, freezer, 3)
    assert trv_of(entry).plan_low and trv_of(entry).hand is None
    hass.states.async_set(A.climate, state.state, state.attributes)
    await tick(hass, freezer, 1)
    assert degrees(hass) == before and not valve


async def test_manual_survives_a_reload(hass: HomeAssistant, freezer):
    entry, room, _ = await auto_room(hass, freezer, (A,))
    turn(hass, A, "heat", 28.0, "heating")
    await hass.async_block_till_done()
    await hass.config_entries.async_reload(entry.entry_id)
    await tick(hass, freezer, 6)
    assert trv_of(entry).hand == "manual" and hass.states.get(A.climate).state == "heat"


async def test_manual_stops_a_calibration_and_an_open_window_closes_it(hass: HomeAssistant, freezer):
    entry, room, _ = await auto_room(hass, freezer, (A,))
    a = trv_of(entry)
    a.press_calibrate()
    assert a.calibration is not None
    turn(hass, A, "heat", 28.0, "heating")
    await hass.async_block_till_done()
    assert a.calibration is None and degrees(hass) == (23, 100)
    a.press_calibrate()
    assert a.calibration is None and "not in auto" in a.calibration_note
    window_on(entry)
    room.window.until = a._now() + 600
    await tick(hass, freezer, 1)
    assert degrees(hass) == (0, 100)


async def test_off_on_a_trv_counts_for_the_room(hass: HomeAssistant, freezer):
    """Scenario: Turned down to OF; turned up again; or switched on from Home Assistant."""
    entry, room, _ = await auto_room(hass, freezer)
    turn(hass, B, "heat", 22.0)
    await hass.async_block_till_done()
    turn(hass, A, "off")
    await hass.async_block_till_done()
    assert room.hvac_mode == "off" and hass.states.get(A.climate).state == "off"
    assert hass.states.get(B.climate).state == "auto" and trv_of(entry, B).applied == 20
    turn(hass, A, "heat", 20.0)
    await hass.async_block_till_done()
    assert room.hvac_mode == "heat" and trv_of(entry).hand == "manual"
    turn(hass, A, "off")
    await hass.async_block_till_done()
    room.set_hvac_mode("heat")
    await tick(hass, freezer, 1)
    assert hass.states.get(A.climate).state == "auto" and trv_of(entry).hand is None and room.hvac_mode == "heat"


async def test_child_lock(hass: HomeAssistant, freezer):
    """Scenario: Unlocked on the TRV."""
    entry, room, (_, _, other) = await auto_room(hass, freezer)
    switch = "switch.living_room_child_lock"
    assert hass.states.get(switch).state == "off"
    hass.states.async_set(B.lock, "on")  # locked on the TRV itself: left alone
    await tick(hass, freezer, 2)
    assert hass.states.get(B.lock).state == "on"
    room.set_child_lock(True)
    await hass.async_block_till_done()
    assert hass.states.get(A.lock).state == "on" and hass.states.get(switch).state == "on"
    hass.states.async_set(A.lock, "off")
    await tick(hass, freezer, 6)
    assert hass.states.get(A.lock).state == "on"
    room.set_child_lock(False)
    await hass.async_block_till_done()
    assert [hass.states.get(t.lock).state for t in (A, B)] == ["off", "off"]
