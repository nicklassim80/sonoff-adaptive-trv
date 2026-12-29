# Spec Delta

## Purpose

Lets a user set up one room with a room temperature sensor and several Sonoff TRVZBs, regulated by this integration alone, with easy basic settings and an expert area for fine-tuning.

## ADDED Requirements

### Requirement: Room setup form
Adding the integration SHALL offer the global settings or a room, and go straight to adding a room once the global settings exist. The integration MUST be listed under Integrations, not Helpers. The room form MUST ask for a room name, a room temperature sensor (required), one or more TRV climate entities, and whether the room uses the global outdoor sensor (default on). No other input SHALL be required.

#### Scenario: Room with two TRVs
- **WHEN** the user enters name "Living room", picks a room sensor and two TRVZB climate entities
- **THEN** a room entry is created with both TRVs and a living room thermostat entity

#### Scenario: No TRV picked
- **WHEN** the user submits the form without a TRV
- **THEN** the form shows an error and no entry is created

### Requirement: Per-TRV inputs in a room
For each TRV, the setup SHALL ask only for an optional maximum onboard temperature (°C, 20–60) and an optional crack point (0–99). An empty crack point MUST leave the TRV uncalibrated with the search start (default 5) as its provisional crack point, so the automatic search finds it. An entered crack point MUST be a suggestion: it is used at once but not calibrated, an automatic check runs around it, and a search follows when the check finds no flow.

#### Scenario: Crack point left empty
- **WHEN** a TRV is added without a crack point
- **THEN** it starts with a provisional crack point of 5, marked not calibrated

#### Scenario: Crack point entered
- **WHEN** a TRV is added with crack point 22
- **THEN** its crack point is 22, marked not calibrated, and an automatic check from 20 to 25 starts once the room is below target

#### Scenario: Suggested crack point too low
- **GIVEN** a TRV added with crack point 22 whose water starts to flow at 27 %
- **THEN** the check goes on upwards from 20 % and finds crack point 27

### Requirement: Shared preset temperatures
The global settings SHALL hold the comfort, eco and away temperatures (defaults 21, 20 and 18 °C). They MUST apply to every room without its own temperature for that preset. A room's basic settings SHALL accept its own, and MUST show the shared value.

#### Scenario: Shared preset temperature
- **WHEN** the user sets comfort to 22 °C in the global settings
- **THEN** every room without its own comfort temperature uses 22 °C

#### Scenario: A room's own temperature
- **GIVEN** a room with its own comfort temperature of 20.5 °C
- **WHEN** the shared comfort temperature changes
- **THEN** the room keeps 20.5 °C

#### Scenario: Back to the shared temperature
- **WHEN** the user empties the room's own comfort temperature
- **THEN** the room uses the shared one

### Requirement: Shared onboard limit
The global settings SHALL hold the maximum onboard temperature (default 30 °C) of every TRV without its own. A TRV's own limit equal to the shared one MUST count as none, so the TRV follows later changes of the shared limit.

#### Scenario: Shared limit changed
- **GIVEN** TRV A with its own limit 35 °C and TRV B without one
- **WHEN** the user sets the shared limit to 26 °C
- **THEN** B's limit is 26 °C and A's stays 35 °C

### Requirement: Basic settings
The room's options SHALL offer a basic settings form. It MUST hold:
- the room sensor, and whether the room uses the global outdoor sensor;
- the room's own comfort, eco and away temperatures, each optional;
- the scheduler entities, and the on and off presets for a schedule helper;
- preheating on or off;
- each TRV's own maximum onboard temperature, optional.

Every field MUST have a short description.

#### Scenario: Changing the eco temperature
- **GIVEN** the room is in preset eco
- **WHEN** the user sets eco to 19.5 °C in the basic settings
- **THEN** the room target becomes 19.5 °C

### Requirement: Global outdoor sensor
The integration SHALL have one global settings entry holding the outdoor temperature sensor (optional), shared by all rooms. A second global settings entry MUST be refused. A room that uses the outdoor sensor MUST use it for regulation and preheating; a room that doesn't MUST regulate and preheat without it. Valve exercise MUST use the global outdoor sensor in every room. Changing the global sensor MUST reload the rooms so they use the new one.
#### Scenario: One room without outdoor
- **GIVEN** a global outdoor sensor at 4 °C, room "Living room" using it and room "Bedroom" not
- **WHEN** both rooms regulate
- **THEN** the living room's demand has an outdoor part and the bedroom's has none, and both rooms' valve exercise sees 4 °C
#### Scenario: Second global settings
- **WHEN** the user adds global settings again
- **THEN** the flow goes straight to adding a room; the existing entry is changed with its own settings
### Requirement: Shared fine-tuning
The global settings SHALL also hold the frost protection temperature (default 7 °C) and, in collapsed sections, the preheat fine-tuning and the valve exercise settings. They MUST apply to every room. Rooms MUST NOT have their own copies.

#### Scenario: Shared setting changed
- **WHEN** the user turns the daily exercise off in the global settings
- **THEN** no TRV in any room makes a daily move

