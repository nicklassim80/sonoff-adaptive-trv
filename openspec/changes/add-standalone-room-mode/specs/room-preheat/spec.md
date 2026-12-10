# Spec Delta

## Purpose

Makes a room work with a scheduler and reach each scheduled temperature on time, by learning how fast the room heats at full valve demand, in relation to the outdoor temperature, and starting the heating early by that much.

## ADDED Requirements

### Requirement: Works with a scheduler
A room SHALL accept HACS Scheduler schedule entities that act on its thermostat, and Home Assistant schedule helpers. Scheduler entities acting on the room's thermostat MUST be found automatically and be changeable in basic settings. A HACS Scheduler schedule MUST change the thermostat only through its own actions. For a schedule helper, the room MUST apply the on preset (default comfort) while it is on and the off preset (default eco) while it is off.

#### Scenario: HACS Scheduler sets presets
- **GIVEN** a HACS Scheduler schedule that sets the living room thermostat to comfort at 06:30 and eco at 22:00
- **WHEN** it is 06:30 and preheating is off
- **THEN** the thermostat switches to comfort at 06:30, as the schedule does it

#### Scenario: Schedule helper
- **GIVEN** a schedule helper chosen in basic settings with on preset comfort and off preset eco
- **WHEN** the helper turns on
- **THEN** the room thermostat switches to comfort

#### Scenario: Scheduler found automatically
- **GIVEN** a HACS Scheduler schedule whose action targets the room's thermostat
- **WHEN** the user opens basic settings
- **THEN** that schedule is already selected

### Requirement: Next scheduled target
The room SHALL know the time and target temperature of the next scheduled change from its schedulers. The target is the preset temperature or temperature that the change sets. When several schedules apply, the earliest change MUST be used.

#### Scenario: Next comfort period
- **GIVEN** it is 04:00 and the next change is comfort (21 °C) at 06:30
- **THEN** the next preheat start sensor's attributes show 06:30 and 21 °C

### Requirement: Preheating to the next scheduled target
With preheating on, the room SHALL start heating for a scheduled change that raises the target, early by the predicted anticipation, so the room reaches the new target at the scheduled time.
- For a HACS Scheduler schedule, it MUST trigger the schedule's own action at the predicted start, so the schedule's conditions still apply.
- For a schedule helper, it MUST apply the on preset at the predicted start.

#### Scenario: Morning preheat
- **GIVEN** the room is at 20 °C in eco, comfort (21 °C) is scheduled at 06:30, and the predicted anticipation is 55 minutes
- **WHEN** it is 05:35
- **THEN** the thermostat switches to comfort with demand 100 %, and the preheat start appears in the log

#### Scenario: No preheat for a lower target
- **WHEN** the next scheduled change lowers the target
- **THEN** no preheat is started and the change happens at its scheduled time

#### Scenario: Schedule condition not met
- **GIVEN** a HACS Scheduler schedule with a condition that is false
- **WHEN** the predicted preheat start is reached
- **THEN** the schedule's action does not run and the room does not preheat

#### Scenario: Preheating switched off
- **WHEN** the preheating switch is off
- **THEN** scheduled changes happen at their scheduled times only

### Requirement: Preheat behaviour
During a preheat the demand SHALL be 100 %. When the room is within 0.2 K of the target, regulation MUST take over without overshoot. The anticipation MUST be recomputed every cycle. A started preheat MUST NOT be stopped by a later prediction unless that prediction moves the start at least 15 minutes later. A manual change to the thermostat during a preheat MUST stop it and be kept until the next scheduled change.

#### Scenario: Handover
- **WHEN** the room reaches target − 0.2 K during a preheat
- **THEN** the regulation loop sets the demand from the next cycle on, with no integral built up during the preheat

#### Scenario: User changes target during preheat
- **WHEN** the user sets 19 °C during a preheat
- **THEN** the preheat stops, the target stays 19 °C, and the next scheduled change applies as normal

