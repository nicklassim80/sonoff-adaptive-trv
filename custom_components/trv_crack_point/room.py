"""Room runtime: thermostat state, PI regulation, frost protection, schedulers and preheat."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfTemperature
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from datetime import timedelta

from .const import (
    CONF_CRACK,
    CONF_CYCLE_MIN,
    CONF_DEADBAND_K,
    CONF_DEFAULT_DEAD_MIN,
    CONF_DEFAULT_SLOPE,
    CONF_FALLBACK_DEMAND,
    CONF_FORECAST_H,
    CONF_FROST_C,
    DEFAULT_FROST_C,
    DEFAULT_LIMIT,
    CONF_HELPER_OFF_PRESET,
    CONF_HELPER_ON_PRESET,
    CONF_KI,
    CONF_KO,
    CONF_KP,
    CONF_LIMIT,
    CONF_MARGIN_MIN,
    CONF_MAX_ANT_MIN,
    CONF_MIN_ANT_MIN,
    CONF_NAME,
    CONF_KIND,
    CONF_OUTDOOR_SENSOR,
    CONF_USE_OUTDOOR,
    CONF_WEATHER,
    KIND_GLOBAL,
    CONF_PREHEAT_ON,
    CONF_REPLAN_MIN,
    CONF_RETENTION_D,
    CONF_ROOM_SENSOR,
    CONF_SCHEDULERS,
    CONF_TRV,
    CONF_TRVS,
    CONF_WINDOW_DROP_K,
    CONF_WINDOW_ON,
    CONF_WINDOW_PAUSE_MIN,
    CONF_WINDOW_PERIOD_MIN,
    CONF_WINDOW_RISE_K,
    DEFAULT_OPTIONS,
    GLOBAL_DEFAULTS,
    PRESET_DEFAULTS,
    DOMAIN,
    EXERCISE_STAGGER_S,
    FORECAST_REFRESH_S,
    FORECAST_RETRY_S,
    ISSUE_ROOM_SENSOR,
    PRESET_COMFORT,
    PRESET_ECO,
    PRESET_KEYS,
    PRESET_NONE,
    ROOM_SENSOR_HOLD_S,
    TICK_SECONDS,
)
from .core.forecast import Forecast
from .core.mapping import CAUSE_PREHEAT, CAUSE_REGULATION, CAUSE_SETTING, CAUSE_WINDOW
from .core.preheat import CycleTracker, PreheatModel, PreheatPlan, PreheatSettings
from .core.regulation import RegulationSettings, Regulator
from .core.roomlog import RoomLog
from .core.window import ENDED, OPENED, WARMER, WindowDetector, WindowSettings
from .saver import Saver
from .schedulers import NextChange, action_of, next_change
from .trv import TrvController

_LOGGER = logging.getLogger(__name__)

MODE_HEAT = "heat"
MODE_OFF = "off"
FROST_HYSTERESIS_K = 1.0
PREHEAT_OVERRUN_S = 3600.0


def global_frost(hass: HomeAssistant) -> float:
    """Frost protection temperature from the global settings, or the default without them."""
    entry = global_entry(hass)
    return float(entry.options.get(CONF_FROST_C, DEFAULT_FROST_C)) if entry else DEFAULT_FROST_C


def global_limit(hass: HomeAssistant) -> float:
    """Highest onboard temperature of every TRV without its own limit."""
    entry = global_entry(hass)
    return float(entry.options.get(CONF_LIMIT, DEFAULT_LIMIT)) if entry else DEFAULT_LIMIT


def own_limit(hass: HomeAssistant, cfg: dict[str, Any], value: float | None) -> dict[str, Any]:
    """The TRV's settings with its own limit `value`; empty or equal to the global limit follows that one."""
    kept = {k: v for k, v in cfg.items() if k != CONF_LIMIT}
    return kept if value is None or float(value) == global_limit(hass) else {**kept, CONF_LIMIT: float(value)}


def global_entry(hass: HomeAssistant) -> ConfigEntry | None:
    return next(
        (e for e in hass.config_entries.async_entries(DOMAIN) if e.data.get(CONF_KIND) == KIND_GLOBAL), None
    )


def outdoor_sensor(hass: HomeAssistant) -> str | None:
    """The outdoor temperature now chosen in the global settings: a sensor or a weather entity."""
    entry = global_entry(hass)
    return entry.options.get(CONF_OUTDOOR_SENSOR) if entry is not None else None


