"""Away for the whole home (spec: away-and-schedule)."""

from datetime import datetime

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.trv_crack_point.home import home_of
from custom_components.trv_crack_point.panel import status

from .helpers import A, B, CLIMATE, add_global, early_morning, follow_climate, follow_writes, set_room, setup_room, tick, trv_of, turn

H = 3600.0
DAY = [["04:00", "comfort"], ["22:00", "eco"]]


async def call(hass, service, entity=CLIMATE, **data):
    await hass.services.async_call("climate", service, {"entity_id": entity, **data}, blocking=True)
    await hass.async_block_till_done()


async def two_rooms(hass: HomeAssistant, freezer=None, room: float = 20.0, trvs_follow: bool = True):
    if freezer is not None:
        early_morning(hass, freezer)
    glob = add_global(hass, None)
    assert await hass.config_entries.async_setup(glob.entry_id)
    first = await setup_room(hass, (A,), room=room)
    second = await setup_room(hass, (B,), room=room, name="Bedroom")
    follow_writes(hass)
    if trvs_follow:  # takes the place of the thermostats' own services too
        follow_climate(hass)
    first.runtime_data.set_preset("comfort")
    second.runtime_data.set_target(19.5)
    return first.runtime_data, second.runtime_data, home_of(hass)


async def test_on_and_off(hass: HomeAssistant, freezer):
    """Scenario: Away and back. Every room uses its own away temperature and gets back what it had."""
    a, b, home = await two_rooms(hass, freezer)
    hass.config_entries.async_update_entry(b.entry, options={**b.entry.options, "away_temperature": 16.0})
    await hass.async_block_till_done()
    home.start()
    assert (a.preset, a.target, b.preset, b.target) == ("away", 18.0, "away", 16.0)
    assert hass.states.get("switch.heating_away").state == "on"
    assert status(hass)["home"] == {"away": True, "return_at": None, "outdoor": None}
    await tick(hass, freezer, 30)
    assert a.target == 18.0 and not a.plan.active
    home.end("switched off")
    assert (a.preset, a.target, b.preset, b.target) == ("comfort", 21.0, "none", 19.5)


async def test_warm_at_the_return_time(hass: HomeAssistant, freezer):
    """Scenario: Return time. The room preheats before it, and away ends at it."""
    a, b, home = await two_rooms(hass, freezer, room=18.0)
    back = a._now() + 8 * H
    home.start(back)
    await tick(hass, freezer, 60)
    assert a.preset == "away" and a.next.at == back and a.next_target == 21.0
    start = back - a.anticipation_min * 60
    assert 2.5 * H < back - start < 3.5 * H
    await tick(hass, freezer, int((start - a._now()) / 60) + 6)
    assert a.plan.active and a.preset == "comfort" and a.demand == 100 and home.away
    assert b.target == 18.0  # needs less time
    set_room(hass, 20.9)
    await tick(hass, freezer, int((back - a._now()) / 60) + 1)
    assert not home.away and home.return_at is None
    assert (a.preset, b.preset, b.target) == ("comfort", "none", 19.5)
    assert a.away_before is None


async def test_later_return_goes_back_to_away(hass: HomeAssistant, freezer):
    a, _, home = await two_rooms(hass, freezer, room=18.0)
    home.start(a._now() + 1 * H)
    await tick(hass, freezer, 6)
    assert a.plan.active and a.target == 21.0
    home.set_return(a._now() + 24 * H)
    assert not a.plan.active and a.preset == "away" and a.target == 18.0
    home.end("switched off")
    assert a.preset == "comfort"


@pytest.mark.parametrize(
    ("service", "data", "want"),
    [
        ("set_temperature", {"temperature": 20.0}, ("none", 20.0, "heat")),
        ("set_preset_mode", {"preset_mode": "eco"}, ("eco", 20.0, "heat")),
        ("set_hvac_mode", {"hvac_mode": "off"}, ("comfort", 21.0, "off")),
    ],
)
async def test_change_ends_it_everywhere(hass: HomeAssistant, freezer, service, data, want):
    """Scenario: Somebody changes one room."""
    a, b, home = await two_rooms(hass, freezer, trvs_follow=False)
    home.start(a._now() + 40 * H)
    await call(hass, service, **data)
    assert not home.away and (a.preset, a.target, a.hvac_mode) == want
    assert (b.preset, b.target) == ("none", 19.5)


async def test_no_change_keeps_it(hass: HomeAssistant, freezer):
    a, _, home = await two_rooms(hass, freezer, trvs_follow=False)
    home.start()
    await call(hass, "set_preset_mode", preset_mode="away")
    await call(hass, "set_hvac_mode", hvac_mode="heat")
    assert home.away and a.preset == "away"


