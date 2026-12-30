# Spec Delta

## Purpose

Turns the 0–100 % valve demand from Versatile Thermostat into the TRV's real opening and closing degrees inside a narrow control band around the TRV's current crack point, so the whole demand range is useful.

## ADDED Requirements

### Requirement: Control band definition
Each TRV SHALL have a control band defined by its crack point C, a closed offset (default 1) and an open span (default 1). The closed position is C minus the closed offset, never below 0. The fully open position is C plus the open span, never above 100.

#### Scenario: Default band with crack point 21
- **GIVEN** crack point 21 and default offsets
- **THEN** the closed position is 20 and the fully open position is 22

#### Scenario: Band clamped at zero
- **GIVEN** crack point 0 and closed offset 1
- **THEN** the closed position is 0

### Requirement: Demand to opening mapping
Demand 0 % SHALL map to the closed position. Any demand above 0 % SHALL map to a whole-percent opening from C up to C plus the open span, with the demand range split into equal-width steps, one for each opening, rising with demand.

#### Scenario: Mapping with crack point 21 and open span 2
- **WHEN** demand is 0 %, then 10 %, then 50 %, then 90 %
- **THEN** the opening sent is 20, then 21, then 22, then 23

#### Scenario: Smallest demand opens the valve
- **WHEN** demand changes from 0 % to 1 %
- **THEN** the opening sent is the crack point, not the closed position

#### Scenario: Crack point changes while demand is steady
- **GIVEN** demand 50 % and crack point 21 (opening 22)
- **WHEN** the crack point changes to 22
- **THEN** the opening sent becomes 23 without waiting for a new demand

### Requirement: Onboard temperature limit
A radiator answers a valve move only after 20-60 minutes, so the limit MUST use few, direct moves and remember them. The limit is a maximum: the limiter SHALL act on the expected temperature, the last raw onboard temperature plus its rise over the next 25 minutes. When the expected or measured temperature reaches the limit, the TRV SHALL go at once to the next lower opening (1 %, or a quarter of a wide range), which becomes its ceiling: the applied opening is the lower of the mapped opening and the ceiling. Reaching the limit at an opening from the crack point up MUST NOT take the ceiling below the crack point.

The valve SHALL close while the temperature heads for 1.5 K or more above the limit, when it is 0.5 K above the limit, or still at the limit one settle time (default 45 min) after the move; in the last case the ceiling drops once more. Heat still arriving within the settle time after a move down MUST NOT lower the ceiling again. It SHALL reopen straight to the ceiling at the limit minus the release margin (default 2 K), once the temperature no longer rises. When the TRV has been at its ceiling and at or below the release temperature for 2 hours, the ceiling SHALL rise by one opening. If the closed position (crack point − 1) does not cool the TRV, because it is 1 K above the limit or still at the limit one settle time later, the valve SHALL go to 0 %; in the second case the ceiling goes one below the closed position, and when the first case happens twice in a row the ceiling drops by one, also below the crack point. The ceiling SHALL survive a restart and be cleared by a new crack point or limit.

#### Scenario: Limit reached while heating
- **GIVEN** limit 35 °C, crack point 21 and opening 23
- **WHEN** the raw onboard temperature reaches 35 °C
- **THEN** the opening becomes 22 in one move, and stays there while the temperature settles below 35 °C

#### Scenario: Heading past the limit
- **GIVEN** limit 35 °C, opening 23, and a temperature that rises 0.5 K every 15 minutes
- **WHEN** it reaches 34.5 °C
- **THEN** the opening becomes 22 before the limit is reached, and the valve does not close

#### Scenario: Heading far past the limit
- **GIVEN** limit 35 °C, opening 23, and a temperature that rises 1.2 K in 10 minutes
- **WHEN** it reaches 33.9 °C
- **THEN** the valve closes before the limit is reached, and at 33 °C it opens straight to 22

#### Scenario: Still climbing
- **GIVEN** the ceiling just became 22
- **WHEN** the temperature reaches 35.5 °C
- **THEN** the valve closes, and at 33 °C it opens straight to 22

#### Scenario: Crack point too hot
- **GIVEN** the opening is the crack point 21
- **WHEN** the temperature reaches the limit
- **THEN** the valve closes, and at the release temperature it opens to 21

#### Scenario: Valve became more sensitive
- **GIVEN** crack point 21 and the valve closed at 20 by the limit
- **WHEN** the TRV is still at the limit 45 minutes later
- **THEN** the valve goes to 0 %, and at the release temperature it opens to 19

#### Scenario: Ceiling gives too little heat
- **GIVEN** ceiling 22 and a mapped opening of 23
- **WHEN** the TRV has been at 22 and at or below 33 °C for 2 hours
- **THEN** it opens to 23

#### Scenario: Temperature between release and limit
- **WHEN** the raw onboard temperature is 34 °C with limit 35 °C and margin 2 K
- **THEN** neither the ceiling nor a closed valve changes

#### Scenario: Onboard temperature unavailable
- **WHEN** the raw onboard temperature cannot be determined
- **THEN** the ceiling stays as it is, and the learning status reports the reason

### Requirement: Opening and closing degrees written together
Whenever the integration sends an applied opening O, it SHALL write O to the TRV's opening-degree entity and 100 − O to its closing-degree entity, so the valve position doesn't depend on whether the TRV itself thinks it is heating.

#### Scenario: Write pair
- **WHEN** the mapped opening is 22
- **THEN** the opening-degree entity is set to 22 and the closing-degree entity to 78

### Requirement: Redundant write suppression
The integration MUST NOT write to the TRV when the mapped opening equals the last opening confirmed by the TRV's entity state, to save battery and motor wear.

#### Scenario: Demand changes within the same step
- **GIVEN** the TRV currently reports opening 21
- **WHEN** demand changes from 10 % to 20 %, which still maps to 21
- **THEN** no write is sent to the TRV

#### Scenario: TRV state differs from intended opening
- **GIVEN** the intended opening is 22
- **WHEN** the TRV reports opening 21, for example after an external change
- **THEN** the integration writes 22 again, at most once per configurable retry interval (default 5 minutes)

### Requirement: TRV unavailable
When the TRV's opening-degree entity is unavailable, the integration SHALL keep the latest demand and send the mapped opening once the entity becomes available again. The valve demand entity MUST still accept writes from VTherm.

#### Scenario: TRV drops off the Zigbee network
- **GIVEN** demand was 50 % when the TRV became unavailable
- **WHEN** VTherm sets demand to 0 % and the TRV then becomes available
- **THEN** the closed position is sent once

### Requirement: Valve recalibration pass-through
Pressing the valve recalibration button SHALL drive the real TRV to opening 100, wait a configurable delay (default 10 seconds), drive it to opening 0, wait the same delay, and then restore the mapped opening for the current demand. Demand updates received during the routine MUST be applied after it ends.

#### Scenario: Recalibrate a wrapped TRV
- **WHEN** the user presses the valve recalibration button
- **THEN** the TRV's opening-degree entity receives 100, then 0, then the mapped opening, and the logbook records the recalibration
