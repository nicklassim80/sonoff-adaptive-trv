# Spec Delta

## Purpose

Regulates a room: a thermostat entity with presets and a control loop turn the room temperature, and the outdoor temperature when given, into one valve demand, which drives every TRV in the room through its own crack point band.

## ADDED Requirements

### Requirement: Room thermostat entity
Each room SHALL have a climate entity with modes heat and off and a target temperature (5–30 °C, step 0.5). Its current temperature MUST be the room sensor's value. Its action MUST be heating while the demand is above 0 %, idle at 0 %, and off in off mode unless frost protection is heating. Mode, preset and manual target MUST survive a restart.

#### Scenario: Restart
- **GIVEN** the room thermostat in heat mode with preset comfort
- **WHEN** Home Assistant restarts
- **THEN** it comes back in heat mode with preset comfort and its target

### Requirement: Temperature presets
The room thermostat SHALL offer presets comfort, eco and away, each with its own temperature (defaults 21, 20 and 18 °C), and preset none. Selecting a preset MUST set the target to its temperature. Setting a target directly MUST switch to preset none.

#### Scenario: Scheduler selects eco
- **WHEN** a scheduler calls climate.set_preset_mode with eco
- **THEN** the preset is eco and the target is 20 °C

#### Scenario: Manual target
- **GIVEN** preset comfort
- **WHEN** the user sets the target to 22 °C
- **THEN** the preset becomes none and the target is 22 °C

### Requirement: Frost protection
In off mode, the room SHALL still heat when the room temperature falls below the frost temperature (global setting, default 7 °C), at the fallback demand until it is 1 K above it. Without a room temperature, off mode MUST NOT heat.

#### Scenario: Cold snap while off
- **GIVEN** the room thermostat is off
- **WHEN** the room falls to 6.8 °C
- **THEN** the TRVs open at the fallback demand until the room reaches 8 °C, and the action shows heating

### Requirement: Open window
The global settings SHALL have an open window function for all rooms: on/off (default off), temperature drop (default 1 K), the time it must happen within (default 10 minutes) and the pause (default 30 minutes). Rooms MUST NOT have their own values. When a heating room gets that much colder in that time, its demand SHALL be 0 for the pause; frost protection still applies.

#### Scenario: Window opened
- **GIVEN** the function is on with its defaults
- **WHEN** the room falls from 21 °C to 20 °C within 10 minutes
- **THEN** its TRVs close for 30 minutes, the open window sensor is on, and the room then heats again

#### Scenario: Slow cooling
- **WHEN** the room falls 1 K over an hour
- **THEN** the heating continues

### Requirement: Pause for an open window
During the pause a calibration SHALL stop, no calibration, preheat or valve exercise SHALL start, and nothing is learned. An automatic calibration SHALL start again after the pause. The pause SHALL end early when the room is warmer than its coldest reading in the pause by the rise setting (global, default 0.5 K; 0 = off). Switching the room thermostat off ends the pause. A restart MUST NOT end it.

#### Scenario: Window closed again
- **GIVEN** a pause in which the room fell to 18.0 °C
- **WHEN** the room reaches 18.5 °C before the pause is over
- **THEN** the room heats again at once

#### Scenario: Window opened during a calibration
- **WHEN** a window is detected while a TRV is being calibrated automatically
- **THEN** the calibration stops and starts again from a closed valve after the pause

### Requirement: Room demand
In heat mode the room SHALL compute one demand (0–100 %) per regulation cycle (default 5 minutes). The demand MUST rise with how far the room is below target, and correct a lasting offset over time. When an outdoor sensor is set, the demand MUST also rise as the outdoor temperature falls. While pinned at 0 or 100 %, its integral MUST NOT keep growing.

#### Scenario: Room well below target
- **GIVEN** target 21 °C
- **WHEN** the room is at 18 °C
- **THEN** the demand is 100 %

