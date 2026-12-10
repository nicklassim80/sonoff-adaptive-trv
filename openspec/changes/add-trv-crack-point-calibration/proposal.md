# Proposal

## Why

Sonoff TRVZB valves driven by Versatile Thermostat (VTherm) in direct valve control only regulate inside a ~3 percentage-point window: closed at 20 %, barely open at 21 %, fully open at 23 %. The point where water starts to flow drifts by ±1 % over time (motor step loss and recalibration), so a fixed configuration overshoots or undershoots the room. Retuning means editing comma-separated per-valve lists in VTherm's multi-TRV options flow, which takes many clicks and touches every TRV in the room at once.

**Name for the "barely open" moment: the _crack point_.** In valve engineering, "cracking" is where a valve first passes flow. This plan uses **crack point** for that opening percentage and **control band** for the small working range built around it.

## What Changes

- New Home Assistant custom integration **TRV Crack Point** (`custom_components/trv_crack_point`), set up **one TRV at a time**. Each TRV gets its own config entry; the only tuning value asked is the onboard temperature limit. The crack point is found automatically.
- For each TRV, the integration exposes a **virtual valve-demand entity (0–100 %)**. VTherm writes its demand there instead of to the TRV. The integration translates that demand into the TRV's real opening and closing degrees inside the control band around the current crack point. VTherm's own per-valve min/max opening lists stay at their defaults and no longer need tuning.
- **Slow automatic crack-point learning.** The crack point found by the first automatic calibration is the starting point. While heating runs normally, the integration watches the TRV's **onboard temperature sensor**. Under the user's radiator covers, that sensor sits in the air the radiator heats, so it is the cracking signal. The integration moves the crack point by 1 % only after repeated, consistent evidence (default: 3 observations in a row, at most one step per 24 h, never more than 3 from the last calibrated value; reaching that limit starts a new search). Evidence means the valve leaks while it should be closed, or passes no flow while it should be barely open.
- **Onboard temperature limit (default 35 °C)** to keep return temperatures low. When the TRV's onboard temperature reaches the limit, the applied opening steps down toward closed. It steps back up once the temperature has dropped below the limit by a margin.
- **Raw onboard reading.** The TRV must use its internal sensor, and VTherm's device temperature sync is turned off for wrapped TRVs (calibration offset 0). As a safeguard, the integration still subtracts any calibration offset. The TRV display is meant to show the target temperature, not the room temperature.
- **Automatic and on-demand calibration**: the valve is stepped up 1 % at a time until flow is detected, and the result is stored. It runs by itself for a new TRV (searching from 10 % to 40 %) and when learning reaches its bound, and from a button (checking around the known crack point).
- **Valve recalibration** that drives the real TRV fully open and fully closed. This replaces VTherm's `recalibrate_valves` for wrapped TRVs, which would otherwise only exercise the control band.
- Diagnostics per TRV: the current crack point, the opening actually sent, the last learning evidence, and a logbook entry whenever the crack point changes.

## Capabilities

### New Capabilities
- `trv-setup`: per-TRV onboarding, auto-discovery of the TRV's Zigbee2MQTT entities, entities exposed per TRV, persistence, and recommended VTherm wiring.
- `valve-command-mapping`: how 0–100 % demand becomes physical opening and closing degrees around the crack point, including the onboard temperature limit, write suppression and recalibration pass-through.
- `crack-point-learning`: the raw onboard temperature signal, slow evidence-based adjustment of the crack point, the active calibration routine, bounds, gating and diagnostics.

### Modified Capabilities
_None. This is the first change in this project._

## Impact

- **New code**: a Python custom integration (config flow, number, sensor, button and switch platforms, learning engine) plus tests based on `pytest-homeassistant-custom-component` and an offline radiator simulation.
- **Home Assistant setup**: on the user's separate HA server, installed through HACS as a custom repository or copied over Samba/SSH. Each VTherm's opening entity is re-pointed from the TRV's `valve_opening_degree` to the new virtual demand entity, and its closing entity is cleared.
- **Dependencies**: Home Assistant core APIs only. No change to VTherm or Zigbee2MQTT. Only its documented entity wiring (opening entity per underlying) is relied on.
- **Devices**: the TRV motors may move slightly more often during learning and active calibration. Writes are suppressed whenever the mapped opening doesn't change, to protect battery life.
- **Out of scope**: editing VTherm configuration automatically, other TRV models (the design keeps them possible), and sub-percent dithering between opening steps.
