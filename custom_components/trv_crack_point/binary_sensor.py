"""Binary sensor: the room's heating is paused because a window seems open."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import RoomConfigEntry
from .entity import RoomEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([OpenWindowSensor(entry.runtime_data)])


class OpenWindowSensor(RoomEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.WINDOW

    def __init__(self, room) -> None:
        super().__init__(room, "open_window")

    @property
    def is_on(self) -> bool:
        return self.room.window.open

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        until = self.room.window.until
        return {
            "detection_enabled": self.room.window_settings.enabled,
            "heating_resumes": dt_util.utc_from_timestamp(until).isoformat() if until is not None else None,
        }
