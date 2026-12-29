"""Reading the next scheduled change from HACS Scheduler switches and schedule helpers.

HACS Scheduler (`switch.schedule_*`): attribute `next_trigger` (ISO time of the next slot) and
`actions` (list of service calls, one per slot, the next one first or in `next_slot` order).
The attribute names are assumptions checked on a real install (design.md §6, task 1.1).
Home Assistant `schedule.*` helper: on/off state with a `next_event` attribute.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util

SCHEDULER_SWITCH_PREFIX = "switch.schedule_"
HELPER_DOMAIN = "schedule"


@dataclass(frozen=True)
class NextChange:
    entity_id: str
    at: float  # UTC timestamp
    preset: str | None
    temperature: float | None
    helper: bool  # True for a schedule helper, False for a HACS Scheduler switch


def _parse_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    return dt_util.parse_datetime(str(value))


def _targets(action: dict[str, Any], climate_entity: str) -> bool:
    for key in ("entity_id", "target", "data", "service_data"):
        value = action.get(key)
        if value == climate_entity:
            return True
        if isinstance(value, list) and climate_entity in value:
            return True
        if isinstance(value, dict) and _targets(value, climate_entity):
            return True
    return False


def _action_target(action: dict[str, Any]) -> tuple[str | None, float | None]:
    service = str(action.get("service") or action.get("action") or "")
    data = action.get("service_data") or action.get("data") or {}
    if service.endswith("set_preset_mode"):
        return data.get("preset_mode"), None
    if service.endswith("set_temperature") and data.get("temperature") is not None:
        return None, float(data["temperature"])
    return None, None


def scheduler_acts_on(state: State, climate_entity: str) -> bool:
    return any(isinstance(a, dict) and _targets(a, climate_entity) for a in state.attributes.get("actions") or [])


def trigger_time(state: State | None) -> float | None:
    """When an enabled HACS Scheduler switch acts next."""
    when = _parse_time(state.attributes.get("next_trigger")) if state is not None and state.state != "off" else None
    return None if when is None else when.timestamp()


def makes_call(state: State | None, climate_entity: str, change: dict[str, Any]) -> bool:
    """One of the schedule's actions sets exactly this preset, temperature or mode on the thermostat."""
    for action in (state.attributes.get("actions") or []) if state is not None else []:
        if isinstance(action, dict) and _targets(action, climate_entity):
            data = action.get("service_data") or action.get("data") or {}
            if all(data.get(key) == value for key, value in change.items()):
                return True
    return False


def find_schedulers(hass: HomeAssistant, climate_entity: str | None) -> list[str]:
    """HACS Scheduler switches with an action on the room's thermostat."""
    if not climate_entity:
        return []
    return sorted(
        s.entity_id
        for s in hass.states.async_all("switch")
        if s.entity_id.startswith(SCHEDULER_SWITCH_PREFIX) and scheduler_acts_on(s, climate_entity)
    )


def next_change(
    hass: HomeAssistant,
    entity_ids: list[str],
    climate_entity: str | None,
    helper_on: str,
    helper_off: str,
) -> NextChange | None:
    """The earliest upcoming change among the schedulers."""
    found: list[NextChange] = []
    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        if state is None:
            continue
        if entity_id.startswith(f"{HELPER_DOMAIN}."):
            when = _parse_time(state.attributes.get("next_event"))
            if when is None:
                continue
            preset = helper_off if state.state == "on" else helper_on
            found.append(NextChange(entity_id, when.timestamp(), preset, None, True))
            continue
        if state.state != "on":
            continue  # a disabled schedule
        when = _parse_time(state.attributes.get("next_trigger"))
        actions = [a for a in state.attributes.get("actions") or [] if isinstance(a, dict)]
        if when is None or not actions:
            continue
        index = state.attributes.get("next_slot")
        ordered = actions[index:] + actions[:index] if isinstance(index, int) and 0 <= index < len(actions) else actions
        action = next((a for a in ordered if climate_entity is None or _targets(a, climate_entity)), None)
        if action is None:
            continue
        preset, temperature = _action_target(action)
        if preset is None and temperature is None:
            continue
        found.append(NextChange(entity_id, when.timestamp(), preset, temperature, False))
    return min(found, key=lambda c: c.at) if found else None


def action_of(hass: HomeAssistant, change: NextChange) -> dict[str, Any] | None:
    """The raw action of a Scheduler change (for applying it ourselves)."""
    state = hass.states.get(change.entity_id)
    if state is None:
        return None
    for action in state.attributes.get("actions") or []:
        if isinstance(action, dict) and _action_target(action) == (change.preset, change.temperature):
            return action
    return None