async def test_trv_knob_does_not_end_it(hass: HomeAssistant, freezer):
    """Scenario: Knob of a TRV during away."""
    a, b, home = await two_rooms(hass, freezer)
    turn(hass, A, "auto")
    await tick(hass, freezer, 1)
    home.start()
    turn(hass, A, "heat", 22.0)
    await hass.async_block_till_done()
    assert trv_of(a.entry).hand == "manual" and home.away
    turn(hass, A, "off")
    await hass.async_block_till_done()
    assert a.hvac_mode == "off" and home.away and b.hvac_mode == "heat"


async def test_boost(hass: HomeAssistant, freezer):
    """Scenario: Boost during away is refused; a running boost ends when away starts."""
    a, _, home = await two_rooms(hass, freezer)
    a.start_boost()
    home.start()
    assert not a.boosting and a.preset == "away"
    with pytest.raises(ServiceValidationError):
        await call(hass, "set_preset_mode", preset_mode="boost")
    assert home.away and not a.boosting
    home.end("switched off")
    assert a.preset == "comfort" and a.target == 21.0


async def test_schedules_wait(hass: HomeAssistant, freezer):
    """Scenario: The schedule changes during away. Afterwards the room follows it."""
    a, _, home = await two_rooms(hass, freezer)
    a.set_week([DAY] * 7, on=True)
    assert a.preset == "comfort"
    home.start()
    await tick(hass, freezer, 60)
    freezer.move_to(dt_util.as_utc(datetime(2027, 3, 5, 22, 30, tzinfo=dt_util.get_time_zone(hass.config.time_zone))))
    await tick(hass, freezer, 1)
    assert a.preset == "away"
    home.end("switched off")
    assert a.preset == "eco" and a.target == 20.0


async def test_helper_during_away(hass: HomeAssistant, freezer):
    a, _, home = await two_rooms(hass, freezer)
    hass.states.async_set("schedule.x", "on")
    hass.config_entries.async_update_entry(a.entry, options={**a.entry.options, "schedulers": ["schedule.x"]})
    await hass.async_block_till_done()
    a = a.entry.runtime_data
    home.start()
    hass.states.async_set("schedule.x", "off")
    await hass.async_block_till_done()
    assert a.preset == "away"
    home.end("switched off")
    assert a.preset == "eco"


async def test_hacs_scheduler_does_not_end_it(hass: HomeAssistant, freezer):
    """Scenario: HACS Scheduler sets the thermostat during away."""
    a, _, home = await two_rooms(hass, freezer)
    at = dt_util.utc_from_timestamp(a._now() + 600)
    action = {"service": "climate.set_preset_mode", "entity_id": CLIMATE, "service_data": {"preset_mode": "eco"}}
    hass.states.async_set("switch.schedule_a", "on", {"next_trigger": at.isoformat(), "actions": [action]})
    hass.config_entries.async_update_entry(a.entry, options={**a.entry.options, "schedulers": ["switch.schedule_a"]})
    await hass.async_block_till_done()
    a = a.entry.runtime_data
    home.start()
    await tick(hass, freezer, 10)
    await call(hass, "set_preset_mode", preset_mode="eco")
    assert home.away and a.preset == "away"
    home.end("switched off")
    assert a.preset == "eco"
    home.start()
    await tick(hass, freezer, 30)
    await call(hass, "set_preset_mode", preset_mode="eco")
    assert not home.away  # not the schedule's time: a person


async def test_restart(hass: HomeAssistant, freezer, hass_storage):
    a, b, home = await two_rooms(hass, freezer)
    home.start(a._now() + 40 * H)
    await hass.async_block_till_done()
    assert hass_storage["trv_crack_point.home"]["data"]["away"] is True
    assert await hass.config_entries.async_reload(a.entry.entry_id)
    a = a.entry.runtime_data
    assert a.preset == "away" and home.rooms.count(a) == 1 and len(home.rooms) == 2
    assert await hass.config_entries.async_unload(a.entry.entry_id)
    home.end("switched off")
    assert await hass.config_entries.async_setup(a.entry.entry_id)
    a = a.entry.runtime_data
    assert a.preset == "comfort" and a.away_before is None
    # over while Home Assistant was off
    home.start(a._now() + H)
    await hass.async_block_till_done()
    freezer.tick(2 * H)
    fresh = type(home)(hass)
    await fresh.async_load()
    assert not fresh.away and fresh.return_at is None