### Requirement: Expert settings
All other settings SHALL be in a separate expert settings form. It MUST group them in collapsed sections (valve band, learning, regulation, writes), with a default and a description for each field. It MUST offer resetting all expert settings to their defaults. Basic settings MUST NOT show expert fields.

#### Scenario: Opening expert settings
- **WHEN** the user opens the room's options
- **THEN** they can choose basic settings, expert settings, add TRV or remove TRV, and the expert form opens with its sections collapsed

#### Scenario: Reset to defaults
- **GIVEN** the user changed the hold time and Kp
- **WHEN** they choose reset to defaults in the expert settings
- **THEN** every expert setting returns to its default, and basic settings, crack points and learned data are unchanged

### Requirement: TRV entities found automatically
For each TRV added to a room, the integration SHALL find the valve opening degree, closing degree, calibration offset and temperature sensor selection entities on the TRV's device. When the opening or closing degree entity can't be found, the user MUST be asked to pick it. When it is disabled, the TRV MUST be refused with an error naming it.

#### Scenario: Opening degree disabled
- **WHEN** a picked TRV's valve opening degree entity is disabled
- **THEN** the form names that TRV and asks the user to enable the entity first

### Requirement: One room per TRV
A TRV SHALL belong to at most one room. Adding a TRV that already belongs to a room MUST be refused, naming that room.

#### Scenario: TRV already in another room
- **GIVEN** a TRV in room "Kitchen"
- **WHEN** the user adds it to room "Living room"
- **THEN** the form refuses it and names "Kitchen"

### Requirement: Changing a room's TRVs
The room's options SHALL let the user add and remove TRVs. Removing a TRV MUST remove its entities and stored learning state. The other TRVs' crack points and learning state, and the room's preheat learning, MUST be kept.

#### Scenario: Adding a third TRV
- **GIVEN** a room with two TRVs with learned crack points 20 and 23
- **WHEN** the user adds a third TRV
- **THEN** the new TRV gets its own entities and the first two keep crack points 20 and 23

#### Scenario: Removing a TRV
- **WHEN** the user removes a TRV from the room
- **THEN** its entities disappear, the integration stops writing to it, and it can be added to another room

### Requirement: Entities of a room
A room SHALL expose a thermostat (climate) entity, a demand sensor (0–100 %), a preheating switch, and sensors for the next preheat start, the learned heating slope, the learned dead time and the number of preheat cycles learned. They MUST be grouped under a room device. Each TRV's own entities (see trv-setup "Entities exposed per TRV") MUST be grouped under a device per TRV.

#### Scenario: Entities after setup
- **WHEN** a room with two TRVs is set up
- **THEN** there is one room device with seven entities and two TRV devices with eight entities each

### Requirement: Status page
The integration SHALL add a status page to the sidebar for every user while at least one room exists. By room it MUST show for each TRV: the valve opening, the crack point and band, the onboard temperature when the valve last moved and now, its onboard limit, a curve of the temperature with the valve opening as numbered steps, the battery, the valve's moves and the status. For each room it MUST show a curve of the room sensor, what the demand is made of, and the next preheat. The curves cover 4, 12 or 24 hours, chosen on the page. It SHALL also list the latest log lines. It MUST be usable on a phone, follow the Home Assistant theme, and cost nothing while closed.

#### Scenario: Calibration running
- **GIVEN** a TRV at 19 % that started this step at 18.8 °C and now reads 19.8 °C
- **THEN** the page shows "18.8 → 19.8 °C", that 19 % is being tested, and when the next step starts

#### Scenario: Changing a value
- **WHEN** the user chooses the onboard limit, crack point, valve range or target on the page
- **THEN** Home Assistant's own dialog for that value opens; the page itself has no fields for them
- **AND** administrators have links to the devices of the room and the TRV, and to the settings

#### Scenario: TRV needs attention
- **WHEN** a TRV does not respond, has a low battery, uses an external sensor or no flow was found
- **THEN** the page marks it with an icon and a text, and counts it at the top

#### Scenario: Last room deleted
- **WHEN** the user deletes the last room
- **THEN** the page disappears from the sidebar

### Requirement: Setup completion note
After a room entry is created, the integration SHALL tell the user:
- which entity is the room thermostat;
- to keep each TRV on its internal temperature sensor with calibration 0 in Zigbee2MQTT;
- that the TRVs run in auto with their weekly plans overwritten, and what manual and OF on a TRV do;
- to point any scheduler at the room thermostat.

#### Scenario: Completion dialog
- **WHEN** a room entry is created
- **THEN** the dialog names the room thermostat entity and gives the Zigbee2MQTT and scheduler hints

### Requirement: Entries from the VTherm version
A config entry created by the earlier VTherm version SHALL NOT regulate its TRV and MUST NOT create entities. It MUST raise a repair issue giving the stored crack point and telling the user to delete the entry, remove the valve demand entity from Versatile Thermostat, and add the TRV to a room with that crack point.

#### Scenario: Upgrade with an old entry
- **GIVEN** a VTherm-mode entry for "Living room left" with crack point 22
- **WHEN** the integration is upgraded
- **THEN** a repair issue names "Living room left" and crack point 22, and the entry has no entities
