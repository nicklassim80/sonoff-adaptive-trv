# Design

## Context

- Today: each room has a Versatile Thermostat (VTherm) `over_climate` thermostat with direct valve control. Its underlyings are Sonoff TRVZB climate entities paired through Zigbee2MQTT (Z2M). VTherm writes its TPI output (0–100 %) to each TRV's `valve_opening_degree` number, adjusted by the per-valve `min_opening_degrees` / `max_opening_degrees` lists, `opening_threshold` and `max_closing_degree`.
- Those settings can only be changed in VTherm's config/options flow, with one comma-separated list covering all TRVs of the thermostat. VTherm offers no runtime service for them (only `set_tpi_parameters` and `recalibrate_valves`) and has no automatic valve calibration (checked against VTherm 12.0 docs).
- VTherm 9.3+ exposes a plugin hook (`vtherm_api`) that can adjust the valve command, but that API has changed between releases.
- The TRVZB has an internal temperature sensor in its body, next to the valve. The user's radiators have **covers**, so the TRV sits in the air the radiator heats: it warms clearly when water flows and cools slowly after the valve closes. Z2M reports it as the climate entity's `local_temperature`, which equals onboard reading + `local_temperature_calibration` and is replaced entirely when `temperature_sensor_select` is set to external.
- The user wants low return temperatures. The onboard temperature under the cover is the available proxy for radiator temperature.
- Home Assistant runs on a separate server. This repository is only for development.

See proposal.md for motivation.

## Goals / Non-Goals

**Goals:**
- Move all valve-band tuning out of VTherm, into a per-TRV layer that VTherm writes into without knowing about it.
- Keep the learning engine pure and simulation-testable, without Home Assistant.
- Make the battery and motor cost of the system no worse than today in steady state.

**Non-Goals:**
- Changing VTherm's TPI/SmartPI behaviour or coefficients.
- Sub-percent dithering between whole-percent openings (possible follow-up once learning is proven).
- Radiator surface or flow sensors as inputs (the learning engine takes its signal through an interface, so they can be added later).
- Supporting ZHA or other TRV models in v1. Entity discovery is isolated so they can be added.

## Decisions

### D1. Proxy "valve demand" entity between VTherm and the TRV
VTherm's opening entity for each underlying is re-pointed to a virtual `number` that the integration owns. The integration maps that value and writes the real Z2M entities.
- *Why*: needs no VTherm code or config internals beyond its documented "opening entity per underlying" field. It works with any VTherm version that supports direct valve control and leaves per-TRV state per TRV.
- *Alternatives*: (a) VTherm plugin via `vtherm_api`: tightest, but tied to an unstable API and to VTherm's release cycle. (b) Rewriting VTherm's `min/max_opening_degrees` through its options flow programmatically: fragile, rewrites every TRV of the thermostat, and reloads VTherm on every change. Both rejected.

### D2. Mapping in whole-percent steps; closed position is C − 1, not 0
With defaults, the band is three positions: C−1 (closed), C, C+1. Demand > 0 is split into equal halves over C and C+1, so the smallest non-zero demand always cracks the valve open.
- *Why C−1 rather than 0*: the motor travels less (faster response, less battery), and a leak at the closed position becomes visible. That is the signal used to learn that the crack point has drifted down. Leak risk is bounded by learning (D4) and the user can set the closed offset larger.
- *Alternative*: continuous mapping with dithering in time. Deferred (Non-Goals) because every extra step change costs battery and the TRVZB only accepts integer percent.

### D3. Always write opening and closing degree as a pair (O, 100 − O)
The TRVZB applies `valve_opening_degree` while it thinks it is heating and `valve_closing_degree` otherwise. Its own heating decision is based on its internal sensor, which differs from the room. Writing the pair pins the valve to O in both states. VTherm's own closing entity is left empty so the two writers never fight.

### D4. Learning signal: raw onboard temperature, judged differently when open and when closed
- **Raw onboard temperature** = `local_temperature` − `local_temperature_calibration`, recomputed on every state change of either entity. A hold during which the offset changed is discarded, because the two Zigbee reports may arrive apart. If `temperature_sensor_select` is external, learning and the limit pause (repair issue).
  - The user wants the TRV display to show the target temperature, so no display offset is needed. VTherm's device temperature sync is turned off for wrapped TRVs and the offset stays 0. The subtraction is kept as a safeguard against a manually set offset.