def weather_entity(hass: HomeAssistant) -> str | None:
    """The outdoor temperature in 2 hours chosen in the global settings: a weather entity or a sensor."""
    entry = global_entry(hass)
    return entry.options.get(CONF_WEATHER) if entry is not None else None


def room_options(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Everything the room runs with: defaults, its own options, and the settings shared by all rooms.

    A room's own preset temperatures win over the global ones."""
    glob = global_entry(hass)
    own = {k: v for k, v in entry.options.items() if k not in GLOBAL_DEFAULTS}
    shared = {k: v for k, v in glob.options.items() if k in GLOBAL_DEFAULTS} if glob else {}
    presets = {k: v for k, v in glob.options.items() if k in PRESET_DEFAULTS} if glob else {}
    return {**DEFAULT_OPTIONS, CONF_LIMIT: global_limit(hass), **presets, **own, **shared}


def trv_key(entry_id: str, trv_entity: str) -> str:
    return f"{entry_id}_{trv_entity.split('.', 1)[-1]}"


def _value(state) -> float | None:
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, None, ""):
        return None
    try:
        return float(state.state)
    except (TypeError, ValueError):
        return None


class RoomController:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.options: dict[str, Any] = room_options(hass, entry)
        self.name: str = entry.data.get(CONF_NAME) or entry.title
        self._saver = Saver(hass, f"{DOMAIN}.room_{entry.entry_id}", self._as_dict)

        self.trvs: dict[str, TrvController] = {}
        for cfg in self.options.get(CONF_TRVS, []):
            key = trv_key(entry.entry_id, cfg[CONF_TRV])
            self.trvs[key] = TrvController(self, key, cfg)

        self.hvac_mode = MODE_HEAT
        self.preset: str = PRESET_COMFORT  # a new room starts in comfort
        self.target: float = float(self.options[PRESET_KEYS[PRESET_COMFORT]])
        self.preset_mode_before: tuple[str, float] | None = None
        self.preheat_enabled: bool = bool(self.options.get(CONF_PREHEAT_ON, True))

        self.regulator = Regulator()
        self.model = PreheatModel()
        self.tracker = CycleTracker()
        self.plan = PreheatPlan()
        self.window = WindowDetector()
        self.roomlog = RoomLog()

        self.room_temperature: float | None = None  # live reading, kept 30 min when unavailable
        self.room_stale = False
        self.outdoor: float | None = None  # measured now (None if the room opts out)
        self.outdoor_ahead: float | None = None  # now plus the forecast change: regulation and preheat
        self.outdoor_reading: float | None = None  # the global sensor or weather, also for valve exercise
        self.weather_entity: str | None = weather_entity(hass)
        self.forecast = Forecast()
        self._forecast_next: float | None = None  # when to fetch again
        self.outdoor_entity: str | None = outdoor_sensor(hass)
        self.demand: float | None = None
        self.demand_cause: str = CAUSE_REGULATION
        self.fallback = False
        self.frost_active = False
        self._room_ok_at: float | None = None
        self._last_cycle_at: float | None = None
        self._pending_cause: str | None = None
        self._cycle_invalid = False
        self._skipped_slot: float | None = None
        self.next: NextChange | None = None
        self.next_target: float | None = None
        self.anticipation_min: float | None = None
        self._exercise_at: float | None = None
        self._exercising_key: str | None = None
        self._eco_after_calibration = False  # switched to eco since the running calibrations began
        self.climate_entity_id: str | None = None
        self._early_lines: list[tuple[str, TrvController | None]] | None = []  # until the entities exist

        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []

    # ------------------------------------------------------------------ settings

    @property
    def regulation_settings(self) -> RegulationSettings:
        o = self.options
        return RegulationSettings(kp=o[CONF_KP], ki=o[CONF_KI], ko=o[CONF_KO], deadband_k=o[CONF_DEADBAND_K])

    @property
    def preheat_settings(self) -> PreheatSettings:
        o = self.options
        return PreheatSettings(
            default_slope_k_per_h=o[CONF_DEFAULT_SLOPE],
            default_dead_min=o[CONF_DEFAULT_DEAD_MIN],
            margin_min=o[CONF_MARGIN_MIN],
            min_anticipation_min=o[CONF_MIN_ANT_MIN],
            max_anticipation_min=o[CONF_MAX_ANT_MIN],
            retention_days=o[CONF_RETENTION_D],
            replan_delta_min=o[CONF_REPLAN_MIN],
        )

    @property
    def window_settings(self) -> WindowSettings:
        o = self.options
        return WindowSettings(
            enabled=bool(o[CONF_WINDOW_ON]),
            drop_k=float(o[CONF_WINDOW_DROP_K]),
            period_s=float(o[CONF_WINDOW_PERIOD_MIN]) * 60,
            pause_s=float(o[CONF_WINDOW_PAUSE_MIN]) * 60,
            rise_k=float(o[CONF_WINDOW_RISE_K]),
        )

    def preset_temperature(self, preset: str) -> float | None:
        key = PRESET_KEYS.get(preset)
        return float(self.options[key]) if key else None

    @property
    def heating(self) -> bool:
        return self.hvac_mode == MODE_HEAT

    @property
    def action_heating(self) -> bool:
        return bool(self.demand) and (self.hvac_mode == MODE_HEAT or self.frost_active)

    # ------------------------------------------------------------------ lifecycle

    async def async_start(self) -> None:
        stored = await self._saver.load()
        if stored:
            self.hvac_mode = stored.get("hvac_mode", MODE_HEAT)
            self.preset = stored.get("preset", PRESET_NONE)
            self.target = float(stored.get("target", self.target))
            self.preheat_enabled = bool(stored.get("preheat_enabled", self.preheat_enabled))
            self.regulator = Regulator.from_dict(stored.get("regulator"))
            self.model = PreheatModel.from_dict(stored.get("preheat"))
            self.roomlog = RoomLog.from_dict(stored.get("log"))
            self.frost_active = bool(stored.get("frost_active", False))
            self._eco_after_calibration = bool(stored.get("eco_after_calibration", False))
            if self.window_settings.enabled:
                self.window.until = stored.get("window_until")
        if self.preset != PRESET_NONE:
            self.target = self.preset_temperature(self.preset) or self.target
        for trv in self.trvs.values():
            await trv.async_start()
        self._read_sensors(self._now())
        watched = [self.options[CONF_ROOM_SENSOR]]
        if self.outdoor_entity:
            watched.append(self.outdoor_entity)
        if self.weather_entity:
            watched.append(self.weather_entity)
        self._unsubs.append(async_track_state_change_event(self.hass, watched, self._on_sensor))
        helpers = [e for e in self.options.get(CONF_SCHEDULERS, []) if e.startswith("schedule.")]
        if helpers:
            self._unsubs.append(async_track_state_change_event(self.hass, helpers, self._on_helper))
        self._unsubs.append(
            async_track_time_interval(self.hass, self._on_tick, timedelta(seconds=TICK_SECONDS))
        )
        self._cycle(self._now(), CAUSE_SETTING)

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        for trv in self.trvs.values():
            await trv.async_stop()
        await self._saver.save_now()

    def _now(self) -> float:
        return dt_util.utcnow().timestamp()

    # ------------------------------------------------------------------ listeners

    @callback
    def add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)

        def remove() -> None:
            self._listeners.remove(update)

        return remove

    @callback
    def notify(self) -> None:
        for update in list(self._listeners):
            update()

    # ------------------------------------------------------------------ sensors and ticks

    def _read_sensors(self, now: float) -> None:
        room = _value(self.hass.states.get(self.options[CONF_ROOM_SENSOR]))
        self.room_stale = room is None
        if room is not None:
            self.room_temperature = room
            self._room_ok_at = now
        elif self._room_ok_at is None or now - self._room_ok_at > ROOM_SENSOR_HOLD_S:
            self.room_temperature = None
        entity = self.outdoor_entity
        self.outdoor_reading = self._outdoor_value(entity)
        if self.outdoor_reading is None and self._forecast_from_weather:
            self.outdoor_reading = self._outdoor_value(self.weather_entity)
        self.outdoor = self.outdoor_reading if self.options.get(CONF_USE_OUTDOOR, True) else None
        self.outdoor_ahead = self.outdoor
        if self.outdoor is not None:
            self.outdoor_ahead = self.outdoor + (self.forecast_change(now) or 0.0)

    def forecast_change(self, now: float) -> float | None:
        """Mean outdoor change expected over the forecast hours, or None without a forecast."""
        hours = float(self.options[CONF_FORECAST_H])
        if self._forecast_from_weather or hours <= 0:
            return self.forecast.change(now, hours)
        # A sensor holds one expected value: with an even change, the mean change is half of it.
        ahead = self._outdoor_value(self.weather_entity)
        return None if ahead is None or self.outdoor_reading is None else (ahead - self.outdoor_reading) / 2

    @property
    def _forecast_from_weather(self) -> bool:
        return (self.weather_entity or "").startswith("weather.")

    def _weather_celsius(self, value: Any) -> float:
        state = self.hass.states.get(self.weather_entity or "")
        unit = state.attributes.get("temperature_unit") if state is not None else None
        return TemperatureConverter.convert(float(value), unit or UnitOfTemperature.CELSIUS, UnitOfTemperature.CELSIUS)

    def _outdoor_value(self, entity: str | None) -> float | None:
        """Temperature in °C of a sensor, or the current temperature of a weather entity."""
        state = self.hass.states.get(entity) if entity else None
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        weather = entity.startswith("weather.")
        unit = state.attributes.get("temperature_unit" if weather else "unit_of_measurement")
        try:
            value = float(state.attributes.get("temperature") if weather else state.state)
        except (TypeError, ValueError):
            return None
        if unit != UnitOfTemperature.FAHRENHEIT:
            return value
        return TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)

    @callback
    def _refresh_forecast(self, now: float) -> None:
        """Fetch the hourly forecast every 30 minutes (5 minutes after a failure)."""
        if (
            not self._forecast_from_weather
            or not self.options.get(CONF_USE_OUTDOOR, True)
            or float(self.options[CONF_FORECAST_H]) <= 0
            or (self._forecast_next is not None and now < self._forecast_next)
        ):
            return
        self._forecast_next = now + FORECAST_RETRY_S
        self.hass.async_create_task(self._fetch_forecast(self.weather_entity))

    async def _fetch_forecast(self, entity: str) -> None:
        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": entity, "type": "hourly"},
                blocking=True,
                return_response=True,
            )
            points = []
            for item in response[entity]["forecast"]:
                when = dt_util.parse_datetime(str(item["datetime"]))
                if when is not None and item.get("temperature") is not None:
                    points.append((dt_util.as_utc(when).timestamp(), self._weather_celsius(item["temperature"])))
        except Exception:  # noqa: BLE001 - without a forecast the current temperature is used
            _LOGGER.debug("no hourly forecast from %s", entity, exc_info=True)
            return
        if points:
            now = self._now()
            self.forecast.set(points, now)
            self._forecast_next = now + FORECAST_REFRESH_S

    @callback
    def _on_sensor(self, event: Event) -> None:
        # Room sensor updates between cycles do not change the demand (few writes).
        self._read_sensors(self._now())
        self.notify()

    @callback
    def _on_helper(self, event: Event) -> None:
        new = event.data.get("new_state")
        if new is None or new.state not in ("on", "off"):
            return
        preset = self.options[CONF_HELPER_ON_PRESET] if new.state == "on" else self.options[CONF_HELPER_OFF_PRESET]
        if self.plan.active and new.state == "on":
            return  # preheat already switched to the on preset
        self.set_preset(preset, source=new.name or new.entity_id)

    @callback
    def _on_tick(self, _now: Any = None) -> None:
        now = self._now()
        self._refresh_forecast(now)
        self._read_sensors(now)
        local = dt_util.now()
        for trv in self.trvs.values():
            trv.exercise_tick(local, self.outdoor_reading)
        self._window_tick(now)
        cycle_s = float(self.options[CONF_CYCLE_MIN]) * 60
        lost = self.room_temperature is None and not self.fallback  # hold time just ran out
        if lost or self._last_cycle_at is None or now - self._last_cycle_at >= cycle_s - 1:
            self._cycle(now, None)
        for trv in self.trvs.values():
            trv.evaluate(observe=True)
        self.roomlog.trim(now)
        self.notify()

    def _window_tick(self, now: float) -> None:
        """Pause the heating while the room gets cold so fast that a window must be open."""
        room = self.room_temperature if self.heating and not self.room_stale else None
        event = self.window.tick(now, room, self.window_settings)
        if event == OPENED:
            minutes = self.options[CONF_WINDOW_PAUSE_MIN]
            self.log(f"open window: the room fell {self.window.drop:.1f} K, heating paused for {minutes:.0f} min")
            for trv in self.trvs.values():
                trv.window_opened()
        elif event == ENDED:
            self.log("open window: pause over, heating again")
        elif event == WARMER:
            self.log("open window: the room gets warmer again, heating again")
        if event is not None:
            self._cycle(now, CAUSE_WINDOW)

    def _frost_demand(self, room: float | None) -> float:
        """Demand while the room is not to be heated: 0, or the fallback demand against frost."""
        frost = global_frost(self.hass)
        if room is None:
            self.frost_active = False
        elif room < frost:
            self.frost_active = True
        elif room >= frost + FROST_HYSTERESIS_K:
            self.frost_active = False
        return float(self.options[CONF_FALLBACK_DEMAND]) if self.frost_active else 0.0

    # ------------------------------------------------------------------ regulation cycle

    def _cycle(self, now: float, cause: str | None) -> None:
        """One regulation cycle; `cause` set for an immediate cycle (bypasses calm stepping)."""
        self._last_cycle_at = now
        self._read_sensors(now)
        room = self.room_temperature
        settings = self.regulation_settings
        cause = cause or self._pending_cause or CAUSE_REGULATION
        self._pending_cause = None

        fallback = room is None
        if fallback != self.fallback:
            self.fallback = fallback
            self._issue(fallback)
            self.log("room sensor unavailable: fallback demand" if fallback else "room sensor back: regulating")

        if self.heating:
            if not self.window.open:
                self.frost_active = False
            was_preheating = self.plan.active
            self._schedule(now)
            if self.plan.active and not was_preheating:
                cause = CAUSE_PREHEAT
            if self.fallback:
                demand = float(self.options[CONF_FALLBACK_DEMAND])
                self.regulator.hold(now, demand)
            elif self.window.open:
                demand = self._frost_demand(room)
                self.regulator.last_at = now
            elif self.plan.active:
                assert room is not None
                if room >= self.target - self.preheat_settings.handover_k or (
                    self.plan.slot_time is not None and now > self.plan.slot_time + PREHEAT_OVERRUN_S
                ):
                    self._end_preheat("reached target" if room >= self.target - 0.2 else "slot passed")
                    cause = CAUSE_PREHEAT
                    demand = self.regulator.update(now, room, self.target, self.outdoor_ahead, settings)
                else:
                    demand = 100.0
                    self.regulator.last_at = now
            elif self.room_stale and self.demand is not None:
                demand = self.demand  # sensor briefly unavailable: keep the last demand
                self.regulator.last_at = now
            else:
                assert room is not None
                freeze = any(t.busy for t in self.trvs.values())
                demand = self.regulator.update(now, room, self.target, self.outdoor_ahead, settings, freeze)
        else:
            demand = self._frost_demand(room)
            self.regulator.last_at = now

        self.demand = demand
        self.demand_cause = cause

        self._learn_preheat(now)
        for trv in self.trvs.values():
            trv.mirror_target(self.target)
            trv.evaluate(observe=False)
        self.demand_cause = CAUSE_REGULATION
        self.roomlog.cycle(now, self._cycle_line())
        if cause == CAUSE_REGULATION:
            self._saver.routine()
        else:
            self._save()
        self.notify()

    def _cycle_line(self) -> dict[str, Any]:
        return {
            "room": self.room_temperature,
            "outdoor": self.outdoor,
            "outdoor_ahead": None if self.outdoor_ahead is None else round(self.outdoor_ahead, 1),
            "target": self.target,
            "preset": self.preset,
            "mode": self.hvac_mode,
            "demand": None if self.demand is None else round(self.demand, 1),
            "parts": self.regulator.parts(),
            "fallback": self.fallback,
            "frost": self.frost_active,
            "preheat": self.plan.active,
            "window": self.window.open,
            "trvs": [t.log_line() for t in self.trvs.values()],
        }

    def recompute(self, cause: str = CAUSE_SETTING) -> None:
        self._cycle(self._now(), cause)

    # ------------------------------------------------------------------ thermostat inputs

    @callback
    def set_hvac_mode(self, mode: str, source: str | None = None) -> None:
        if mode == self.hvac_mode:
            return
        self.hvac_mode = mode
        self.window.stop()
        if mode == MODE_OFF and self.plan.active:
            self._end_preheat("thermostat off")
        self.log(f"mode {mode}", source)
        self.recompute()

    @callback
    def set_preset(self, preset: str, source: str | None = None) -> None:
        temperature = self.preset_temperature(preset)
        if preset == PRESET_NONE or temperature is None:
            self.preset = PRESET_NONE
            self.log("preset none", source)
            self.recompute()
            return
        self._manual_change(temperature)
        self.preset = preset
        self.target = temperature
        self.log(f"preset {preset} ({temperature:.1f} °C)", source)
        self.recompute()

    @callback
    def set_target(self, temperature: float, source: str | None = None) -> None:
        self._manual_change(temperature)
        self.preset = PRESET_NONE
        self.target = float(temperature)
        self.log(f"target {self.target:.1f} °C", source)
        self.recompute()

    def _manual_change(self, temperature: float) -> None:
        """A change during a preheat to another target stops it; kept until the next change."""
        if self.plan.active and self.plan.target is not None and abs(temperature - self.plan.target) > 0.01:
            self._end_preheat("changed by hand")
            if self.plan.slot_time is not None:
                self._skipped_slot = self.plan.slot_time

    @callback
    def on_knob(self, trv: TrvController, value: float) -> None:
        self.set_target(value, source=f"set on {trv.name}")

    @callback
    def set_preheat_enabled(self, on: bool) -> None:
        self.preheat_enabled = on
        if not on and self.plan.active:
            self._end_preheat("preheating switched off")
        self._save()
        self.notify()

    @callback
    def set_trv_limit(self, trv: TrvController, value: float) -> None:
        trvs = [
            own_limit(self.hass, c, value) if c[CONF_TRV] == trv.trv else c for c in self.options.get(CONF_TRVS, [])
        ]
        trv.cfg = own_limit(self.hass, trv.cfg, value)
        self.options[CONF_TRVS] = trvs
        self.hass.config_entries.async_update_entry(self.entry, options={**self.entry.options, CONF_TRVS: trvs})

    def apply_options(self) -> None:
        """Options changed without a reload (preset temperatures, limits)."""
        self.options = room_options(self.hass, self.entry)
        for cfg in self.options.get(CONF_TRVS, []):
            trv = self.trvs.get(trv_key(self.entry.entry_id, cfg[CONF_TRV]))
            if trv is not None:
                trv.cfg = cfg
        if self.preset != PRESET_NONE:
            temperature = self.preset_temperature(self.preset)
            if temperature is not None and temperature != self.target:
                self.target = temperature
                self.log(f"preset {self.preset} now {temperature:.1f} °C")
        self.recompute()

    # ------------------------------------------------------------------ schedulers and preheat

    def _schedule(self, now: float) -> None:
        climate = self.climate_entity_id or self._find_climate()
        change = next_change(
            self.hass,
            list(self.options.get(CONF_SCHEDULERS, [])),
            climate,
            self.options[CONF_HELPER_ON_PRESET],
            self.options[CONF_HELPER_OFF_PRESET],
        )
        self.next = change
        self.next_target = None
        self.anticipation_min = None
        if change is None:
            return
        target = change.temperature if change.temperature is not None else self.preset_temperature(change.preset or "")
        self.next_target = target
        room = self.room_temperature
        if target is None or room is None:
            return
        settings = self.preheat_settings
        self.anticipation_min = self.model.anticipation_min(room, target, self.outdoor_ahead, settings)
        if self.plan.active:
            if self.plan.slot_time == change.at and self.plan.should_withdraw(now, change.at, self.anticipation_min, settings):
                self._withdraw_preheat()
            return
        if (
            not self.preheat_enabled
            or self.fallback
            or self.window.open
            or target <= self.target
            or self._skipped_slot == change.at
            or not self.plan.should_start(now, change.at, self.anticipation_min)
        ):
            return
        self._start_preheat(now, change, target)

    def _find_climate(self) -> str | None:
        return er.async_get(self.hass).async_get_entity_id("climate", DOMAIN, f"{self.entry.entry_id}_thermostat")

    def _start_preheat(self, now: float, change: NextChange, target: float) -> None:
        self._skipped_slot = change.at
        before = (self.preset, self.target)
        when = dt_util.as_local(dt_util.utc_from_timestamp(change.at)).strftime("%H:%M")
        if change.helper:
            self.preset = self.options[CONF_HELPER_ON_PRESET]
            self.target = target
        else:
            self._spawn_action(change)
            return
        self.preset_mode_before = before
        self.plan.start(now, change.at, target)
        self.tracker.abort()
        self.log(f"preheat started for {target:.1f} °C at {when} ({self.anticipation_min:.0f} min ahead)")

    def _spawn_action(self, change: NextChange) -> None:
        async def run() -> None:
            before = (self.preset, self.target)
            saved = (self.regulator.integral, self.regulator.demand)
            if self.hass.services.has_service("scheduler", "run_action"):
                try:
                    await self.hass.services.async_call(
                        "scheduler", "run_action", {"entity_id": change.entity_id, "time": None}, blocking=True
                    )
                except Exception:  # noqa: BLE001
                    _LOGGER.debug("scheduler.run_action failed for %s", change.entity_id, exc_info=True)
            else:
                action = action_of(self.hass, change)
                if action is not None:
                    if change.preset:
                        self.set_preset(change.preset, source=change.entity_id)
                    elif change.temperature is not None:
                        self.set_target(change.temperature, source=change.entity_id)
            target = change.temperature if change.temperature is not None else self.preset_temperature(change.preset or "")
            when = dt_util.as_local(dt_util.utc_from_timestamp(change.at)).strftime("%H:%M")
            if target is not None and abs(self.target - target) < 0.01:
                # The schedule's own change ran a cycle; keep the integral as it was before.
                self.regulator.integral, self.regulator.demand = saved
                self.preset_mode_before = before
                self.plan.start(self._now(), change.at, target)
                self.tracker.abort()
                self.log(f"preheat started for {target:.1f} °C at {when} ({(self.anticipation_min or 0):.0f} min ahead)")
                self.recompute(CAUSE_PREHEAT)
            else:
                self.log(f"preheat for {when} not started: the schedule's action did not run")

        self.hass.async_create_task(run())

    def _end_preheat(self, reason: str) -> None:
        self.plan.stop()
        self.preset_mode_before = None
        self.log(f"preheat ended: {reason}")

    def _withdraw_preheat(self) -> None:
        before = self.preset_mode_before
        self.plan.stop()
        self.preset_mode_before = None
        if before is not None:
            self.preset, self.target = before
        self.log("preheat withdrawn: the new prediction starts at least 15 min later")
        self._skipped_slot = None

    @callback
    def preheat_invalidate(self) -> None:
        self._cycle_invalid = True

    def _learn_preheat(self, now: float) -> None:
        valid = not self.fallback and not self._cycle_invalid and self.heating and not self.window.open
        valid = valid and all(not t.busy and not t.searching and t.learner.calibrated for t in self.trvs.values())
        self._cycle_invalid = False
        limited = any(t.limited for t in self.trvs.values())
        cycle = self.tracker.feed(
            now,
            self.room_temperature,
            self.target,
            self.outdoor,
            self.demand or 0.0,
            valid,
            limited,
            self.preheat_settings,
        )
        if cycle is not None:
            self.model.add(cycle, now, self.preheat_settings)
            self._save()
            self.log(
                f"preheat learned: dead time {cycle.dead_min:.0f} min, slope {cycle.slope:.2f} °C/h"
                + (" (limited)" if cycle.limited else "")
            )
        else:
            self.model.prune(now, self.preheat_settings)

    @callback
    def heat_output_changed(self) -> None:
        """A valve range changed: heating cycles from now on count instead of the earlier ones."""
        self.model.output_changed(self._now())
        self.tracker.abort()
        self._save()

    @callback
    def reset_preheat_learning(self) -> None:
        self.model.reset()
        self.tracker.abort()
        self.log("preheat learning reset")
        self._save()
        self.notify()

    # ------------------------------------------------------------------ TRV coordination

    def others_calibrating(self, trv: TrvController) -> bool:
        return any(t is not trv and t.calibration is not None and t.calibration.active for t in self.trvs.values())

    def calibration_started(self, trv: TrvController) -> None:
        if not self.others_calibrating(trv):
            self._eco_after_calibration = False

    def calibration_found(self, trv: TrvController) -> None:
        """The first crack point found takes the room down to eco, so its heat disturbs the other TRVs less.

        Only once: a preset or target chosen after that stays, also when the next TRV is done."""
        eco = self.preset_temperature(PRESET_ECO)
        if self._eco_after_calibration or not self.heating:
            return
        self._eco_after_calibration = True
        if eco is not None and self.target > eco:
            self.set_preset(PRESET_ECO, source=f"{trv.name} calibrated")
        else:
            self._save()

    def exercise_slot_free(self, trv: TrvController) -> bool:
        if self._exercising_key is not None and self._exercising_key != trv.key:
            return False
        return self._exercise_at is None or self._now() - self._exercise_at >= EXERCISE_STAGGER_S

    def exercise_started(self, trv: TrvController) -> None:
        self._exercising_key = trv.key
        self._exercise_at = self._now()

    def exercise_ended(self, trv: TrvController) -> None:
        if self._exercising_key == trv.key:
            self._exercising_key = None

    # ------------------------------------------------------------------ log, issues, storage

    def log(self, message: str, source: str | None = None, trv: TrvController | None = None) -> None:
        """A line in the room's log and in Home Assistant's activity, there on the page of the room or the TRV."""
        self.roomlog.event(self._now(), message, source)
        text = f"{source}: {message}" if source else message
        if self._early_lines is not None:
            self._early_lines.append((text, trv))
        else:
            self._activity(text, trv)

    def _activity(self, text: str, trv: TrvController | None) -> None:
        data: dict[str, Any] = {"name": self.name, "message": text, "domain": DOMAIN}
        entity_id = trv.log_entity_id if trv is not None else self.climate_entity_id
        if entity_id:
            data["entity_id"] = entity_id
        self.hass.bus.async_fire("logbook_entry", data)

    @callback
    def entities_added(self) -> None:
        """The room's entities exist now: send the lines logged before, which had no page to go to."""
        lines, self._early_lines = self._early_lines or [], None
        for text, trv in lines:
            self._activity(text, trv)

    def _issue(self, active: bool) -> None:
        issue_id = f"{ISSUE_ROOM_SENSOR}_{self.entry.entry_id}"
        if active:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_ROOM_SENSOR,
                translation_placeholders={"name": self.name, "sensor": self.options[CONF_ROOM_SENSOR]},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    def demand_attributes(self) -> dict[str, Any]:
        searching = [t.name for t in self.trvs.values() if t.calibration is not None and t.calibration.active]
        return {
            "room_temperature": self.room_temperature,
            "outdoor_temperature": self.outdoor_reading,
            "outdoor_used": self.outdoor is not None,
            "outdoor_expected": None if self.outdoor_ahead is None else round(self.outdoor_ahead, 1),
            "forecast_used": self.outdoor is not None and self.forecast_change(self._now()) is not None,
            "target": self.target,
            "preset": self.preset,
            **self.regulator.parts(),
            "fallback": self.fallback,
            "frost_protection": self.frost_active,
            "open_window": self.window.open,
            "preheating": self.plan.active,
            "searching": ", ".join(searching) or None,
            "last_log_line": self.roomlog.last,
        }

    def preheat_attributes(self) -> dict[str, Any]:
        slope_source = self.model.slope(self.room_temperature, self.outdoor, self.preheat_settings)[1]
        return {
            "next_change": (
                dt_util.utc_from_timestamp(self.next.at).isoformat() if self.next is not None else None
            ),
            "next_target": self.next_target,
            "next_scheduler": self.next.entity_id if self.next else None,
            "anticipation_minutes": None if self.anticipation_min is None else round(self.anticipation_min),
            "outdoor_fit": slope_source == "fit",
            "slope_source": slope_source,
            "preheating": self.plan.active,
        }

    @property
    def next_preheat_start(self) -> float | None:
        if self.plan.active:
            return self.plan.started_at
        if self.next is None or self.anticipation_min is None or self.next_target is None:
            return None
        if not self.preheat_enabled or self.next_target <= self.target:
            return None
        return self.next.at - self.anticipation_min * 60

    def diagnostics(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "options": self.options,
            "state": self._as_dict(),
            "trvs": [t.diagnostics() for t in self.trvs.values()],
        }

    def _as_dict(self) -> dict[str, Any]:
        return {
            "hvac_mode": self.hvac_mode,
            "preset": self.preset,
            "target": self.target,
            "preheat_enabled": self.preheat_enabled,
            "frost_active": self.frost_active,
            "eco_after_calibration": self._eco_after_calibration,
            "window_until": self.window.until,
            "regulator": self.regulator.to_dict(),
            "preheat": self.model.to_dict(),
            "log": self.roomlog.to_dict(),
        }

    def _save(self) -> None:
        """Write soon: something that must survive a power cut changed."""
        self._saver.soon()


def initial_trv(trv: str, limit: float, crack: int | None, found: dict[str, Any]) -> dict[str, Any]:
    cfg = {CONF_TRV: trv, CONF_LIMIT: float(limit), **found}
    if crack is not None:
        cfg[CONF_CRACK] = int(crack)
    return cfg
