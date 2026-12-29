## ADDED Requirements

### Requirement: Less heating ahead of sunny hours
The global settings SHALL have a sun function for all rooms: on/off (default off), hours ahead (default 3), highest reduction (default 30 % of demand, in points) and how much colder than its target a room may get (default 1 K). Rooms MUST NOT have their own values. The sun strength (0–1) SHALL be the clear part of the sky in the hourly forecast times the elevation of the sun, full from 10°. The demand SHALL be lowered by the highest reduction times the rise from the strength an hour ago to the strongest within the hours ahead; a rise below 0.1 is ignored. It applies to regulation only: not to preheating, boost, the fallback demand or frost protection.

#### Scenario: Clear morning
- **GIVEN** an overcast night and a clear sky from 10:00
- **WHEN** it is 07:00
- **THEN** the demand is 30 points lower, until the sun has shone for an hour

#### Scenario: Room without sun
- **WHEN** the sun has shone for an hour at full strength
- **THEN** every room heats by its room sensor again

#### Scenario: Room gets too cold
- **WHEN** a room is 1 K below its target
- **THEN** it heats normally, and less again only once it is within 0.5 K

### Requirement: No making up for the sun
While the sun lowers the demand, the integral part MUST NOT grow.

#### Scenario: Two hours of waiting
- **WHEN** a room waits 0.5 K below its target for the sun
- **THEN** its integral part is the same afterwards

### Requirement: Source of the sun
The forecast SHALL come from the weather service chosen for the later temperature, or else from the one chosen for the temperature now. The function MUST NOT be switched on without either. Without a forecast of the last 3 hours the demand is not lowered.

#### Scenario: Only sensors chosen
- **WHEN** the user switches the sun function on with no weather service chosen
- **THEN** the form asks for one
