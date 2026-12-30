# Spec Delta

## Purpose

Keeps each TRV's crack point matched to where its valve really starts passing water, by learning from normal heating behaviour and by an on-demand calibration routine, so drift of ±1 % stops causing overshoot or undershoot.

## ADDED Requirements

### Requirement: Raw onboard temperature as the only cracking signal
The integration SHALL detect cracking only from the TRV's onboard sensor: the reported local temperature minus the TRV's current calibration offset. When the TRV is set to an external temperature sensor, learning and the onboard temperature limit MUST pause and a repair issue MUST tell the user to select the internal sensor.

#### Scenario: Calibration offset set on the TRV
- **GIVEN** the TRV reports 22.0 °C with a calibration offset of −4.0 K
- **THEN** the raw onboard temperature used for learning and the limit is 26.0 °C

#### Scenario: External sensor selected
- **WHEN** the TRV's temperature sensor selection is set to external
- **THEN** learning status reports "gated", no evidence is recorded, the opening cap is frozen and a repair issue is raised

#### Scenario: Offset changes during a hold
- **WHEN** the calibration offset changes while a hold is in progress
- **THEN** that hold is discarded

### Requirement: Resting difference per TRV
Each TRV SHALL have a resting difference: the normal gap between its raw onboard temperature and the room temperature when no water flows. It is the 10th percentile of onboard minus room, sampled at most every 30 minutes while learning is not gated, in any valve state, over the last 7 days. Heating only raises the gap, so the low end is the resting gap. It is valid from 4 samples. A manual value in the options MUST override it.

#### Scenario: TRV on a cold wall
- **GIVEN** the room is 21.0 °C and the TRV sits by a cold wall
- **WHEN** at least a tenth of the week's samples of onboard minus room are around −3.0 K, and the rest are higher because the radiator was warm
- **THEN** the resting difference is about −3.0 K

#### Scenario: Warm samples from a leak do not raise it
- **GIVEN** six days of samples around −3.0 K and one day of samples around +0.5 K, from heating or a leak
- **THEN** the resting difference stays about −3.0 K

#### Scenario: Not yet measured
- **WHEN** fewer than 4 samples exist and no manual value is set
- **THEN** no leak judgement is made and holds at open positions are inconclusive

#### Scenario: Manual override
- **WHEN** the user sets a resting difference of −2.5 K in the options
- **THEN** −2.5 K is used and samples no longer change it

### Requirement: Flow detection at open positions
A hold is a period of at least the hold time (default 30 minutes) at one unchanged applied opening. At an opening at or above the crack point, a rise of the raw onboard temperature of at least the flow threshold (default 1.0 K) SHALL count as flow. A rise of at most the no-flow threshold (default 0.2 K) after 60 minutes SHALL count as no flow, because some radiators need 40 minutes to react. Anything in between after 60 minutes is inconclusive.

#### Scenario: Flow detected
- **GIVEN** the room is 22.5 °C, the resting difference is 0 K, and the opening has been 21 for 30 minutes, entered from 20
- **WHEN** the raw onboard temperature rose from 24.0 °C to 25.4 °C over that time
- **THEN** the hold is classified as flow

#### Scenario: Inconclusive hold
- **WHEN** the raw onboard temperature rose by 0.5 K during a 60-minute hold
- **THEN** no evidence is recorded

#### Scenario: Hold entered from a higher opening
- **GIVEN** the valve was at 22 and the cover is warm
- **WHEN** the applied opening drops to 21 and the raw onboard temperature does not rise during the hold
- **THEN** no evidence is recorded, because only holds entered from a lower opening are judged

#### Scenario: Cover still warm when the hold starts
- **GIVEN** the room is 20.4 °C and the resting difference is 0 K
- **WHEN** a hold at the crack point starts with the raw onboard temperature at 28.0 °C, more than the leak margin above room plus resting difference
- **THEN** the hold is inconclusive whatever the rise, because a warm cover can keep rising or falling regardless of the valve

### Requirement: Leak detection at the closed position
Radiator covers trap heat, so a hold at the closed position SHALL be judged only after the settle time (default 2 hours) at that position. It counts as a leak when the raw onboard temperature is at least the leak margin (default 2.0 K) above room temperature plus the TRV's resting difference, and has not fallen over the last 30 minutes.

#### Scenario: Cover still warm after closing
- **GIVEN** the valve closed 45 minutes ago and the onboard temperature is falling
- **THEN** no leak judgement is made yet

