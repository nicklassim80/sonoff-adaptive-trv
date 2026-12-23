"""Entities, devices and diagnostics (specs: room-setup, room-regulation, room-preheat, trv-setup)."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.trv_crack_point.diagnostics import async_get_config_entry_diagnostics

from .helpers import A, B, DEMAND, fix_demand, setup_room, trv_of


async def test_room_and_trv_devices(hass: HomeAssistant):
    """Scenario: Entities after setup (room with two TRVs)."""
    entry = await setup_room(hass, (A, B))
    reg = er.async_get(hass)
    ours = er.async_entries_for_config_entry(reg, entry.entry_id)
    by_device: dict = {}
    for e in ours:
        by_device.setdefault(e.device_id, []).append(e.entity_id)
    sizes = sorted(len(v) for v in by_device.values())
    assert sizes == [7, 10, 10]
    devices = dr.async_get(hass)
    names = sorted(devices.async_get(d).name for d in by_device)
    assert names == ["Living room", "Living room left crack point", "Living room right crack point"]
    for key in ("crack_point", "onboard_temperature_limit", "valve_range"):
        assert hass.states.get(A.ours("number", key)) is not None
    for key in ("onboard_temperature", "applied_opening", "learning_status"):
        assert hass.states.get(A.ours("sensor", key)) is not None


async def test_demand_sensor_attributes(hass: HomeAssistant):
    """Scenario: Why is the room heating."""
    entry = await setup_room(hass)
    fix_demand(entry, 40)
    await hass.async_block_till_done()
    attrs = hass.states.get(DEMAND).attributes
    for key in ("room_temperature", "outdoor_temperature", "target", "preset", "p", "i", "outdoor", "fallback", "preheating", "searching", "last_log_line"):
        assert key in attrs
    assert float(hass.states.get(DEMAND).state) == 40.0


async def test_preheat_diagnostics_entities(hass: HomeAssistant):
    """Scenario: After a week (entities exist with defaults)."""
    await setup_room(hass)
    assert float(hass.states.get("sensor.living_room_heating_slope").state) == 1.0
    assert float(hass.states.get("sensor.living_room_dead_time").state) == 15.0
    assert hass.states.get("sensor.living_room_preheat_cycles_learned").state == "0"
    assert hass.states.get("sensor.living_room_next_preheat_start").state == "unknown"
    assert hass.states.get("switch.living_room_preheating").state == "on"


async def test_diagnostics_download(hass: HomeAssistant):
    """Scenario: Download; event lines in both the log and the logbook."""
    entry = await setup_room(hass)
    events = async_capture_events(hass, "logbook_entry")
    room = entry.runtime_data
    room.set_preset("eco")
    trv_of(entry).set_crack_manual(22)
    await hass.async_block_till_done()
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert {"log", "options", "trvs", "state"} <= set(data)
    assert data["trvs"][0]["learner"]["crack"] == 22
    messages = [line.get("message") for line in data["log"] if line["kind"] == "event"]
    for text in ("preset eco", "crack point 21 → 22"):
        assert any(text in (m or "") for m in messages)
        assert any(text in e.data["message"] for e in events)
    assert any(line["kind"] == "cycle" and "trvs" in line for line in data["log"])
