# Design

## Context

- `CrackPointController` (coordinator.py) runs one TRV per config entry today:
  - Its demand comes from a number entity that VTherm writes.
  - It reads room temperature, target and heat mode from the VTherm climate state.
  - Store key, unique ids, device, issue ids and logbook name all derive from `entry.entry_id` / `entry.title`.
- The pure core (`core/`: mapping, limiter, learner, calibration, gating, onboard, resting) has no Home Assistant imports and no notion of VTherm. It is reused as it is.
- The TRVZB only regulates in a window of about 3 points above its crack point C. The band is C−1 (closed), C, C+1, C+2 (full), so heat output per demand step is coarse and varies by radiator.
- The test environment runs Home Assistant 2025.1. It has collapsible form sections (`data_entry_flow.section`), but no config sub-entries (2025.3).
- Intelligent Heating Pilot (IHP, MIT, RastaChaum) is a preheating layer over VTherm:
  - It learns a dead time (until +0.2 °C) and a heating slope (°C/h) per cycle, from recorder history, using plain averages.
  - It predicts the start as dead time + ΔT ÷ slope, kept between 10 min and 6 h.
  - It triggers the scheduler's next slot early.
  - It doesn't set valve positions, and doesn't yet use outdoor temperature.
- Per-TRV requirements come from the in-flight change `add-trv-crack-point-calibration`.

## Goals / Non-Goals

**Goals:**
- One room entry regulates all its TRVs, with no VTherm.
- Every regulation and preheat decision is aware of the narrow band.
- Few valve writes.
- Basic settings that a non-expert can fill in. Everything else has a default.

**Non-Goals:**
- Humidity or cloud corrections; letting the room cool early before an eco period.
- Open-window or presence detection; boiler control.
- Schedulers other than HACS Scheduler and Home Assistant schedule helpers.
- Migrating VTherm-mode entries automatically, since there is no room sensor to migrate to.

## Decisions

### 1. Room controller drives per-TRV controllers

`RoomController` owns the room state:
- thermostat mode, preset and target;
- the PI loop, preheat and schedule tracking;
- the 4-hour log.

`CrackPointController` becomes `TrvController`:
- It takes a TRV key and a reference to its room instead of an entry.
- It reads the room temperature, target, heating state and demand from the room.
- It writes logbook entries under the room.

The TRV key is `"{entry_id}_{trv_object_id}"`. It sets the store file, unique ids, device and issue ids. VTherm-specific code is deleted, not abstracted.

### 2. TRVs kept in the room entry's options, not in sub-entries

`entry.options["trvs"]` holds one dict per TRV: climate entity, discovered entities, limit, and the initial crack point. The options flow is a menu:
- Basic settings
- Expert settings
- Add TRV
- Remove TRV

Saving reloads the entry. Removing a TRV deletes its store file and device. Sub-entries would need Home Assistant 2025.3 or later; moving to them can be a later change.

### 3. Basic vs expert settings

**Config flow, basic only:** a menu: add a room, or global settings. A room asks for its name, room sensor, TRVs, and whether it uses the outdoor sensor, then per TRV the limit and optional crack point.

**Global settings** are one more config entry (`data.kind = "global"`, unique id `global`) holding the outdoor sensor shared by all rooms. Each room has a `use_outdoor` switch: on, the outdoor temperature feeds the PI loop's outdoor term and the preheat fit; off, both run without it. Valve exercise always reads the global sensor, since it is about the heating season rather than this room's regulation. Changing the global sensor reloads every room.

**Options:**
- *Basic settings:* the room sensor and the use-outdoor switch, the comfort, eco and away temperatures, the scheduler entities, preheating on or off, and each TRV's limit.
- *Expert settings:* one form with collapsed sections:
  - **Valve band:** closed offset, open span, hysteresis, minimum time between moves.
  - **Exercise:** exercise time, outdoor threshold, daily move on or off.
  - **Learning:** hold time, settle time, thresholds, evidence, cooldown, range, search start and max, resting override, heat-source entity.
  - **Regulation:** cycle, deadband, Kp, Ki, Ko, fallback demand, frost temperature.
  - **Preheat:** default slope, default dead time, margin, minimum and maximum anticipation, retention, re-plan delta.
  - **Writes:** retry interval, recalibration delay.

