# Spec Delta

## MODIFIED Requirements

### Requirement: Learned crack point survives option changes
Saving the room's options MUST NOT change a calibrated, learned or manually set crack point.

#### Scenario: Options saved
- **GIVEN** learned crack point 22
- **WHEN** the user changes another option and saves
- **THEN** the crack point stays 22

### Requirement: Auto-discovery of TRV entities
When a TRV is added to a room, the integration SHALL find the valve opening-degree and closing-degree number entities that belong to the same device as the chosen climate entity. When either cannot be found, the form MUST let the user pick it manually.

#### Scenario: Zigbee2MQTT TRVZB with entities enabled
- **WHEN** the selected climate entity belongs to a Zigbee2MQTT TRVZB device whose opening and closing degree entities are enabled
- **THEN** both entities are filled in without user input

#### Scenario: Onboard sensor entities found
- **WHEN** the TRV device exposes a temperature sensor selection entity and a local temperature calibration entity
- **THEN** both are stored so the raw onboard temperature can be derived

#### Scenario: Opening degree entity disabled
- **WHEN** the device's opening-degree entity is disabled in Home Assistant
- **THEN** the form shows an error explaining that the entity must be enabled, and the TRV is not added

### Requirement: Entities exposed per TRV
For each TRV in a room the integration SHALL expose: a crack point number (writable, 0–99 %), an onboard temperature limit number (°C), an onboard temperature sensor (raw, offset removed), an applied opening sensor (the opening actually sent), a learning switch, an active calibration button, a valve recalibration button, and a learning status sensor.

#### Scenario: Entities after setup
- **WHEN** TRV "Living room left" is added to a room
- **THEN** all eight entities appear, grouped under one device named after the TRV

#### Scenario: User overrides crack point
- **WHEN** the user sets the crack point number to 22
- **THEN** the next valve command uses 22 and the change is recorded in the logbook as a manual change

### Requirement: Persistence across restarts
The current crack point, the learning switch state and any learning evidence not yet acted on SHALL persist across Home Assistant restarts and integration reloads.

#### Scenario: Restart after learning
- **GIVEN** learning moved the crack point from 21 to 22
- **WHEN** Home Assistant restarts
- **THEN** the crack point is 22 and the valve follows the room demand from the first regulation cycle

## REMOVED Requirements

### Requirement: One config entry per TRV
**Reason**: TRVs are now set up as part of a room entry; VTherm mode is removed.
**Migration**: Add the TRV to a room (see room-setup "Room setup form" and "One room per TRV").

### Requirement: Minimal setup form
**Reason**: Replaced by the room setup form and per-TRV inputs.
**Migration**: See room-setup "Room setup form" and "Per-TRV inputs in a room".

### Requirement: VTherm wiring guidance
**Reason**: Versatile Thermostat is no longer used.
**Migration**: Remove the valve demand entity from the VTherm underlying, then add the TRV to a room (see room-setup "Entries from the VTherm version").
