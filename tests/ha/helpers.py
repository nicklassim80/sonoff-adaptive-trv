"""Synthetic Zigbee2MQTT TRVZBs, room and outdoor sensors for tests.

Entity naming follows Zigbee2MQTT's MQTT discovery: unique_id "<ieee>_<property>_zigbee2mqtt".
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from unittest.mock import patch

from custom_components.trv_crack_point.trv import TrvController
from custom_components.trv_crack_point.const import (
    CONF_CRACK,
    CONF_LIMIT,
    CONF_NAME,
    CONF_KIND,
    CONF_OUTDOOR_SENSOR,
    KIND_GLOBAL,
    CONF_ROOM_SENSOR,
    CONF_TRVS,
    DOMAIN,
)

ROOM_SENSOR = "sensor.living_room_temperature"
OUTDOOR = "sensor.outdoor_temperature"
CLIMATE = "climate.living_room"
DEMAND = "sensor.living_room_demand"


DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
PLAN = "00:00/16 07:00/19 10:00/16 23:00/16"


@dataclass(frozen=True)
class Trv:
    slug: str
    name: str
    ieee: str

    @property
    def climate(self) -> str:
        return f"climate.{self.slug}"

    @property
    def opening(self) -> str:
        return f"number.{self.slug}_valve_opening_degree"

    @property
    def closing(self) -> str:
        return f"number.{self.slug}_valve_closing_degree"

    @property
    def calib(self) -> str:
        return f"number.{self.slug}_local_temperature_calibration"

    @property
    def select(self) -> str:
        return f"select.{self.slug}_temperature_sensor_select"

    @property
    def window(self) -> str:
        return f"switch.{self.slug}_open_window"

    @property
    def lock(self) -> str:
        return f"switch.{self.slug}_child_lock"

    @property
    def plan(self) -> list[str]:
        return [f"text.{self.slug}_weekly_schedule_{day}" for day in DAYS]

    def ours(self, platform: str, key: str) -> str:
        return f"{platform}.{self.slug}_crack_point_{key}"


A = Trv("living_room_left", "Living room left", "0x00124b0029aabb01")
B = Trv("living_room_right", "Living room right", "0x00124b0029aabb02")
C = Trv("living_room_window", "Living room window", "0x00124b0029aabb03")
TRV = A.climate
OPENING, CLOSING, CALIB, SELECT = A.opening, A.closing, A.calib, A.select

_mqtt: dict = {}


def add_trv(
    hass: HomeAssistant,
    trv: Trv = A,
    *,
    opening_disabled: bool = False,
    onboard: float = 22.0,
    offset: float = 0.0,
    sensor: str = "internal",
    opening: float = 20,
    closing: float = 80,
    setpoint: float = 21.0,
    with_valve_entities: bool = True,
) -> None:
    mqtt_entry = MockConfigEntry(domain="mqtt")
    mqtt_entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=mqtt_entry.entry_id,
        identifiers={("mqtt", f"zigbee2mqtt_{trv.ieee}")},
        name=trv.name,
        manufacturer="SONOFF",
        model="TRVZB",
    )
    reg = er.async_get(hass)

    def ent(domain: str, prop: str, entity_id: str, disabled: bool = False):
        reg.async_get_or_create(
            domain,
            "mqtt",
            f"{trv.ieee}_{prop}_zigbee2mqtt",
            suggested_object_id=entity_id.split(".", 1)[1],
            device_id=device.id,
            config_entry=mqtt_entry,
            disabled_by=er.RegistryEntryDisabler.USER if disabled else None,
        )

    ent("climate", "climate", trv.climate)
    if with_valve_entities:
        ent("number", "valve_opening_degree", trv.opening, opening_disabled)
        ent("number", "valve_closing_degree", trv.closing)
    ent("number", "local_temperature_calibration", trv.calib)
    ent("select", "temperature_sensor_select", trv.select)
    ent("switch", "open_window", trv.window)
    ent("switch", "child_lock", trv.lock)
    for day, entity_id in zip(DAYS, trv.plan):
        ent("text", f"weekly_schedule_{day}", entity_id)
        hass.states.async_set(entity_id, PLAN)
    hass.states.async_set(trv.lock, "off")

    set_onboard(hass, onboard, offset, trv, setpoint=setpoint)
    hass.states.async_set(trv.opening, str(opening))
    hass.states.async_set(trv.closing, str(closing))
    hass.states.async_set(trv.select, sensor)


def set_onboard(hass: HomeAssistant, value: float, offset: float = 0.0, trv: Trv = A, setpoint: float | None = None) -> None:
    old = hass.states.get(trv.climate)
    attrs = dict(old.attributes) if old is not None else {}
    attrs.update(
        {
            "current_temperature": value + offset,
            "friendly_name": trv.name,
            "target_temp_step": 0.5,
            "min_temp": 5,
            "max_temp": 35,
        }
    )
    if setpoint is not None:
        attrs["temperature"] = setpoint
    attrs.setdefault("temperature", 21.0)
    hass.states.async_set(trv.climate, old.state if old is not None else "heat", attrs)
    hass.states.async_set(trv.calib, str(offset))


def set_room(hass: HomeAssistant, value: float | str) -> None:
    hass.states.async_set(ROOM_SENSOR, str(value), {"device_class": "temperature", "unit_of_measurement": "°C"})


def set_outdoor(hass: HomeAssistant, value: float | str) -> None:
    hass.states.async_set(OUTDOOR, str(value), {"device_class": "temperature", "unit_of_measurement": "°C"})


async def setup_room(
    hass: HomeAssistant,
    trvs: tuple[Trv, ...] = (A,),
    *,
    calibrated: bool = True,
    cracks: dict | None = None,
    room: float = 20.5,
    outdoor: float | None = None,
    name: str = "Living room",
    use_outdoor: bool | None = None,
    **trv_kwargs,
) -> MockConfigEntry:
    """Add the TRVs and sensors, run the real config flow; returns the created entry.

    By default every crack point is entered as 21 and marked calibrated, so tests of mapping, limiting
    and regulation don't have an automatic calibration take over the valve. With calibrated=False the
    TRVs stay as setup leaves them; `cracks` are then unchecked suggestions.
    """
    set_room(hass, room)
    if outdoor is not None:
        set_outdoor(hass, outdoor)
        add_global(hass)
    for trv in trvs:
        if hass.states.get(trv.climate) is None:
            add_trv(hass, trv, **trv_kwargs)
    data = {CONF_NAME: name, CONF_ROOM_SENSOR: ROOM_SENSOR, CONF_TRVS: [t.climate for t in trvs]}
    if use_outdoor is not None:
        data["use_outdoor"] = use_outdoor
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    if result["type"] == "menu":  # no global settings yet
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "room"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], data)
    for trv in trvs:
        assert result["type"] == "form" and result["step_id"] == "trv", result
        step = {CONF_LIMIT: 35.0}
        crack = (cracks or {}).get(trv, 21 if calibrated else None)
        if crack is not None:
            step[CONF_CRACK] = crack
        finish = hass.config_entries.flow.async_configure(result["flow_id"], step)
        if calibrated:
            with patch.object(TrvController, "_maybe_auto_calibrate"):
                result = await finish
                await hass.async_block_till_done()
        else:
            result = await finish
    assert result["type"] == "create_entry", result
    await hass.async_block_till_done()
    entry = hass.config_entries.async_get_entry(result["result"].entry_id)
    if calibrated:
        for c in entry.runtime_data.trvs.values():
            c.learner.recentre(c.learner.crack, c._now(), "manual")
            c.evaluate(observe=False)
    return entry


def add_global(hass: HomeAssistant, sensor: str | None = OUTDOOR) -> MockConfigEntry:
    """The global settings entry with the outdoor sensor (once per test)."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.data.get(CONF_KIND) == KIND_GLOBAL:
            return entry
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id=KIND_GLOBAL,
        title="Global settings",
        data={CONF_KIND: KIND_GLOBAL},
        options={CONF_OUTDOOR_SENSOR: sensor} if sensor else {},
    )
    entry.add_to_hass(hass)
    return entry


