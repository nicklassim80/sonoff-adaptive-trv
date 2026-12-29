"""Base entities: one device per room, one device per TRV (linked to the TRV's own device)."""

from __future__ import annotations

from homeassistant.const import MATCH_ALL
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .home import home_of
from .room import RoomController
from .trv import TrvController


def settings_url(room: RoomController) -> str:
    """The integration's own page, where the room's settings are. Shown as a link on the device page."""
    return f"homeassistant://config/integrations/integration/{DOMAIN}#config_entry={room.entry.entry_id}"


def room_device(room: RoomController) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, room.entry.entry_id)},
        name=room.name,
        manufacturer="Sonoff Adaptive TRV",
        model="Room thermostat",
        configuration_url=settings_url(room),
    )


class QuietEntity(Entity):
    """Hands its state to Home Assistant only when the value or an attribute changed."""

    _written: tuple | None = None

    @callback
    def _update(self) -> None:
        now = (self.state, self.state_attributes, self.extra_state_attributes)
        if now != self._written:
            self._written = now
            self.async_write_ha_state()


class RoomEntity(QuietEntity):
    _unrecorded_attributes = frozenset({MATCH_ALL})  # details stay live, but out of the database
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, room: RoomController, key: str) -> None:
        self.room = room
        self._attr_unique_id = f"{room.entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = room_device(room)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.room.add_listener(self._update))


class HomeEntity(QuietEntity):
    """For the whole home, on the device of the global settings."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, key: str) -> None:
        self.home = home_of(hass)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Heating", manufacturer="Sonoff Adaptive TRV", model="Whole home"
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.home.add_listener(self._update))


class TrvEntity(QuietEntity):
    _unrecorded_attributes = frozenset({MATCH_ALL})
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
            configuration_url=settings_url(controller.room),
            via_device=(DOMAIN, controller.room.entry.entry_id),
        )
        self._attr_device_info = info

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.controller.add_listener(self._update))