#### Scenario: Valve leaks when it should be closed
- **GIVEN** the valve has been at the closed position for 2 hours with the room at 21.0 °C and a resting difference of 0 K
- **WHEN** the raw onboard temperature is 24.5 °C and steady or rising over the last 30 minutes
- **THEN** the hold is classified as a leak

#### Scenario: Leak on a TRV that normally reads colder
- **GIVEN** the room is 21.0 °C and the resting difference is −3.0 K
- **WHEN** after 2 hours at the closed position the raw onboard temperature is 20.5 °C and steady
- **THEN** the hold is classified as a leak, because 20.5 °C is 2.5 K above the TRV's normal 18.0 °C

#### Scenario: Valve truly closed
- **WHEN** after 2 hours at the closed position the raw onboard temperature is within 2.0 K of room plus resting difference
- **THEN** the hold is classified as closed and no evidence is recorded

### Requirement: Leak evidence lowers the crack point
A hold at the closed position classified as a leak SHALL record leak evidence. After the required number of consecutive leak evidences (default 3), the crack point SHALL decrease by 1.

#### Scenario: Repeated leak
- **GIVEN** crack point 21 (closed position 20)
- **WHEN** three consecutive closed-position holds are classified as leaks
- **THEN** the crack point becomes 20 and the logbook records "leak at closed position"

### Requirement: Dead-band evidence raises the crack point
A hold at the crack point classified as no flow, while the room temperature is not more than the room tolerance (default 0.2 K) above the VTherm target, SHALL record dead-band evidence. After the required number of consecutive dead-band evidences (default 3), the crack point SHALL increase by 1.

#### Scenario: Valve does not open at the crack point
- **GIVEN** crack point 21 and the room 0.6 K below target
- **WHEN** three consecutive holds at opening 21 are classified as no flow
- **THEN** the crack point becomes 22 and the logbook records "no flow at crack point"

#### Scenario: Room already warm
- **WHEN** a hold at the crack point shows no flow while the room is more than 0.2 K above target
- **THEN** no evidence is recorded

### Requirement: No heat above the crack point raises it
Most valves rest above the crack point, so those openings SHALL be judged too, every 60 minutes at one unchanged opening. A raw onboard temperature that rose at most the no-flow threshold, and is at most 0.5 K above room plus resting difference and at most 2 K above the room, SHALL record dead-band evidence, whatever the room target. Heat at that opening or a lower one SHALL clear the evidence.

#### Scenario: Cold two openings above the crack point
- **GIVEN** crack point 20, the valve at 22 and another TRV that is hot
- **WHEN** the TRV stays as cold as its resting difference for 3 hours
- **THEN** the crack point becomes 21

#### Scenario: Steady heat
- **WHEN** the TRV holds 24.5 °C in a room of 19.4 °C without rising
- **THEN** no evidence is recorded

### Requirement: No-heat evidence needs running heating
No-heat evidence above the crack point MUST only count while the heating is known to run: the heat source is on, or another TRV of the home is at least 4 K above its room.

#### Scenario: Heating off
- **WHEN** all TRVs of the home are cold and no heat source is set up
- **THEN** no evidence is recorded

### Requirement: Evidence reset
Evidence in one direction SHALL be cleared when evidence in the opposite direction is recorded, when the crack point changes for any reason, or when the valve is recalibrated.

#### Scenario: Mixed evidence
- **GIVEN** one leak evidence is stored
- **WHEN** a dead-band evidence is recorded
- **THEN** the leak evidence count returns to 0 and the dead-band count is 1

### Requirement: Learning bounds and rate limit
Automatic learning SHALL adapt slowly: it MUST change the crack point by exactly 1 per adjustment, at most once per cooldown (default 24 hours), and never more than the learning range (default 3) away from the learning centre: the last calibrated or manually set crack point. When evidence would push the crack point past a bound, the integration SHALL leave it unchanged, mark the crack point as not calibrated, and so start an automatic search calibration when allowed.

#### Scenario: Bound reached
- **GIVEN** learning centre 21, learning range 3 and current crack point 24
- **WHEN** dead-band evidence would raise it to 25
- **THEN** the crack point stays 24, it is marked not calibrated, and a search calibration starts once the room is below target

#### Scenario: Cooldown
- **GIVEN** the crack point changed 10 hours ago
- **WHEN** new evidence reaches the required count
- **THEN** the change waits until the 24-hour cooldown has passed, and is applied then if the evidence is still current

