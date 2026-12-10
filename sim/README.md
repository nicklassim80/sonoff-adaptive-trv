# Simulation

Offline model of one covered radiator: room + radiator + the air under the cover (where the TRV
sits). The model is driven by a TPI-like demand and runs the integration's pure core (mapping,
limiter, learner, gating) once per simulated minute.

```powershell
.venv\Scripts\python sim\run.py
```

Plots are written to `sim/out/`.

## Status: assumed parameters, not yet fitted

Every physical parameter in `radiator.Params` is an assumption. Tasks 1.3 and 4.1 call for
fitting them to real Home Assistant history, which is not done yet. Until then, the results
show that the logic behaves sensibly, not that the default thresholds suit the user's house.

Still needed from the HA server (task 1.3), for 2 covered TRVs over 7 days, as CSV in `sim/data/`:

- TRV `local_temperature`, `local_temperature_calibration`, `temperature_sensor_select`
- `valve_opening_degree` / `valve_closing_degree`
- VTherm `current_temperature`, `temperature` (target), and its valve demand

From that data, record here:

- the TRV temperature reporting interval and resolution
- the calibration offset range
- how fast the covered TRV warms after the valve opens and cools after it closes

## Results with assumed parameters (2026-12-10)

| Scenario | Room RMS | Max overshoot | Max cover | Adapted | Resting difference |
|---|---|---|---|---|---|
| Fixed band, crack drifts 21→22 | 0.27 K | 0.76 K | 39.0 °C | n/a | n/a |
| Fixed band, crack drifts 21→20 | 10.9 K | 13.2 K | 44.8 °C | n/a | n/a |
| Learning, crack drifts 21→22 | 0.37 K | 0.78 K | 39.1 °C | after 2.1 days | +1.9 K |
| Learning, crack drifts 21→20 | 0.72 K | 4.16 K | 40.3 °C | after 0.2 days | +1.8 K |
| Learning, no drift, 30 days | 0.41 K | 0.76 K | 39.0 °C | 0 false changes | +2.0 K |
| Cold wall (TRV 3 K below room at rest), drifts 21→22 | 0.41 K | 0.91 K | 37.1 °C | after 2.1 days | −1.1 K |
| Cold wall, drifts 21→20 | 0.73 K | 4.06 K | 37.2 °C | after 0.2 days | −1.3 K |
| Cold wall, no drift, 30 days | 0.45 K | 0.89 K | 37.1 °C | 0 false changes | −0.9 K |

Findings that changed the learner during tuning:

1. **Long closed periods are judged repeatedly.** Without this, a valve that leaks while it should be
   closed was judged only once, and the room overheated indefinitely.
2. **Open-position holds count only if the cover started cool** (within the leak margin of room
   temperature). A warm cover lags a hot radiator, which produced false "flow" results, or it cools,
   which produced false "no flow" results.
3. **Dead-band evidence allows the room to be up to 0.2 K above target.** Clean no-flow holds happen
   about once a day, after the morning setpoint change, while the room is within ±0.05 K of target.
   A strict "below target" rule discarded half of them.
4. **Hold time (15/20/30 min) made no difference**, so the default stays at 30 min.
5. **The resting difference is sampled in any valve state.** Sampling only after 2 h closed never
   produced a value, because VTherm pulses the valve every hour or two. Sampling every 30 min
   in any state, and taking the 10th percentile over 7 days, works for both a normal and a
   cold-wall TRV. The measured value is about 2 K above the true resting gap, the same for both,
   because the radiator is rarely fully cold.

Open issue: **the temperature limit overshoots.** With a 35 °C limit, the cover peaks at 38–40 °C
during the morning warm-up. Stepping every 2 min instead of 10 min only gets it to 37.7 °C. The
radiator's stored heat keeps warming the cover after the valve closes. Task 4.2 requires ≤ limit
+ 1 K, which fails in this model. Whether it fails in reality depends on the real cover dynamics
(task 1.3). If it does, the candidate fix is to start stepping down early when the temperature is
rising fast. That would be a spec change.

## Room simulation: regulation, calm movement and preheat (2026-12-10)

`sim/room_sim.py` models one room with two covered radiators of different size and crack point
(large at crack 20, small at crack 24), driven by the room runtime's pure core: PI regulation
(`core/regulation.py`), calm stepping (`core/mapping.py`), the onboard limit (35 °C) and morning
preheats learned online (`core/preheat.py`). Schedule: comfort 21 °C from 06:30, eco 20 °C from
22:00. Weather: a mild week (≈6 °C), a cold week (≈−2 °C), a colder week (≈−6 °C), then a steady
week at 2 °C. Same assumed physics as above, so the numbers show behaviour, not the real house.

```powershell
.venv\Scripts\python sim\room_sim.py          # defaults, plot in sim/out/room_defaults.png
.venv\Scripts\python sim\room_sim.py --tune   # grid over Kp, Ki, Ko and the default slope
```

Results with the defaults (Kp 35 %/K, Ki 10 %/(K·h), Ko 1 %/K, deadband ±0.2 K, hysteresis 10 %,
minimum 30 min between moves, default slope 1.0 °C/h):

| Target (task 2.4) | Result |
|---|---|
| Room within ±0.3 K of target, no lasting offset | RMS 0.33 K (daytime, from day 2), mean offset +0.07 K |
| Preheats reach comfort within ±10 min after one week | 16 of 21 mornings; the misses are the first days of a sudden colder week (up to 29 min late) before the outdoor fit has cold cycles |
| Onboard temperature ≤ limit + 1 K | at most limit + 0.6 K |
| ≤ about 12 valve moves per TRV per day, steady weather | 10 (large radiator) and 13 (small radiator) |

The grid search (Kp 20–50, Ki 5–20, Ko 0.5–2) moved the room RMS only between 0.30 and 0.36 K
and the moves between 10 and 14 per day. The defaults are among the best and were kept. A default
slope of 0.5 °C/h starts the first preheats too early; 2.0 °C/h works as well as 1.0 but makes more
moves, so 1.0 stays.

One finding changed the code: the first prediction formula, dead time + (target − room) ÷ slope,
arrived about 30 minutes early every morning. The room already rises 0.2 K during the dead time,
and regulation takes over 0.2 K below target, so both were counted twice. The anticipation is now
dead time + (target − 0.2 − room − 0.2) ÷ slope + margin, which brought 16 of 21 mornings within
±10 min (was 1 of 21).

## Ground truth still to check on a real TRVZB (task 1.1)

Not done yet. It needs the real hardware:

- Write opening/closing pairs 0/100, crack/(100−crack), crack+2 and 100/0. With each pair set,
  change the TRV's setpoint to 5 °C and to 30 °C, and check in HA history that the valve only
  follows the pair.
- Turn the knob on the device and note how the setpoint change is reported (steps, delay).
- Read one HACS Scheduler `switch.schedule_*` entity's attributes and services, and confirm
  `next_trigger`, `actions` (and `next_slot`) and the `scheduler.run_action` service exist as
  `custom_components/trv_crack_point/schedulers.py` assumes.