- **At open positions (≥ C)**: rise over a 30-min hold. ≥ 1.0 K is flow, ≤ 0.2 K is no flow. Judged only when the hold was entered from a lower opening and the cover started within the leak margin of room temperature. A warm cover lags a hot radiator or cools regardless of the valve, which gave false results in simulation.
- **At the closed position**: covers make a "rise" test useless right after closing, because the enclosure is still hot and cooling. Instead, after a 2-h settle, it is a leak if the onboard temperature is ≥ room + 2.0 K and has not fallen over the last 30 min. Cooling toward room temperature means closed. A long closed period is judged again after every settle period. Otherwise a persistent leak was judged only once and never reached 3 observations (found in simulation).
- **Resting difference** per TRV: a TRV by a cold wall can read a few K below the room sensor even with no flow, which would hide leaks and let warm covers pass as cool. Both room-relative checks therefore use room + resting difference. It is the 10th percentile of onboard − room over 7 days, sampled at most every 30 min whenever learning is not gated, in any valve state. Heating and leaks only push samples up, so the low percentile stays near the resting gap. Until 4 samples exist those checks wait. A first version sampled only in settled closed periods (≥ 2 h). In simulation the valve was almost never closed that long, because VTherm pulses it every hour or two, so the value was never measured. In simulation the any-state estimate is about 2 K warmer than the true gap, because the radiator is rarely fully cold. The bias is the same for every TRV, and leaks still have to warm the TRV about 4 K above its true rest to be noticed. A manual value in the options overrides it. *Alternative*: a fixed offset entered at setup. Rejected as the only mechanism because the gap changes with season and outdoor temperature.
- **Dead-band evidence** allows the room to be up to 0.2 K above target. A strict "below target" rule discarded half the clean observations, which happen right at target after the morning setpoint change.
- **Slow adaptation**: the calibrated crack point is the start value and learning centre. Steps are ±1, need 3 consecutive same-direction evidences, at most one per 24 h, within ±3 of the centre. Past a bound → the crack point is marked not calibrated and a new search runs, not an adjustment.
- **No crack point input**: a new TRV gets a provisional 21 % (used only for mapping) and an automatic search from 10 % to 40 % once the room is below target while heating. Searching starts low because stepping up only finds the first flow without hysteresis ambiguity. A one-time ~6 h search is cheaper than asking users for a value they can't know.
- *Why this signal*: it is on every TRVZB, local to the valve (unlike room temperature, which is slow and shared by several TRVs), and amplified by the cover. `hvac_action` / `running_state` was rejected because VTherm documents it as unreliable on the TRVZB.
- *Gating*: learning is skipped while the heat source is off (optional entity), while VTherm is off or in window-open/presence-off states, while the temperature limit is capping, and during calibration or recalibration.

### D4a. Onboard temperature limit as a slow ratchet on the opening
`applied = min(mapped, cap)`. While raw onboard ≥ limit (default 35 °C), cap −1 every 10 min, down to the closed position. While ≤ limit − 2 K, cap +1 every 10 min until it no longer limits. Between the two the cap holds.
- *Why a 1 %-per-10-min ratchet*: one step in this band is a large change in flow, and the covered sensor reacts in minutes, so bigger or faster steps would oscillate and spend battery. The 2 K margin prevents chattering around the limit.
- *Why cap the opening rather than lower the VTherm target*: it only throttles the hot radiator and leaves room control and the other TRVs in the room alone.
- *Alternative*: a PI loop on onboard temperature. Rejected for v1: it gives little in a 4-position band and is harder to make battery-friendly.
- *Interaction*: VTherm may keep asking for more heat while the cap holds. That is intended: the room heats slower but return temperatures stay low. The status sensor shows "limiting" so the cause is visible.

### D5. Active calibration as an explicit, cancellable routine
Step-up from crack point − 2 (check) or from 10 % (search) after the 2-h settle, one hold per step, using the same flow classifier as passive learning. Steps up only, so the first flow found is the crack point, with no hysteresis ambiguity from coming down. Demand from VTherm is buffered and re-applied at the end.

### D6. Code structure: pure core + thin HA layer
```
custom_components/trv_crack_point/
  core/mapping.py      # band + demand→opening (pure)
  core/limiter.py      # onboard temperature cap ratchet (pure)
  core/onboard.py      # raw onboard temperature from reported value + offset (pure)
  core/gating.py       # when holds may produce evidence (pure)
  core/learner.py      # hold tracking, classifier, evidence, bounds (pure, injected clock)
  core/calibration.py  # active calibration state machine (pure)
  discovery.py         # Z2M device → opening/closing entities, owning VTherm
  coordinator.py       # per-entry runtime: listens to states, drives core, writes TRV
  config_flow.py, number.py, sensor.py, switch.py, button.py, repairs.py
  storage.py           # helpers.storage.Store per entry
tests/                 # pytest-homeassistant-custom-component
sim/                   # offline radiator/room model to tune defaults
```
- *Why*: the core can be unit-tested and run against a simulated radiator with a drifting crack point to tune thresholds, without Home Assistant.

