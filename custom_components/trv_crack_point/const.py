"""Constants for Sonoff Adaptive TRV (standalone room thermostat for Sonoff TRVZB valves)."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "trv_crack_point"
PLATFORMS: Final = ["binary_sensor", "climate", "number", "sensor", "switch", "button"]
GLOBAL_PLATFORMS: Final = ["datetime", "switch"]  # of the global settings: away for the whole home
CONFIG_VERSION: Final = 2
CONFIG_MINOR_VERSION: Final = 2  # 2: a room stores only its own preset temperatures

# ---------------------------------------------------------------- room entry data
CONF_NAME: Final = "name"

# ---------------------------------------------------------------- basic settings (options)
CONF_ROOM_SENSOR: Final = "room_sensor"
CONF_OUTDOOR_SENSOR: Final = "outdoor_sensor"  # global settings entry
CONF_WEATHER: Final = "weather_entity"  # global settings entry
CONF_USE_OUTDOOR: Final = "use_outdoor"  # per room: regulate and preheat with the outdoor sensor
CONF_KIND: Final = "kind"
KIND_GLOBAL: Final = "global"  # the one global settings entry (data[CONF_KIND])
CONF_TRVS: Final = "trvs"
CONF_COMFORT: Final = "comfort_temperature"
CONF_ECO: Final = "eco_temperature"
CONF_AWAY: Final = "away_temperature"
CONF_SCHEDULERS: Final = "schedulers"
CONF_HELPER_ON_PRESET: Final = "helper_on_preset"
CONF_HELPER_OFF_PRESET: Final = "helper_off_preset"
CONF_PREHEAT_ON: Final = "preheat_enabled"

# Per TRV (inside options[CONF_TRVS])
CONF_TRV: Final = "trv_climate"
CONF_LIMIT: Final = "onboard_limit"
CONF_CRACK: Final = "crack_point"
CONF_OPENING: Final = "opening_entity"
CONF_CLOSING: Final = "closing_entity"
CONF_CALIBRATION: Final = "calibration_entity"
CONF_SENSOR_SELECT: Final = "sensor_select_entity"

# ---------------------------------------------------------------- expert settings (options)
# Valve band
CONF_CLOSED_OFFSET: Final = "closed_offset"
CONF_OPEN_SPAN: Final = "open_span"
CONF_RANGE_MAX: Final = "range_max"
CONF_RANGE_GAIN_K: Final = "range_gain"
CONF_HYSTERESIS: Final = "hysteresis"
CONF_MIN_MOVE_MIN: Final = "min_move_minutes"
# Learning
CONF_HOLD_MIN: Final = "hold_minutes"
CONF_SETTLE_MIN: Final = "settle_minutes"
CONF_FLOW_K: Final = "flow_threshold"
CONF_NO_FLOW_K: Final = "no_flow_threshold"
CONF_LEAK_K: Final = "leak_margin"
CONF_ROOM_TOL_K: Final = "room_tolerance"
CONF_EVIDENCE: Final = "required_evidence"
CONF_COOLDOWN_H: Final = "cooldown_hours"
CONF_RANGE: Final = "learning_range"
CONF_SEARCH_START: Final = "search_start"
CONF_SEARCH_MAX: Final = "search_max"
CONF_RESTING_OVERRIDE: Final = "resting_difference_override"
CONF_HEAT_SOURCE: Final = "heat_source_entity"
CONF_LIMIT_MARGIN: Final = "limit_margin"
CONF_LIMIT_SETTLE_MIN: Final = "limit_settle_minutes"
# Regulation
CONF_CYCLE_MIN: Final = "cycle_minutes"
CONF_DEADBAND_K: Final = "deadband"
CONF_KP: Final = "kp"
CONF_KI: Final = "ki"
CONF_KO: Final = "ko"
CONF_FORECAST_H: Final = "forecast_hours"
CONF_FALLBACK_DEMAND: Final = "fallback_demand"
CONF_FROST_C: Final = "frost_temperature"
# Open window (global only)
CONF_WINDOW_ON: Final = "window_detection"
CONF_WINDOW_DROP_K: Final = "window_drop"
CONF_WINDOW_PERIOD_MIN: Final = "window_period"
CONF_WINDOW_PAUSE_MIN: Final = "window_pause"
CONF_WINDOW_RISE_K: Final = "window_rise"
# Sun (global only)
CONF_SUN_ON: Final = "sun_lowering"
CONF_SUN_H: Final = "sun_hours"
CONF_SUN_REDUCTION: Final = "sun_reduction"
CONF_SUN_BELOW_K: Final = "sun_below"
# Preheat
CONF_DEFAULT_SLOPE: Final = "default_slope"
CONF_DEFAULT_DEAD_MIN: Final = "default_dead_time"
CONF_MARGIN_MIN: Final = "preheat_margin"
CONF_MIN_ANT_MIN: Final = "min_anticipation"
CONF_MAX_ANT_MIN: Final = "max_anticipation"
CONF_RETENTION_D: Final = "retention_days"
CONF_REPLAN_MIN: Final = "replan_delta"
# Boost
CONF_BOOST_MIN: Final = "boost_minutes"
CONF_BOOST_RISE_K: Final = "boost_rise"
# Exercise
CONF_EXERCISE_TIME: Final = "exercise_time"
CONF_EXERCISE_OUTDOOR_C: Final = "exercise_outdoor_threshold"
CONF_DAILY_EXERCISE: Final = "daily_exercise"
# Writes
CONF_RETRY_MIN: Final = "retry_minutes"
CONF_RECAL_DELAY_S: Final = "recalibration_delay_seconds"

DEFAULT_LIMIT: Final = 30.0
DEFAULT_FROST_C: Final = 7.0  # global setting
PRESET_COMFORT: Final = "comfort"
PRESET_ECO: Final = "eco"
PRESET_AWAY: Final = "away"
PRESET_BOOST: Final = "boost"  # temporary: goes back to what was before, so a schedule helper can't use it
PRESET_NONE: Final = "none"
PRESETS: Final = [PRESET_COMFORT, PRESET_ECO, PRESET_AWAY]
BOOST_MAX_C: Final = 30.0  # highest target of the thermostat
BOOST_ABOVE: Final = 3  # % a boosted valve opens above its crack point, or to the top of a wider band
BOOST_AHEAD_S: Final = 10 * 60.0  # a boost looks this far ahead for the onboard limit, normal heating 25 min
BOOST_MARGIN_K: Final = 1.0  # and opens again this far below it
CALIBRATION_LIFT: Final = 2  # % a calibration opens above each step first
LIFT_S: Final = 2.0  # time for the motor to get up there; then straight down, so no extra heat gets in
PRESET_KEYS: Final = {PRESET_COMFORT: CONF_COMFORT, PRESET_ECO: CONF_ECO, PRESET_AWAY: CONF_AWAY}

# Preset temperatures: in the global settings, and optionally a room's own.
PRESET_DEFAULTS: Final[dict] = {CONF_COMFORT: 21.0, CONF_ECO: 20.0, CONF_AWAY: 18.0}
BASIC_DEFAULTS: Final[dict] = {
    CONF_HELPER_ON_PRESET: PRESET_COMFORT,
    CONF_HELPER_OFF_PRESET: PRESET_ECO,
    CONF_PREHEAT_ON: True,
    CONF_USE_OUTDOOR: True,
}

# Expert settings grouped by section (the order is the form order).
EXPERT_SECTIONS: Final[dict[str, dict]] = {
    "valve_band": {
        CONF_CLOSED_OFFSET: 1,
        CONF_OPEN_SPAN: 1,
        CONF_RANGE_MAX: 30,
        CONF_RANGE_GAIN_K: 0.3,
        CONF_HYSTERESIS: 10.0,
        CONF_MIN_MOVE_MIN: 30,
    },
    "learning": {
        CONF_HOLD_MIN: 30,
        CONF_SETTLE_MIN: 120,
        CONF_FLOW_K: 1.0,
        CONF_NO_FLOW_K: 0.2,
        CONF_LEAK_K: 2.0,
        CONF_ROOM_TOL_K: 0.2,
        CONF_EVIDENCE: 3,
        CONF_COOLDOWN_H: 24,
        CONF_RANGE: 3,
        CONF_SEARCH_START: 5,
        CONF_SEARCH_MAX: 40,
        CONF_LIMIT_MARGIN: 2.0,
        CONF_LIMIT_SETTLE_MIN: 45,
    },
    "regulation": {
        CONF_CYCLE_MIN: 5,
        CONF_DEADBAND_K: 0.2,
        CONF_KP: 35.0,
        CONF_KI: 10.0,
        CONF_KO: 1.0,
        CONF_FORECAST_H: 3,
        CONF_FALLBACK_DEMAND: 30.0,
    },
    "writes": {
        CONF_RETRY_MIN: 5,
        CONF_RECAL_DELAY_S: 10,
    },
}
# Fine-tuning shared by all rooms, in the global settings.
GLOBAL_SECTIONS: Final[dict[str, dict]] = {
    "window": {
        CONF_WINDOW_ON: False,
        CONF_WINDOW_DROP_K: 1.0,
        CONF_WINDOW_PERIOD_MIN: 10,
        CONF_WINDOW_PAUSE_MIN: 30,
        CONF_WINDOW_RISE_K: 0.5,
    },
    "sun": {
        CONF_SUN_ON: False,
        CONF_SUN_H: 3,
        CONF_SUN_REDUCTION: 30.0,
        CONF_SUN_BELOW_K: 1.0,
    },
    "preheat": {
        CONF_DEFAULT_SLOPE: 1.0,
        CONF_DEFAULT_DEAD_MIN: 15,
        CONF_MARGIN_MIN: 5,
        CONF_MIN_ANT_MIN: 10,
        CONF_MAX_ANT_MIN: 360,
        CONF_RETENTION_D: 30,
        CONF_REPLAN_MIN: 15,
    },
    "boost": {
        CONF_BOOST_MIN: 30,
        CONF_BOOST_RISE_K: 2.0,
    },
    "exercise": {
        CONF_EXERCISE_TIME: "09:00:00",
        CONF_EXERCISE_OUTDOOR_C: 10.0,
        CONF_DAILY_EXERCISE: True,
    },
}
# Optional expert fields (no default value; empty means "off" / "measure").
EXPERT_OPTIONAL: Final = {"learning": [CONF_RESTING_OVERRIDE, CONF_HEAT_SOURCE]}
EXPERT_DEFAULTS: Final[dict] = {k: v for sec in EXPERT_SECTIONS.values() for k, v in sec.items()}
GLOBAL_DEFAULTS: Final[dict] = {k: v for sec in GLOBAL_SECTIONS.values() for k, v in sec.items()}
DEFAULT_OPTIONS: Final[dict] = {**PRESET_DEFAULTS, **BASIC_DEFAULTS, **EXPERT_DEFAULTS, **GLOBAL_DEFAULTS}

# Learning status values (per TRV)
STATUS_IDLE: Final = "idle"
STATUS_OBSERVING: Final = "observing"
STATUS_LIMITING: Final = "limiting"
STATUS_CALIBRATING: Final = "calibrating"
STATUS_GATED: Final = "gated"
STATUS_BOUND: Final = "bound reached"
STATUSES: Final = [STATUS_IDLE, STATUS_OBSERVING, STATUS_LIMITING, STATUS_CALIBRATING, STATUS_GATED, STATUS_BOUND]

# Repair issues
ISSUE_EXTERNAL: Final = "external_sensor"
ISSUE_NO_FLOW: Final = "calibration_no_flow"
ISSUE_VALVE: Final = "valve_not_confirmed"
ISSUE_ROOM_SENSOR: Final = "room_sensor"
ISSUE_VTHERM_REMOVED: Final = "vtherm_mode_removed"

EVENT_CRACK_CHANGED: Final = f"{DOMAIN}_crack_point_changed"
TICK_SECONDS: Final = 60
STORAGE_VERSION: Final = 1
SAVE_SOON_S: Final = 10
SAVE_ROUTINE_S: Final = 3600
FORECAST_REFRESH_S: Final = 30 * 60
FORECAST_RETRY_S: Final = 5 * 60
ROOM_SENSOR_HOLD_S: Final = 30 * 60
ROOM_SENSOR_SILENT_S: Final = 6 * 3600  # battery sensors report at least every hour or so
# A TRV in auto follows its own weekly plan. Kept this low, it never opens by itself; its frost protection stays.
TRV_PLAN_C: Final = 7
TRV_PLAN_RETRY_S: Final = 3600.0
EXERCISE_STAGGER_S: Final = 120.0

HEAT_SOURCE_ON_STATES: Final = {"on", "heat", "heating", "true", "running"}
