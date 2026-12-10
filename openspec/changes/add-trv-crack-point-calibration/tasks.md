# Tasks

## 1. Project setup and ground truth

- [x] 1.1 Initialise a git repository with `custom_components/trv_crack_point/` (manifest.json, `__init__.py`), `hacs.json`, `tests/`, `sim/`, `pyproject.toml` with `pytest-homeassistant-custom-component`; verify `pytest` runs and collects zero tests without errors
- [ ] 1.2 Collect one real TRVZB's Z2M entity ids, device registry entry and attributes from the user's HA (Developer tools → States export) into `tests/fixtures/trvzb_z2m.json`; verify the fixture contains the climate, opening-degree and closing-degree entities on one device, and record in `README.md` whether the TRVZB screen can be set (via Z2M or on the device) to show only the setpoint
- [ ] 1.3 Export 7 days of HA history (TRV `local_temperature`, `local_temperature_calibration`, `temperature_sensor_select`, valve opening, VTherm current/target temperature) for 2 covered TRVs as CSV into `sim/data/`; verify and record in `sim/README.md` the local temperature reporting interval and resolution, the calibration offset range, and how fast the covered TRV warms after opening and cools after closing

## 2. Core mapping (pure)

- [x] 2.1 Implement `core/mapping.py` (band from C, closed offset, open span; demand→opening with equal steps; clamping); verify unit tests cover every scenario in specs/valve-command-mapping "Control band definition" and "Demand to opening mapping"
- [x] 2.2 Implement `core/onboard.py` (raw = reported − offset; external-sensor flag; offset-changed marker); verify unit tests for the "Calibration offset set on the TRV", "External sensor selected" and "Offset changes during a hold" scenarios pass
- [x] 2.3 Implement `core/limiter.py` (cap ratchet: step down at or above the limit, hold in the margin, step up at or below limit − margin, floor at closed position, frozen when raw temperature unavailable) and `applied = min(mapped, cap)`; verify unit tests for every "Onboard temperature limit" scenario pass
- [x] 2.4 Implement write-decision logic (pair O / 100−O, redundant-write suppression, retry interval); verify unit tests for the "Opening and closing degrees written together" and "Redundant write suppression" scenarios pass

## 3. Learning engine (pure)

- [x] 3.1 Implement hold tracking and the open-position flow classifier in `core/learner.py` with an injected clock, using the raw onboard temperature; verify unit tests for flow, no-flow and inconclusive holds pass
- [x] 3.2 Implement the closed-position leak classifier (settle time, margin above room, not falling over the last 30 min); verify unit tests for "Cover still warm after closing", "Valve leaks when it should be closed" and "Valve truly closed" pass
- [x] 3.3 Implement leak/dead-band evidence (3 consecutive), opposite-direction reset, 24-h cooldown, ±1 steps and bounds (returning a "bound reached" outcome); verify unit tests for every scenario from "Leak evidence" to "Learning bounds and rate limit" pass
- [x] 3.4 Implement gating inputs (learning on, thermostat heat mode, temperatures available, external sensor, limiter capping, heat source, calibration running); verify unit tests show gated holds are discarded, including "Limit capping the valve"
- [x] 3.5 Implement `core/calibration.py` step-up routine (settle time, step per hold, success, no flow, limit reached counts as flow, cancel, room-too-warm refusal); verify unit tests for each "Active calibration" scenario pass
- [x] 3.6 Implement the per-TRV resting difference (samples in any valve state while not gated, 30-min spacing, 7-day window, 10th percentile, valid from 4 samples, manual override) and use it in the leak and cover-started-cool checks; verify unit tests for every "Resting difference per TRV" scenario and "Leak on a TRV that normally reads colder" pass

- [x] 3.7 Automatic crack point calibration: no crack point asked at setup; a search calibration (10–40 %) starts by itself while the crack point is not calibrated (new TRV, learning bound reached, check without flow); each result re-centres learning; manual crack point counts as calibrated; retry after 24 h on no flow or cancel; entries with a stored expected value count as calibrated; verify unit and integration tests for every "Automatic calibration" scenario pass