### Requirement: Anticipation prediction
The predicted anticipation SHALL be dead time + (next target − 0.2 K − room temperature − 0.2 K) ÷ heating slope, plus a margin (default 5 minutes), kept between 10 minutes and 6 hours. The first 0.2 K is the handover band, where regulation takes over; the second is the rise already made during the dead time.

#### Scenario: Prediction
- **GIVEN** dead time 20 min, heating slope 2.0 °C/h, room 18 °C and next target 21 °C
- **THEN** the anticipation is 20 + 78 + 5 = 103 minutes (2.6 K at 2.0 °C/h is 78 minutes)

#### Scenario: Very slow room
- **WHEN** the prediction comes to 9 hours
- **THEN** the anticipation is 6 hours

### Requirement: Learning from full-demand heating only
The room SHALL learn dead time and heating slope from heating cycles at 100 % demand only, so every calibrated TRV is at the top of its band. A cycle starts with the room at least 0.3 K below target. Dead time lasts until the room is 0.2 K above its start; the slope is the rise after that over the time after that. A cycle ends when demand leaves 100 %, the target is reached, or the room gains less than 0.1 K in an hour.

#### Scenario: Learned from a preheat
- **GIVEN** a preheat from 18.0 °C where the room reaches 18.2 °C after 20 minutes and 21.0 °C 80 minutes later
- **THEN** a cycle is stored with dead time 20 minutes and slope 2.1 °C/h

#### Scenario: Partial demand not learned
- **WHEN** the room heats from 20.5 °C to 21 °C with demand between 30 and 70 %
- **THEN** no cycle is stored

### Requirement: Cycles that are not learned
A cycle SHALL be discarded when, during it:
- any TRV of the room was calibrating, recalibrating, searching or uncalibrated;
- the room sensor was on fallback;
- the target was lowered;
- it heated less than 5 minutes after the dead time, or rose less than 0.2 K.

A cycle where an onboard limit throttled a TRV MUST be kept and marked as limited.

#### Scenario: Search running
- **WHEN** a TRV runs a crack point search during a full-demand period
- **THEN** that period is not learned

#### Scenario: Limited cycle
- **WHEN** a TRV's onboard limit capped its valve during a learned cycle
- **THEN** the cycle is stored and marked limited

### Requirement: Heating slope depends on outdoor temperature
With an outdoor sensor, each cycle SHALL store the mean room and outdoor temperature. With at least 6 cycles spanning at least 5 K of room minus outdoor temperature, the slope MUST fall linearly as room minus outdoor temperature grows. Otherwise the slope is the mean of the cycles, or the default (expert setting, 1.0 °C/h) when none. Dead time is the mean of the cycles, or 15 minutes when none. Cycles older than 30 days MUST be dropped.

#### Scenario: Colder morning
- **GIVEN** cycles learned between 0 and 10 °C outdoors with slopes falling as it gets colder
- **WHEN** the outdoor temperature is −5 °C
- **THEN** the predicted slope is lower than at 5 °C, and preheating starts earlier

#### Scenario: Too little spread
- **GIVEN** 8 cycles, all between 4 and 6 °C outdoors
- **THEN** the slope is their mean

#### Scenario: No outdoor sensor
- **WHEN** the room has no outdoor sensor
- **THEN** the slope is the mean of the cycles

### Requirement: Preheat diagnostics
The room SHALL expose the next preheat start (a timestamp, or unknown), the learned heating slope at the current outdoor temperature, the learned dead time, and the number of cycles learned. The next preheat start's attributes MUST include the next scheduled time and target, the anticipation, and whether the outdoor fit is used. A reset learning button in the expert settings MUST clear the room's preheat cycles.

#### Scenario: After a week
- **WHEN** the user opens the room device after a week of scheduled mornings
- **THEN** they see the slope, dead time, number of cycles and the next preheat start
