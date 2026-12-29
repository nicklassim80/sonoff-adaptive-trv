"""Valve range and weather forecast in Home Assistant (specs: valve-range, weather-forecast)."""

from datetime import timedelta

from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.util import dt as dt_util

from custom_components.trv_crack_point.const import DOMAIN

from .helpers import (
    A,
    B,
    DEMAND,
    OUTDOOR,
    add_global,
    early_morning,
    fix_demand,
    follow_writes,
    set_onboard,
    set_outdoor,
    setup_room,
    tick,
    trv_of,
)

WEATHER = "weather.home"


def add_weather(hass: HomeAssistant, temperature=8.0, change_per_hour=0.0, features=2, unit="°C") -> list:
    calls: list = []
    attrs = {"temperature": temperature, "temperature_unit": unit, "supported_features": features}
    hass.states.async_set(WEATHER, "cloudy", attrs)

    async def handler(call):
        calls.append(call)
        start = dt_util.utcnow()
        points = [
            {"datetime": (start + timedelta(hours=i)).isoformat(), "temperature": temperature + i * change_per_hour}
            for i in range(12)
        ]
        return {WEATHER: {"forecast": points}}

    hass.services.async_register("weather", "get_forecasts", handler, supports_response=SupportsResponse.ONLY)
    return calls


def use_weather(hass: HomeAssistant, sensor: bool = True) -> None:
    entry = add_global(hass)
    hass.config_entries.async_update_entry(
        entry, options={"weather_entity": WEATHER, **({"outdoor_sensor": OUTDOOR} if sensor else {})}
    )


async def test_range_widens_for_one_trv_and_survives_restart(hass: HomeAssistant, freezer):
    """Scenarios: Two valves in one room; Wide valve."""
    entry = await setup_room(hass, (A, B), room=18.0)
    follow_writes(hass)
    a, b = trv_of(entry, A), trv_of(entry, B)
    set_onboard(hass, 28.0, trv=A)
    set_onboard(hass, 19.0, trv=B)  # not clearly warmer than the room: no trial
    fix_demand(entry, 100)
    await tick(hass, freezer, 32)
    assert a.range.trial == 3 and a.applied == 24 and b.applied == 23
    set_onboard(hass, 28.5, trv=A)
    await tick(hass, freezer, 2)
    assert a.range.span == 3 and a.applied == 24
    assert entry.runtime_data.model.output_changed_at is not None
    assert hass.states.get(A.ours("number", "valve_range")).state == "3"
    assert any("widened to 3 %" in str(line.get("message")) for line in entry.runtime_data.roomlog.lines)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert trv_of(entry, A).valve_range == 3 and trv_of(entry, B).valve_range == 2


async def test_range_that_overheats_is_taken_back(hass: HomeAssistant, freezer):
    """Scenario: Range reaches the onboard limit."""
    entry = await setup_room(hass, room=18.0)
    calls = follow_writes(hass)
    a = trv_of(entry)
    a.range.span = 5
    set_onboard(hass, 28.0)
    fix_demand(entry, 100)
    await tick(hass, freezer, 1)
    top = a.learner.crack + 5
    assert a.applied == top
    calls.clear()
    set_onboard(hass, a.limit)
    await hass.async_block_till_done()
    assert a.applied == top - 1 and a.valve_range == 4 and a.range.next_trial_at is not None
    await tick(hass, freezer, 5)
    assert a.applied == top - 1 and not a.limited
    assert any("too hot" in str(line.get("message")) for line in entry.runtime_data.roomlog.lines)


async def test_no_trial_close_to_the_limit(hass: HomeAssistant, freezer):
    """Scenario: Close to the onboard limit."""
    entry = await setup_room(hass, room=18.0)
    follow_writes(hass)
    a = trv_of(entry)
    set_onboard(hass, a.limit - 1.5)
    fix_demand(entry, 100)
    await tick(hass, freezer, 40)
    assert a.range.trial is None and a.valve_range == 2


async def test_narrow_valve_returns(hass: HomeAssistant, freezer):
    """Scenario: Narrow valve."""
    entry = await setup_room(hass, room=18.0)
    follow_writes(hass)
    a = trv_of(entry)
    set_onboard(hass, 30.0)
    fix_demand(entry, 100)
    await tick(hass, freezer, 32)
    assert a.applied == 24
    await tick(hass, freezer, 31)
    assert a.applied == 23 and a.valve_range == 2 and a.range.next_trial_at is not None


async def test_range_set_by_hand(hass: HomeAssistant):
    """Scenario: Known valve."""
    entry = await setup_room(hass)
    follow_writes(hass)
    fix_demand(entry, 100)
    switch = A.ours("switch", "automatic_valve_range")
    assert hass.states.get(switch).state == "on"
    entity = hass.data["number"].get_entity(A.ours("number", "valve_range"))
    await entity.async_set_native_value(8)
    await hass.async_block_till_done()
    assert trv_of(entry).applied == 29
    assert hass.states.get(switch).state == "off"
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert trv_of(entry).range.auto and trv_of(entry).valve_range == 8