#### Scenario: Lasting offset
- **GIVEN** the room has stayed 0.3 K below target for 2 hours with steady demand
- **WHEN** the next cycles are computed
- **THEN** the demand rises until the room reaches target

#### Scenario: Colder outside
- **GIVEN** an outdoor sensor, the room at target and a steady demand of 40 %
- **WHEN** the outdoor temperature falls by 10 K
- **THEN** the demand rises in the next cycle, before the room cools

#### Scenario: No wind-up after a long cold period
- **GIVEN** the demand was pinned at 100 % for 6 hours while the room warmed up
- **WHEN** the room reaches target
- **THEN** the demand starts falling within one cycle

#### Scenario: Switched off
- **WHEN** the room thermostat is set to off and frost protection is not needed
- **THEN** the demand is 0 % and every TRV in the room goes to its closed position (crack point − 1), not to 0

### Requirement: Boost
The room thermostat SHALL offer a preset boost. It MUST give a demand of 100 % for at most the boost time (global setting, default 30 minutes), or until the room is the boost rise (global setting, default 2 K) above its target, or above its temperature at the start if that was higher. The room MUST then return to the preset or target from before. Every TRV MUST go at once to 3 % above its crack point, or to the top of its control band if that is higher, and its onboard temperature limit MUST apply. The boost MUST heat closer to that limit than normal heating: it looks 10 minutes ahead instead of 25, starts without the ceiling learned before, and opens again 1 K below the limit. What normal heating learned MUST be kept, and the boost MUST NOT add to it. Any other preset or target MUST end the boost and apply instead; preset none MUST only end it. An open window MUST pause the heating while the boost time runs on. A boost MUST survive a restart. It MUST be refused while the room is off or a TRV calibrates, and no calibration or preheat starts during it.

#### Scenario: Boost for its full time
- **GIVEN** a room in eco at 20 °C
- **WHEN** boost is chosen and the room does not reach 22 °C within 30 minutes
- **THEN** the demand is 100 % for 30 minutes, and the room is then back in eco at 20 °C

#### Scenario: Boosted room gets warm
- **WHEN** the boosted room reaches the boost target
- **THEN** the boost ends within a minute and the preset from before returns

#### Scenario: Boost at the onboard limit
- **WHEN** a TRV reaches its onboard temperature limit during a boost
- **THEN** its valve is throttled while the boost goes on for the other TRVs

#### Scenario: Schedule during a boost
- **WHEN** a schedule switches the room to comfort during a boost
- **THEN** the boost ends and the room is in comfort

### Requirement: Steady demand near target
The demand SHALL change as little as possible once the room is near target. While the room is within the deadband of the target (expert setting, default ±0.2 K), the demand MUST be held at its last value, with no proportional or integral change. The defaults MUST favour slow, integral-led changes, so the demand settles on the lowest value that holds the target.

#### Scenario: Room around target
- **GIVEN** target 21 °C and a demand of 45 %
- **WHEN** the room moves between 20.9 and 21.1 °C for 3 hours
- **THEN** the demand stays 45 % and no TRV is moved

#### Scenario: Leaving the deadband
- **GIVEN** target 21 °C and a demand of 45 %
- **WHEN** the room falls to 20.7 °C
- **THEN** the demand rises from the next cycle

### Requirement: Demand shared by the room's TRVs
The room demand SHALL go to every TRV in the room. Each TRV MUST map it onto its own control band and apply its own onboard temperature limit.

#### Scenario: Two TRVs with different crack points
- **GIVEN** a room with TRV A at crack point 20 and TRV B at crack point 24
- **WHEN** the room demand is 50 %
- **THEN** A is set to opening 21 and B to opening 25

#### Scenario: One TRV limited
- **GIVEN** TRV A's onboard temperature is at its limit
- **WHEN** the room demand is 80 %
- **THEN** A's opening is capped by its limiter and B follows the demand normally

