"""Find a Zigbee2MQTT TRVZB's sibling entities (valve degrees, calibration, sensor select)."""

from __future__ import annotations

from dataclasses import dataclass, field
from homeassistant.const import ATTR_FRIENDLY_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

# Matched against entity_id and unique_id (Z2M: "<ieee>_<property>_zigbee2mqtt").
OPENING_KEYS = ("valve_opening_degree", "opening_degree")
CLOSING_KEYS = ("valve_closing_degree", "closing_degree")
CALIBRATION_KEYS = ("local_temperature_calibration",)
SENSOR_SELECT_KEYS = ("temperature_sensor_select",)
OPEN_WINDOW_KEYS = ("open_window",)
CHILD_LOCK_KEYS = ("child_lock",)
WEEKLY_PLAN_KEYS = ("weekly_schedule",)


@dataclass
class Discovery:
    opening: str | None = None
    closing: str | None = None
    calibration: str | None = None
    sensor_select: str | None = None
    open_window: str | None = None  # switch of the TRV's own window detection
    child_lock: str | None = None
    weekly_plan: list[str] = field(default_factory=list)  # one text per day
    disabled: list[str] = field(default_factory=list)

    def entities(self) -> dict[str, str | None]:
        """Stored per TRV; disabled optional entities are left out."""
        from .const import CONF_CALIBRATION, CONF_CLOSING, CONF_OPENING, CONF_SENSOR_SELECT

        return {
            CONF_OPENING: self.opening,
            CONF_CLOSING: self.closing,
            CONF_CALIBRATION: self.calibration if self.calibration not in self.disabled else None,
            CONF_SENSOR_SELECT: self.sensor_select if self.sensor_select not in self.disabled else None,
        }


def _matches(entry: er.RegistryEntry, keys: tuple[str, ...], exclude: tuple[str, ...] = ()) -> bool:
    haystack = f"{entry.entity_id} {entry.unique_id}".lower()
    if any(x in haystack for x in exclude):
        return False
    return any(k in haystack for k in keys)


def entity_name(hass: HomeAssistant, entity_id: str) -> str:
    """The name shown for an entity. Right after a start it may have no state yet: then its registered name."""
    state = hass.states.get(entity_id)
    if state is not None and state.attributes.get(ATTR_FRIENDLY_NAME):
        return state.attributes[ATTR_FRIENDLY_NAME]
    entry = er.async_get(hass).async_get(entity_id)
    if entry is None:
        return entity_id
    device = dr.async_get(hass).async_get(entry.device_id) if entry.device_id else None
    device_name = (device.name_by_user or device.name) if device is not None else None
    return entry.name or entry.original_name or device_name or entity_id


def device_of(hass: HomeAssistant, entity_id: str | None) -> str | None:
    entry = er.async_get(hass).async_get(entity_id) if entity_id else None
    return entry.device_id if entry is not None else None


def last_heard(hass: HomeAssistant, entity_id: str) -> float | None:
    """When the sensor's device last reported anything; None when that can't be told (a helper has no device).

    An unchanged temperature may not count as a report, so its humidity, battery and the like count too.
    """
    registry = er.async_get(hass)
    entry = registry.async_get(entity_id)
    if entry is None or entry.device_id is None:
        return None
    states = (
        hass.states.get(e.entity_id)
        for e in er.async_entries_for_device(registry, entry.device_id)
        if e.domain in ("sensor", "binary_sensor")
    )
    return max((s.last_reported_timestamp for s in states if s is not None and s.state != "unavailable"), default=None)


def discover(hass: HomeAssistant, trv_entity_id: str) -> Discovery:
    registry = er.async_get(hass)
    result = Discovery()
    trv = registry.async_get(trv_entity_id)
    if trv is None or trv.device_id is None:
        return result
    for entry in er.async_entries_for_device(registry, trv.device_id, include_disabled_entities=True):
        if entry.domain == "number" and _matches(entry, OPENING_KEYS, exclude=("closing",)):
            result.opening = entry.entity_id
        elif entry.domain == "number" and _matches(entry, CLOSING_KEYS):
            result.closing = entry.entity_id
        elif entry.domain == "number" and _matches(entry, CALIBRATION_KEYS):
            result.calibration = entry.entity_id
        elif entry.domain == "select" and _matches(entry, SENSOR_SELECT_KEYS):
            result.sensor_select = entry.entity_id
        elif entry.domain == "switch" and _matches(entry, OPEN_WINDOW_KEYS):
            result.open_window = entry.entity_id
        elif entry.domain == "switch" and _matches(entry, CHILD_LOCK_KEYS):
            result.child_lock = entry.entity_id
        elif entry.domain == "text" and _matches(entry, WEEKLY_PLAN_KEYS):
            result.weekly_plan.append(entry.entity_id)
        else:
            continue
        if entry.disabled_by is not None:
            result.disabled.append(entry.entity_id)
    return result
