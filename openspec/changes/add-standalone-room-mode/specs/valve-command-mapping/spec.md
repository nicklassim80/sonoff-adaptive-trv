# Spec Delta

## MODIFIED Requirements

### Requirement: TRV unavailable
When the TRV's opening-degree entity is unavailable, the integration SHALL keep following the room demand and send the mapped opening once the entity becomes available again.

#### Scenario: TRV drops off the Zigbee network
- **GIVEN** the room demand was 50 % when the TRV became unavailable
- **WHEN** the room demand falls to 0 % and the TRV then becomes available
- **THEN** the closed position is sent once

## ADDED Requirements

### Requirement: Calm opening changes
A demand-driven change of a TRV's opening SHALL happen only when the demand has crossed a step boundary by more than the hysteresis (expert setting, default 10 %), and the TRV has stayed at its opening for at least the minimum time between moves (expert setting, default 30 minutes). It MUST move one step at a time. These rules MUST NOT delay the onboard limit, calibration, recalibration, valve exercise, preheat start or end, or a mode, preset or target change.

#### Scenario: Demand wobbling on a boundary
- **GIVEN** crack point 21, open span 2, and the TRV at 22 (step boundaries at 33 % and 67 %)
- **WHEN** the demand moves between 60 % and 72 % for an hour
- **THEN** the TRV stays at 22

#### Scenario: Demand clearly higher
- **GIVEN** the TRV has been at 22 for 40 minutes
- **WHEN** the demand reaches 78 %
- **THEN** the TRV moves to 23

#### Scenario: Minimum time between moves
- **GIVEN** the TRV moved to 22 ten minutes ago
- **WHEN** the demand drops to 10 %
- **THEN** the TRV stays at 22 until 30 minutes after its last move, then moves to 21

#### Scenario: One step at a time
- **GIVEN** the TRV at 21 for an hour
- **WHEN** the demand jumps from 20 % to 95 %
- **THEN** the TRV moves to 22, and to 23 only 30 minutes later, if the demand is still high

#### Scenario: Preheat starts
- **GIVEN** the TRV moved to 21 five minutes ago
- **WHEN** a preheat starts
- **THEN** the TRV moves to 23 right away

#### Scenario: Thermostat switched off
- **WHEN** the room thermostat is set to off
- **THEN** the TRV goes to its closed position right away

### Requirement: Valve move count
Each TRV SHALL count the valve moves it sends per day, by cause: regulation, limit, calibration, exercise, preheat, or mode, preset or target change. Its learning status attributes MUST show today's and yesterday's counts.

#### Scenario: Battery check
- **WHEN** the user opens a TRV's learning status
- **THEN** the attributes show how many moves were sent today and yesterday, and why
