"""Base entities: one device per room, one device per TRV (linked to the TRV's own device)."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .room import RoomController
from .trv import TrvController


def room_device(room: RoomController) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, room.entry.entry_id)},
        name=room.name,
        manufacturer="Sonoff Adaptive TRV",
        model="Room thermostat",
    )


class RoomEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, room: RoomController, key: str) -> None:
        self.room = room
        self._attr_unique_id = f"{room.entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = room_device(room)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.room.add_listener(self.async_write_ha_state))


class TrvEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, controller: TrvController, key: str) -> None:
        self.controller = controller
        self._attr_unique_id = f"{controller.key}_{key}"
        self._attr_translation_key = key
        info = DeviceInfo(
            identifiers={(DOMAIN, controller.key)},
            name=f"{controller.name} crack point",
            manufacturer="Sonoff Adaptive TRV",
            model="Valve band controller",
            via_device=(DOMAIN, controller.room.entry.entry_id),
        )
        self._attr_device_info = info

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.controller.add_listener(self.async_write_ha_state))