## 4. Simulation and default tuning

- [ ] 4.1 Build `sim/radiator.py`: room + radiator + covered-TRV-air thermal model (warming and cooling rates fitted to the 1.3 data) with a crack point that drifts ±1 on a schedule, driven by a simple TPI demand; verify plotted room temperature overshoots/undershoots with a fixed band (reproduces the user's problem)
- [ ] 4.2 Run the learner and limiter in the simulation and replay the CSVs from 1.3; tune hold time, settle time and flow/no-flow/leak thresholds; verify the learner tracks a ±1 drift within 5 simulated days with no false adjustment in 30 simulated days without drift, that the onboard temperature stays ≤ 35 °C + 1 K, and write the results to `sim/README.md`
- [x] 4.3 Add a cold-wall scenario to the simulation (TRV reads 3 K below the room at rest); verify the learner tracks ±1 drift in both directions and makes no false change in 30 days without drift

## 5. Home Assistant integration

- [ ] 5.1 Implement `discovery.py` (opening/closing, calibration and sensor-selection entities from the TRV's device; owning VTherm by underlying attribute); verify tests with the 1.2 fixture cover found, disabled-entity, onboard-sensor-entities and no/multiple-VTherm cases
- [x] 5.2 Implement the config flow (TRV + expected crack point + limit 35 °C, manual-pick fallbacks, duplicate abort, completion message with VTherm wiring and internal-sensor note) and the options flow (expected crack point, offsets, limit, margin, step interval, hold/settle time, thresholds, evidence count, cooldown, range, heat-source entity, retry interval); verify config-flow tests for every specs/trv-setup scenario pass, including "Expected crack point is only a starting point"
- [x] 5.3 Implement `storage.py` and `coordinator.py` (state listeners, raw onboard temperature, mapping + limiter, TRV writes, unavailable handling, learner/calibration drive, logbook events, repair issues incl. external sensor); verify integration tests with mocked TRV entities: demand 50 % → writes 22/78; onboard 35.2 °C steps 23→22→21 at 10-min intervals; crack change re-applies; TRV unavailable then available sends once; restart restores crack point 22 and the cap
- [x] 5.4 Implement entity platforms (demand number, crack point number, limit number, raw onboard temperature sensor, applied opening sensor, learning switch, calibration button, recalibration button, learning status sensor with attributes); verify a test asserts all nine entities exist under one device and that setting crack point manually logs a "manual" change
- [x] 5.5 Implement valve recalibration (100 → delay → 0 → mapped, demand buffered, evidence reset); verify an integration test for the "Recalibrate a wrapped TRV" scenario passes
- [ ] 5.6 Write `README.md`: install via HACS custom repository and manual copy, per-TRV setup, exact VTherm re-wiring steps, rollback, and the meaning of each entity; verify each step against a fresh HA dev instance (`hass -c` with the integration and a mocked TRV)
- [x] 5.7 Persist the resting difference, add the manual override to the options flow, and show it on the learning status sensor; verify an integration test where the override is used and the value survives a reload
- [x] 5.8 Write logbook messages, limiting start/end, calibration start/result, external-sensor pause and bound reached to the owning VTherm's event log through vtherm_api's log collector, skipping silently when it is not available; verify tests for every "Entries in the thermostat's event log" scenario pass

## 6. Rollout on the real system

- [ ] 6.1 Install on the HA server, set the TRV's sensor selection to internal, configure one TRV with learning off, re-wire its VTherm underlying; verify for 24 h in HA history that applied openings follow the band, the raw onboard temperature stays ≤ 36 °C and the room holds target ±0.3 K
- [ ] 6.2 Turn learning on for that TRV, then run active calibration once; verify the learning status shows the calibrated crack point and history, and that over 7 days the crack point moved at most once per 24 h with no repair issue
- [ ] 6.3 Configure the remaining TRVs one at a time; verify after 7 days that each shows a learning status other than "bound reached" or "gated"

## Workflow follow-up

- Archive the change with `openspec archive add-trv-crack-point-calibration` once the rollout in group 6 is accepted.
