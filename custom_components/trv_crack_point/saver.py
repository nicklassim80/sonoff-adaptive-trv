"""Saving state with few disk writes (SD cards wear out).

Things that must survive a power cut (settings, calibration, learned values) are written after a
few seconds. Everything that changes all the time (log, integral, samples, counters) is written at
most once an hour. Home Assistant writes pending data when it stops, so only a power cut can lose
the last hour of the latter.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import SAVE_ROUTINE_S, SAVE_SOON_S, STORAGE_VERSION


class Saver:
    def __init__(self, hass: HomeAssistant, key: str, data: Callable[[], dict[str, Any]]) -> None:
        self._hass = hass
        self._store: Store = Store(hass, STORAGE_VERSION, key)
        self._data = data
        self._due: float | None = None  # loop time of the pending write

    async def load(self) -> dict[str, Any] | None:
        return await self._store.async_load()

    def soon(self) -> None:
        self._schedule(SAVE_SOON_S)

    def routine(self) -> None:
        self._schedule(SAVE_ROUTINE_S)

    def _schedule(self, delay: float) -> None:
        """Keep the earliest pending write: Store would let every later call postpone it."""
        due = self._hass.loop.time() + delay
        if self._due is not None and self._due <= due:
            return
        self._due = due
        self._store.async_delay_save(self._collect, delay)

    def _collect(self) -> dict[str, Any]:
        self._due = None
        return self._data()

    async def save_now(self) -> None:
        self._due = None
        await self._store.async_save(self._data())

    async def remove(self) -> None:
        self._due = None
        await self._store.async_remove()