### Requirement: Eco after a calibration
When a calibration finds a crack point, the heating room SHALL switch to preset eco if its target is higher, and stay there until the user or a schedule changes it. This MUST happen once per round of calibrations. A crack point set by hand MUST NOT change the preset. While another TRV of the room calibrates, a TRV MUST NOT open further than its crack point.

#### Scenario: One of two TRVs done
- **GIVEN** a room in comfort where TRV A and B calibrate
- **WHEN** A finds crack point 20
- **THEN** the room goes to eco and A opens to 20 at most until B is done

#### Scenario: User changes the preset meanwhile
- **GIVEN** the room went to eco when A was done, and the user chose comfort again
- **WHEN** B is done
- **THEN** the room stays in comfort

### Requirement: Few valve writes
A TRV SHALL be written only when its applied opening changes, or when its reported opening differs from the applied opening (at most once per retry interval). Room sensor updates between regulation cycles MUST NOT change the demand.

#### Scenario: Room sensor updates every 30 seconds
- **WHEN** the room sensor reports many small changes within one regulation cycle
- **THEN** no TRV is written until the next cycle, and then only if its applied opening changes

### Requirement: TRVs run in auto
Every TRV in a room SHALL be put in auto mode once, and its own weekly plan set to 7 °C at all times. The integration MUST NOT write a TRV's setpoint, because that switches it to manual. Once the TRV reports the low plan, the closing degree alone MUST place the valve, and the opening degree MUST stay at the top of the TRV's band, ready for manual mode. Until then both degrees MUST be written as the same opening.

#### Scenario: New TRV
- **WHEN** a TRV in manual mode is added to a room
- **THEN** it is set to auto, its weekly plan is set to 7 °C, and its valve doesn't move because of that

#### Scenario: Valve closed in auto
- **GIVEN** a TRV with crack point 21 and range 2 in auto, with the low plan
- **WHEN** the room needs no heat
- **THEN** its opening degree is 23 and its closing degree places the valve at 20

### Requirement: Manual on a TRV
A TRV set to manual on the device SHALL follow its own temperature sensor and knob until it is in auto again, also when Home Assistant is down. Its opening degree MUST be the top of its band and its closing degree 100, or both closed while a window is open. The room MUST go on with its other TRVs. A running calibration of that TRV MUST stop, and no learning, calibration, exercise or onboard limit applies to it meanwhile.

#### Scenario: Button pressed
- **GIVEN** a room with TRVs A and B in auto
- **WHEN** someone presses A to manual
- **THEN** A opens and closes by its own sensor, B follows the room, and the logbook tells it

#### Scenario: Back to auto
- **WHEN** someone presses A back to auto
- **THEN** the room controls A's valve again

#### Scenario: Home Assistant down
- **GIVEN** Home Assistant is down and A's valve is closed in auto
- **WHEN** someone presses A to manual and turns it above its own temperature
- **THEN** A opens to the top of its band

### Requirement: Off on a TRV
A TRV turned to off on the device SHALL switch the whole room off, with frost protection. Turning it on again on the device MUST switch the room on. Switching the room on from Home Assistant MUST return that TRV to auto, and switching the room off MUST return TRVs in manual to auto.

#### Scenario: Turned down to OF
- **WHEN** someone turns TRV A to OF
- **THEN** the room thermostat is off and the room's other TRVs close

### Requirement: Child lock
Each room SHALL have a child lock switch, off by default, for all its TRVs. While it is on, a TRV unlocked on the device MUST be locked again, at most once per retry interval. Switching it off MUST unlock the TRVs once. While it is off, a lock set on the device MUST be left alone.

#### Scenario: Unlocked on the TRV
- **GIVEN** the room's child lock is on
- **WHEN** someone unlocks a TRV by holding its button
- **THEN** it is locked again within 5 minutes

### Requirement: Room sensor unavailable
When the room sensor is unavailable, or its device has reported nothing for 6 hours, the room SHALL keep its last demand for 30 minutes. After that it MUST use the fallback demand (expert setting, default 30 %) and raise a repair issue until the sensor is back. A restart counts the same way: the room goes on with its last demand, and the 30 minutes run from the start. Crack point learning, automatic searches and preheat learning MUST pause meanwhile.

