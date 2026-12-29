"""Sonoff Adaptive TRV: a standalone room thermostat for Sonoff TRVZB valves on their crack point band."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_AWAY,
    CONF_COMFORT,
    CONF_ECO,
    CONF_LIMIT,
    CONF_TRV,
    CONF_KIND,
    CONF_TRVS,
    CONF_USE_OUTDOOR,
    CONFIG_MINOR_VERSION,
    CONFIG_VERSION,
    DOMAIN,
    GLOBAL_PLATFORMS,
    ISSUE_VTHERM_REMOVED,
    KIND_GLOBAL,
    PLATFORMS,
    PRESET_DEFAULTS,
    STORAGE_VERSION,
)
from .home import home_of
from .panel import add_panel, register_command, remove_panel
from .room import RoomController, own_limit, room_options, trv_key

type RoomConfigEntry = ConfigEntry[RoomController | None]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Options applied without a reload.
LIVE_KEYS = {CONF_COMFORT, CONF_ECO, CONF_AWAY, CONF_USE_OUTDOOR}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    register_command(hass)
    await home_of(hass).async_load()
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RoomConfigEntry) -> bool:
    if entry.version < CONFIG_VERSION:
        await _old_entry(hass, entry)
        entry.runtime_data = None
        return True
    if entry.data.get(CONF_KIND) == KIND_GLOBAL:
        entry.runtime_data = None
        entry.async_on_unload(entry.add_update_listener(_async_global_updated))
        await hass.config_entries.async_forward_entry_setups(entry, GLOBAL_PLATFORMS)
        return True
    room = RoomController(hass, entry)
    await room.async_start()
    entry.runtime_data = room
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    room.entities_added()
    await add_panel(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: RoomConfigEntry) -> bool:
    """Version 1 (VTherm mode) entries stay as they are: they load as a stub with a repair issue.

    2.1 stored the preset temperatures in every room. Those at the default follow the global settings from 2.2."""
    if entry.version == 2 and entry.minor_version < 2:
        options = {k: v for k, v in entry.options.items() if k not in PRESET_DEFAULTS or v != PRESET_DEFAULTS[k]}
        hass.config_entries.async_update_entry(entry, options=options, minor_version=CONFIG_MINOR_VERSION)
    return entry.version <= CONFIG_VERSION


async def async_unload_entry(hass: HomeAssistant, entry: RoomConfigEntry) -> bool:
    room = entry.runtime_data
    if entry.data.get(CONF_KIND) == KIND_GLOBAL:
        return await hass.config_entries.async_unload_platforms(entry, GLOBAL_PLATFORMS)
    if room is None:
        return True
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await room.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: RoomConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, f"{ISSUE_VTHERM_REMOVED}_{entry.entry_id}")
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.room_{entry.entry_id}").async_remove()
    for cfg in entry.options.get(CONF_TRVS, []):
        await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{trv_key(entry.entry_id, cfg[CONF_TRV])}").async_remove()
    if not any(e.options.get(CONF_TRVS) for e in hass.config_entries.async_entries(DOMAIN) if e is not entry):
        remove_panel(hass)


async def _async_global_updated(hass: HomeAssistant, entry: RoomConfigEntry) -> None:
    """The global settings changed: reload every room. A TRV limit equal to the global one follows it from now on."""
    for room_entry in hass.config_entries.async_entries(DOMAIN):
        trvs = room_entry.options.get(CONF_TRVS)
        if trvs:
            follow = [own_limit(hass, c, c.get(CONF_LIMIT)) for c in trvs]
            if follow != trvs:
                hass.config_entries.async_update_entry(room_entry, options={**room_entry.options, CONF_TRVS: follow})
        if room_entry.state is ConfigEntryState.LOADED and getattr(room_entry, "runtime_data", None) is not None:
            await hass.config_entries.async_reload(room_entry.entry_id)


async def _old_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """A VTherm-mode entry from version 1: no regulation, no entities, a repair issue."""
    stored = await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_load() or {}
    crack = (stored.get("learner") or {}).get("crack")
    if crack is None:
        crack = entry.options.get("expected_crack_point", entry.data.get("expected_crack_point"))
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"{ISSUE_VTHERM_REMOVED}_{entry.entry_id}",
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=ISSUE_VTHERM_REMOVED,
        translation_placeholders={"name": entry.title, "crack": str(crack) if crack is not None else "unknown"},
    )


def _limits_only(old: list, new: list) -> bool:
    strip = lambda items: [{k: v for k, v in c.items() if k != CONF_LIMIT} for c in items]  # noqa: E731
    return strip(old) == strip(new)


async def _async_options_updated(hass: HomeAssistant, entry: RoomConfigEntry) -> None:
    room = entry.runtime_data
    if room is None:
        return
    new = room_options(hass, entry)
    changed = {k for k in new.keys() | room.options.keys() if room.options.get(k) != new.get(k)}
    trvs_live = CONF_TRVS not in changed or _limits_only(room.options.get(CONF_TRVS, []), new.get(CONF_TRVS, []))
    if changed - {CONF_TRVS} <= LIVE_KEYS and trvs_live:
        room.apply_options()
        return
    await hass.config_entries.async_reload(entry.entry_id)
