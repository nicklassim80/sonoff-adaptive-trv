# Sonoff Adaptive TRV

A Home Assistant custom integration that turns a room with a room temperature sensor and one or
more Sonoff TRVZB valves (Zigbee2MQTT) into a thermostat. No other thermostat integration is needed.

A TRVZB on a typical radiator valve only regulates inside a window of about 3 percentage points. The **crack point** is the
valve opening where water starts to flow, for example 21 %. It differs per radiator and drifts by
about ±1 % over time. For each room, this integration:

- **regulates the room** with its own thermostat entity: a slow PI loop on the room sensor, plus an
  outdoor term when you give it an outdoor sensor. The result is one demand (0–100 %).
- **maps that demand onto each TRV's narrow band** around its own crack point:
  - 0 % → crack − 1 (closed)
  - 1–49 % → crack
  - 50–100 % → crack + 1
- **widens that band for valves that need more**, one TRV at a time (see Valve range).
- **looks 3 hours ahead** when you give it a weather entity with an hourly forecast.
- **finds each crack point by itself.** The first time the room is below target while heating, a
  TRV closes until the radiator has cooled (20 min if it is cold, at most 2 h), then opens to 5 % and 1 % more every 30 min until its
  own sensor has risen 1 K, counted from the lowest temperature of the last three steps. If water already flows at 5 %, it closes again and starts at 1 %. All TRVs of a room do
  this at the same time, before they heat, so the room gets little heat meanwhile. This takes a few hours, once per TRV,
  and goes on after a restart of Home Assistant. Until then
  it works from 5 %.
- **learns the crack point slowly** from the TRV's own sensor under the radiator cover: ±1 % at a
  time, after 3 observations in a row, at most once per 24 h. A TRV that stays cold for an hour with its valve above
  the crack point counts too, as long as another TRV in the home is hot (or the heat source is on).
- **limits each TRV's onboard temperature** (default 30 °C) to keep return temperatures low. The limit is a maximum:
  when the temperature is heading for it within 25 min, the valve goes straight to the next lower opening and remembers it,
  instead of stepping up and down. It closes if the temperature is heading 1.5 °C or more over the limit,
  climbs 0.5 °C over the limit or stays there for 45 min (to 0 % if that is not enough), and tries one opening more if the TRV stays 2 °C below the limit for 2 h.
- **moves the valves as little as possible**, to save battery.
- **preheats** so scheduled temperatures are reached on time, learning how fast the room heats.

## Install

**HACS (custom repository):** in HACS → ⋮ → Custom repositories, add
`https://github.com/nicklassim80/sonoff-adaptive-trv`
with type *Integration*, install **Sonoff Adaptive TRV**, and restart Home Assistant.

**Manual:** copy `custom_components/trv_crack_point/` to `/config/custom_components/` on the Home
Assistant server (over Samba or SSH), then restart Home Assistant.

## Before you start (per TRV, in Zigbee2MQTT)

1. Enable the TRV's `valve_opening_degree` and `valve_closing_degree` entities. They are sometimes
   disabled by default.
2. Set `temperature_sensor_select` to **internal** (**local_temperature** on some models) and `local_temperature_calibration` to **0**.
   The integration needs the TRV's own sensor reading.