### Requirement: Learning gating
Learning SHALL run only when the learning switch is on, the owning thermostat is in heat mode with room and target temperatures available, the raw onboard temperature is available, the temperature limit is not capping the opening, the crack point is calibrated, and no calibration or recalibration is running. When a heat-source entity is configured, it MUST also be on. Holds that overlap a gated period MUST be discarded.

#### Scenario: Limit capping the valve
- **WHEN** the temperature limit holds the applied opening below the mapped opening during a hold
- **THEN** that hold produces no evidence

#### Scenario: Boiler off at night
- **GIVEN** a heat-source entity is configured
- **WHEN** it is off during a hold at the crack point
- **THEN** that hold produces no evidence

#### Scenario: Learning switched off
- **WHEN** the user turns the learning switch off
- **THEN** the crack point changes only through manual input or active calibration

### Requirement: Active calibration
A calibration SHALL take over the valve, close it fully until the radiator has cooled (see "Cooling before a calibration step"), then open it to a start opening and raise it by 1 per hold until flow or the top opening. The first opening with flow becomes the crack point and learning centre, marked calibrated. A **check** (crack point calibrated) runs from crack point − 2 up to 40 %; a **search** (not calibrated) from 5 % to 40 %.

#### Scenario: Successful check
- **GIVEN** calibrated crack point 21 and the room below target
- **WHEN** holds at 19, 20 and 21 show no flow and the hold at 22 shows flow
- **THEN** the crack point becomes 22, the learning bounds re-centre on 22 and normal mapping resumes

#### Scenario: Check finds no flow
- **WHEN** no hold of a check up to 40 % shows flow
- **THEN** the crack point is marked not calibrated, a repair issue is raised and the next automatic search waits 24 hours

#### Scenario: Search finds no flow
- **WHEN** no hold of a search up to 40 % shows flow
- **THEN** the crack point is unchanged, a repair issue is raised, normal mapping resumes and the next automatic search waits 24 hours

### Requirement: Cooling before a calibration step
The radiator SHALL count as cooled when its onboard temperature moved less than 0.2 K in 20 minutes and is less than 3 K above the room, or when the settle time is over. The valve MUST NOT open while the onboard temperature is less than the flow threshold below the onboard limit; when that is still so after the settle time, the calibration MUST stop without a result.

#### Scenario: Hot radiator just closed
- **GIVEN** a room at 18.5 °C and a radiator that stays at 27.2 °C for 40 minutes after its valve closed
- **THEN** it does not count as cooled until it has fallen and is steady again

#### Scenario: Radiator never cools
- **WHEN** the onboard temperature is still at the limit after the settle time
- **THEN** the calibration stops and the crack point is unchanged

### Requirement: Flow detection in a calibration
Flow SHALL mean that the onboard temperature is the flow threshold above the lowest one of the current step and the two before it for 5 minutes, or has reached the onboard limit; the hold MUST then end without waiting for the rest of the hold. A changed temperature offset MUST start the comparison over. The logbook SHALL show the onboard temperature before and after each hold.

#### Scenario: Slow heating
- **GIVEN** 20.0 °C during the hold at 18 % and 20.4 °C at the end of the hold at 19 %
- **WHEN** the temperature has been 21.1 °C for 5 minutes at 20 %
- **THEN** the crack point becomes 20

#### Scenario: One odd reading
- **WHEN** one reading is 2 K higher and the next one is back
- **THEN** it is not flow and the hold goes on

### Requirement: Rise at the end of a hold
A hold that ends at least half the flow threshold above its own lowest temperature SHALL go on for up to half a hold more, so its flow is not credited to the next opening.

#### Scenario: Rise in the last minutes
- **GIVEN** the temperature rose from 18.8 to 19.8 °C in the last 9 minutes of the hold at 19 %
- **THEN** the hold goes on and the crack point becomes 19, not 20

### Requirement: Calibration waits for the valve
Cooling and hold times SHALL only count while the TRV reports the commanded opening; otherwise the phase MUST start over once it does. After 30 minutes without it, the calibration MUST stop without a result and raise a repair issue, and an automatic one retries after an hour.

#### Scenario: TRV slow to answer
- **GIVEN** a calibration that closed the valve, and a TRV that reports the closed position 10 minutes later
- **THEN** the cooling time starts when the TRV reports it

#### Scenario: TRV does not answer
- **WHEN** the TRV has not reported the commanded opening for 30 minutes
- **THEN** the calibration stops, the crack point is unchanged and a repair issue names the TRV

