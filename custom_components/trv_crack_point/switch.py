"""Switches: per-TRV learning and automatic valve range, per-room preheating, schedule and child lock, and away for the home."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import RoomConfigEntry
from .entity import HomeEntity, RoomEntity, TrvEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    room = entry.runtime_data
    if room is None:  # the global settings
        async_add_entities([AwaySwitch(hass, entry)])
        return
    entities: list[SwitchEntity] = [PreheatingSwitch(room), ScheduleSwitch(room), ChildLockSwitch(room)]
    for trv in room.trvs.values():
        entities += [LearningSwitch(trv), AutoRangeSwitch(trv)]
    async_add_entities(entities)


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


class ScheduleSwitch(RoomEntity, SwitchEntity):
    """The room's own week from the TRV page; off keeps it for later."""

    def __init__(self, room) -> None:
        super().__init__(room, "schedule")

    @property
    def is_on(self) -> bool:
        return self.room.week_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.room.set_week(on=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.room.set_week(on=False)


class AwaySwitch(HomeEntity, SwitchEntity):
    """Away in every room. Uses the return time if one is chosen."""

    def __init__(self, hass: HomeAssistant, entry: RoomConfigEntry) -> None:
        super().__init__(hass, entry, "away")

    @property
    def is_on(self) -> bool:
        return self.home.away

    async def async_turn_on(self, **kwargs: Any) -> None:
        if not self.home.away:
            self.home.tick(dt_util.utcnow().timestamp())  # forget a chosen time that has passed
            self.home.start(self.home.return_at)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.home.end("switched off")


class ChildLockSwitch(RoomEntity, SwitchEntity):
    """Locks the knob and button of every TRV in the room."""

    def __init__(self, room) -> None:
        super().__init__(room, "child_lock")

    @property
    def is_on(self) -> bool:
        return self.room.child_lock

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.room.set_child_lock(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.room.set_child_lock(False)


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


class AutoRangeSwitch(TrvEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller) -> None:
        super().__init__(controller, "auto_range")

    @property
    def is_on(self) -> bool:
        return self.controller.range.auto

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.controller.set_auto_range(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.controller.set_auto_range(False)
