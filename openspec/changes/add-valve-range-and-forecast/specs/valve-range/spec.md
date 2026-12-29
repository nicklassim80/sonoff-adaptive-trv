# Spec Delta

## ADDED Requirements

### Requirement: Range per TRV
Each TRV SHALL have its own range above its crack point, starting at the room's "Fully open above crack point" setting (default 2 %). The range SHALL be kept across restarts.

#### Scenario: Two valves in one room
- **GIVEN** a room with TRVs A and B, and A's range has widened to 6 %
- **WHEN** the demand is 100 %
- **THEN** A opens to its crack point + 6 and B to its crack point + 2

### Requirement: Automatic widening
While the demand is 100 %, the TRV is calibrated, at the top of its range, not limited, clearly warmer than the room, and its onboard temperature has been level for the hold time below the limit minus the release margin, the integration SHALL try a range one third wider (at least 1 %), up to the maximum range (expert setting, default 30 %). It SHALL keep the wider range if the onboard temperature rises by at least the range gain within the hold time, and otherwise return and wait 7 days before the next trial. When a widened range or a trial reaches the onboard limit, the range SHALL go back below that opening, but not below the room's setting, and the next trial SHALL wait 7 days.

#### Scenario: Wide valve
- **GIVEN** a valve that needs 10 % above its crack point for full flow
- **WHEN** the room keeps needing full heat
- **THEN** the range widens step by step until opening further no longer warms the radiator

#### Scenario: Narrow valve
- **GIVEN** a valve with full flow at crack point + 2
- **WHEN** a trial at + 3 gives no rise
- **THEN** the range returns to 2 and no trial runs for 7 days

#### Scenario: Range reaches the onboard limit
- **GIVEN** crack point 20 and an automatic range of 5 %
- **WHEN** the TRV reaches its onboard limit at 25 %
- **THEN** the range becomes 4 % and no trial runs for 7 days

#### Scenario: Close to the onboard limit
- **WHEN** the onboard temperature is level 1.5 K below the limit
- **THEN** no trial starts

#### Scenario: Demand drops during a trial
- **WHEN** the demand falls below 100 % before the gain is reached
- **THEN** the previous range is used again, and a later trial is not delayed

### Requirement: Range set by hand
Each TRV SHALL have a valve range number and an automatic valve range switch. Setting the number SHALL use exactly that range and turn the switch off.

#### Scenario: Known valve
- **WHEN** the user sets the range to 8 %
- **THEN** the top of the band is crack point + 8 and no trials run until the switch is turned on

### Requirement: Moves scale with the range
A demand-driven move SHALL cover up to one third of the band's openings, and at least 1 %. A demand of 100 % SHALL always be able to reach the top, and 0 % the closed position.

#### Scenario: Range of 11 %
- **GIVEN** a TRV at its crack point for an hour with a range of 11 %
- **WHEN** the demand jumps to 100 %
- **THEN** it reaches the top in 3 moves

#### Scenario: Range of 2 %
- **WHEN** the range is 2 %
- **THEN** each move is 1 %, as before
