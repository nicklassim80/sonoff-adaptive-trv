"""Switches: per-TRV learning, per-room preheating."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RoomConfigEntry
from .entity import RoomEntity, TrvEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    room = entry.runtime_data
    async_add_entities([PreheatingSwitch(room), *(LearningSwitch(t) for t in room.trvs.values())])


class PreheatingSwitch(RoomEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, room) -> None:
        super().__init__(room, "preheating")

    @property
    def is_on(self) -> bool:
        return self.room.preheat_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.room.set_preheat_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.room.set_preheat_enabled(False)


class LearningSwitch(TrvEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller) -> None:
        super().__init__(controller, "learning")

    @property
    def is_on(self) -> bool:
        return self.controller.learning_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.controller.set_learning(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.controller.set_learning(False)