### D7. Persistence with `helpers.storage.Store`, not entity restore
Crack point, evidence counters, cooldown timestamp and change history live in one store file per entry. A single file is atomic and holds history, which entity restore can't do cleanly. The crack point `number` reads from it.

### D8. Distribution via a Git repository installed as a HACS custom repository
Include `hacs.json` and `manifest.json` with a version. A manual copy into `/config/custom_components/` over Samba/SSH stays documented as the fallback.

### D9. Entries in VTherm's event log
VTherm's event log is plain Python logging. Records from any logger created with `vtherm_api.log_collector.get_vtherm_logger` go to an in-memory ring buffer (4 h by default). VTherm's `download_logs` action filters it per thermostat by the text before the first " - " in the message: `<Prefix>-<VTherm name>` matches. `write_event_log(logger, label, message)` writes the highlighted "NEW EVENT" line. The integration imports these at runtime (vtherm_api is installed with VTherm), uses the label `TRVCrackPoint-<VTherm name>`, and skips the entries if the import fails. *Alternative*: a HA bus event for VTherm to pick up. Rejected because VTherm offers no service or event for adding entries.

*Noted for later*: vtherm_api 0.14 also offers a valve write hook (`async_before_valve_write`) that lets a VTherm plugin change the opening degree before VTherm writes it. It could replace the virtual valve-demand entity of D1. Not adopted in this change.

## Risks / Trade-offs

- [TRVZB reports `local_temperature` coarsely or rarely, so rises go unseen] → flow threshold of 1.0 K is above the 0.5 K reporting step; verify the Z2M reporting interval on the user's devices before tuning (task 1.3); thresholds are options.
- [Hot pipes or a sunny window warm the TRV body without flow → false leak evidence] → 3 consecutive evidences, 2-h settle, 24-h cooldown, heat-source gating, ±3 bound plus a repair issue, learning switch per TRV.
- [A valve that leaks continuously for more than 7 days lifts its own resting difference and hides the leak] → learning normally catches a leak within hours; the 10th percentile ignores a minority of warm samples; manual override available.
- [Covers make the cooling after closing slow, so leaks are judged late] → accepted. Slow adaptation is the goal, and the closed position is usually held for hours.
- [Limit set too low → room cannot reach target in cold weather] → status shows "limiting"; the limit is a per-TRV number entity that can be raised without reconfiguring.
- [The TRVZB screen may not support showing only the setpoint] → checked in task 1.2. The TRV's target temperature is set by VTherm in any case. If the screen shows the onboard temperature, that is cosmetic only, because control uses the room sensor via VTherm.
- [Holds at C are short because VTherm demand moves around → dead-band evidence is rare] → evidence comes mostly from the closed position, which is held for long; active calibration covers the rest.
- [VTherm's `recalibrate_valves` only exercises the band once wrapped] → own recalibration button (spec: valve-command-mapping); documented as replacing VTherm's for wrapped TRVs.
- [Integration down or uninstalled → VTherm writes to an entity nobody forwards] → valve stays at its last opening. Rollback re-points VTherm to the Z2M opening entity (Migration Plan).
- [Default thresholds wrong for the user's hydronics] → the simulation plus the user's own HA history (exported CSV of TRV local temperature and valve opening) are used to set defaults before rollout.

## Migration Plan

1. Install the integration on the HA server (HACS custom repository).
2. Per TRV: add an entry (TRV climate entity, temperature limit) → note the demand entity shown at the end.
3. In VTherm's options for that room: set the TRV's opening entity to the demand entity, clear its closing entity, and reset its min/max opening degrees to 0/100. Leave `opening_threshold` / `max_closing_degree` at defaults. Turn VTherm's device temperature sync off for this TRV and set `local_temperature_calibration` to 0. Check in Z2M that `temperature_sensor_select` is internal.
4. Start with one TRV and the learning switch off for a day to check the mapping. Then turn learning on.
5. Rollback: in VTherm, re-point the opening/closing entities back to the Z2M entities and restore the old degree lists, then remove the entry.

## Open Questions

- Whether the TRVZB screen can be set to show only the setpoint (affects display only, not control).
- Exact Z2M entity id suffixes on the user's install (`valve_opening_degree` vs `opening_degree`). Discovery matches by device and translation key, so this only affects test fixtures.
- Whether a heat-source entity (boiler or heat pump state) exists in the user's HA. It is optional either way.
