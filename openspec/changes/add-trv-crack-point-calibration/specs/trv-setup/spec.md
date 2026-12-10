# Spec Delta

## Purpose

Lets a user put one Sonoff TRVZB under crack-point control in a single short setup, without editing per-valve lists in Versatile Thermostat, and keeps each TRV's settings and learned state independent.

## ADDED Requirements

### Requirement: One config entry per TRV
The integration SHALL be set up through the Home Assistant UI with exactly one config entry per TRV. Adding, changing or removing one TRV's entry MUST NOT affect any other TRV's entry, even when several TRVs heat the same room.

#### Scenario: Two TRVs in the same room
- **GIVEN** a room with TRV A and TRV B, both already configured
- **WHEN** the user removes the entry for TRV A
- **THEN** TRV B keeps its crack point, learning state and entities unchanged

#### Scenario: Same TRV added twice
- **WHEN** the user starts setup for a TRV that already has an entry
- **THEN** setup aborts with a message that the TRV is already configured

### Requirement: Minimal setup form
The setup form SHALL ask only for the TRV's climate entity and the onboard temperature limit (°C, 20–60, default 35). It MUST NOT ask for a crack point: that is found by automatic calibration (see crack-point-learning). All other settings MUST have defaults or be discovered, and be editable later in the entry's options.

#### Scenario: Setup with defaults
- **WHEN** the user selects a TRVZB climate entity and accepts limit 35 °C
- **THEN** the entry is created with limit 35 °C, a provisional crack point of 21 marked not calibrated, and default control band, learning and timing settings

### Requirement: Learned crack point survives option changes
Saving the options MUST NOT change a calibrated, learned or manually set crack point. Entries created before automatic calibration, which stored an expected crack point, SHALL keep it as a calibrated crack point and learning centre.

#### Scenario: Options saved
- **GIVEN** learned crack point 22
- **WHEN** the user changes another option and saves
- **THEN** the crack point stays 22

#### Scenario: Entry from an older version
- **GIVEN** an entry whose setup data holds expected crack point 23 and no stored state
- **WHEN** it is loaded
- **THEN** the crack point is 23, counts as calibrated, and the learning bounds are 20–26

### Requirement: Auto-discovery of TRV entities
During setup the integration SHALL find the valve opening-degree and closing-degree number entities that belong to the same device as the chosen climate entity. When either cannot be found, the form MUST let the user pick it manually.

#### Scenario: Zigbee2MQTT TRVZB with entities enabled
- **WHEN** the selected climate entity belongs to a Zigbee2MQTT TRVZB device whose opening and closing degree entities are enabled
- **THEN** both entities are filled in without user input

#### Scenario: Owning VTherm thermostat found
- **WHEN** exactly one Versatile Thermostat climate entity lists the selected TRV climate entity as an underlying
- **THEN** that thermostat is stored as the source of room temperature and target temperature, without user input

#### Scenario: No owning VTherm thermostat found
- **WHEN** no Versatile Thermostat, or more than one, lists the TRV as an underlying
- **THEN** the form asks the user to pick the thermostat that controls this TRV

#### Scenario: Onboard sensor entities found
- **WHEN** the TRV device exposes a temperature sensor selection entity and a local temperature calibration entity
- **THEN** both are stored so the raw onboard temperature can be derived

#### Scenario: Opening degree entity disabled
- **WHEN** the device's opening-degree entity is disabled in Home Assistant
- **THEN** setup shows an error explaining that the entity must be enabled, and does not create the entry

### Requirement: Entities exposed per TRV
For each configured TRV the integration SHALL expose: a valve demand number (0–100 %) for VTherm to write to, a crack point number (writable, 0–99 %), an onboard temperature limit number (°C), an onboard temperature sensor (raw, offset removed), an applied opening sensor (the opening actually sent), a learning switch, an active calibration button, a valve recalibration button, and a learning status sensor.

#### Scenario: Entities after setup
- **WHEN** an entry for TRV "Living room left" is created
- **THEN** all nine entities appear, grouped under one device named after the TRV

#### Scenario: User overrides crack point
- **WHEN** the user sets the crack point number to 22
- **THEN** the next valve command uses 22 and the change is recorded in the logbook as a manual change

### Requirement: Persistence across restarts
The current crack point, the learning switch state and any learning evidence not yet acted on SHALL persist across Home Assistant restarts and integration reloads.

#### Scenario: Restart after learning
- **GIVEN** learning moved the crack point from 21 to 22
- **WHEN** Home Assistant restarts
- **THEN** the crack point is 22 and the last valve demand from VTherm is re-applied once it is received again

### Requirement: VTherm wiring guidance
After an entry is created, the integration SHALL show the user which entity to set as that underlying's opening entity in Versatile Thermostat (the valve demand number). It SHALL also say that VTherm's closing entity for that underlying must be left empty, its minimum and maximum opening degrees left at defaults, the TRV kept on its internal temperature sensor, and VTherm's device temperature sync turned off for that TRV so its calibration offset stays at 0.

#### Scenario: Setup completion message
- **WHEN** setup for a TRV finishes
- **THEN** the completion step names the valve demand entity id to use in VTherm, together with the closing-entity and default-degree instructions
