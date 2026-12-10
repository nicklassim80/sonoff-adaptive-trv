"""Sensors: room demand and preheat learning; per TRV raw onboard temperature, applied opening, learning status."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from homeassistant.util import dt as dt_util

from . import RoomConfigEntry
from .const import STATUSES
from .entity import RoomEntity, TrvEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    room = entry.runtime_data
    entities: list[SensorEntity] = [
        DemandSensor(room),
        NextPreheatSensor(room),
        SlopeSensor(room),
        DeadTimeSensor(room),
        CyclesSensor(room),
    ]
    for c in room.trvs.values():
        entities += [OnboardTemperatureSensor(c), AppliedOpeningSensor(c), LearningStatusSensor(c)]
    async_add_entities(entities)


class DemandSensor(RoomEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 0

    def __init__(self, room) -> None:
        super().__init__(room, "demand")

    @property
    def native_value(self) -> float | None:
        return None if self.room.demand is None else round(self.room.demand, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.room.demand_attributes()


class NextPreheatSensor(RoomEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, room) -> None:
        super().__init__(room, "next_preheat_start")

    @property
    def native_value(self):
        ts = self.room.next_preheat_start
        return dt_util.utc_from_timestamp(ts) if ts is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.room.preheat_attributes()


class SlopeSensor(RoomEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = "°C/h"
    _attr_suggested_display_precision = 2

    def __init__(self, room) -> None:
        super().__init__(room, "heating_slope")

    @property
    def native_value(self) -> float:
        return round(self.room.model.slope(self.room.room_temperature, self.room.outdoor, self.room.preheat_settings)[0], 2)


class DeadTimeSensor(RoomEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = "min"
    _attr_suggested_display_precision = 0

    def __init__(self, room) -> None:
        super().__init__(room, "dead_time")

    @property
    def native_value(self) -> float:
        return round(self.room.model.dead_min(self.room.preheat_settings), 1)


class CyclesSensor(RoomEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, room) -> None:
        super().__init__(room, "preheat_cycles")

    @property
    def native_value(self) -> int:
        return len(self.room.model.cycles)


class OnboardTemperatureSensor(TrvEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1

    def __init__(self, controller) -> None:
        super().__init__(controller, "onboard_temperature")

    @property
    def native_value(self) -> float | None:
        return self.controller.reading.raw

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "calibration_offset": self.controller.reading.offset,
            "external_sensor": self.controller.reading.external,
        }


class AppliedOpeningSensor(TrvEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, controller) -> None:
        super().__init__(controller, "applied_opening")

    @property
    def native_value(self) -> int | None:
        return self.controller.applied


class LearningStatusSensor(TrvEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUSES
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller) -> None:
        super().__init__(controller, "learning_status")

    @property
    def native_value(self) -> str:
        return self.controller.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.controller.status_attributes()
