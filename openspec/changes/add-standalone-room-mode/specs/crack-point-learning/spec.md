# Spec Delta

## MODIFIED Requirements

### Requirement: Dead-band evidence raises the crack point
A hold at the crack point classified as no flow, while the room temperature is not more than the room tolerance (default 0.2 K) above the room thermostat's target, SHALL record dead-band evidence. After the required number of consecutive dead-band evidences (default 3), the crack point SHALL increase by 1.

#### Scenario: Valve does not open at the crack point
- **GIVEN** crack point 21 and the room 0.6 K below target
- **WHEN** three consecutive holds at opening 21 are classified as no flow
- **THEN** the crack point becomes 22 and the logbook records "no flow at crack point"

#### Scenario: Room already warm
- **WHEN** a hold at the crack point shows no flow while the room is more than 0.2 K above target
- **THEN** no evidence is recorded

### Requirement: Learning gating
Learning SHALL run only when the learning switch is on, the room thermostat is in heat mode with room and target temperatures available, the raw onboard temperature is available, the temperature limit is not capping the opening, the crack point is calibrated, and no calibration or recalibration is running. When a heat-source entity is configured, it MUST also be on. Holds that overlap a gated period MUST be discarded.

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

## REMOVED Requirements

### Requirement: Entries in the thermostat's event log
**Reason**: Versatile Thermostat is no longer used.
**Migration**: The same entries go to the Home Assistant logbook and the room's 4-hour log (see room-regulation "Four-hour room log").