def window_on(entry, **values) -> None:
    """Switch the global open window function on for a running room."""
    entry.runtime_data.options.update({"window_detection": True, **values})


def trv_of(entry, trv: Trv = A):
    room = entry.runtime_data
    return next(t for t in room.trvs.values() if t.trv == trv.climate)


async def tick(hass: HomeAssistant, freezer, minutes: float = 1) -> None:
    """Advance time minute by minute (the room ticks every minute)."""
    whole = int(minutes)
    for _ in range(whole):
        freezer.tick(timedelta(minutes=1))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()
    rest = minutes - whole
    if rest:
        freezer.tick(timedelta(minutes=rest))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()


def early_morning(hass: HomeAssistant, freezer) -> None:
    """05:00 local: before the 09:00 valve exercise, whatever time the tests really run.

    With a cold outdoor sensor the exercise would start and wait on the frozen clock forever.
    """
    zone = dt_util.get_time_zone(hass.config.time_zone)
    freezer.move_to(dt_util.as_utc(datetime(2027, 3, 5, 5, 0, tzinfo=zone)))


def pairs(calls) -> list[tuple[str, float]]:
    return [(c.data["entity_id"], c.data["value"]) for c in calls]


def openings(calls, trv: Trv = A) -> list[float]:
    return [v for e, v in pairs(calls) if e == trv.opening]


