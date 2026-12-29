"""The room thermostat."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RoomConfigEntry
from .const import DOMAIN, PRESET_AWAY, PRESET_BOOST, PRESET_NONE, PRESETS
from .entity import RoomEntity
from .room import MODE_HEAT, MODE_OFF


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([RoomThermostat(entry.runtime_data)])


class RoomThermostat(RoomEntity, ClimateEntity):
    _unrecorded_attributes = frozenset()  # its history graph needs the temperatures
    _attr_name = None  # the device (room) name
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]
    _attr_preset_modes = [*PRESETS, PRESET_BOOST, PRESET_NONE]
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_min_temp = 5.0
    _attr_max_temp = 30.0
    _attr_target_temperature_step = 0.5
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(self, room) -> None:
        super().__init__(room, "thermostat")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.room.climate_entity_id = self.entity_id

    @property
    def current_temperature(self) -> float | None:
        return self.room.room_temperature

    @property
    def target_temperature(self) -> float:
        return self.room.target

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode.HEAT if self.room.hvac_mode == MODE_HEAT else HVACMode.OFF

    @property
    def hvac_action(self) -> HVACAction:
        if self.room.action_heating:
            return HVACAction.HEATING
        return HVACAction.IDLE if self.room.hvac_mode == MODE_HEAT else HVACAction.OFF

    @property
    def preset_mode(self) -> str:
        return self.room.preset

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode != self.hvac_mode and self.room.held_against(hvac_mode=str(hvac_mode)):
            return
        self.room.set_hvac_mode(MODE_HEAT if hvac_mode == HVACMode.HEAT else MODE_OFF)

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode == PRESET_BOOST and (reason := self.room.boost_refused()) is not None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=reason)
        if self.room.home.away and preset_mode == PRESET_AWAY:
            return
        if not self.room.held_against(preset_mode=preset_mode):
            self.room.choose_preset(preset_mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (mode := kwargs.get(ATTR_HVAC_MODE)) is not None:
            await self.async_set_hvac_mode(mode)
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is not None:
            if not self.room.held_against(temperature=float(temperature)):
                self.room.set_target(float(temperature))
