"""Room regulation: PI on room error with an outdoor term, a hold deadband and anti-windup (pure).

demand = clamp(Kp*e + I + Ko*(target - outdoor), 0, 100), with e = target - room.

- Deadband: once the room is within +-deadband of target, the P and I parts are held at their
  last value until the room leaves the band or the target changes. The outdoor part still
  follows the outdoor temperature, so a cold front raises the demand before the room cools. The cycle that *enters* the
  band still computes a new demand, so a room arriving at target from far below stops heating.
- Sun: `sun` % is taken off ahead of sunny hours (core/sun.py). Meanwhile I does not grow, or it would
  make up for the missing heat and warm the room too much when the sun comes.
- Conditional integration: I only integrates while the unclamped output is inside 0..100, or
  when integrating would move it back inside. No integration while frozen (preheat, calibration,
  fallback).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RegulationSettings:
    kp: float = 35.0  # % per K (3 K below target already gives 100 %)
    ki: float = 10.0  # % per K per hour
    ko: float = 1.0  # % per K of target - outdoor
    deadband_k: float = 0.2


@dataclass
class Regulator:
    integral: float = 0.0
    demand: float = 0.0
    last_at: float | None = None
    last_target: float | None = None
    in_band: bool = False
    p_part: float = 0.0
    o_part: float = 0.0
    sun_part: float = 0.0  # what the sun really takes off the demand
    held: bool = False

    def update(
        self,
        now: float,
        room: float,
        target: float,
        outdoor: float | None,
        settings: RegulationSettings,
        freeze: bool = False,
        sun: float = 0.0,
    ) -> float:
        """Compute this cycle's demand (0..100)."""
        dt_h = 0.0 if self.last_at is None else max(0.0, (now - self.last_at) / 3600.0)
        self.last_at = now
        target_changed = self.last_target is not None and target != self.last_target
        self.last_target = target
        e = target - room

        o_new = settings.ko * (target - outdoor) if outdoor is not None else 0.0
        if abs(e) <= settings.deadband_k:
            if self.in_band and not target_changed:
                self.held = True
                base = self.p_part + self.integral  # held P and I
                self.o_part = o_new
                return self._finish(base + self.o_part, sun)
            self.in_band = True
        else:
            self.in_band = False
        self.held = False

        self.p_part = settings.kp * e
        self.o_part = o_new
        unclamped = self.p_part + self.integral + self.o_part
        step = settings.ki * e * dt_h
        if not freeze and dt_h > 0 and not self.in_band and not (sun > 0 and step > 0):
            inside = 0.0 < unclamped < 100.0
            unwinding = (unclamped >= 100.0 and step < 0) or (unclamped <= 0.0 and step > 0)
            if inside or unwinding:
                self.integral = max(-100.0, min(100.0, self.integral + step))
                unclamped = self.p_part + self.integral + self.o_part
        return self._finish(unclamped, sun)

    def _finish(self, unclamped: float, sun: float) -> float:
        without = max(0.0, min(100.0, unclamped))
        self.demand = max(0.0, min(100.0, unclamped - sun))
        self.sun_part = without - self.demand
        return self.demand

    def hold(self, now: float, demand: float) -> None:
        """Record a demand set from outside (preheat, fallback) without touching the integral."""
        self.last_at = now
        self.demand = demand
        self.in_band = False

    def parts(self) -> dict[str, float]:
        return {
            "p": round(self.p_part, 1),
            "i": round(self.integral, 1),
            "outdoor": round(self.o_part, 1),
            "sun": round(-self.sun_part, 1) + 0.0,
            "held": self.held,
        }

    def to_dict(self) -> dict[str, Any]:
        return {"integral": self.integral, "demand": self.demand}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Regulator":
        data = data or {}
        return cls(integral=float(data.get("integral", 0.0)), demand=float(data.get("demand", 0.0)))