def follow_writes(hass: HomeAssistant) -> list:
    """Mock number.set_value so the TRV entities report what was written (like a real TRV)."""
    calls: list = []

    async def handler(call):
        calls.append(call)
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]))

    hass.services.async_register("number", "set_value", handler)
    return calls


def follow_climate(hass: HomeAssistant) -> list:
    """Mock climate services on the TRVs so their state reports what was written."""
    calls: list = []

    async def handler(call):
        calls.append(call)
        entity_id = call.data["entity_id"]
        old = hass.states.get(entity_id)
        attrs = dict(old.attributes)
        state = old.state
        if "temperature" in call.data:
            attrs["temperature"] = call.data["temperature"]
            state = "heat"  # the real TRV leaves auto when its setpoint is written
        if "hvac_mode" in call.data:
            state = call.data["hvac_mode"]
        hass.states.async_set(entity_id, state, attrs)

    hass.services.async_register("climate", "set_temperature", handler)
    hass.services.async_register("climate", "set_hvac_mode", handler)
    return calls


def fix_demand(entry, value: float) -> None:
    """Pin the room demand at `value` (gains zeroed, integral set) and run a cycle now."""
    room = entry.runtime_data
    room.options.update({"kp": 0.0, "ki": 0.0, "ko": 0.0})
    room.regulator.integral = float(value)
    room.regulator.in_band = False
    room.recompute()


def turn(hass: HomeAssistant, trv: Trv, mode: str, setpoint: float | None = None, action: str = "idle") -> None:
    """Someone presses or turns the TRV itself."""
    attrs = {**hass.states.get(trv.climate).attributes, "hvac_action": action}
    if setpoint is not None:
        attrs["temperature"] = setpoint
    hass.states.async_set(trv.climate, mode, attrs)


def follow_device(hass: HomeAssistant) -> tuple[list, list, list]:
    """Everything a real TRV follows: valve degrees, mode, weekly plan and child lock. Returns the calls."""
    valve, climate, other = follow_writes(hass), follow_climate(hass), []

    async def text(call):
        other.append(call)
        entity_id = call.data["entity_id"]
        hass.states.async_set(entity_id, call.data["value"])
        trv = next(t for t in (A, B, C) if entity_id in t.plan)
        if hass.states.get(trv.climate).state == "auto":
            turn(hass, trv, "auto", 7.0)

    async def switch(call):
        other.append(call)
        hass.states.async_set(call.data["entity_id"], call.service.removeprefix("turn_"))

    hass.services.async_register("text", "set_value", text)
    hass.services.async_register("switch", "turn_on", switch)
    hass.services.async_register("switch", "turn_off", switch)
    return valve, climate, other