async def test_entities(hass: HomeAssistant, freezer):
    """Scenario: Away from a dashboard."""
    a, _, home = await two_rooms(hass, freezer)
    back = dt_util.utc_from_timestamp(a._now() + 30 * H)

    async def set_time(when):
        await hass.services.async_call(
            "datetime", "set_value", {"entity_id": "datetime.heating_return_time", "datetime": when}, blocking=True
        )

    await set_time(back)
    assert not home.away
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.heating_away"}, blocking=True)
    assert home.away and home.return_at == back.timestamp()
    with pytest.raises(ServiceValidationError):
        await set_time(dt_util.utc_from_timestamp(a._now() - 60))
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.heating_away"}, blocking=True)
    assert not home.away and hass.states.get("datetime.heating_return_time").state == "unknown"


async def test_page_command(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token):
    a, _, home = await two_rooms(hass)  # the access tokens would expire on another date
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "trv_crack_point/away", "away": True, "return_at": a._now() + H})
    reply = await client.receive_json()
    assert reply["success"] and reply["result"]["home"]["away"] and home.away
    await client.send_json_auto_id({"type": "trv_crack_point/away", "away": True, "return_at": a._now() - H})
    assert not (await client.receive_json())["success"]
    reader = await hass_ws_client(hass, hass_read_only_access_token)
    await reader.send_json_auto_id({"type": "trv_crack_point/away", "away": False})
    assert (await reader.receive_json())["error"]["code"] == "unauthorized" and home.away


@pytest.mark.parametrize("kind", ["week", "helper", "hacs"])
async def test_one_room_away_holds_against_schedules(hass: HomeAssistant, freezer, kind):
    """Scenario: Away in one room. No schedule changes it or preheats, also after a restart or boost."""
    a, _, home = await two_rooms(hass, freezer, room=17.5)
    entry, at = a.entry, dt_util.utc_from_timestamp(a._now() + 1800)
    action = {"service": "climate.set_preset_mode", "entity_id": CLIMATE, "service_data": {"preset_mode": "comfort"}}
    if kind == "week":
        a.set_week([[["04:00", "eco"], ["05:30", "comfort"], ["07:00", "eco"]]] * 7, on=True)
    else:
        name = "schedule.x" if kind == "helper" else "switch.schedule_a"
        attrs = {"next_event": at.isoformat()} if kind == "helper" else {"next_trigger": at.isoformat(), "actions": [action]}
        hass.states.async_set(name, "off" if kind == "helper" else "on", attrs)
        hass.config_entries.async_update_entry(entry, options={**entry.options, "schedulers": [name]})
        await hass.async_block_till_done()
    await call(hass, "set_preset_mode", preset_mode="away")
    assert await hass.config_entries.async_reload(entry.entry_id)
    a = entry.runtime_data
    await tick(hass, freezer, 25)
    assert a.preset == "away" and not a.plan.active and a.next is None
    a.start_boost()
    await tick(hass, freezer, 5)
    if kind == "helper":
        hass.states.async_set("schedule.x", "on")
    elif kind == "hacs":
        await call(hass, "set_preset_mode", preset_mode="comfort")
    await tick(hass, freezer, 5)
    assert a.boosting
    await tick(hass, freezer, 25)
    assert a.preset == "away" and a.target == 18.0
    home.start()
    home.end("switched off")
    assert a.preset == "away"
    await call(hass, "set_preset_mode", preset_mode="comfort")
    await tick(hass, freezer, 2)
    assert a.preset == "comfort" and not a.held_away  # the point that passed is not applied afterwards
    if kind == "week":
        await tick(hass, freezer, 60)
        assert a.preset == "eco"


async def test_away_set_by_a_schedule_is_ended_by_it(hass: HomeAssistant, freezer):
    a, _, _ = await two_rooms(hass, freezer)
    hass.states.async_set("schedule.x", "on")
    options = {**a.entry.options, "schedulers": ["schedule.x"], "helper_off_preset": "away"}
    hass.config_entries.async_update_entry(a.entry, options=options)
    await hass.async_block_till_done()
    a = a.entry.runtime_data
    for state, preset in (("off", "away"), ("on", "comfort")):
        hass.states.async_set("schedule.x", state)
        await hass.async_block_till_done()
        assert a.preset == preset


async def test_hacs_scheduler_switching_off_during_away(hass: HomeAssistant, freezer):
    a, _, home = await two_rooms(hass, freezer, trvs_follow=False)
    at = dt_util.utc_from_timestamp(a._now() + 600)
    action = {"service": "climate.set_hvac_mode", "entity_id": CLIMATE, "service_data": {"hvac_mode": "off"}}
    hass.states.async_set("switch.schedule_a", "on", {"next_trigger": at.isoformat(), "actions": [action]})
    home.start()
    await tick(hass, freezer, 10)
    await call(hass, "set_hvac_mode", hvac_mode="off")
    assert home.away and a.hvac_mode == "heat"