### Requirement: Calibration survives a restart
A running calibration SHALL be stored and go on after a restart of Home Assistant or a reload. After a gap of up to 15 minutes its clocks go on; after a longer one the valve MUST close to cool first, and stepping goes on from the opening it had reached. It SHALL wait up to 10 minutes for the TRV's states. A new TRV due for calibration MUST close without opening first.

#### Scenario: Short restart
- **GIVEN** a calibration that has held 16 % for 20 minutes
- **WHEN** Home Assistant restarts within 5 minutes
- **THEN** the hold at 16 % goes on and is judged 30 minutes after it began

#### Scenario: Long outage
- **GIVEN** a calibration at 18 % without flow at 17 %
- **WHEN** Home Assistant is back after 2 hours
- **THEN** the valve closes to cool and stepping goes on from 18 %

### Requirement: Open window detection off
The integration SHALL turn off the open window detection of every TRV in a room when it is on, and retry at the write retry interval.

#### Scenario: Window detection on
- **WHEN** a TRV with its open window switch on is added to a room
- **THEN** the switch is turned off within a minute or two

### Requirement: Crack point below the start opening
When the start opening of a calibration shows flow and is above 1 %, the valve MUST close to cool again and start 5 lower, at 1 % at the lowest.

#### Scenario: Crack point below the search start
- **GIVEN** a TRV whose water starts to flow at 3 %
- **WHEN** a search shows flow at its start opening of 5 %
- **THEN** the valve closes to cool, the search goes on from 1 % and finds crack point 3

### Requirement: Automatic calibration
While the crack point is not calibrated, the integration SHALL start a search calibration by itself as soon as the learning switch is on, the thermostat is heating with the room below target, the raw onboard temperature is available, no recalibration is running and a configured heat source is on. Until then the provisional crack point drives the mapping and learning is paused. Setting the crack point by hand SHALL count as calibrated and cancel a running calibration.

#### Scenario: New TRV
- **GIVEN** a TRV just set up, with the room above target
- **WHEN** the room falls below target while heating
- **THEN** a search starts at 5 % and its result becomes the crack point and learning centre

#### Scenario: Search stopped by the user
- **WHEN** the user presses the calibration button during an automatic search
- **THEN** it stops and the next automatic search waits 24 hours

#### Scenario: Crack point set by hand
- **WHEN** the user sets the crack point number during a search
- **THEN** the search stops, the crack point counts as calibrated and learning re-centres on it

#### Scenario: Warm room, started by hand
- **WHEN** the button is pressed while the room is at or above target
- **THEN** calibration starts, and the valve closes to cool the radiator

#### Scenario: Warm room, automatic start
- **WHEN** a TRV without a crack point is due for an automatic calibration while the room is at or above target
- **THEN** it waits until the room is below target

#### Scenario: Temperature limit reached during calibration
- **WHEN** the raw onboard temperature reaches the limit during a calibration hold
- **THEN** that hold counts as flow, the crack point becomes that opening and normal mapping (with the limit) resumes

#### Scenario: Cancel
- **WHEN** the user turns the learning switch off or presses the button again during calibration
- **THEN** calibration stops, the crack point is unchanged and normal mapping resumes

### Requirement: Learning diagnostics
The learning status sensor SHALL report one of: idle, observing, limiting, calibrating, gated or bound reached. Its attributes MUST include the current evidence counts, the last hold result with its opening and temperature rise, the time of the last crack point change, and the last 10 crack point changes with their cause.

#### Scenario: Inspecting history
- **WHEN** the user opens the learning status sensor
- **THEN** the attributes list recent crack point changes with timestamps and causes: leak, no flow, calibration or manual

### Requirement: Entries in the thermostat's event log
Every logbook message, limiting start and end, calibration start and result, a pause for an external sensor and the bound being reached SHALL be written to the owning VTherm's event log. Each entry MUST name the VTherm, so VTherm's per-thermostat filter includes it. Without VTherm's log collector these entries SHALL be skipped silently.

#### Scenario: Crack point change in the VTherm log
- **GIVEN** the TRV belongs to the VTherm named "Living room"
- **WHEN** the crack point changes from 21 to 20 because of leaks
- **THEN** VTherm's log export for "Living room" contains a NEW EVENT line saying the crack point changed from 21 to 20 because of a leak

#### Scenario: Limiting in the VTherm log
- **WHEN** the onboard temperature limit starts capping the valve, and later releases it
- **THEN** VTherm's event log gets one entry when limiting starts and one when it ends

#### Scenario: VTherm log collector not available
- **WHEN** VTherm's log collector cannot be loaded
- **THEN** no error is raised and the logbook entry is still written
