# Proposal

## Why

The band above the crack point is 2 % for every TRV of a room. That suits narrow valves (Danfoss), but a valve that needs 8–12 % never gets full flow, so its room stays cold. The room also reacts to outdoor temperature only once it has changed, although a weather forecast is available in Home Assistant.

## What Changes

- Each TRV has its own valve range. It starts at the room's setting (2 %) and widens by itself when the room needs full heat and a wider opening measurably warms the radiator. It can also be set by hand.
- Moves scale with the range, so a wide valve crosses its range in about as many moves as a narrow one.
- The global settings can hold a weather entity. Rooms use its hourly forecast for the next 3 hours in regulation and preheating, and its current temperature when there is no outdoor sensor reading.

## Capabilities

### New Capabilities
- `valve-range`: per-TRV range above the crack point, found automatically or set by hand
- `weather-forecast`: current weather and the 3-hour forecast in regulation and preheating
- `sun-forecast`: less heating ahead of sunny hours, one global setting

### Modified Capabilities

None in `openspec/specs`: the earlier changes are not archived yet. In `add-standalone-room-mode`, "Calm opening changes" says one step at a time and "Onboard temperature limit" drops 1 % at a time; both still hold for ranges up to 3 %, and `valve-range` defines larger ranges.

## Impact

- `core/mapping.py`, `core/limiter.py`, new `core/valverange.py` and `core/forecast.py`
- `trv.py`, `room.py`, `config_flow.py`, `number.py`, `switch.py`, texts, tests, `sim/room_sim.py`
- Two new entities per TRV: valve range (number) and automatic valve range (switch)
- No migration: stored state without a range starts at the room's setting
