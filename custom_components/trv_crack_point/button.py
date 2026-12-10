"""Per-TRV buttons: active calibration (press again to cancel) and valve recalibration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RoomConfigEntry
from .entity import TrvEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities: list[ButtonEntity] = []
    for trv in entry.runtime_data.trvs.values():
        entities += [CalibrateButton(trv), RecalibrateButton(trv)]
    async_add_entities(entities)


class CalibrateButton(TrvEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller) -> None:
        super().__init__(controller, "calibrate")

    async def async_press(self) -> None:
        self.controller.press_calibrate()


class RecalibrateButton(TrvEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller) -> None:
        super().__init__(controller, "recalibrate_valve")

    async def async_press(self) -> None:
        self.controller.press_recalibrate()