Every expert field has a default and a one-line description. A **Reset to defaults** choice sits in the expert menu.

### 4. Regulation: PI with outdoor term

Every cycle (default 5 min):

`demand = clamp(Kp·e + I + Ko·(target − outdoor), 0, 100)`, with `e = target − room`.

- `I += Ki·e·dt` only while the unclamped output is inside 0–100.
- `I` is frozen during preheat, calibration or recalibration of any TRV, and fallback.
- Inside the deadband (default ±0.2 K) neither the P nor the I part changes: the demand is held.
- Defaults favour a slow, integral-led loop: a modest Kp (35 %/K, just enough that 3 K below target gives 100 %), Ki around 10 %/(K·h), and Ko 1 %/K. The demand creeps to the lowest value that holds the target instead of reacting to every 0.1 K. They are tuned in simulation against both room accuracy and valve moves per day.
- It lives in pure `core/regulation.py` with an injected clock and is persisted.
- Sampling only at the cycle, plus the band's four positions and the existing write gate, keeps writes rare.

Why not TPI: it's proportional only, which leaves a lasting offset that the coarse band makes visible. IHP doesn't replace a regulator; it sits on top of one, so this loop is still needed.

### 5. Presets and frost protection

The climate entity uses the standard Home Assistant presets:

| Preset | Default |
|---|---|
| comfort | 21 °C |
| eco | 20 °C |
| away | 18 °C |
| none | manual target |

- `climate.set_temperature` sets preset none.
- Changing a preset's temperature in the options applies right away if that preset is active.
- In off mode the room still heats if it falls below the frost temperature (expert, default 7 °C). There it runs at the fallback demand until it is 1 K above.
- Mode, preset and manual target are restored after a restart.

### 6. Schedulers

The room's basic settings take any number of scheduler entities:

- **HACS Scheduler** `switch.schedule_*` entities whose actions target this room's climate.
  - They are found automatically and can be changed.
  - The scheduler itself calls `climate.set_preset_mode` or `set_temperature`, so the thermostat just follows.
  - For preheating, the room reads the next trigger time and its action (preset or temperature) from the switch's attributes. At the predicted start it calls `scheduler.run_action` for that schedule, so the scheduler's own conditions still apply.
  - If `run_action` is unavailable, it applies the action itself.
- **Home Assistant `schedule.*` helper.**
  - The room applies it: on means comfort, off means eco (both presets set in basic settings).
  - The next change comes from its `next_event` attribute.

The attribute names (`next_trigger`, `actions`) are assumptions, checked against the installed Scheduler first (task 1.1).

A manual change to the thermostat during a preheat stops the preheat and is kept until the next scheduled change.

### 7. Preheat learning that works around the narrow band

Pure `core/preheat.py`, fed by the room every cycle. It learns online into its own storage and does no recorder queries.

**What counts as a cycle:** a period with demand at 100 %, either during a preheat or when the PI loop saturates, starting with the room at least 0.3 K below target. While demand is 100 %, every calibrated TRV sits at C+2, so heat output is the same from one cycle to the next. Partial-demand periods sit at C or C+1 and vary by radiator, so they are never used.

**Measurements:**
- Dead time: until the room is 0.2 K above the start.
- Slope: the rise after the dead time, over the time after it.
- The cycle ends when demand leaves 100 %, the room reaches target, or the room gains less than 0.1 K in an hour.

**Discarded cycles:**
- any TRV calibrating, recalibrating, searching or uncalibrated;
- room sensor fallback;
- the target lowered during the cycle;
- less than 5 min of effective heating, or less than 0.2 K rise.

Cycles where a TRV's onboard limit throttled are kept and flagged: the limit also applies during real preheats.

**Stored per cycle:** time, dead time, slope, mean room temperature, mean outdoor temperature and the flags. Cycles are kept 30 days.

