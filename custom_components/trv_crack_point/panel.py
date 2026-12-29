"""The status page in the sidebar: every TRV by room, away for the whole home, and the rooms' schedules.

The page asks for `status` every few seconds while it is open; nothing runs when nobody looks at it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import CONF_ROOM_SENSOR, DOMAIN, ISSUE_NO_FLOW, STATUS_BOUND
from .core.week import checked_week
from .discovery import device_of
from .home import home_of
from .room import RoomController
from .trv import TrvController

URL_PATH = "sonoff-adaptive-trv"
ELEMENT = "sonoff-adaptive-trv-panel"
TITLE = "TRV status"
ICON = "mdi:radiator"
FILE = "status-panel.js"
LOG_LINES = 40
LOW_BATTERY = 15


@callback
def register_command(hass: HomeAssistant) -> None:
    for command in (ws_status, ws_away, ws_schedule):
        websocket_api.async_register_command(hass, command)


async def add_panel(hass: HomeAssistant) -> None:
    """Put the page in the sidebar, once. Home Assistant without its web interface has none."""
    if "frontend" not in hass.config.components:
        return
    from homeassistant.components import frontend, panel_custom
    from homeassistant.components.http import StaticPathConfig

    data = hass.data.setdefault(f"{DOMAIN}_panel", {})
    if data.get("shown"):
        return
    data["shown"] = True
    url = f"/{DOMAIN}_static"
    if not data.get("served"):  # paths cannot be taken away again
        data["served"] = True
        await hass.http.async_register_static_paths(
            [StaticPathConfig(url, str(Path(__file__).parent / "frontend"), cache_headers=False)]
        )
    version = (await async_get_integration(hass, DOMAIN)).version
    frontend.async_remove_panel(hass, URL_PATH, warn_if_unknown=False)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=URL_PATH,
        webcomponent_name=ELEMENT,
        sidebar_title=TITLE,
        sidebar_icon=ICON,
        module_url=f"{url}/{FILE}?v={version}",
    )


@callback
def remove_panel(hass: HomeAssistant) -> None:
    data = hass.data.get(f"{DOMAIN}_panel", {})
    if data.pop("shown", False):
        from homeassistant.components import frontend

        frontend.async_remove_panel(hass, URL_PATH, warn_if_unknown=False)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/status"})
@callback
def ws_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    connection.send_result(msg["id"], status(hass))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/away",
        vol.Required("away"): bool,
        vol.Optional("return_at"): vol.Any(None, vol.Coerce(float)),
    }
)
@callback
def ws_away(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Away on, with a return time or without, or off. For everyone who may control all the thermostats."""
    for room in _rooms(hass):
        if not connection.user.permissions.check_entity(room.climate_entity_id or "", POLICY_CONTROL):
            raise Unauthorized
    home = home_of(hass)
    if not msg["away"]:
        home.end("switched off")
    else:
        try:
            home.start(msg.get("return_at"))
        except ValueError as err:
            connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
            return
    connection.send_result(msg["id"], status(hass))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/schedule",
        vol.Required("rooms"): [str],
        vol.Optional("days"): list,
        vol.Optional("on"): bool,
    }
)
@websocket_api.require_admin
@callback
def ws_schedule(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Give rooms a week, or switch their schedule on or off."""
    try:
        days = checked_week(msg["days"]) if "days" in msg else None
    except ValueError as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    for room in _rooms(hass):
        if room.entry.entry_id in msg["rooms"]:
            room.set_week(days, msg.get("on"))
    connection.send_result(msg["id"], status(hass))


def _rooms(hass: HomeAssistant) -> list[RoomController]:
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if isinstance(entry.runtime_data, RoomController)
    ]


def status(hass: HomeAssistant) -> dict[str, Any]:
    rooms = _rooms(hass)
    rooms.sort(key=lambda r: r.entry.title.casefold())
    log = [
        {"at": line["t"], "room": room.entry.title, "source": line.get("source"), "message": line["message"]}
        for room in rooms
        for line in room.roomlog.lines
        if line["kind"] == "event"
    ]
    log.sort(key=lambda line: line["at"], reverse=True)
    return {
        "home": {**home_of(hass).as_dict(), "outdoor": _outdoor(rooms)},
        "rooms": [_room(hass, room) for room in rooms],
        "log": log[:LOG_LINES],
    }


def _outdoor(rooms: list[RoomController]) -> dict[str, Any] | None:
    """Outdoor temperature now and later; the source is the same for every room."""
    for room in rooms:
        if room.outdoor_reading is not None:
            later = room.outdoor_later(dt_util.utcnow().timestamp())
            return {
                "now": round(room.outdoor_reading, 1),
                "hours": later[0] if later else None,
                "later": round(later[1], 1) if later else None,
            }
    return None


def _room(hass: HomeAssistant, room: RoomController) -> dict[str, Any]:
    trvs = sorted(room.trvs.values(), key=lambda t: t.name.casefold())
    slope, slope_source = room.model.slope(room.room_temperature, room.outdoor, room.preheat_settings)
    return {
        "id": room.entry.entry_id,
        "name": room.entry.title,
        "climate": room.climate_entity_id,
        "device": device_of(hass, room.climate_entity_id),
        "sensor": room.options[CONF_ROOM_SENSOR],
        "parts": room.regulator.parts() if room.regulating else None,
        "preheating_on": room.preheat_enabled,
        "preheat_start": room.next_preheat_start,
        "preheat_model": {
            "slope": round(slope, 2),
            "learned": slope_source != "default",
            "dead": round(room.model.dead_min(room.preheat_settings)),
            "cycles": len(room.model.used),
        },
        "temperature": room.room_temperature,
        "target": room.target,
        "preset": room.preset,
        "mode": room.hvac_mode,
        "demand": None if room.demand is None else round(room.demand),
        "window": room.window.open,
        "preheat": room.plan.active,
        "sun": room.sun_lowering >= 1,
        "boost_until": room.boost_until,
        "week": {"on": room.week_on, "days": room.week, "from_ha": bool(room.ha_schedules)},
        "next": None if room.next is None else {"at": room.next.at, "preset": room.next.preset, "target": room.next_target},
        "sensor_missing": room.room_temperature is None,
        "trvs": [_trv(hass, trv) for trv in trvs],
    }


def _trv(hass: HomeAssistant, trv: TrvController) -> dict[str, Any]:
    registry = er.async_get(hass)
    entity = lambda key, domain="sensor": registry.async_get_entity_id(domain, DOMAIN, f"{trv.key}_{key}")  # noqa: E731
    cal = trv.calibration if trv.calibration is not None and trv.calibration.active else None
    before = cal.step_start_temp if cal is not None and cal.step_start_temp is not None else trv.moved_temp
    battery = _battery(hass, registry, trv.trv)
    band = trv.band
    problems = []
    if not trv.trv_available:
        problems.append("unavailable")
    if battery is not None and battery <= LOW_BATTERY:
        problems.append("battery")
    if trv.reading.external:
        problems.append("external")
    if trv.has_issue(ISSUE_NO_FLOW):
        problems.append("no_flow")
    if trv.status == STATUS_BOUND:
        problems.append("bound")
    return {
        "id": trv.key,
        "name": trv.name,
        "entity": entity("learning_status") or trv.trv,
        "temperature_entity": entity("onboard_temperature"),
        "opening_entity": entity("applied_opening"),
        "opening": trv.applied,
        "crack": trv.learner.crack,
        "calibrated": trv.learner.calibrated,
        "closed": band.closed,
        "full": band.full,
        "before": before,
        "now": trv.reading.raw,
        "since": cal.step_start if cal is not None else trv.moved_at,
        "limit": trv.limit,
        "limit_entity": entity("onboard_limit", "number"),
        "crack_entity": entity("crack_point", "number"),
        "range_entity": entity("valve_range", "number"),
        "device": device_of(hass, entity("learning_status")),
        "trv_device": device_of(hass, trv.trv),
        "moves": trv.moves.summary(dt_util.now().date().isoformat()),
        "last_stroke": trv.exercise.last_stroke_at,
        "status": trv.status,
        "hand": trv.hand,
        "reason": trv.status_attributes()["reason"],
        "battery": battery,
        "problems": problems,
        "calibration": None if cal is None else _calibration(cal),
    }


def _calibration(cal) -> dict[str, Any]:
    cooling = cal.phase == "settling"
    st = cal.settings
    return {
        "phase": cal.phase,
        "opening": cal.opening,
        "start": cal.start_opening,
        "max": cal.max_opening,
        "waiting": cal.waiting_since is not None,
        "step_start": cal.step_start,
        # Cooling usually ends earlier; a hold ends earlier with flow and a little later in the middle of a rise.
        "step_end": cal.step_start + (st.settle_time_s if cooling else st.hold_time_s),
        "flow_at": cal.flow_at,
    }


def _battery(hass: HomeAssistant, registry: er.EntityRegistry, climate: str) -> int | None:
    trv = registry.async_get(climate)
    if trv is None or trv.device_id is None:
        return None
    for entry in er.async_entries_for_device(registry, trv.device_id):
        if entry.domain == "sensor" and (entry.device_class or entry.original_device_class) == "battery":
            state = hass.states.get(entry.entity_id)
            try:
                return round(float(state.state)) if state is not None else None
            except ValueError:
                return None
    return None
