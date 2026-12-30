"""Room runtime (specs: room-regulation, valve-exercise)."""

from datetime import datetime, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events, async_mock_service

from custom_components.trv_crack_point.const import DOMAIN

from .helpers import (
    A,
    B,
    C,
    CLIMATE,
    early_morning,
    fix_demand,
    follow_climate,
    follow_writes,
    openings,
    set_onboard,
    set_outdoor,
    set_room,
    setup_room,
    tick,
    trv_of,
    window_on,
)


def local(hass, *args) -> datetime:
    return datetime(*args, tzinfo=dt_util.get_time_zone(hass.config.time_zone))


# ---------------------------------------------------------------- thermostat


async def test_presets_and_manual_target(hass: HomeAssistant):
    """Scenarios: Scheduler selects eco; Manual target."""
    entry = await setup_room(hass)
    await hass.services.async_call("climate", "set_preset_mode", {"entity_id": CLIMATE, "preset_mode": "eco"}, blocking=True)
    state = hass.states.get(CLIMATE)
    assert state.attributes["preset_mode"] == "eco" and state.attributes["temperature"] == 20.0
    await hass.services.async_call("climate", "set_preset_mode", {"entity_id": CLIMATE, "preset_mode": "comfort"}, blocking=True)
    await hass.services.async_call("climate", "set_temperature", {"entity_id": CLIMATE, "temperature": 22}, blocking=True)
    state = hass.states.get(CLIMATE)
    assert state.attributes["preset_mode"] == "none" and state.attributes["temperature"] == 22.0
    assert entry.runtime_data.target == 22.0


async def test_restart_restores_mode_preset_target(hass: HomeAssistant):
    """Scenario: Restart."""
    entry = await setup_room(hass)
    entry.runtime_data.set_preset("away")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(CLIMATE)
    assert state.state == "heat" and state.attributes["preset_mode"] == "away" and state.attributes["temperature"] == 18.0
    entry.runtime_data.set_hvac_mode("off")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).state == "off"


async def test_changing_preset_temperature_applies(hass: HomeAssistant):
    """Scenario: Changing the eco temperature."""
    entry = await setup_room(hass)
    room = entry.runtime_data
    room.set_preset("eco")
    hass.config_entries.async_update_entry(entry, options={**entry.options, "eco_temperature": 19.5})
    await hass.async_block_till_done()
    assert entry.runtime_data is room and room.target == 19.5


# ---------------------------------------------------------------- demand


async def test_demand_shared_by_trvs(hass: HomeAssistant):
    """Scenario: Two TRVs with different crack points."""
    entry = await setup_room(hass, (A, B), cracks={A: 20, B: 24})
    calls = follow_writes(hass)
    fix_demand(entry, 50)
    await hass.async_block_till_done()
    assert openings(calls, A)[-1] == 21 and openings(calls, B)[-1] == 25


async def test_one_trv_limited(hass: HomeAssistant):
    """Scenario: One TRV limited."""
    entry = await setup_room(hass, (A, B))
    follow_writes(hass)
    fix_demand(entry, 80)
    await hass.async_block_till_done()
    set_onboard(hass, 35.5, trv=A)
    await hass.async_block_till_done()
    assert trv_of(entry, A).applied < 23 and trv_of(entry, B).applied == 23


async def test_switched_off_goes_to_closed_position(hass: HomeAssistant):
    """Scenario: Switched off."""
    entry = await setup_room(hass, (A, B), cracks={A: 20, B: 24})
    calls = follow_writes(hass)
    fix_demand(entry, 80)
    await hass.services.async_call("climate", "set_hvac_mode", {"entity_id": CLIMATE, "hvac_mode": "off"}, blocking=True)
    await hass.async_block_till_done()
    assert entry.runtime_data.demand == 0
    assert openings(calls, A)[-1] == 19 and openings(calls, B)[-1] == 23
    assert hass.states.get(CLIMATE).attributes["hvac_action"] == "off"


async def test_frost_protection(hass: HomeAssistant, freezer):
    """Scenario: Cold snap while off."""
    entry = await setup_room(hass)
    room = entry.runtime_data
    follow_writes(hass)
    room.set_hvac_mode("off")
    set_room(hass, 6.8)
    await tick(hass, freezer, 5)
    assert room.demand == 30.0 and room.frost_active
    assert hass.states.get(CLIMATE).attributes["hvac_action"] == "heating"
    set_room(hass, 7.5)
    await tick(hass, freezer, 5)
    assert room.demand == 30.0
    set_room(hass, 8.0)
    await tick(hass, freezer, 5)
    assert room.demand == 0.0 and not room.frost_active


