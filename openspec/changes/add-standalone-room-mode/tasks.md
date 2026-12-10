# Tasks

## 1. Ground truth

- [ ] 1.1 On one real TRVZB (unwired from VTherm), write opening/closing pairs 0/100, crack/(100−crack), crack+2 and 100/0. With each pair set, change the TRV's setpoint to 5 °C and to 30 °C. In HA history, verify the valve position follows only the pair and doesn't move with the setpoint or the TRV's own heating state. Turn the knob on the device and note how the setpoint change is reported (steps, delay). Also read one HACS Scheduler `switch.schedule_*` entity's attributes and services, and confirm the next trigger time, its action and `scheduler.run_action` exist under the names used in design.md §6. Record both results in `sim/README.md`
- [x] 1.2 Delete VTherm mode: the VTherm config flow steps, VTherm discovery, `vtherm_log.py`, the valve demand number and their tests. Turn `CrackPointController` into `TrvController`, keyed by a TRV key and driven by a room interface (room temperature, target, heating, demand, log, search token). Verify the remaining tests in `tests/core` pass unchanged, and the TRV controller tests pass against a fake room

## 2. Pure cores

- [x] 2.1 Implement `core/regulation.py` (PI on room error, deadband hold, outdoor term, conditional integration, freeze flag, persistence) with an injected clock. Verify unit tests for every "Room demand" and "Steady demand near target" scenario, including "Colder outside" and no wind-up after 6 h at 100 %
- [x] 2.1a Add calm opening changes to `core/mapping.py` (hysteresis, minimum time between moves, one step at a time, bypass causes) and a per-day move counter by cause. Verify unit tests for every "Calm opening changes" and "Valve move count" scenario
- [x] 2.1b Implement `core/exercise.py` (monthly stroke and daily top-of-band move planning, the outdoor threshold, the skip when already at the top in the last 24 h, the monthly stroke counting as the daily move, postponement, persistence) with an injected clock. Verify unit tests for every valve-exercise scenario except the logbook parts
- [x] 2.2 Implement `core/preheat.py`:
  - cycle detection at 100 % demand, dead time, slope, end conditions;
  - discard rules, with limited cycles kept and flagged;
  - 30-day retention and the outdoor least-squares fit with its fallbacks;
  - anticipation with margin and the 10 min–6 h bounds;
  - the 15-minute re-plan rule.

  Verify unit tests for every scenario in room-preheat "Learning from full-demand heating only", "Cycles that are not learned", "Heating slope depends on outdoor temperature" and "Anticipation prediction"
- [x] 2.3 Implement the 4-hour log buffer (cycle lines, event lines, time-based trimming, persistence). Verify unit tests for "Cycle line content" and "Older than four hours"
- [x] 2.4 Extend `sim/` with a room holding two radiators of different size and crack point, driven by `core/regulation.py` and morning preheats from `core/preheat.py` over varying outdoor temperatures. Tune Kp, Ki, Ko and the default slope so that:
  - the room settles within ±0.3 K of target without lasting offset;
  - preheats reach comfort within ±10 min of the slot after one week;
  - onboard temperatures stay ≤ limit + 1 K;
  - each TRV makes at most about 12 valve moves per day in steady weather.

  Write the defaults, move counts and plots to `sim/README.md`

## 3. Room runtime

- [x] 3.1 Implement `RoomController`:
  - room sensor sampling per cycle;
  - demand to each `TrvController`, and off → each TRV's closed position;
  - frost protection;
  - the room sensor hold, fallback and repair issue;
  - the outdoor sensor optional and unavailable;
  - the frozen integral.

  Verify integration tests for "Demand shared by the room's TRVs", "Frost protection", "Room sensor unavailable", "Outdoor sensor unavailable" and "TRV unavailable in a room"
