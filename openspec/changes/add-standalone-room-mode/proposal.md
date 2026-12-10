# Proposal

## Why

Today every TRV needs a Versatile Thermostat (VTherm) to decide how much heat the room needs, plus careful re-wiring of each VTherm underlying. Most of the valve work (band mapping, crack point search and learning, onboard limit) already lives in this integration. Making it a complete room thermostat removes VTherm and that wiring, and lets the integration regulate with full knowledge of its narrow valve band. That makes it more efficient: fewer valve moves, lower return temperatures, and heating that starts just in time.

## What Changes

- **BREAKING:** VTherm mode is removed. That covers the per-TRV VTherm entries, the valve demand number, VTherm discovery, the VTherm wiring instructions and writing to VTherm's event log. Entries from the old version don't load. Each raises a repair issue naming its stored crack point, so the TRV can be added to a room with it.
- **Room entries.** One entry per room holds:
  - a room temperature sensor (required),
  - one or more Sonoff TRVZBs,
  - an outdoor temperature sensor (optional, but used by regulation and preheating when given).

  Per TRV there are only two inputs: the maximum onboard temperature and an optional crack point. Left empty, the automatic search finds the crack point.
- **Room thermostat** (climate entity):
  - heat/off modes;
  - temperature presets: comfort (21 °C), eco (20 °C) and away (18 °C), plus none for a manual target;
  - every TRV's own display shows the room target, and turning a TRV's knob sets the room target;
  - frost protection while off.
- **Regulation loop.** A PI loop per room turns room temperature vs target, with an outdoor term, into one 0–100 % demand. Every TRV gets that demand and maps it onto its own C−1 / C / C+1 / C+2 band. TPI is not used.
- **As little valve movement as possible**, to save TRV battery:
  - the demand is held while the room is within ±0.2 K of target, and settles slowly on the lowest value that holds it;
  - each TRV moves only after the demand has clearly crossed a step (hysteresis), at most once per 30 min (expert setting), and one step at a time;
  - off goes to the closed position (crack point − 1), not 0;
  - each TRV counts its moves per day, by cause.
- **Valve exercise against sticking:**
  - both run only when it is below 10 °C outside;
  - on the 1st of every month at 09:00, each TRV is fully opened and closed once;
  - once a day at 09:00, each TRV is moved to the top of its band and straight back, unless it was already there in the last 24 h.
- **Schedulers.** The room thermostat works with a scheduler (HACS Scheduler, or a Home Assistant schedule helper mapped to two presets) that changes its preset or target.
- **Preheating**, based on the model of Intelligent Heating Pilot (IHP):
  - It learns each room's dead time and heating slope, and starts the next scheduled comfort period early, so the room reaches it on time.
  - It learns only from full-demand heating, so the narrow valve band doesn't distort the slope.
  - Unlike IHP, the slope depends on the outdoor temperature.
- **4-hour log** per room: one line per regulation cycle with room, outdoor, target, preset, demand, preheat state and each TRV's opening, onboard temperature and limit. It can be downloaded as the room's diagnostics file.
- **Basic and expert settings.** Setup and the main options show only easy settings:
  - sensors and TRVs;
  - preset temperatures;
  - the scheduler;
  - each TRV's maximum temperature.

  Fine-tuning goes in a collapsed **Expert** section: band, learning, regulation gains, preheat and timing.

Not included: humidity or cloud corrections to preheating, letting the room cool early before an eco period, open-window or presence detection, boiler control, and the valve linearisation curve (tried and dropped).

## Capabilities

### New Capabilities

- `room-setup`: setting up a room (sensors, TRVs, per-TRV limit and optional crack point), basic and expert settings, changing a room's TRVs, one room per TRV, and old entries.
- `room-regulation`: the room thermostat with presets and frost protection, the TRV setpoint showing the room target and knob changes, the PI loop with outdoor temperature and its deadband, sharing demand across TRVs, taking over the TRVZB's own control, unavailable sensors or TRVs, learning inputs in a room, one search per room at a time, and the room diagnostics and 4-hour log.
- `room-preheat`: working with a scheduler, learning dead time and heating slope from full-demand heating, the outdoor-temperature dependence, and starting a scheduled comfort period early.
- `valve-exercise`: the monthly full stroke and the daily move to the top of the band, both only below 10 °C outside, and how they avoid disturbing learning, limits and battery.

### Modified Capabilities

These capabilities come from the in-flight change `add-trv-crack-point-calibration`, which must be archived first:

- `trv-setup`: the VTherm-specific requirements are removed: one entry per TRV, the setup form, VTherm wiring guidance, the valve demand number and VTherm discovery.
- `valve-command-mapping`: demand comes from the room rather than VTherm, demand-driven opening changes are calmed (hysteresis, minimum 30 min between moves, one step at a time), and valve moves are counted.
- `crack-point-learning`: the target, heating state and room temperature come from the room thermostat, and the VTherm event-log requirement is removed.

## Impact

- `custom_components/trv_crack_point/`:
  - **Removed:** the VTherm config flow, `discovery.py` (VTherm part), `vtherm_log.py`, and the valve demand number.
  - **New:** a room config flow and an options flow with an expert section, `RoomController`, a climate platform, and diagnostics.
  - **New pure modules:** `core/regulation.py` (PI) and `core/preheat.py` (cycle detection, slope fit, anticipation).
  - **Changed:** `CrackPointController` becomes a per-TRV controller driven by the room.
- `core/` mapping, limiter, learner, calibration, onboard and resting are reused unchanged.
- `sim/`: one room with several radiators, the PI loop and preheating, used to tune defaults.
- `README.md` is rewritten for room setup. `openspec/config.yaml`'s context (which mentions VTherm) is updated.
- No new dependencies. Works on Home Assistant 2025.1 or later. HACS Scheduler is optional.