async def test_frost_temperature_from_global_settings(hass: HomeAssistant, freezer):
    from .helpers import add_global

    glob = add_global(hass)
    hass.config_entries.async_update_entry(glob, options={"frost_temperature": 10.0})
    entry = await setup_room(hass)
    room = entry.runtime_data
    follow_writes(hass)
    room.set_hvac_mode("off")
    set_room(hass, 9.5)
    await tick(hass, freezer, 5)
    assert room.frost_active


async def test_room_sensor_unavailable(hass: HomeAssistant, freezer):
    """Scenarios: Sensor battery empty; Sensor back."""
    entry = await setup_room(hass)
    room = entry.runtime_data
    follow_writes(hass)
    fix_demand(entry, 60)
    set_room(hass, "unavailable")
    await tick(hass, freezer, 25)
    assert room.demand == 60
    await tick(hass, freezer, 7)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"room_sensor_{entry.entry_id}")
    assert room.demand == 30.0 and room.fallback and issue is not None
    assert trv_of(entry).gate_reason is not None  # learning paused
    set_room(hass, 20.8)
    await tick(hass, freezer, 5)
    assert not room.fallback
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"room_sensor_{entry.entry_id}") is None


async def test_room_sensor_later_than_the_restart(hass: HomeAssistant, freezer):
    """Scenario: Sensor comes back a little after a restart."""
    entry = await setup_room(hass)
    calls = follow_writes(hass)
    fix_demand(entry, 60)
    await hass.async_block_till_done()
    calls.clear()
    assert await hass.config_entries.async_unload(entry.entry_id)
    set_room(hass, "unavailable")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    room = entry.runtime_data
    issue = lambda: ir.async_get(hass).async_get_issue(DOMAIN, f"room_sensor_{entry.entry_id}")  # noqa: E731
    await tick(hass, freezer, 25)
    assert room.demand == 60 and not room.fallback and issue() is None
    assert calls == []
    await tick(hass, freezer, 7)
    assert room.demand == 30.0 and room.fallback and issue() is not None
    set_room(hass, 20.8)
    await hass.async_block_till_done()  # at once, not in the next cycle
    assert not room.fallback and issue() is None