- [x] 3.2 Mirror the room target to each TRV's setpoint (heat mode, rounded to the TRV step), and turn a stable hand-made setpoint change into the room's manual target (10 s debounce, ignore own writes, stop preheat). Verify integration tests for "Preset change shown on the TRVs", "Knob turned to 22 °C", "Knob turned in steps" and "Next scheduled change"
- [x] 3.2a Run valve exercise from the room's tick through each `TrvController` (recalibration routine for the monthly stroke, staggered 2 min apart; learning paused; preheat cycle discarded; logbook and 4-hour log entries). Verify integration tests for "First of the month", "Mild 1st of the month", "Cold day", "Learning after a stroke" and "TRV offline on the 1st"
- [x] 3.3 Add the one-search-per-room token. Verify an integration test with three uncalibrated TRVs where searches run one after another and the button can start a second
- [x] 3.4 Verify an integration test for "Few valve writes": the room sensor updating every 30 s for an hour writes each TRV only when its applied opening changes
- [x] 3.5 Implement schedulers and preheating in the room:
  - auto-find and select HACS Scheduler entities;
  - apply the on/off presets for a schedule helper;
  - compute the next scheduled target;
  - plan, start (`scheduler.run_action` or the helper preset) and hand over;
  - stop on a manual change;
  - feed cycles to `core/preheat.py`.

  Verify integration tests for every room-preheat scenario under "Works with a scheduler", "Next scheduled target", "Preheating to the next scheduled target" and "Preheat behaviour", with a mocked Scheduler entity and service

## 4. Entities and diagnostics

- [x] 4.1 Add the climate platform:
  - heat/off;
  - presets comfort, eco, away and none, with defaults 21, 20 and 18 °C;
  - target 5–30 °C, step 0.5;
  - current temperature, and the action including frost protection;
  - restored after a restart.

  Verify integration tests for "Room thermostat entity" and "Temperature presets"
- [x] 4.2 Add the room device entities: demand sensor with diagnostic attributes, preheating switch, next preheat start, heating slope, dead time and cycle count sensors. Add per-TRV devices with eight entities each. Verify a test that a room with two TRVs has one room device with seven entities and two TRV devices with eight entities each, plus tests for "Room diagnostics on the demand sensor" and "Preheat diagnostics"
- [x] 4.3 Add `diagnostics.py` exporting the 4-hour log, the room settings and each TRV's learning state, and write the log's event lines and logbook entries under the room. Verify a test for "Download" and that each event type appears in both

## 5. Setup and settings

- [x] 5.1 Replace the config flow with a menu (add a room, global settings with the shared outdoor sensor) and the room flow: name, room sensor, TRVs, use outdoor on/off, then per TRV the limit and optional crack point, with discovery and manual pick. Add the completion note and config entry version 2. Verify config-flow tests for "Room setup form", "Per-TRV inputs in a room", "TRV entities found automatically", "One room per TRV" and "Setup completion note"
- [x] 5.2 Implement the options menu: basic settings, expert settings in collapsed sections with descriptions and reset to defaults, add TRV, and remove TRV with store and device clean-up. Verify tests for "Basic settings", "Opening expert settings", "Reset to defaults", "Adding a third TRV" and "Removing a TRV", including that crack points and preheat learning survive the reload
- [x] 5.3 Add the version 1 stub with the `vtherm_mode_removed` repair issue. Verify a test for "Upgrade with an old entry"
- [x] 5.4 Update `strings.json` and `translations/en.json` for all flows, sections, field descriptions, entities, presets and repair issues. Verify the config-flow tests render every step and section without missing translation keys

## 6. Documentation and rollout

- [x] 6.1 Rewrite `README.md` for room setup:
  - basic vs expert settings;
  - presets, frost protection, and setting the target with a TRV's knob;
  - calm valve movement, the move counts, and valve exercise;
  - using HACS Scheduler or a schedule helper, and how preheating learns;
  - the 4-hour log and diagnostics download;
  - migrating from the VTherm version, and rollback.

  Update `openspec/config.yaml`'s context to drop VTherm. Verify each README step against a mocked HA instance
- [ ] 6.2 Set up one real room with a HACS Scheduler schedule. Over 7 days in HA history and the diagnostics log, verify:
  - the room holds target ±0.3 K;
  - each TRV's search ran once, one at a time;
  - mornings after day 3 reach comfort within ±15 min of the slot;
  - no onboard temperature exceeded its limit + 1 K;
  - the monthly stroke and daily moves ran only below 10 °C outside (the stroke on the 1st, if inside the 7 days);
  - each TRV averaged at most 15 valve moves per day.

## Workflow follow-up

- Archive `add-trv-crack-point-calibration` before this change, so the per-TRV specs this change modifies exist in `openspec/specs/`. After archiving this change, update the `valve-command-mapping` and `trv-setup` main spec purposes, which still mention Versatile Thermostat.
- Archive this change with `openspec archive add-standalone-room-mode` once rollout 6.2 is accepted.
