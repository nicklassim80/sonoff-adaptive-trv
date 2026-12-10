"""Learning gate: when holds may produce evidence (pure)."""

from __future__ import annotations

from dataclasses import dataclass

LEARNING_OFF = "learning off"
THERMOSTAT_NOT_HEATING = "thermostat not heating"
TEMPS_UNAVAILABLE = "room or target temperature unavailable"
ONBOARD_UNAVAILABLE = "onboard temperature unavailable"
EXTERNAL_SENSOR = "TRV uses an external temperature sensor"
LIMITING = "temperature limit is capping the valve"
HEAT_SOURCE_OFF = "heat source off"
CALIBRATING = "calibration running"
RECALIBRATING = "valve recalibration running"
UNCALIBRATED = "waiting for crack point calibration"


@dataclass(frozen=True)
class GateInputs:
    learning_on: bool
    thermostat_heating: bool
    room: float | None
    target: float | None
    raw: float | None
    external_sensor: bool
    limiting: bool
    heat_source_on: bool | None  # None = no heat-source entity configured
    calibrating: bool
    recalibrating: bool
    calibrated: bool = True


def gate(inputs: GateInputs) -> tuple[bool, str | None]:
    """Return (ok, reason). The first failing condition is the reason."""
    checks = (
        (inputs.learning_on, LEARNING_OFF),
        (not inputs.recalibrating, RECALIBRATING),
        (not inputs.calibrating, CALIBRATING),
        (inputs.calibrated, UNCALIBRATED),
        (not inputs.external_sensor, EXTERNAL_SENSOR),
        (inputs.thermostat_heating, THERMOSTAT_NOT_HEATING),
        (inputs.room is not None and inputs.target is not None, TEMPS_UNAVAILABLE),
        (inputs.raw is not None, ONBOARD_UNAVAILABLE),
        (inputs.heat_source_on is not False, HEAT_SOURCE_OFF),
        (not inputs.limiting, LIMITING),
    )
    for ok, reason in checks:
        if not ok:
            return False, reason
    return True, None
