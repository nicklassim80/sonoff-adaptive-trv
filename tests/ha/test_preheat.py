"""Schedulers and preheating (spec: room-preheat)."""

from datetime import datetime

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events

from .helpers import CLIMATE, add_global, follow_writes, set_room, setup_room, tick

SCHEDULE = "switch.schedule_living_room"
HELPER = "schedule.living_room"


def local(hass, *args) -> datetime:
    return datetime(*args, tzinfo=dt_util.get_time_zone(hass.config.time_zone))


async def _at(hass, freezer, *args):
    freezer.move_to(dt_util.as_utc(local(hass, *args)))


def set_schedule(hass, at: datetime, preset: str = "comfort", state: str = "on") -> None:
    hass.states.async_set(
        SCHEDULE,
        state,
        {
            "next_trigger": at.isoformat(),
            "actions": [
                {"service": "climate.set_preset_mode", "entity_id": CLIMATE, "service_data": {"preset_mode": preset}}
            ],
        },
    )


def scheduler_service(hass, runs: bool = True) -> list:
    """A fake `scheduler.run_action` that runs the schedule's action (if its condition holds)."""
    calls: list = []

    async def run_action(call: ServiceCall) -> None:
        calls.append(call)
        if runs:
            state = hass.states.get(call.data["entity_id"])
            action = state.attributes["actions"][0]
            await hass.services.async_call(
                "climate", "set_preset_mode", {"entity_id": CLIMATE, **action["service_data"]}, blocking=True
            )

    hass.services.async_register("scheduler", "run_action", run_action)
    return calls


async def room_with_schedule(hass, freezer, schedulers=(SCHEDULE,), slope=36 / 35, **kw):
    entry = await setup_room(hass, room=20.0, **kw)
    glob = add_global(hass, None)
    hass.config_entries.async_update_entry(glob, options={**glob.options, "default_slope": slope})
    hass.config_entries.async_update_entry(entry, options={**entry.options, "schedulers": list(schedulers)})
    await hass.async_block_till_done()
    room = entry.runtime_data
    room.set_preset("eco")
    await hass.async_block_till_done()
    follow_writes(hass)
    return entry, room


async def test_next_scheduled_target(hass: HomeAssistant, freezer):
    """Scenario: Next comfort period."""
    await _at(hass, freezer, 2027, 1, 12, 4, 0)
    set_schedule(hass, local(hass, 2027, 1, 12, 6, 30))
    entry, room = await room_with_schedule(hass, freezer)
    await tick(hass, freezer, 5)
    attrs = hass.states.get("sensor.living_room_next_preheat_start").attributes
    assert dt_util.parse_datetime(attrs["next_change"]) == local(hass, 2027, 1, 12, 6, 30)
    assert attrs["next_target"] == 21.0 and attrs["anticipation_minutes"] == 55


async def test_morning_preheat(hass: HomeAssistant, freezer):
    """Scenario: Morning preheat; Handover."""
    await _at(hass, freezer, 2027, 1, 12, 5, 0)
    set_schedule(hass, local(hass, 2027, 1, 12, 6, 30))
    runs = scheduler_service(hass)
    entry, room = await room_with_schedule(hass, freezer)
    integral = room.regulator.integral
    events = async_capture_events(hass, "logbook_entry")
    await tick(hass, freezer, 34)  # 05:34
    assert not room.plan.active and runs == []
    await tick(hass, freezer, 1)  # 05:35
    assert room.plan.active and room.preset == "comfort" and room.demand == 100.0
    assert len(runs) == 1
    assert any("preheat started" in e.data["message"] for e in events)
    assert any("preheat started" in (line.get("message") or "") for line in room.roomlog.lines)
    set_room(hass, 20.85)
    await tick(hass, freezer, 5)
    assert not room.plan.active and room.demand < 100.0
    assert room.regulator.integral == integral  # no integral built up during the preheat


async def test_no_preheat_for_lower_target(hass: HomeAssistant, freezer):
    await _at(hass, freezer, 2027, 1, 12, 5, 0)
    set_schedule(hass, local(hass, 2027, 1, 12, 6, 30), preset="away")
    runs = scheduler_service(hass)
    entry, room = await room_with_schedule(hass, freezer)
    await tick(hass, freezer, 80)
    assert runs == [] and not room.plan.active


async def test_schedule_condition_not_met(hass: HomeAssistant, freezer):
    await _at(hass, freezer, 2027, 1, 12, 5, 0)
    set_schedule(hass, local(hass, 2027, 1, 12, 6, 30))
    runs = scheduler_service(hass, runs=False)
    entry, room = await room_with_schedule(hass, freezer)
    await tick(hass, freezer, 40)
    assert len(runs) == 1  # tried once, not every cycle
    assert not room.plan.active and room.preset == "eco"


async def test_preheating_switched_off(hass: HomeAssistant, freezer):
    await _at(hass, freezer, 2027, 1, 12, 5, 0)
    set_schedule(hass, local(hass, 2027, 1, 12, 6, 30))
    runs = scheduler_service(hass)
    entry, room = await room_with_schedule(hass, freezer)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.living_room_preheating"}, blocking=True)
    await tick(hass, freezer, 80)
    assert runs == [] and not room.plan.active


async def test_user_changes_target_during_preheat(hass: HomeAssistant, freezer):
    await _at(hass, freezer, 2027, 1, 12, 5, 0)
    set_schedule(hass, local(hass, 2027, 1, 12, 6, 30))
    scheduler_service(hass)
    entry, room = await room_with_schedule(hass, freezer)
    await tick(hass, freezer, 35)
    assert room.plan.active
    await hass.services.async_call("climate", "set_temperature", {"entity_id": CLIMATE, "temperature": 19}, blocking=True)
    await tick(hass, freezer, 5)
    assert not room.plan.active and room.target == 19.0


async def test_schedule_helper(hass: HomeAssistant, freezer):
    """Scenario: Schedule helper."""
    await _at(hass, freezer, 2027, 1, 12, 5, 0)
    hass.states.async_set(HELPER, "off", {"next_event": local(hass, 2027, 1, 12, 6, 30).isoformat()})
    entry, room = await room_with_schedule(hass, freezer, schedulers=(HELPER,))
    room.set_preheat_enabled(False)
    hass.states.async_set(HELPER, "on", {"next_event": local(hass, 2027, 1, 12, 22, 0).isoformat()})
    await hass.async_block_till_done()
    assert room.preset == "comfort"
    hass.states.async_set(HELPER, "off", {"next_event": local(hass, 2027, 1, 13, 6, 30).isoformat()})
    await hass.async_block_till_done()
    assert room.preset == "eco"


async def test_schedule_helper_preheat(hass: HomeAssistant, freezer):
    await _at(hass, freezer, 2027, 1, 12, 5, 0)
    hass.states.async_set(HELPER, "off", {"next_event": local(hass, 2027, 1, 12, 6, 30).isoformat()})
    entry, room = await room_with_schedule(hass, freezer, schedulers=(HELPER,))
    await tick(hass, freezer, 35)
    assert room.plan.active and room.preset == "comfort" and room.demand == 100.0


async def test_scheduler_found_automatically(hass: HomeAssistant):
    """Scenario: Scheduler found automatically."""
    entry = await setup_room(hass)
    set_schedule(hass, dt_util.now())
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "basic"})
    field = next(k for k in result["data_schema"].schema if k == "schedulers")
    assert field.description["suggested_value"] == [SCHEDULE]