async def test_cold_front_raises_demand(hass: HomeAssistant, freezer):
    """Scenarios: Cold front coming; Weather service down; fetched every 30 minutes."""
    early_morning(hass, freezer)
    calls = add_weather(hass, 8.0, change_per_hour=-2.0)
    use_weather(hass)
    entry = await setup_room(hass, outdoor=5.0)
    room = entry.runtime_data
    await tick(hass, freezer, 6)
    assert len(calls) == 1 and calls[0].data["type"] == "hourly"
    assert room.outdoor == 5.0 and abs(room.outdoor_ahead - 2.0) < 0.05
    assert abs(room.regulator.o_part - 19.0) < 0.1
    attrs = hass.states.get(DEMAND).attributes
    assert attrs["forecast_used"] is True and attrs["outdoor_expected"] == 2.0
    await tick(hass, freezer, 30)
    assert len(calls) == 2
    hass.services.async_remove("weather", "get_forecasts")
    freezer.tick(timedelta(hours=3, minutes=5))
    await tick(hass, freezer, 1)
    assert room.outdoor_ahead == 5.0


async def test_weather_replaces_missing_outdoor_sensor(hass: HomeAssistant, freezer):
    """Scenario: Outdoor sensor offline; the weather unit is converted."""
    early_morning(hass, freezer)
    add_weather(hass, 50.0, unit="°F")
    use_weather(hass)
    entry = await setup_room(hass, outdoor=5.0)
    assert entry.runtime_data.outdoor == 5.0
    set_outdoor(hass, "unavailable")
    await hass.async_block_till_done()
    assert entry.runtime_data.outdoor == 10.0


async def test_room_opting_out_ignores_the_forecast(hass: HomeAssistant, freezer):
    early_morning(hass, freezer)
    calls = add_weather(hass, change_per_hour=-2.0)
    use_weather(hass)
    entry = await setup_room(hass, outdoor=5.0, use_outdoor=False)
    await tick(hass, freezer, 6)
    assert entry.runtime_data.outdoor_ahead is None and calls == []


async def test_global_settings_need_an_hourly_forecast(hass: HomeAssistant):
    """Scenario: No hourly forecast."""
    add_weather(hass, features=1)
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "global_settings"})
    result = await flow.async_configure(result["flow_id"], {"weather_entity": WEATHER, "window": {}, "sun": {}, "preheat": {}, "boost": {}, "exercise": {}})
    assert result["type"] == "form" and result["errors"] == {"weather_entity": "no_hourly_forecast"}
    add_weather(hass, features=2)
    result = await flow.async_configure(result["flow_id"], {"weather_entity": WEATHER, "window": {}, "sun": {}, "preheat": {}, "boost": {}, "exercise": {}})
    assert result["type"] == "create_entry"
    assert result["options"]["weather_entity"] == WEATHER and result["options"]["frost_temperature"] == 7.0


async def test_weather_now_and_sensor_in_three_hours(hass: HomeAssistant, freezer):
    """Scenario: Sensor for the temperature in 3 hours."""
    early_morning(hass, freezer)
    calls = add_weather(hass, 8.0)
    ahead = {"device_class": "temperature", "unit_of_measurement": "°C"}
    hass.states.async_set("sensor.in_three_hours", "4.0", ahead)
    glob = add_global(hass)
    hass.config_entries.async_update_entry(
        glob, options={"outdoor_sensor": WEATHER, "weather_entity": "sensor.in_three_hours"}
    )
    entry = await setup_room(hass, outdoor=20.0)
    room = entry.runtime_data
    await tick(hass, freezer, 6)
    assert room.outdoor == 8.0 and room.outdoor_ahead == 6.0 and calls == []
    assert hass.states.get(DEMAND).attributes["forecast_used"] is True
    hass.states.async_set("sensor.in_three_hours", "unavailable", ahead)
    await hass.async_block_till_done()
    assert room.outdoor_ahead == 8.0


async def test_same_weather_entity_for_both(hass: HomeAssistant, freezer):
    early_morning(hass, freezer)
    add_weather(hass, 8.0, change_per_hour=-2.0)
    hass.config_entries.async_update_entry(
        add_global(hass), options={"outdoor_sensor": WEATHER, "weather_entity": WEATHER}
    )
    entry = await setup_room(hass, outdoor=20.0)
    await tick(hass, freezer, 6)
    room = entry.runtime_data
    assert room.outdoor == 8.0 and abs(room.outdoor_ahead - 5.0) < 0.05


async def test_global_form_takes_sensor_or_weather_in_both(hass: HomeAssistant):
    """Scenario: Only the later temperature chosen."""
    add_weather(hass)
    rest = {"window": {}, "sun": {}, "preheat": {}, "boost": {}, "exercise": {}}
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "global_settings"})
    result = await flow.async_configure(result["flow_id"], {"weather_entity": "sensor.in_three_hours", **rest})
    assert result["errors"] == {"outdoor_sensor": "outdoor_now_missing"}
    result = await flow.async_configure(
        result["flow_id"], {"outdoor_sensor": WEATHER, "weather_entity": "sensor.in_three_hours", **rest}
    )
    assert result["type"] == "create_entry"
    assert result["options"]["outdoor_sensor"] == WEATHER
    assert result["options"]["weather_entity"] == "sensor.in_three_hours"
