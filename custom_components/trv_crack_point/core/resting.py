"""Resting difference: a TRV's normal onboard-minus-room gap when no water flows (pure).

A TRV mounted by a cold wall can read several K below the room sensor even with the valve
closed. Room-relative checks (leak at the closed position, "cover started cool") compare
against room + resting difference instead of the room alone.

Samples are taken (by the learner) at most every `spacing_s` whenever learning is not gated,
in any valve state. The value is a low percentile over `window_s`: heating and leaks only push
samples up, so the low end stays near the resting gap.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RestingDifference:
    window_s: float = 7 * 24 * 3600
    spacing_s: float = 30 * 60
    min_samples: int = 4
    percentile: float = 0.1
    samples: list[tuple[float, float]] = field(default_factory=list)

    def add(self, now: float, diff: float) -> bool:
        """Record one sample (onboard - room); returns False if too soon after the last one."""
        if self.samples and now - self.samples[-1][0] < self.spacing_s:
            return False
        self.samples.append((now, round(float(diff), 2)))
        cutoff = now - self.window_s
        while self.samples and self.samples[0][0] < cutoff:
            self.samples.pop(0)
        return True

    @property
    def measured(self) -> float | None:
        """The learned value, or None until there are enough samples."""
        if len(self.samples) < self.min_samples:
            return None
        values = sorted(v for _, v in self.samples)
        return values[int(self.percentile * (len(values) - 1))]

    def to_dict(self) -> dict[str, Any]:
        return {"samples": [list(s) for s in self.samples]}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "RestingDifference":
        rd = cls()
        for t, v in (data or {}).get("samples", []):
            rd.samples.append((float(t), float(v)))
        return rd