The integration keeps the `open_window` switch (the TRV's own window detection) off on every TRV in a
room: a radiator that cools during calibration looks like an open window to the TRV.

## Set up a room

Settings → Devices & services → Add integration → **Sonoff Adaptive TRV**.

First choose **Global settings** and pick the **outdoor temperature now** and the
**outdoor temperature in 3 hours**. Both take a weather entity or a temperature sensor; for the
second, a weather entity with an hourly forecast is best, and a sensor needs the first filled in. Rooms use both; each
is optional. Then set the comfort, eco and away temperatures (defaults 21, 20 and 18 °C), the frost protection temperature (default 7 °C), the maximum onboard temperature of the TRVs (default 30 °C), and
the fine-tuning of preheating and valve exercise. All rooms share them, and valve exercise always uses the
outdoor temperature. Without an outdoor sensor reading, the weather entity's current temperature
is used. Change them later with that entry's **Configure**; the rooms then reload.

Everything is on the integration's own page: Settings → Devices & services → **Integrations** →
**Sonoff Adaptive TRV**. It lists the global settings and each room, with a gear for its settings.
For each room, add an entry there:

1. Enter the room name, pick the room temperature sensor and the room's TRVs, and choose whether
   the room uses the outdoor sensor (for regulation and preheating; on by default).
2. For each TRV, enter its own maximum onboard temperature if it needs one and, if you know it, the
   crack point. It is only a suggestion: the TRV uses it at once, checks from 2 % below it
   the first time the room is below target, and goes on upwards until water flows (at most 40 %).
   Leave it empty to search from 5 % right away.

If a TRV's valve entities can't be found, you're asked to pick them. If one is disabled, or the TRV
already belongs to another room, the form says so.

The room gets a thermostat named after it (for example `climate.living_room`). It starts in heat
mode with preset comfort.

## Settings

On the integration's page, open the room's gear (the room's device page links there):

- **Basic settings:** room sensor; whether the room uses the outdoor sensor; comfort, eco and away temperatures
  for this room only (empty = the global ones); schedulers and the presets used while a schedule helper is on or off;
  preheating on or off; each TRV's maximum onboard temperature. Changed preset temperatures apply
  right away.
- **Expert settings:** everything else, in collapsed sections: valve band, crack point learning,
  regulation and writes. Every field has a default and a description.
  Tick **Reset all expert settings to defaults** to go back (crack points and learned data are
  kept), or **Reset preheat learning** to forget the room's learned heating cycles.
- **Add TRV / Remove TRV.** Removing a TRV removes its entities and learned state; the other
  TRVs and the room's preheat learning are kept.

## Using the thermostat

- **After a calibration** the room goes to eco, and stays there until you or a schedule change it. While other TRVs of the
  room still calibrate, a finished one opens no further than its crack point.
- **Presets:** comfort, eco and away set the target to their temperature. Setting a temperature
  directly switches to preset none.
- **Off:** every TRV goes to its closed position (crack point − 1, not 0, to save motor travel).
  **Frost protection** still heats in off mode when the room falls below the global frost
  protection temperature (default 7 °C), at the fallback
  demand, until it is 1 K above.
- **Boost:** preset boost heats the room at 100 % demand for at most 30 minutes, or until it is 2 K above its target
  (or above its temperature at the start, if that was higher). Then the preset or target from before returns. Both values
  are in the global settings. Each TRV opens at once to 3 % above its crack point (or to the top of its valve range, if that is wider), and its onboard limit still applies, but the
  boost heats closer to it than normal heating does. So it uses a little more heat, and what the TRV learned about its limit is kept. Preset none stops a boost;
  any other preset or target, also from a schedule, ends it and applies instead. An open window pauses the
  heat while the time runs on. Boost can't start while the room is off or a TRV is calibrating.
- **Open window** (off by default; global settings, the same for all rooms): when a room gets 1 K colder within
  10 minutes, its TRVs close for 30 minutes, or until the room is 0.5 K warmer than its coldest in the pause. A running crack point calibration stops and an automatic
  one starts again afterwards. Frost protection still works. Switching the thermostat off and on
  ends the pause. The room's **Open window** sensor shows it.
- **Auto on the TRV is normal operation.** The room thermostat controls the valve. The TRV shows 7 °C and its knob does
  nothing: its own weekly plan is overwritten with 7 °C, so that it never opens by itself above that.
- **Manual on the TRV** is the way to get heat without Home Assistant, one TRV at a time. Wake the display and press the
  button once: the TRV then follows its own temperature sensor, and its knob sets the temperature, until you press it back to
  auto. It opens to the top of its valve range. The sensor sits by the radiator, so set it some degrees above the
  room temperature you want. The room thermostat, presets, schedules and boost don't reach a TRV in manual, and its onboard limit
  is off. An open window still closes it. When Home Assistant is down, turning it down returns the valve to its last opening.
- **OF on the TRV** (turned all the way down in manual) switches the whole room off, with frost protection. Turning it up again,
  or switching the room thermostat on, ends it. Switching the room thermostat off also ends manual.
- **Child lock:** one switch per room locks the knob and button of its TRVs. Anyone can unlock a TRV by holding its button for 3 seconds;
  Home Assistant then locks it again within a few minutes.
- **Room sensor gone** (unavailable, or silent for 6 hours): the last demand is kept for 30 minutes, then the room heats at the
  fallback demand (30 %) and raises a repair issue until the sensor is back. Learning pauses.

## Away for the whole home

Switch away on from the TRV page, or with the switch **Away** and the entity **Return time** on the device of the global settings.

- Every room uses its own away temperature. Schedules and presets wait until away ends.
- **Return time** (optional): rooms with preheating on are warm at that time and away ends then. They start at most 6 hours
  ahead (global setting *Maximum anticipation*). Without a return time, away lasts until you end it.
- Changing the preset, target or mode of any room thermostat, also from the Home app, a script or an automation, ends away in
  every room. A TRV's own knob does not. A change by HACS Scheduler at its planned time is kept for later.
- Afterwards a room follows its schedule. Without one it returns to the preset or target it had before.
  HACS Scheduler doesn't tell what applies now, so there the room returns to its last change.
- Boost is refused during away.

**Away in one room:** preset away on its thermostat. No schedule changes that either, and the room doesn't preheat for one, until you
choose another preset or target there. The schedule goes on from its next time. Only away set by a schedule itself is ended by it.

## Schedule on the TRV page

Every room can have its own week: times at which it switches to comfort or eco, per weekday. Only administrators can edit it.
Copy a day to other days, or tick other rooms to give them the same week. A day without times goes on from the day before.

A change by hand lasts until the next time in the schedule. The room preheats for it as described below. **Follow the schedule** on the page, or the
room's **Schedule** switch, turns it off without deleting it. If the room also follows a schedule from Home Assistant
(below), that one applies and the week on the page is ignored.

## Schedulers and preheating

- **HACS Scheduler:** create schedules that set the room thermostat's preset or temperature.
  Schedules acting on the room are selected automatically in basic settings. The schedule itself
  changes the thermostat.
- **Schedule helper** (`schedule.*`): pick it in basic settings. The room uses the on preset
  (default comfort) while it is on, and the off preset (default eco) while it is off.

With **preheating** on, the room starts heating early for a scheduled change that raises the
target. It predicts how long it needs:

dead time + (next target − 0.2 K − room − 0.2 K) ÷ heating slope + 5 min, between 10 min and 6 h.

At that time it runs the schedule's own action (so its conditions still apply), or switches a
schedule helper's on preset, and heats at 100 %. 0.2 K below the target, regulation takes over.

It learns the dead time and heating slope only from heating at 100 % demand, when every TRV is at
the top of its band, so the heat output is comparable. With an outdoor sensor and enough cycles
(6 over at least 5 K of spread), the slope is fitted against room minus outdoor temperature, so cold
mornings start earlier. Until then it uses the mean of the learned cycles, or 1.0 °C/h.

The room device shows the next preheat start, the learned heating slope, dead time and number of
cycles. The **Preheating** switch turns it off.

## Weather forecast

With a weather entity chosen, rooms that use the outdoor sensor regulate and preheat with the
outdoor temperature now plus the average change the forecast expects over the next 3 hours. Only
the change is used, so a forecast that is a few degrees off for your address does no harm. It is
fetched every 30 minutes; if it is missing or more than 3 hours old, only the current temperature
counts. The demand sensor shows it as `outdoor_expected`. Change the hours in the expert settings
(regulation); 0 turns the forecast off. In simulation it made little difference, and 3 hours was no better than 2.

## Less heat before the sun

Off by default; switch it on in the global settings (**Sun**). It applies to all rooms and needs a weather entity with
an hourly forecast, in either of the two outdoor temperature fields.

- Up to 3 hours before a sunny hour the demand is lowered by up to 30 points: full sun from a clear sky takes off 30, half
  clouded 15. A sun lower than 10° counts for less.
- Once the sun has shone for an hour, only the room sensor counts, so a room without sun is not kept cold all day.
- A room 1 K below its target heats normally again until it is halfway back.
- Preheating, boost, frost protection and the fallback demand are not lowered.

The demand sensor shows the points taken off as `sun`; the status page and the log say when it happens. The hours, the
points and the 1 K are in the same settings.

## Valve range

Each TRV starts with a range of 1 % above its crack point (expert setting) and widens it by itself:

- When the room needs 100 % heat, the TRV is at the top of its range and its onboard temperature
  has been level for 30 minutes, it tries a third more (at least 1 %).
- If the onboard temperature rises at least 0.3 K within 30 minutes, the wider range is kept.
  Otherwise it goes back and waits a week before trying again.
- It does not try within 2 °C of the onboard limit, and a widened range that reaches the limit is taken back for a week.

This takes days to weeks of cold weather for a valve that needs 10 % or more. If you know the range,
set **Valve range** on the TRV's device; that turns **Automatic valve range** off for that TRV.
After a range widens, preheating relearns how fast the room heats.

## Calm valve movement

The goal is a valve that sits still at the lowest opening that holds the room:

- Within ±0.2 K of target the demand is held.
- A TRV moves one step at a time (up to a third of a wide range), only when the demand is clearly past a step boundary (10 %), and
  at most once every 30 minutes (expert setting).
- Mode, preset and target changes, preheat, the limit, calibration and exercise move a valve right away.

Each TRV's learning status shows its valve moves today and yesterday, by cause.

**Opening from above:** a valve that leaves its closed position first opens to the top of its range and then goes straight down
to its position, 2 seconds later, the time the motor needs to get there. That loosens a sticky pin, at the cost of one more move. In a calibration, every step up first goes 2 % further.

## Valve exercise

Against sticking, only when it is below 10 °C outside (global settings):

- **On the 1st of the month at 09:00**, each TRV opens to 100 % and closes to 0 %, with 10 seconds for each, and returns, one TRV
  every 2 minutes. On a mild 1st, or without an outdoor reading, that month is skipped.
- **Daily at 09:00**, each TRV moves to the top of its band and straight back. It is skipped
  if the TRV was at the top in the last 24 hours. The monthly stroke counts as that day's move.

A TRV that is busy or unavailable at 09:00 is exercised once it is free that day. A missed monthly
stroke runs at the next 09:00 when it is cold enough.

## Status page

**TRV status** in the sidebar shows every room and its TRVs, with curves over the last 4, 12 or 24 hours. It is dark in every theme.
At the top is one tile per room, which goes to that room. The icon is that of the room's thermostat, or else of its area in Home Assistant.

- **Room:** temperature from the room sensor, what the demand is made of, the next preheat and what it has learned, and the schedule.
- **TRV:** onboard temperature with its limit, and the valve opening as steps with their number. The valve has its own scale,
  so 1 % is easy to see. Under *Details*: how often the valve moved and its last full exercise.
- **Links:** the limit, crack point, valve range and target open Home Assistant's own dialog, where you change them.
  Administrators also get links to the devices and settings.

While a crack point is being found the page shows the current opening and when the next step starts. The latest log lines are at the bottom.
Only away and the schedules are changed on the page itself. It is in English or Danish, after the language of your Home Assistant profile; log lines are in English.

## Entities

**Room device:** thermostat, demand (with the parts of the demand, fallback, preheat and searching
TRV as attributes), preheating switch, next preheat start, heating slope, dead time and preheat
cycles learned.

**Per TRV** (a device named "<TRV> crack point"):

| Entity | Purpose |
|---|---|
| Crack point (number) | Current crack point. Setting it counts as calibrated. |
| Valve range (number) | How far the TRV opens above its crack point. Setting it turns automatic widening off. |
| Onboard temperature limit (number) | Maximum TRV onboard temperature. Set it to the value in the global settings to follow that one. |
| Onboard temperature (sensor) | TRV reading with the calibration offset removed. |
| Applied opening (sensor) | The opening actually sent to the TRV. |
| Learning status (sensor) | Idle, observing, limiting, calibrating, paused or bound reached. Attributes: reason, evidence, last hold, history, calibration, valve moves, last full stroke and daily move. |
| Learning (switch) | Turns crack point learning on or off. |
| Automatic valve range (switch) | Widens the valve range when the radiator needs more. |
| Calibrate crack point (button) | Closes the valve to cool the radiator, then checks around the crack point, also when the room is warm enough. Press again to cancel. |
| Recalibrate valve (button) | Drives the valve 100 % → 0 % and back. |

### Where to see what it did

- **Home Assistant's logbook:** mode, preset and target changes, preheat start and end,
  fallback, crack point changes, limiting, calibration and exercise.
- **The room's 4-hour log:** one line per regulation cycle (room, outdoor, target, preset, demand
  and its parts, preheat, and per TRV its crack point, openings, onboard temperature, cap and
  status) plus the same events. It survives a restart. Download it with the room's **Download
  diagnostics**, together with the room settings and each TRV's learning state.

### TRV that reads colder or warmer than the room

The TRV's onboard sensor often reads differently from the room sensor even when no water flows,
for example a few degrees colder by a cold wall. The integration measures this **resting
difference** for each TRV. If automatic measuring doesn't suit a TRV, set **Resting difference
override** in the expert settings' learning section.

## Load on a Raspberry Pi

The integration is built to be easy on an SD card or eMMC:

- Settings, calibration and learned values are saved within seconds of a change. The 4-hour log,
  the regulation state and other data that changes all the time are saved at most once an hour, and
  when Home Assistant stops. A power cut can lose up to the last hour of those.
- Only the thermostat's attributes go into Home Assistant's history database. The detailed
  attributes of the other entities are live only; use the 4-hour log to look back.

Files are saved in Home Assistant's own `/config` folder, on whichever disk that is.

## Migrating from the Versatile Thermostat version

The earlier version sat between Versatile Thermostat and one TRV. Its entries no longer regulate;
each shows a repair issue with its crack point. For each:

1. Note the crack point from the repair issue, then delete the entry.
2. In Versatile Thermostat, set the TRV's opening entity back to the Zigbee2MQTT
   `valve_opening_degree` entity (or delete that VTherm).
3. Add a room with the TRVs, entering their crack points.

## Rollback

Delete the room. The TRVZBs keep their last opening and closing degrees, so reset them (for
example 100 / 0) in Zigbee2MQTT.

## Development

```powershell
python -m venv .venv; .venv\Scripts\pip install pytest matplotlib
.venv\Scripts\python -m pytest tests/core      # pure logic, any OS
.venv\Scripts\python sim\run.py                 # crack point learning simulation, plots in sim/out
.venv\Scripts\python sim\room_sim.py            # room regulation and preheat simulation
```

The Home Assistant tests (`tests/ha`) need `pytest-homeassistant-custom-component`. On Windows
with Python 3.12 that installs Home Assistant 2025.1. `tests/ha/conftest.py` works around
asyncio's loopback sockets on Windows.

```powershell
python -m venv .venv-ha; .venv-ha\Scripts\pip install pytest-homeassistant-custom-component
.venv-ha\Scripts\python -m pytest tests/ha
```

`tests/ha/bench_load.py` measures disk writes, database rows and CPU for one room with two TRVs:

```powershell
.venv-ha\Scripts\python -m pytest -q -s tests/ha/bench_load.py
```

The plan for this integration is kept with [OpenSpec](https://github.com/Fission-AI/OpenSpec)
under `openspec/`.

## Credits

- **[Versatile Thermostat](https://github.com/jmcollin78/versatile_thermostat)** by Jean-Marc
  Collin. This project began as an add-on for it, and its direct valve control of
  TRVs is what inspired the valve control here.
- **[Intelligent Heating Pilot](https://github.com/RastaChaum/Intelligent-Heating-Pilot)** by
  RastaChaum. Learning the dead time and heating slope to preheat on time follows its approach.

This is a separate implementation. It is not affiliated with or endorsed by either project, or by Sonoff.

## License

[MIT](LICENSE)
