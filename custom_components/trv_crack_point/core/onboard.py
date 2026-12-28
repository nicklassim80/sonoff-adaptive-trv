"""Raw onboard temperature of the TRV (pure).

The TRVZB reports local_temperature = onboard reading + local_temperature_calibration, and
replaces it entirely with an external value when temperature_sensor_select is not internal.
"""

from __future__ import annotations

from dataclasses import dataclass

# Zigbee2MQTT names the choices differently per TRV model. With "remote_source_offline" the TRV has
# lost its external sensor and uses the built-in one.
INTERNAL_SENSOR_VALUES = {"internal", "local_temperature", "remote_source_offline"}


def is_external_sensor(sensor_select_state: str | None) -> bool:
    """True when the TRV is set to use an external temperature source.

    Unknown or missing selection entities are treated as internal (nothing to check).
    """
    if sensor_select_state is None:
        return False
    value = str(sensor_select_state).strip().lower()
    if value in ("", "unknown", "unavailable"):
        return False
    return value not in INTERNAL_SENSOR_VALUES


def raw_onboard(reported: float | None, offset: float | None) -> float | None:
    """Raw onboard temperature = reported local temperature minus calibration offset."""
    if reported is None:
        return None
    return float(reported) - float(offset or 0.0)


@dataclass(frozen=True)
class OnboardReading:
    """One snapshot of the TRV's own sensor."""

    raw: float | None
    offset: float
    external: bool

    @property
    def usable(self) -> bool:
        return self.raw is not None and not self.external

    @classmethod
    def from_states(
        cls,
        reported: float | None,
        offset: float | None,
        sensor_select_state: str | None,
    ) -> "OnboardReading":
        return cls(
            raw=raw_onboard(reported, offset),
            offset=float(offset or 0.0),
            external=is_external_sensor(sensor_select_state),
        )
