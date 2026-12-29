"""A room's own schedule (spec: away-and-schedule)."""

from datetime import datetime

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.trv_crack_point.panel import status

from .helpers import B, follow_climate, follow_writes, set_room, setup_room, tick

DAY = [["06:30", "comfort"], ["22:00", "eco"]]


def at(hass, freezer, hour, minute=0, day=5):
    zone = dt_util.get_time_zone(hass.config.time_zone)
    freezer.move_to(dt_util.as_utc(datetime(2027, 3, day, hour, minute, tzinfo=zone)))


async def planned(hass, freezer, hour, room=20.0, **kw):
    at(hass, freezer, hour)
    entry = await setup_room(hass, room=room, **kw)
    follow_writes(hass)
    follow_climate(hass)
    entry.runtime_data.set_week([DAY] * 7, on=True)
    return entry, entry.runtime_data


async def test_follows_the_week(hass: HomeAssistant, freezer):
    """Scenario: Next point of the schedule."""
    entry, room = await planned(hass, freezer, 5, room=21.0)
    assert room.preset == "eco"
    await tick(hass, freezer, 91)
    assert room.preset == "comfort"
    assert status(hass)["rooms"][0]["next"]["preset"] == "eco"


async def test_change_by_hand_lasts_until_the_next_point(hass: HomeAssistant, freezer):
    """Scenario: Changed by hand."""
    entry, room = await planned(hass, freezer, 7)
    room.set_target(19.0)
    await tick(hass, freezer, 30)
    assert room.target == 19.0
    at(hass, freezer, 21, 59)
    await tick(hass, freezer, 2)
    assert room.preset == "eco"


async def test_preheats(hass: HomeAssistant, freezer):
    """Scenario: Warm at the time of the schedule."""
    entry, room = await planned(hass, freezer, 5)
    assert room.next_target == 21.0
    await tick(hass, freezer, 60)
    assert room.plan.active and room.preset == "comfort" and room.demand == 100
    started = room.plan.started_at
    await tick(hass, freezer, 31)
    assert room.plan.active and room.plan.started_at == started  # the point itself changes nothing
    set_room(hass, 20.9)
    await tick(hass, freezer, 5)
    assert not room.plan.active and room.preset == "comfort"


async def test_point_missed_while_off(hass: HomeAssistant, freezer):
    """Scenario: Restart after a point. A change by hand after the last point survives a restart."""
    entry, room = await planned(hass, freezer, 7)
    room.set_target(19.0)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await tick(hass, freezer, 1)
    assert entry.runtime_data.target == 19.0
    assert await hass.config_entries.async_unload(entry.entry_id)
    at(hass, freezer, 23)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await tick(hass, freezer, 1)
    assert entry.runtime_data.preset == "eco" and entry.runtime_data.week == [DAY] * 7


async def test_switched_off_and_on(hass: HomeAssistant, freezer):
    """Scenario: Schedule switched off."""
    entry, room = await planned(hass, freezer, 5)
    switch = "switch.living_room_schedule"
    await tick(hass, freezer, 45)
    assert room.plan.active
    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    assert not room.plan.active and room.preset == "eco" and any(room.week)
    await tick(hass, freezer, 60)
    assert room.preset == "eco" and room.next is None
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert room.preset == "comfort"


async def test_home_assistants_schedule_wins(hass: HomeAssistant, freezer):
    """Scenario: Both kinds of schedule."""
    entry, room = await planned(hass, freezer, 7)
    hass.states.async_set("schedule.x", "off")
    hass.config_entries.async_update_entry(entry, options={**entry.options, "schedulers": ["schedule.x"]})
    await hass.async_block_till_done()
    room = entry.runtime_data
    room.set_preset("eco")
    at(hass, freezer, 7, 0, day=6)
    await tick(hass, freezer, 1)
    assert room.preset == "eco" and status(hass)["rooms"][0]["week"]["from_ha"]


async def test_room_that_is_off(hass: HomeAssistant, freezer):
    entry, room = await planned(hass, freezer, 5)
    room.set_hvac_mode("off")
    await tick(hass, freezer, 100)
    assert room.hvac_mode == "off" and room.demand == 0
    room.set_hvac_mode("heat")
    assert room.preset == "comfort"


async def test_page_command(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token):
    """Scenario: Same schedule in several rooms; only administrators."""
    first = await setup_room(hass)
    room = first.runtime_data
    second = await setup_room(hass, (B,), name="Bedroom")
    client = await hass_ws_client(hass)
    message = {"type": "trv_crack_point/schedule", "rooms": [first.entry_id, second.entry_id]}
    week = [[["08:00", "comfort"]]] * 7
    await client.send_json_auto_id({**message, "days": week, "on": True})
    reply = await client.receive_json()
    assert reply["success"] and [r["week"]["days"] for r in reply["result"]["rooms"]] == [week, week]
    await client.send_json_auto_id({**message, "days": [[["25:00", "comfort"]]] + [[]] * 6})
    assert not (await client.receive_json())["success"] and room.week == week
    reader = await hass_ws_client(hass, hass_read_only_access_token)
    await reader.send_json_auto_id({**message, "on": False})
    assert (await reader.receive_json())["error"]["code"] == "unauthorized" and room.week_on
