# Spec Delta

## ADDED Requirements

### Requirement: Weather entity
The global settings SHALL accept an optional weather entity with an hourly forecast, next to the outdoor sensor. When there is no outdoor sensor reading, its current temperature SHALL be used as the outdoor temperature.

#### Scenario: No hourly forecast
- **WHEN** the user picks a weather entity without an hourly forecast
- **THEN** the form says so and nothing is saved

#### Scenario: Outdoor sensor offline
- **GIVEN** both are chosen and the outdoor sensor is unavailable
- **THEN** the weather entity's current temperature is used

### Requirement: Forecast in regulation and preheating
A room that uses the outdoor temperature SHALL regulate and predict preheating with the outdoor temperature now plus the mean forecast change over the next 2 hours (expert setting, 0 = off). Learned heating cycles SHALL keep the measured outdoor temperature.

#### Scenario: Cold front coming
- **GIVEN** 5 °C now and a forecast falling 2 K per hour
- **THEN** the room regulates as if it were 3 °C outside

#### Scenario: Forecast biased for the address
- **GIVEN** the sensor shows 5 °C and a steady forecast of 8 °C
- **THEN** the room regulates with 5 °C

### Requirement: Missing forecast
The forecast SHALL be fetched every 30 minutes. Without a forecast covering the present, or with one fetched more than 3 hours ago, only the current outdoor temperature SHALL be used.

#### Scenario: Weather service down
- **WHEN** no forecast has been fetched for 3 hours
- **THEN** regulation continues with the current outdoor temperature
