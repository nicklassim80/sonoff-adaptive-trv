"""specs/sun-forecast in Home Assistant."""

from datetime import timedelta
from unittest.mock import patch

from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.util import dt as dt_util

from custom_components.trv_crack_point.const import DOMAIN

from .helpers import DEMAND, add_global, early_morning, follow_writes, set_room, setup_room, tick

WEATHER = "weather.home"
ELEVATION = "astral.location.Location.solar_elevation"
SECTIONS = {"window": {}, "preheat": {}, "boost": {}, "exercise": {}}


def add_sunny(hass: HomeAssistant, sunny_after_h: float = 2, clouds: bool = True) -> list:
    """Overcast now, clear `sunny_after_h` hours from now."""
    calls: list = []
    attrs = {"temperature": 8.0, "temperature_unit": "°C", "supported_features": 2}
    hass.states.async_set(WEATHER, "cloudy", attrs)
    start = dt_util.utcnow()

    async def handler(call):
        calls.append(call)
        points = []
        for i in range(12):
            clear = i >= sunny_after_h
            point = {"datetime": (start + timedelta(hours=i)).isoformat(), "temperature": 8.0}
            point |= {"cloud_coverage": 0 if clear else 100} if clouds else {"condition": "sunny" if clear else "rainy"}
            points.append(point)
        return {WEATHER: {"forecast": points}}

    hass.services.async_register("weather", "get_forecasts", handler, supports_response=SupportsResponse.ONLY)
    return calls


async def sunny_room(hass, options, **kwargs):
    hass.config_entries.async_update_entry(add_global(hass), options=options)
    entry = await setup_room(hass, room=21.0, **kwargs)
    follow_writes(hass)
    room = entry.runtime_data
    room.regulator.integral = 50.0
    room.regulator.in_band = False
    return room


async def test_less_heat_before_the_sun(hass: HomeAssistant, freezer):
    early_morning(hass, freezer)
    calls = add_sunny(hass)
    with patch(ELEVATION, return_value=20.0):
        room = await sunny_room(hass, {"weather_entity": WEATHER, "sun_lowering": True}, use_outdoor=False)
        await tick(hass, freezer, 6)
    assert len(calls) == 1 and room.outdoor_ahead is None  # also in a room without the outdoor temperature
    assert room.demand == 20.0 and room.sun_lowering == 30.0
    attrs = hass.states.get(DEMAND).attributes
    assert attrs["sun"] == -30.0
    assert sum("sun expected" in str(line.get("message")) for line in room.roomlog.lines) == 1
    set_room(hass, 20.0)
    await tick(hass, freezer, 5)
    assert 85.0 <= room.demand < 86.0 and room.sun_lowering == 0.0
    assert any("heating normally" in str(line.get("message")) for line in room.roomlog.lines)


async def test_off_by_default(hass: HomeAssistant, freezer):
    early_morning(hass, freezer)
    add_sunny(hass)
    with patch(ELEVATION, return_value=20.0):
        room = await sunny_room(hass, {"weather_entity": WEATHER}, use_outdoor=False)
        await tick(hass, freezer, 6)
    assert room.demand == 50.0 and hass.states.get(DEMAND).attributes["sun"] == 0.0


async def test_weather_chosen_as_temperature_now(hass: HomeAssistant, freezer):
    """The later temperature is a sensor: the sun comes from the weather chosen for now, by its condition."""
    early_morning(hass, freezer)
    add_sunny(hass, clouds=False)
    hass.states.async_set("sensor.in_three_hours", "8.0", {"device_class": "temperature", "unit_of_measurement": "°C"})
    options = {"outdoor_sensor": WEATHER, "weather_entity": "sensor.in_three_hours", "sun_lowering": True}
    with patch(ELEVATION, return_value=20.0):
        room = await sunny_room(hass, options)
        await tick(hass, freezer, 6)
    assert room.sun_lowering == 30.0 and room.outdoor_ahead == 8.0


async def test_no_sun_at_night(hass: HomeAssistant, freezer):
    early_morning(hass, freezer)
    add_sunny(hass)
    with patch(ELEVATION, return_value=-10.0):
        room = await sunny_room(hass, {"weather_entity": WEATHER, "sun_lowering": True}, use_outdoor=False)
        await tick(hass, freezer, 6)
    assert room.demand == 50.0


async def test_real_sun_position(hass: HomeAssistant, freezer):
    """The elevation comes from Home Assistant's own location."""
    early_morning(hass, freezer)
    add_sunny(hass, 0)
    room = await sunny_room(hass, {"weather_entity": WEATHER, "sun_lowering": True}, use_outdoor=False)
    await tick(hass, freezer, 2)
    values = [v for _, v in room.sun.points]
    assert min(values) == 0.0 and max(values) == 1.0


async def test_form_needs_a_weather_service(hass: HomeAssistant):
    add_sunny(hass)
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "global_settings"})
    sun = {"sun_lowering": True, "sun_hours": 4}
    result = await flow.async_configure(result["flow_id"], {"outdoor_sensor": "sensor.garden", "sun": sun, **SECTIONS})
    assert result["errors"] == {"weather_entity": "sun_needs_weather"}
    result = await flow.async_configure(result["flow_id"], {"weather_entity": WEATHER, "sun": sun, **SECTIONS})
    assert result["type"] == "create_entry"
    options = result["options"]
    assert options["sun_lowering"] is True and options["sun_hours"] == 4 and options["sun_reduction"] == 30.0
