"""Away for the whole home: one state for all rooms, with an optional return time.

Away overrules presets, targets and schedules. The rooms ask for `away` and `return_at`, and preheat to the
return time by themselves. Ends at the return time, when switched off, or when a room thermostat is changed."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, STORAGE_VERSION

if TYPE_CHECKING:
    from .room import RoomController


class HomeAway:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.away = False
        self.return_at: float | None = None  # may be set before away is switched on
        self.rooms: list[RoomController] = []
        self._store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.home")
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self.away = bool(stored.get("away", False))
        self.return_at = stored.get("return_at")
        if self.return_at is not None and self.return_at <= dt_util.utcnow().timestamp():
            self.away, self.return_at = False, None  # over while Home Assistant was off; the rooms see it when they start

    @callback
    def start(self, return_at: float | None = None) -> None:
        """Away from now; without a return time until somebody ends it. While away it changes the return time."""
        self._check(return_at)
        changed = self.away and return_at != self.return_at
        self.away, self.return_at = True, return_at
        for room in list(self.rooms):
            if changed:
                room.away_time_changed()
            else:
                room.enter_away()
        self._changed()

    @callback
    def set_return(self, return_at: float) -> None:
        """The return time alone: for the running away, or for the next one."""
        if self.away:
            self.start(return_at)
            return
        self._check(return_at)
        self.return_at = return_at
        self._changed()

    @callback
    def end(self, reason: str, *, returned: bool = False) -> None:
        if not self.away:
            return
        self.away, self.return_at = False, None
        for room in list(self.rooms):
            room.leave_away(reason, returned=returned)
        self._changed()

    @callback
    def tick(self, now: float) -> None:
        """Called every minute by the rooms."""
        if self.return_at is None or now < self.return_at:
            return
        if self.away:
            self.end("return time", returned=True)
        else:
            self.return_at = None  # chosen, but away was never switched on
            self._changed()

    @staticmethod
    def _check(return_at: float | None) -> None:
        if return_at is not None and return_at <= dt_util.utcnow().timestamp():
            raise ValueError("the return time has passed")

    @callback
    def add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    def _changed(self) -> None:
        self.hass.async_create_task(self._store.async_save(self.as_dict()))
        for update in list(self._listeners):
            update()

    def as_dict(self) -> dict[str, Any]:
        return {"away": self.away, "return_at": self.return_at}


def home_of(hass: HomeAssistant) -> HomeAway:
    key = f"{DOMAIN}_home"
    if key not in hass.data:
        hass.data[key] = HomeAway(hass)
    return hass.data[key]
