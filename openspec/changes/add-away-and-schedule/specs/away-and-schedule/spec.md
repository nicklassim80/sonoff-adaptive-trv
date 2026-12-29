## ADDED Requirements

### Requirement: Away for the whole home
The integration SHALL have one away state for all rooms, switched on and off by hand on the TRV page or with the switch **Away**. While it is on, every room uses its own away temperature, and presets, targets and schedules MUST NOT change that. When it ends, each room SHALL go to what its schedule says now, or to the preset or target it had before if it has no schedule. The state MUST survive a restart. Everyone who may control the thermostats can use it.

#### Scenario: Away and back
- **GIVEN** a room in comfort and a room with target 19.5 °C, both without a schedule
- **WHEN** away is switched on and off again
- **THEN** both use their away temperature meanwhile, and return to comfort and 19.5 °C

#### Scenario: Schedule changes during away
- **WHEN** a room's schedule, a schedule helper or HACS Scheduler changes the room during away
- **THEN** the room stays at its away temperature, and follows the change when away ends

#### Scenario: Away in one room
- **GIVEN** a room whose own thermostat was set to preset away by a person
- **WHEN** a schedule of any kind reaches a change, or a preheat for one would start
- **THEN** the room stays in away until a person changes it

#### Scenario: Somebody changes one room
- **WHEN** a room thermostat's preset, target or mode is changed during away
- **THEN** away ends in all rooms, and that room uses the change

#### Scenario: Knob of a TRV during away
- **WHEN** a TRV is put in manual or OF
- **THEN** away goes on

#### Scenario: Boost during away
- **WHEN** boost is chosen
- **THEN** it is refused with a message

### Requirement: Return time
Away SHALL take an optional return time, on the page or with the entity **Return time**. Rooms with preheating on MUST preheat to it, each by its own prediction, and away ends at that time. Without a return time away lasts until it is ended. A time that has passed MUST be refused.

#### Scenario: Warm at the return time
- **GIVEN** away with a return time 8 hours ahead, and a room predicted to need 3 hours
- **THEN** the room starts to heat 3 hours before the return time, and away ends at it

#### Scenario: Return postponed
- **WHEN** the return time is moved a day while a room preheats for it
- **THEN** the room goes back to its away temperature

### Requirement: Schedule of a room
Each room SHALL have its own week: for every weekday up to 12 times at which it switches to comfort or eco. A day without times goes on from the day before. Rooms MUST preheat to it. It can be switched off without being deleted. A schedule in Home Assistant that the room follows wins over it.

#### Scenario: Changed by hand
- **WHEN** the target is changed between two points
- **THEN** it stays until the next point, also after a restart

#### Scenario: Restart after a point
- **WHEN** Home Assistant was off at a point
- **THEN** the point is applied after the start

#### Scenario: Both kinds of schedule
- **WHEN** a schedule in Home Assistant is chosen for the room
- **THEN** the room follows only that one, and the page says so

### Requirement: Editing on the TRV page
Administrators SHALL be able to edit a room's week on the TRV page, copy a day to other days, and give other rooms the same week.

#### Scenario: Same schedule in several rooms
- **WHEN** an administrator saves a week and ticks two more rooms
- **THEN** all three rooms follow it
