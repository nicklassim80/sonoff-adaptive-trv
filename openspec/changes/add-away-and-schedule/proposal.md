# Away for the whole home, and a built-in schedule

## Why

Away is a preset per room today, and schedules need Home Assistant helpers or HACS Scheduler. The home has neither
schedules nor presence tracking.

## Decided with the user (2026-12-29)

**Away**
- Switched on by hand, for all rooms at once. No presence detection.
- It is temporary and overrules schedules, presets and targets set by hand. Schedules never contain away.
- Each room uses its own away temperature.
- The return time is optional. With one, rooms preheat so they are warm at that time, each by its own learned
  heating speed. Without one, away lasts until it is switched off, and rooms heat from then.
- If someone changes the heat in any room meanwhile (thermostat or Home app), away ends in all rooms.
- Afterwards each room follows its schedule. A room without a schedule goes back to what it had before.
- On the TRV page and as entities in Home Assistant, so dashboards and later Siri can use it.

**Schedule**
- Made and edited on the TRV page, one week per room.
- Each point in time switches to comfort or eco.
- Every weekday has its own day; a day can be copied to other days, and a week to other rooms.
- A change by hand lasts until the next point in the schedule.

**Answered later the same day**
- A TRV's own knob does not end away, neither manual nor OF. Only the room thermostat (also from the Home app) does.
- A schedule from Home Assistant (helper or HACS Scheduler) wins over the room's own; the page says so.
- Boost is refused during away.
- Each room's schedule can be switched off without deleting it, on the page and with a switch entity.

## Order of work

Starts when the other session's changes to the same files are done.

- [x] Ask the open questions
- [x] Away: state for the home, return time, preheat to it, end on change, survives a restart
- [x] Away: entities and a control on the TRV page
- [x] Schedule: storage per room, next change for preheating, survives a restart and passed changes
- [x] Schedule: editor on the TRV page with copy to days and rooms; only administrators may edit
- [x] Specs, README, translations (English and Danish on the page), tests
