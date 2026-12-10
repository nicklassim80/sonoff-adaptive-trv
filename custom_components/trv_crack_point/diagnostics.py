"""Diagnostics download: the room's 4-hour log, its settings and each TRV's learning state."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import RoomConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: RoomConfigEntry) -> dict[str, Any]:
    room = entry.runtime_data
    if room is None:
        return {"version": entry.version, "note": "entry from the VTherm version; delete it"}
    data = room.diagnostics()
    data["log"] = room.roomlog.to_dict()["lines"]
    return data