**Outdoor dependence:**
- With at least 6 cycles spanning at least 5 K of indoor minus outdoor temperature, the slope is fitted by least squares as `slope = a − b·(T_room − T_out)`, with `b ≥ 0`.
- Otherwise it uses the mean slope. With no cycles it uses the default (expert, 1.0 °C/h), which is lower than IHP's 2.0 because covered radiators on a narrow band heat slowly.
- Dead time is the mean of the cycles (default 15 min).

**Prediction:** `anticipation = dead + (target_next − 0.2 − room − 0.2)/slope·60 + margin(5 min)`, kept between 10 min and 6 h. The two 0.2 K terms are the handover band and the rise already made during the dead time; simulation (task 2.4) showed that without them every preheat arrived about 30 minutes early. It uses the current outdoor temperature in the fit.
- It's recomputed every cycle.
- Once a preheat has started, it is withdrawn only when a new prediction, from the room as it is now, could start at least 15 min later than now. A preheat on track is kept, since its remaining anticipation shrinks with the remaining time.

**During a preheat:**
- Target is the next slot's target, and demand is forced to 100 %.
- At target − 0.2 K the PI loop takes over with its integral as it was before the preheat. This avoids overshoot.

### 8. 4-hour log

The room keeps a ring buffer of 4 h at one line per cycle (48 lines at the default cycle), plus event lines:
- preset, mode or target changes;
- preheat planned, started and ended;
- fallback;
- crack point changes;
- limiting;
- searches.

Each cycle line holds:
- time, room, outdoor, target, preset;
- demand and its P, I and outdoor parts;
- preheat state;
- for each TRV: crack point, mapped and applied opening, onboard temperature, cap and learning status.

The buffer is persisted with the room state, so it survives a restart. It is exported via `diagnostics.py`, and the last line shows on the room demand sensor. The size is fixed by time (4 h), not by line count, so a changed cycle keeps the window.

### 9. TRV setpoint mirrors the room target; the knob sets it

The opening and closing degrees are always written as a pair (O, 100 − O). So the valve sits at O whether or not the TRVZB's own regulation thinks it is heating, and its setpoint has no effect on the valve. That frees the setpoint to be useful:
- **Mirror:** every TRV is kept in heat mode with its setpoint equal to the room target, rounded to the TRV's 0.5 °C step. The TRV's display shows the room target. Writing a setpoint is a radio message only; the motor doesn't move.
- **Knob:** the room remembers the setpoint it last wrote to each TRV. A reported setpoint that differs, and has been stable for 10 s (so a knob turned in steps counts once), is a change by hand. It becomes the room's manual target (preset none), is mirrored to the other TRVs, and stops a running preheat.
- A TRV mode changed on the device is set back to heat, at most once per retry interval.
- **Off mode** (without frost need) sends each TRV to its closed position, crack point − 1, not 0. That saves motor travel, and the monthly stroke covers the full range.

Task 1.1 checks on a real TRVZB that a setpoint far below the onboard reading doesn't move the valve when the pair is written.

### 10. Old VTherm-mode entries

The config entry version becomes 2. Version 1 entries load a stub controller with no entities, which raises the repair issue `vtherm_mode_removed`. The issue gives the stored crack point and tells the user to delete the entry, remove the valve demand entity from VTherm, and add the TRV to a room with that crack point.

### 11. All TRVs of a room calibrate at the same time

Each TRV starts on its own once the room is below target. Taking turns kept the room warm but took most of a day with three TRVs, and the others heated on unchecked crack points. Together it takes a few hours, and neighbouring radiators do not disturb the measurement.

### 12. Calm valve movement