async def test_room_sensor_silent(hass: HomeAssistant, freezer):
    """Scenario: Sensor silent. A steady temperature alone is no reason, as long as the device reports."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from .helpers import ROOM_SENSOR

    other = MockConfigEntry(domain="mqtt")
    other.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=other.entry_id, identifiers={("mqtt", "room")})
    reg = er.async_get(hass)
    for entity_id in (ROOM_SENSOR, "sensor.room_humidity"):
        name = entity_id.split(".")[1]
        reg.async_get_or_create("sensor", "mqtt", name, suggested_object_id=name, config_entry=other, device_id=device.id)
    entry = await setup_room(hass)
    room = entry.runtime_data
    follow_writes(hass)
    fix_demand(entry, 60)
    await tick(hass, freezer, 5 * 60)
    hass.states.async_set("sensor.room_humidity", "45")  # still alive
    await tick(hass, freezer, 5 * 60)
    assert not room.fallback
    await tick(hass, freezer, 95)
    assert room.fallback and room.demand == 30.0
    set_room(hass, 20.8)
    await hass.async_block_till_done()
    assert not room.fallback


async def test_outdoor_sensor_unavailable(hass: HomeAssistant, freezer):
    """Scenarios: Outdoor sensor offline; Colder outside."""
    early_morning(hass, freezer)
    entry = await setup_room(hass, outdoor=5.0)
    room = entry.runtime_data
    follow_writes(hass)
    await tick(hass, freezer, 5)
    assert room.regulator.parts()["outdoor"] == 16.0
    set_outdoor(hass, "unavailable")
    await tick(hass, freezer, 5)
    assert room.regulator.parts()["outdoor"] == 0.0 and room.demand is not None


async def test_trv_unavailable_in_room(hass: HomeAssistant):
    """Scenario: One TRV drops off the Zigbee network."""
    entry = await setup_room(hass, (A, B))
    calls = follow_writes(hass)
    hass.states.async_set(B.opening, "unavailable")
    fix_demand(entry, 80)
    await hass.async_block_till_done()
    assert openings(calls, A) == [23] and openings(calls, B) == []
    hass.states.async_set(B.opening, "20")
    await hass.async_block_till_done()
    assert openings(calls, B) == [23]


async def test_few_writes(hass: HomeAssistant, freezer):
    """Scenario: Room sensor updates every 30 seconds."""
    entry = await setup_room(hass, room=20.6)
    calls = follow_writes(hass)
    room = entry.runtime_data
    demands = set()
    for i in range(120):
        set_room(hass, 20.6 + (0.05 if i % 2 else -0.05))
        await tick(hass, freezer, 0.5)
        demands.add(room.demand)
    # The demand only changes at regulation cycles (every 5 min) ...
    assert len(demands) <= 13
    # ... and each TRV only gets a write when its applied opening changes.
    values = openings(calls)
    assert all(a != b for a, b in zip(values, values[1:]))
    assert len(values) <= 3


async def test_room_thermostat_off_pauses_learning(hass: HomeAssistant):
    """Scenario: Room thermostat off."""
    entry = await setup_room(hass)
    entry.runtime_data.set_hvac_mode("off")
    await hass.async_block_till_done()
    assert trv_of(entry).gate_reason == "thermostat not heating"


# ---------------------------------------------------------------- search token


async def test_all_trvs_calibrate_at_once(hass: HomeAssistant, freezer):
    """Scenario: New room with three TRVs."""
    calls = follow_writes(hass)
    events = async_capture_events(hass, "logbook_entry")
    entry = await setup_room(hass, (A, B, C), calibrated=False, cracks={A: 19, B: 8, C: 19}, room=18.0)
    for trv in (A, B, C):
        set_onboard(hass, 21.0, trv=trv)
    await tick(hass, freezer, 2)
    trvs = list(entry.runtime_data.trvs.values())
    assert all(t.calibration is not None and t.applied == 0 for t in trvs)
    # The start is logged on each TRV's own page, though it began before that page existed.
    started = [e.data["entity_id"] for e in events if "calibration started" in e.data["message"]]
    assert started == [trv.ours("sensor", "learning_status") for trv in (A, B, C)]
    assert all(openings(calls, trv) == [0] for trv in (A, B, C))  # none opened to heat first
    assert hass.states.get("sensor.living_room_demand").attributes["searching"].count(",") == 2
    # One that is done heats while the others go on.
    trvs[0].set_crack_manual(22)
    await tick(hass, freezer, 1)
    assert trvs[0].applied == 22 and [t.calibration is not None for t in trvs] == [False, True, True]


# ---------------------------------------------------------------- valve exercise


async def _at(hass, freezer, *args):
    freezer.move_to(dt_util.as_utc(local(hass, *args)))


@pytest.fixture
def no_travel(monkeypatch):
    """The test clock stands still, so an exercise would wait for the motor for ever."""
    monkeypatch.setattr("custom_components.trv_crack_point.trv.LIFT_S", 0)


async def test_first_of_month_stroke(hass: HomeAssistant, freezer, no_travel):
    """Scenario: First of the month."""
    await _at(hass, freezer, 2027, 3, 1, 8, 50)
    entry = await setup_room(hass, (A, B), outdoor=4.0)
    entry.runtime_data.options["recalibration_delay_seconds"] = 0
    calls = follow_writes(hass)
    fix_demand(entry, 10)
    await hass.async_block_till_done()
    events = async_capture_events(hass, "logbook_entry")
    await tick(hass, freezer, 10)  # 09:00
    assert openings(calls, A)[-4:] == [100, 0, 23, 21]
    assert 100 not in openings(calls, B)
    await tick(hass, freezer, 2)  # 09:02
    assert openings(calls, B)[-4:] == [100, 0, 23, 21]
    strokes = [e for e in events if "full stroke" in e.data["message"]]
    assert len(strokes) == 2
    assert any("full stroke" in (line.get("message") or "") for line in entry.runtime_data.roomlog.lines)
    assert trv_of(entry, A).status_attributes()["last_full_stroke"] is not None
    # Learning after a stroke: the hold starts fresh.
    hold = trv_of(entry, A).learner._hold
    assert hold is None or hold.start >= entry.runtime_data._now() - 180


async def test_mild_first_of_month(hass: HomeAssistant, freezer):
    """Scenario: Mild 1st of the month."""
    await _at(hass, freezer, 2027, 4, 1, 8, 58)
    entry = await setup_room(hass, outdoor=12.0)
    calls = follow_writes(hass)
    await tick(hass, freezer, 5)
    assert 100 not in openings(calls)
    assert "skipped" in trv_of(entry).status_attributes()["exercise"]


async def test_cold_day_daily_move(hass: HomeAssistant, freezer, no_travel):
    """Scenario: Cold day."""
    await _at(hass, freezer, 2027, 3, 5, 8, 58)
    entry = await setup_room(hass, outdoor=4.0)
    entry.runtime_data.options["recalibration_delay_seconds"] = 0
    calls = follow_writes(hass)
    fix_demand(entry, 10)
    await hass.async_block_till_done()
    await tick(hass, freezer, 3)
    assert openings(calls)[-2:] == [23, 21]
    n = len(calls)
    await tick(hass, freezer, 60)
    assert 23 not in openings(calls[n:])


async def test_trv_offline_on_first(hass: HomeAssistant, freezer, no_travel):
    """Scenario: TRV offline on the 1st."""
    await _at(hass, freezer, 2027, 3, 1, 8, 58)
    entry = await setup_room(hass, outdoor=4.0)
    entry.runtime_data.options["recalibration_delay_seconds"] = 0
    calls = follow_writes(hass)
    hass.states.async_set(A.opening, "unavailable")
    await tick(hass, freezer, 5)
    assert 100 not in openings(calls)
    await _at(hass, freezer, 2027, 3, 2, 11, 59)
    await tick(hass, freezer, 1)
    hass.states.async_set(A.opening, "21")
    await tick(hass, freezer, 1)
    assert 100 in openings(calls)


# ---------------------------------------------------------------- open window

WINDOW = "binary_sensor.living_room_open_window"


async def test_open_window_closes_the_valves_for_a_while(hass: HomeAssistant, freezer):
    """Scenario: Window opened."""
    follow_writes(hass)
    entry = await setup_room(hass, (A, B), room=20.0)
    window_on(entry)
    room = entry.runtime_data
    await tick(hass, freezer, 2)
    assert room.demand > 0 and hass.states.get(WINDOW).state == "off"
    set_room(hass, 19.0)
    await tick(hass, freezer, 1)
    assert room.demand == 0 and hass.states.get(WINDOW).state == "on"
    assert [trv_of(entry, t).applied for t in (A, B)] == [20, 20]
    assert trv_of(entry).gate_reason == "thermostat not heating"
    room.set_preset("eco")  # a schedule does not end it
    await tick(hass, freezer, 28)
    assert room.demand == 0
    await tick(hass, freezer, 2)
    assert room.demand > 0 and hass.states.get(WINDOW).state == "off"


async def test_open_window_off_by_default_and_ends_with_mode_off(hass: HomeAssistant, freezer):
    entry = await setup_room(hass, room=20.0)
    room = entry.runtime_data
    await tick(hass, freezer, 2)
    set_room(hass, 18.0)
    await tick(hass, freezer, 1)
    assert not room.window.open and room.demand > 0
    window_on(entry)
    await tick(hass, freezer, 1)
    set_room(hass, 16.0)
    await tick(hass, freezer, 1)
    assert room.window.open
    room.set_hvac_mode("off")
    room.set_hvac_mode("heat")
    assert not room.window.open and room.demand > 0


async def test_open_window_frost_protection_and_restart(hass: HomeAssistant, freezer):
    from .helpers import add_global

    glob = add_global(hass, None)
    hass.config_entries.async_update_entry(glob, options={"window_detection": True})
    entry = await setup_room(hass, room=20.0)
    await tick(hass, freezer, 2)
    set_room(hass, 10.0)
    await tick(hass, freezer, 1)
    assert entry.runtime_data.demand == 0
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    room = entry.runtime_data
    assert room.window.open and room.demand == 0
    set_room(hass, 6.5)
    await tick(hass, freezer, 5)
    assert room.window.open and room.demand == 30.0


async def test_open_window_stops_a_calibration_and_it_starts_again(hass: HomeAssistant, freezer):
    follow_writes(hass)
    entry = await setup_room(hass, calibrated=False, room=20.0)
    window_on(entry)
    c = trv_of(entry)
    await tick(hass, freezer, 3)
    assert c.calibration is not None
    set_room(hass, 18.5)
    await tick(hass, freezer, 1)
    assert c.calibration is None and c.calibration_note == "stopped: open window"
    c.press_calibrate()
    assert c.calibration is None
    await tick(hass, freezer, 32)
    assert c.calibration is not None


async def test_open_window_heats_again_when_the_room_gets_warmer(hass: HomeAssistant, freezer):
    """Scenario: Window closed again."""
    entry = await setup_room(hass, room=20.0)
    window_on(entry)
    room = entry.runtime_data
    await tick(hass, freezer, 2)
    set_room(hass, 18.0)
    await tick(hass, freezer, 2)
    assert room.demand == 0
    set_room(hass, 18.5)
    await tick(hass, freezer, 1)
    assert room.demand > 0 and hass.states.get(WINDOW).state == "off"
