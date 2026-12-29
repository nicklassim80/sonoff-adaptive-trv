"""The time everybody is back from away."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.datetime import DateTimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import RoomConfigEntry
from .const import DOMAIN
from .entity import HomeEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RoomConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([ReturnTime(hass, entry)])


class ReturnTime(HomeEntity, DateTimeEntity):
    def __init__(self, hass: HomeAssistant, entry: RoomConfigEntry) -> None:
        super().__init__(hass, entry, "return_time")

    @property
    def native_value(self) -> datetime | None:
        at = self.home.return_at
        return None if at is None else dt_util.utc_from_timestamp(at)

    async def async_set_value(self, value: datetime) -> None:
        try:
            self.home.set_return(value.timestamp())
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="return_passed") from err