The goal is a valve that sits still at the lowest opening that holds the room. There are three layers:
1. **Room:** the deadband and slow PI loop (§4) keep the demand steady.
2. **Per TRV, in `core/mapping.py`:** a demand-driven change needs:
   - the demand past a step boundary by more than the hysteresis (default 10 %);
   - the current opening held for at least the minimum time between moves (expert setting, default 30 min). The deadband and hysteresis usually keep openings longer than that; the 30 min is a hard floor against back-and-forth. It also matches the learning hold time, so every demand-driven opening lasts long enough for a hold to be judged.
   - and it moves only one step at a time.

   Everything else bypasses these rules: limit, calibration, recalibration, exercise, preheat start and end, and mode, preset or target changes.
3. **Write gate:** unchanged; it writes only when the applied opening differs from what the TRV reports.

Each TRV counts moves per day by cause and shows today's and yesterday's counts. Simulation task 2.4 targets at most about 12 moves per TRV per day in steady weather.

### 13. Valve exercise

A per-TRV exercise scheduler is driven by the room's tick:
- **Monthly:** on the 1st at the exercise time (default 09:00), only when it is below the outdoor threshold (default 10 °C), the existing recalibration routine runs: 100, then the delay, then 0, then the applied opening. TRVs go one after another, 2 min apart. On a mild 1st, or without an outdoor reading, that month is skipped.
- **Daily:** once, at the exercise time (09:00), when the outdoor temperature is below 10 °C, each TRV is moved to C + open span once, held only for the recalibration delay (10 s), then back to the opening it had before. At most one daily move per TRV per day. It is skipped if the TRV was at the top of its band in the last 24 h (tracked from the write gate), so heating days cost nothing extra. Without an outdoor reading it is skipped. The monthly stroke counts as that day's move.
- **Limits and learning:**
  - The daily move respects the limiter cap.
  - Learning treats exercise like a recalibration: the gate is paused and the hold restarted.
  - Preheat learning discards a cycle containing a full stroke.
- **When busy or unavailable:** the exercise is postponed while the TRV is busy or unavailable. A missed monthly stroke runs at the next exercise time.
- **Persisted:** the last-run times go into the TRV's store.

## Risks / Trade-offs

- [The TRVZB still moves the valve when its own setpoint is below its onboard reading, even with the pair written] → Task 1.1 runs first, on a real TRV. If it does, fall back to keeping the setpoint at max and dropping knob control.
- [HACS Scheduler attribute or service names differ] → Task 1.1 reads them from the installed Scheduler. If `run_action` is missing, the room applies the action directly.
- [Few full-demand cycles, so learning is slow and the first preheats start late] → PI saturation also counts as a cycle; the default slope is conservative (starts early, not late); the slope and cycle count show on sensors.
- [The outdoor fit is unstable with little spread] → It's used only with 6+ cycles over 5 K+ and `b ≥ 0`; otherwise the mean is used.
- [The onboard limit makes preheat cycles slower than the radiator could manage] → That's intended, since a real preheat is limited the same way. Cycles are flagged so this can be analysed.
- [Calm movement makes the room react slower to real changes] → Target and preset changes, preheat and off bypass it. Errors beyond the deadband still move the demand every cycle, and only the valve's step-by-step following is slowed. Simulation checks room accuracy together with the move count.
- [Exercise adds motor moves] → Both exercises run only below 10 °C outside. The daily one adds at most two moves per TRV per day, and none on days the TRV reached the top of its band anyway.
- [The setpoint mirror adds Zigbee messages] → One per TRV per target change; no motor movement.
- [One loop for unequal radiators] → Each TRV maps the same demand onto its own band, and the onboard limit caps the hot one.
- [Deleting VTherm mode breaks existing users] → The rollout of the VTherm version has not happened (tasks 6.x of `add-trv-crack-point-calibration`). Old entries get a repair issue with their crack point.

## Migration Plan

1. For each VTherm-mode entry, note its crack point, delete the entry, and restore VTherm's own opening entity for that underlying (or delete that VTherm).
2. Add a room with the TRVs, entering their known crack points.
3. Rollback: delete the room. The TRVZBs keep their last opening and closing degrees, so reset them (for example 100 / 0) in Zigbee2MQTT.

## Open Questions

- None. The exercise time (09:00) and the daily move's hold (the recalibration delay, 10 s) are expert settings.
