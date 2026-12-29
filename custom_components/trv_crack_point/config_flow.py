"""Config flow: one entry per room. Options: basic settings, expert settings, add / remove TRV."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.weather import WeatherEntityFeature
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import selector
from homeassistant.util import slugify

from .const import (
    BASIC_DEFAULTS,
    CONF_CLOSING,
    CONF_CRACK,
    CONF_HELPER_OFF_PRESET,
    CONF_HELPER_ON_PRESET,
    CONF_KIND,
    CONF_LIMIT,
    CONF_NAME,
    CONF_OPENING,
    CONF_OUTDOOR_SENSOR,
    CONF_PREHEAT_ON,
    CONF_ROOM_SENSOR,
    CONF_SCHEDULERS,
    CONF_SUN_ON,
    CONF_TRV,
    CONF_TRVS,
    CONF_USE_OUTDOOR,
    CONF_WEATHER,
    CONFIG_MINOR_VERSION,
    CONFIG_VERSION,
    CONF_FROST_C,
    DEFAULT_FROST_C,
    DEFAULT_LIMIT,
    DOMAIN,
    EXPERT_DEFAULTS,
    EXPERT_OPTIONAL,
    EXPERT_SECTIONS,
    GLOBAL_DEFAULTS,
    PRESET_DEFAULTS,
    GLOBAL_SECTIONS,
    KIND_GLOBAL,
    PRESETS,
)
from .discovery import discover, entity_name
from .room import global_entry, global_limit, own_limit, trv_key
from .schedulers import find_schedulers

CONF_RESET_DEFAULTS = "reset_defaults"
CONF_RESET_PREHEAT = "reset_preheat_learning"
CONF_REMOVE = "remove"


def _num(min_v: float, max_v: float, step: float, unit: str | None = None) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(min=min_v, max=max_v, step=step, mode=selector.NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


FROST_SELECTOR = _num(3, 12, 0.5, "°C")
LIMIT_SELECTOR = _num(20, 60, 0.5, "°C")
CRACK_SELECTOR = _num(0, 99, 1, "%")
TEMP_SELECTOR = _num(5, 30, 0.5, "°C")
TRV_SELECTOR = selector.EntitySelector(selector.EntitySelectorConfig(domain="climate"))
TRVS_SELECTOR = selector.EntitySelector(selector.EntitySelectorConfig(domain="climate", multiple=True))
TEMP_SENSOR = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class="temperature"))
OUTDOOR_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(
        filter=[{"domain": "weather"}, {"domain": "sensor", "device_class": "temperature"}]
    )
)
NUMBER_SELECTOR = selector.EntitySelector(selector.EntitySelectorConfig(domain="number"))
SCHEDULERS_SELECTOR = selector.EntitySelector(selector.EntitySelectorConfig(domain=["switch", "schedule"], multiple=True))
PRESET_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(options=PRESETS, translation_key="preset", mode=selector.SelectSelectorMode.DROPDOWN)
)

# Selectors of the expert sections and the global sections.
EXPERT_SELECTORS: dict[str, Any] = {
    "closed_offset": _num(0, 10, 1, "%"),
    "open_span": _num(0, 60, 1, "%"),
    "range_max": _num(1, 60, 1, "%"),
    "range_gain": _num(0.1, 5, 0.1, "K"),
    "hysteresis": _num(0, 30, 1, "%"),
    "min_move_minutes": _num(0, 240, 1, "min"),
    "hold_minutes": _num(5, 180, 1, "min"),
    "settle_minutes": _num(10, 600, 5, "min"),
    "flow_threshold": _num(0.1, 10, 0.1, "K"),
    "no_flow_threshold": _num(0, 5, 0.1, "K"),
    "leak_margin": _num(0.5, 10, 0.1, "K"),
    "room_tolerance": _num(0, 2, 0.1, "K"),
    "required_evidence": _num(1, 10, 1),
    "cooldown_hours": _num(1, 168, 1, "h"),
    "learning_range": _num(1, 10, 1, "%"),
    "search_start": _num(0, 90, 1, "%"),
    "search_max": _num(5, 99, 1, "%"),
    "limit_margin": _num(0.5, 10, 0.5, "K"),
    "limit_settle_minutes": _num(10, 180, 5, "min"),
    "resting_difference_override": _num(-10, 10, 0.1, "K"),
    "heat_source_entity": selector.EntitySelector(selector.EntitySelectorConfig()),
    "cycle_minutes": _num(1, 30, 1, "min"),
    "deadband": _num(0, 1, 0.05, "K"),
    "kp": _num(0, 200, 1, "%/K"),
    "ki": _num(0, 100, 0.5, "%/(K·h)"),
    "ko": _num(0, 10, 0.1, "%/K"),
    "forecast_hours": _num(0, 12, 1, "h"),
    "fallback_demand": _num(0, 100, 1, "%"),
    "window_detection": selector.BooleanSelector(),
    "window_drop": _num(0.3, 5, 0.1, "K"),
    "window_period": _num(2, 60, 1, "min"),
    "window_pause": _num(5, 240, 5, "min"),
    "window_rise": _num(0, 3, 0.1, "K"),
    "sun_lowering": selector.BooleanSelector(),
    "sun_hours": _num(1, 6, 1, "h"),
    "sun_reduction": _num(5, 100, 5, "%"),
    "sun_below": _num(0, 3, 0.5, "K"),
    "default_slope": _num(0.1, 10, 0.1, "°C/h"),
    "default_dead_time": _num(0, 120, 1, "min"),
    "preheat_margin": _num(0, 60, 1, "min"),
    "min_anticipation": _num(0, 120, 1, "min"),
    "max_anticipation": _num(30, 720, 10, "min"),
    "retention_days": _num(3, 120, 1, "d"),
    "replan_delta": _num(5, 120, 1, "min"),
    "boost_minutes": _num(5, 240, 5, "min"),
    "boost_rise": _num(0.5, 5, 0.5, "K"),
    "exercise_time": selector.TimeSelector(),
    "exercise_outdoor_threshold": _num(-10, 25, 0.5, "°C"),
    "daily_exercise": selector.BooleanSelector(),
    "retry_minutes": _num(1, 60, 1, "min"),
    "recalibration_delay_seconds": _num(0, 300, 1, "s"),
}


def rooms_of(hass: HomeAssistant, exclude: str | None = None) -> dict[str, str]:
    """TRV climate entity -> name of the room it belongs to."""
    owners: dict[str, str] = {}
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id == exclude or entry.version < CONFIG_VERSION or entry.data.get(CONF_KIND) == KIND_GLOBAL:
            continue
        for cfg in entry.options.get(CONF_TRVS, []):
            owners[cfg[CONF_TRV]] = entry.title
    return owners


def _global_schema(options: dict[str, Any]) -> vol.Schema:
    current = {**PRESET_DEFAULTS, **GLOBAL_DEFAULTS, **options}
    return vol.Schema(
        {
            vol.Optional(key, description={"suggested_value": current.get(key)}): OUTDOOR_SELECTOR
            for key in (CONF_OUTDOOR_SENSOR, CONF_WEATHER)
        }
        | {vol.Required(key, default=current[key]): TEMP_SELECTOR for key in PRESET_DEFAULTS}
        | {vol.Required(CONF_FROST_C, default=current.get(CONF_FROST_C, DEFAULT_FROST_C)): FROST_SELECTOR}
        | {vol.Required(CONF_LIMIT, default=current.get(CONF_LIMIT, DEFAULT_LIMIT)): LIMIT_SELECTOR}
        | {
            vol.Required(name): section(
                vol.Schema({vol.Required(k, default=current[k]): EXPERT_SELECTORS[k] for k in defaults}),
                {"collapsed": True},
            )
            for name, defaults in GLOBAL_SECTIONS.items()
        }
    )


def _global_options(user_input: dict[str, Any]) -> dict[str, Any]:
    keys = (CONF_OUTDOOR_SENSOR, CONF_WEATHER, *PRESET_DEFAULTS, CONF_FROST_C, CONF_LIMIT)
    options = {k: user_input[k] for k in keys if user_input.get(k)}
    for name in GLOBAL_SECTIONS:
        options.update(user_input.get(name) or {})
    return options


def _global_errors(hass: HomeAssistant, user_input: dict[str, Any]) -> dict[str, str]:
    ahead = user_input.get(CONF_WEATHER) or ""
    now = user_input.get(CONF_OUTDOOR_SENSOR) or ""
    if ahead.startswith("weather."):
        return {CONF_WEATHER: "no_hourly_forecast"} if _not_hourly(hass, ahead) else {}
    if ahead and not now:
        return {CONF_OUTDOOR_SENSOR: "outdoor_now_missing"}
    if (user_input.get("sun") or {}).get(CONF_SUN_ON) and (not now.startswith("weather.") or _not_hourly(hass, now)):
        return {CONF_WEATHER: "sun_needs_weather"}
    return {}


def _not_hourly(hass: HomeAssistant, weather: str) -> bool:
    state = hass.states.get(weather)
    features = 0 if state is None else state.attributes.get("supported_features", 0)
    return state is not None and not features & WeatherEntityFeature.FORECAST_HOURLY


class _TrvSteps:
    """Shared per-TRV steps: limit and optional crack point, entity discovery, manual pick."""

    hass: HomeAssistant
    _pending: list[str]
    _current: dict[str, Any]
    _done: list[dict[str, Any]]

    def _check_trv(self, trv: str, exclude: str | None) -> tuple[str | None, dict[str, str]]:
        owner = rooms_of(self.hass, exclude).get(trv)
        if owner is not None:
            return "in_other_room", {"trv": entity_name(self.hass, trv), "room": owner}
        found = discover(self.hass, trv)
        for entity, error in ((found.opening, "opening_disabled"), (found.closing, "closing_disabled")):
            if entity and entity in found.disabled:
                return error, {"trv": entity_name(self.hass, trv), "entity": entity}
        return None, {}

    async def _next_trv(self) -> ConfigFlowResult:
        if not self._pending:
            return await self._trvs_done()
        trv = self._pending[0]
        self._current = {CONF_TRV: trv, **discover(self.hass, trv).entities()}
        return await self.async_step_trv()

    async def async_step_trv(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        trv = self._current[CONF_TRV]
        missing = not self._current.get(CONF_OPENING) or not self._current.get(CONF_CLOSING)
        if user_input is not None:
            self._current = own_limit(self.hass, self._current, user_input.get(CONF_LIMIT))
            if user_input.get(CONF_CRACK) is not None:
                self._current[CONF_CRACK] = int(user_input[CONF_CRACK])
            if missing:
                self._current[CONF_OPENING] = user_input[CONF_OPENING]
                self._current[CONF_CLOSING] = user_input[CONF_CLOSING]
            self._done.append(self._current)
            self._pending.pop(0)
            return await self._next_trv()
        fields: dict[Any, Any] = {
            vol.Optional(CONF_LIMIT): LIMIT_SELECTOR,
            vol.Optional(CONF_CRACK): CRACK_SELECTOR,
        }
        if missing:
            fields[vol.Required(CONF_OPENING, default=self._current.get(CONF_OPENING) or vol.UNDEFINED)] = NUMBER_SELECTOR
            fields[vol.Required(CONF_CLOSING, default=self._current.get(CONF_CLOSING) or vol.UNDEFINED)] = NUMBER_SELECTOR
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="trv",
            data_schema=vol.Schema(fields),
            description_placeholders={"trv": entity_name(self.hass, trv), "limit": f"{global_limit(self.hass):g}"},
        )

    async def _trvs_done(self) -> ConfigFlowResult:
        raise NotImplementedError


class RoomConfigFlow(_TrvSteps, ConfigFlow, domain=DOMAIN):
    VERSION = CONFIG_VERSION
    MINOR_VERSION = CONFIG_MINOR_VERSION

    def __init__(self) -> None:
        self._room: dict[str, Any] = {}
        self._pending = []
        self._current = {}
        self._done = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return RoomOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Global settings are offered until they exist; after that, adding goes straight to a room."""
        if any(e.data.get(CONF_KIND) == KIND_GLOBAL for e in self._async_current_entries()):
            return await self.async_step_room()
        return self.async_show_menu(step_id="user", menu_options=["global_settings", "room"])

    async def async_step_global_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The one global settings entry: the outdoor sensor and weather shared by all rooms."""
        await self.async_set_unique_id(KIND_GLOBAL)
        self._abort_if_unique_id_configured()
        errors = _global_errors(self.hass, user_input or {})
        if user_input is not None and not errors:
            return self.async_create_entry(
                title="Global settings", data={CONF_KIND: KIND_GLOBAL}, options=_global_options(user_input)
            )
        return self.async_show_form(
            step_id="global_settings", data_schema=_global_schema(_global_options(user_input or {})), errors=errors
        )

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            trvs = list(dict.fromkeys(user_input.get(CONF_TRVS) or []))
            if not trvs:
                errors[CONF_TRVS] = "no_trv"
            for trv in trvs:
                error, placeholders = self._check_trv(trv, None)
                if error:
                    errors["base"] = error
                    break
            if not errors:
                self._room = {
                    CONF_NAME: user_input[CONF_NAME].strip(),
                    CONF_ROOM_SENSOR: user_input[CONF_ROOM_SENSOR],
                    CONF_USE_OUTDOOR: bool(user_input.get(CONF_USE_OUTDOOR, True)),
                }
                self._pending = trvs
                return await self._next_trv()
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(CONF_ROOM_SENSOR): TEMP_SENSOR,
                vol.Required(CONF_TRVS): TRVS_SELECTOR,
                vol.Required(CONF_USE_OUTDOOR, default=True): selector.BooleanSelector(),
            }
        )
        if user_input is not None:
            schema = self.add_suggested_values_to_schema(schema, user_input)
        return self.async_show_form(
            step_id="room", data_schema=schema, errors=errors, description_placeholders=placeholders
        )

    async def _trvs_done(self) -> ConfigFlowResult:
        name = self._room[CONF_NAME]
        options: dict[str, Any] = {
            CONF_ROOM_SENSOR: self._room[CONF_ROOM_SENSOR],
            CONF_TRVS: self._done,
            CONF_SCHEDULERS: [],
            **BASIC_DEFAULTS,
        }
        options[CONF_USE_OUTDOOR] = self._room[CONF_USE_OUTDOOR]
        return self.async_create_entry(
            title=name,
            data={CONF_NAME: name},
            options=options,
            description="created",
            description_placeholders={"thermostat": f"climate.{slugify(name)}"},
        )


class RoomOptionsFlow(_TrvSteps, OptionsFlow):
    def __init__(self) -> None:
        self._pending = []
        self._current = {}
        self._done = []

    @property
    def _options(self) -> dict[str, Any]:
        return dict(self.config_entry.options)

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self.config_entry.data.get(CONF_KIND) == KIND_GLOBAL:
            return await self.async_step_global_settings()
        return self.async_show_menu(step_id="init", menu_options=["basic", "expert", "add_trv", "remove_trv"])

    async def async_step_global_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = _global_errors(self.hass, user_input or {})
        if user_input is not None and not errors:
            return self.async_create_entry(data=_global_options(user_input))
        current = self._options if user_input is None else _global_options(user_input)
        return self.async_show_form(step_id="global_settings", data_schema=_global_schema(current), errors=errors)

    # ---------------------------------------------------------------- basic

    async def async_step_basic(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = self._options
        trvs = [dict(c) for c in options.get(CONF_TRVS, [])]
        if user_input is not None:
            trvs = [own_limit(self.hass, cfg, user_input.pop(cfg[CONF_TRV], None)) for cfg in trvs]
            kept = {k: v for k, v in options.items() if k not in PRESET_DEFAULTS}  # an emptied one follows the global
            new = {**kept, **user_input, CONF_TRVS: trvs}
            new[CONF_SCHEDULERS] = list(user_input.get(CONF_SCHEDULERS) or [])
            return self.async_create_entry(data=new)

        current = {**BASIC_DEFAULTS, **options}
        schedulers = options.get(CONF_SCHEDULERS) or []
        if not schedulers:
            room = self.config_entry.runtime_data
            schedulers = find_schedulers(self.hass, room.climate_entity_id if room else None)
        fields: dict[Any, Any] = {
            vol.Required(CONF_ROOM_SENSOR, default=current[CONF_ROOM_SENSOR]): TEMP_SENSOR,
            vol.Required(CONF_USE_OUTDOOR, default=current[CONF_USE_OUTDOOR]): selector.BooleanSelector(),
            **{
                vol.Optional(key, description={"suggested_value": options.get(key)}): TEMP_SELECTOR
                for key in PRESET_DEFAULTS
            },
            vol.Optional(CONF_SCHEDULERS, description={"suggested_value": schedulers}): SCHEDULERS_SELECTOR,
            vol.Required(CONF_HELPER_ON_PRESET, default=current[CONF_HELPER_ON_PRESET]): PRESET_SELECTOR,
            vol.Required(CONF_HELPER_OFF_PRESET, default=current[CONF_HELPER_OFF_PRESET]): PRESET_SELECTOR,
            vol.Required(CONF_PREHEAT_ON, default=current[CONF_PREHEAT_ON]): selector.BooleanSelector(),
        }
        for cfg in trvs:
            fields[vol.Optional(cfg[CONF_TRV], description={"suggested_value": cfg.get(CONF_LIMIT)})] = LIMIT_SELECTOR
        glob = global_entry(self.hass)
        shared = {**PRESET_DEFAULTS, **(glob.options if glob else {})}
        return self.async_show_form(
            step_id="basic",
            data_schema=vol.Schema(fields),
            description_placeholders={
                **{key: f"{shared[key]:g}" for key in PRESET_DEFAULTS},
                "limit": f"{global_limit(self.hass):g}",
            },
        )

    # ---------------------------------------------------------------- expert

    async def async_step_expert(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = self._options
        if user_input is not None:
            new = dict(options)
            if user_input.get(CONF_RESET_DEFAULTS):
                for key in (*EXPERT_DEFAULTS, *(k for keys in EXPERT_OPTIONAL.values() for k in keys)):
                    new.pop(key, None)
            else:
                for name in EXPERT_SECTIONS:
                    values = dict(user_input.get(name) or {})
                    for key in EXPERT_OPTIONAL.get(name, []):
                        if values.get(key) in (None, ""):
                            values.pop(key, None)
                            new.pop(key, None)
                    new.update(values)
            if user_input.get(CONF_RESET_PREHEAT) and self.config_entry.runtime_data is not None:
                self.config_entry.runtime_data.reset_preheat_learning()
            return self.async_create_entry(data=new)

        current = {**EXPERT_DEFAULTS, **options}
        fields: dict[Any, Any] = {
            vol.Optional(CONF_RESET_DEFAULTS, default=False): selector.BooleanSelector(),
            vol.Optional(CONF_RESET_PREHEAT, default=False): selector.BooleanSelector(),
        }
        for name, defaults in EXPERT_SECTIONS.items():
            inner: dict[Any, Any] = {
                vol.Required(key, default=current[key]): EXPERT_SELECTORS[key] for key in defaults
            }
            for key in EXPERT_OPTIONAL.get(name, []):
                value = current.get(key)
                desc = {"suggested_value": value} if value is not None else None
                inner[vol.Optional(key, description=desc)] = EXPERT_SELECTORS[key]
            fields[vol.Required(name)] = section(vol.Schema(inner), {"collapsed": True})
        return self.async_show_form(step_id="expert", data_schema=vol.Schema(fields))

    # ---------------------------------------------------------------- add / remove TRV

    async def async_step_add_trv(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            trv = user_input[CONF_TRV]
            if trv in [c[CONF_TRV] for c in self._options.get(CONF_TRVS, [])]:
                errors["base"] = "already_in_room"
            else:
                error, placeholders = self._check_trv(trv, self.config_entry.entry_id)
                if error:
                    errors["base"] = error
            if not errors:
                self._pending = [trv]
                return await self._next_trv()
        return self.async_show_form(
            step_id="add_trv",
            data_schema=vol.Schema({vol.Required(CONF_TRV): TRV_SELECTOR}),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _trvs_done(self) -> ConfigFlowResult:
        options = self._options
        options[CONF_TRVS] = [*options.get(CONF_TRVS, []), *self._done]
        return self.async_create_entry(data=options)

    async def async_step_remove_trv(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = self._options
        trvs = options.get(CONF_TRVS, [])
        if user_input is not None:
            remove = user_input[CONF_REMOVE]
            options[CONF_TRVS] = [c for c in trvs if c[CONF_TRV] != remove]
            registry = dr.async_get(self.hass)
            device = registry.async_get_device(identifiers={(DOMAIN, trv_key(self.config_entry.entry_id, remove))})
            if device is not None:
                registry.async_update_device(device.id, remove_config_entry_id=self.config_entry.entry_id)
            return self.async_create_entry(data=options)
        if not trvs:
            return self.async_abort(reason="no_trvs")
        choices = [selector.SelectOptionDict(value=c[CONF_TRV], label=entity_name(self.hass, c[CONF_TRV])) for c in trvs]
        return self.async_show_form(
            step_id="remove_trv",
            data_schema=vol.Schema(
                {vol.Required(CONF_REMOVE): selector.SelectSelector(selector.SelectSelectorConfig(options=choices))}
            ),
        )

