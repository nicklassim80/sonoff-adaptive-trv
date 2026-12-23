"""Per-TRV numbers: crack point, valve range and onboard temperature limit."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RoomConfigEntry
from .entity import TrvEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities: list[NumberEntity] = []
    for trv in entry.runtime_data.trvs.values():
        entities += [CrackPointNumber(trv), ValveRangeNumber(trv), OnboardLimitNumber(trv)]
    async_add_entities(entities)


class CrackPointNumber(TrvEntity, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_max_value = 99
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, controller) -> None:
        super().__init__(controller, "crack_point")

    @property
    def native_value(self) -> int:
        return self.controller.learner.crack

    async def async_set_native_value(self, value: float) -> None:
        self.controller.set_crack_manual(int(round(value)))


class ValveRangeNumber(TrvEntity, NumberEntity):
    """How far the TRV opens above its crack point. Setting it turns automatic widening off."""

    _attr_native_min_value = 0
    _attr_native_max_value = 60
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller) -> None:
        super().__init__(controller, "valve_range")

    @property
    def native_value(self) -> int:
        return self.controller.valve_range

    async def async_set_native_value(self, value: float) -> None:
        self.controller.set_range_manual(int(round(value)))


class OnboardLimitNumber(TrvEntity, NumberEntity):
    _attr_native_min_value = 20
    _attr_native_max_value = 60
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, controller) -> None:
        super().__init__(controller, "onboard_limit")

    @property
    def native_value(self) -> float:
        return self.controller.limit

    async def async_set_native_value(self, value: float) -> None:
        # Stored in the room's options; the update listener applies it without a reload.
        self.controller.set_limit(value)
