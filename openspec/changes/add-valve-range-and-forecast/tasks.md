# Tasks

## 1. Pure cores

- [x] 1.1 Scale moves and limit steps with the range (`core/mapping.py`, `core/limiter.py`); verify existing tests pass unchanged and unit tests for "Moves scale with the range"
- [x] 1.2 Implement `core/valverange.py`; verify unit tests for "Automatic widening"
- [x] 1.3 Implement `core/forecast.py`; verify unit tests for the forecast scenarios
- [x] 1.4 Simulate valves needing 2, 6 and 12 %, and the forecast on and off, in `sim/room_sim.py`; record the results in `sim/README.md`

## 2. Home Assistant

- [x] 2.1 Per-TRV range in `trv.py` with the number and switch entities; verify HA tests
- [x] 2.2 Weather entity in the global settings and forecast use in `room.py`; verify HA tests
- [x] 2.3 Texts, README and TODO; verify translation tests and both test suites

## 3. Sun

- [x] 3.1 `core/sun.py` and the reduction in `core/regulation.py`; verify unit tests
- [x] 3.2 Global section, forecast fetch and use in `room.py`, status page; verify HA tests
- [x] 3.3 Simulate in `sim/room_sim.py --sun`; record in `sim/README.md`