#### Scenario: Sensor battery empty
- **GIVEN** the room demand was 60 %
- **WHEN** the room sensor has been unavailable for 31 minutes
- **THEN** the demand is 30 %, a repair issue names the room, and learning is paused

#### Scenario: Sensor silent
- **GIVEN** a room sensor whose battery died, so that it still shows 20.5 °C
- **WHEN** no entity of its device has reported for 6 hours and 31 minutes
- **THEN** the demand is 30 % and a repair issue names the room

#### Scenario: Sensor back
- **WHEN** the room sensor reports again
- **THEN** the repair issue is removed and normal regulation resumes at once

#### Scenario: Sensor comes back a little after a restart
- **GIVEN** the room demand was 60 % before the restart
- **WHEN** the room sensor reports 1 minute after the start
- **THEN** the demand stayed 60 %, no repair issue was raised, and the valves were left alone meanwhile

### Requirement: Outdoor sensor unavailable
When the outdoor sensor is set but unavailable, the room SHALL regulate without the outdoor term, and preheating MUST use its outdoor-independent slope. No repair issue is raised.

#### Scenario: Outdoor sensor offline
- **WHEN** the outdoor sensor becomes unavailable
- **THEN** the demand is computed without the outdoor part and the room keeps heating

### Requirement: TRV unavailable in a room
When one TRV of a room is unavailable, the room SHALL keep regulating its other TRVs. Once the TRV is back, its current opening MUST be sent once.

#### Scenario: One TRV drops off the Zigbee network
- **WHEN** TRV B is unavailable
- **THEN** TRV A keeps following the room demand, and B gets its opening when it returns

### Requirement: Learning inputs in a room
Crack point learning and calibration for a room's TRVs SHALL use the room sensor as room temperature, the room thermostat's target as target, and the thermostat being in heat mode as heating.

#### Scenario: Room thermostat off
- **WHEN** the room thermostat is off
- **THEN** every TRV's learning status shows paused with reason "thermostat not heating"

### Requirement: All TRVs of a room calibrate at the same time
When a room is below target while heating, all its uncalibrated TRVs SHALL start their automatic calibration at once. They MUST NOT open above their suggested crack point to heat first.

#### Scenario: New room with three TRVs
- **GIVEN** a new room whose three TRVs have no crack point
- **WHEN** the room is below target while heating
- **THEN** all three close to cool and then search, each at its own pace; a TRV that is done heats while the others go on

### Requirement: Four-hour room log
Each room SHALL keep a log of the last 4 hours, one line per regulation cycle, plus event lines. Event lines record:
- mode, preset and target changes;
- preheat planned, started and ended;
- fallback start and end;
- crack point changes, limiting start and end, and searches.

The log MUST survive a restart and MUST be downloadable as the room's diagnostics file.

#### Scenario: Cycle line content
- **WHEN** a regulation cycle runs
- **THEN** the log gets a line with the time, room, outdoor, target, preset, demand and its parts, preheat state, and per TRV its crack point, mapped and applied opening, onboard temperature, cap and learning status

#### Scenario: Older than four hours
- **WHEN** a line is more than 4 hours old
- **THEN** it is dropped from the log

#### Scenario: Download
- **WHEN** the user downloads the room's diagnostics
- **THEN** the file contains the 4-hour log, the room settings and each TRV's learning state

### Requirement: Room diagnostics on the demand sensor
The room demand sensor SHALL have attributes for:
- the room temperature, outdoor temperature, target and preset;
- the proportional, integral and outdoor parts of the demand;
- the fallback and preheat state;
- which TRV is searching, if any;
- the last log line.

#### Scenario: Why is the room heating
- **WHEN** the user opens the room demand sensor
- **THEN** the attributes show the parts of the current demand and whether a preheat or search is running
