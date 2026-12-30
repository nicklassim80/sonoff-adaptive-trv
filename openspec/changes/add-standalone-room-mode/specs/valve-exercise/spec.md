# Spec Delta

## Purpose

Keeps TRV valves from sticking in cold weather: a full stroke on the 1st of the month and a move to the top of the control band once a day, both only when it is below 10 °C outside, with as few extra motor moves as possible.

## ADDED Requirements

### Requirement: Monthly full stroke
On the 1st of every month at the exercise time (default 09:00), when it is below the outdoor threshold (default 10 °C), each TRV SHALL be opened to 100, held for the recalibration delay (10 s), closed to 0, held there just as long, then returned to its applied opening. TRVs MUST go one after another, at least 2 minutes apart. Above the threshold, or without an outdoor reading, that month's stroke MUST be skipped.

#### Scenario: Mild 1st of the month
- **WHEN** it is 12 °C outside at 09:00 on 1 April
- **THEN** no full stroke runs in April, and the learning status shows it was skipped

#### Scenario: First of the month
- **GIVEN** a room with TRVs A and B and 4 °C outside
- **WHEN** it is 09:00 on 1 March
- **THEN** A receives 100, then 0, then its applied opening; B does the same 2 minutes later; and each stroke appears in the 4-hour log and the logbook

### Requirement: Daily move to the top of the band
Once a day, only at the exercise time, when the outdoor temperature is below the outdoor threshold, each TRV SHALL be moved to the top of its control band (crack point + open span) once and then straight back to the opening it had before, without a hold (see Valve opens from above). There MUST be at most one daily move per TRV per day. A TRV that was already at the top of its band in the last 24 hours MUST be skipped. Without an outdoor reading, the daily move MUST be skipped.

#### Scenario: Cold day
- **GIVEN** the outdoor temperature is 4 °C, and TRV A (crack point 21) has been at 21 or 22 for the last 24 hours and is at 21
- **WHEN** it is 09:00
- **THEN** A is set to 23 and, without a hold, back to 21, and no other daily move is made that day

#### Scenario: Already exercised by heating
- **GIVEN** TRV A was at 23 during this morning's preheat
- **WHEN** the exercise time comes
- **THEN** A is not moved

#### Scenario: Mild weather
- **WHEN** the outdoor temperature is 12 °C at the exercise time
- **THEN** no daily move is made

#### Scenario: 1st of the month
- **WHEN** the monthly full stroke runs
- **THEN** it counts as that day's daily move

### Requirement: Valve opens from above
A valve that leaves its closed position SHALL first open to the top of its control band and then go straight down to its position. It MUST NOT be held at the top: the move down is sent 2 seconds after the move up, the time the motor needs to get there. In a calibration, the start opening and every step up MUST first open 2 % further in the same way. Nothing else is sent to the TRV meanwhile, and the move down goes to the opening wanted at that time. Steps within the band while the valve is open MUST go straight there.

#### Scenario: Closed valve starts to heat
- **GIVEN** crack point 19, valve range 2 and a valve closed at 18 %
- **WHEN** the demand asks for 19 %
- **THEN** the valve goes to 21 % and, without a hold, down to 19 %

#### Scenario: Step up in a calibration
- **WHEN** a calibration goes from 19 to 20 %
- **THEN** the valve goes to 22 % and then to 20 %, and the hold counts from when the TRV reports 20 %

#### Scenario: Heating stops during the lift
- **WHEN** the demand falls to 0 % while the valve is at the top
- **THEN** it goes down to its closed position

### Requirement: Exercise does not disturb learning or limits
During an exercise, the TRV's crack point learning SHALL be paused and its current hold discarded, as for a valve recalibration. Preheat learning MUST discard a cycle that includes a full stroke. A daily move MUST NOT exceed the onboard limit's cap: a TRV being capped goes no higher than its cap.

#### Scenario: Learning after a stroke
- **WHEN** a monthly full stroke ends
- **THEN** the TRV's next hold starts fresh and the stroke produces no learning evidence

#### Scenario: Limit capping during the daily move
- **GIVEN** TRV A's cap is 21 because its onboard temperature is at the limit
- **WHEN** the daily move runs
- **THEN** A stays at 21

### Requirement: Exercise postponed when busy or unavailable
An exercise SHALL be postponed while the TRV is calibrating, searching or recalibrating, and while it is unavailable. It MUST run once that ends, on the same day; otherwise it MUST run at the next exercise time. A monthly stroke missed this way MUST run at the next exercise time it can, even after the 1st, if it is then below the outdoor threshold.

#### Scenario: TRV offline on the 1st
- **GIVEN** TRV B is unavailable on 1 March, and it stays below 10 °C outside
- **WHEN** it is back at 12:00 on 2 March
- **THEN** its monthly full stroke runs at 12:00 on 2 March, as soon as it is back

### Requirement: Exercise status
Each TRV's learning status attributes SHALL show the time of the last full stroke and the last daily move. The global settings MUST let the user change the exercise time and the outdoor threshold, and turn the daily move off.

#### Scenario: Checking the last stroke
- **WHEN** the user opens a TRV's learning status
- **THEN** the attributes show when its last full stroke and last daily move ran
