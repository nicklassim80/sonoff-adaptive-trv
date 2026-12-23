"""Outdoor temperature change expected over the next hours, from an hourly forecast (pure).

Only the change counts, not the forecast's level: a forecast that is a few degrees off for the
address does no harm.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SAMPLE_S = 600.0


@dataclass
class Forecast:
    points: list[tuple[float, float]] = field(default_factory=list)  # (time, °C), sorted
    fetched_at: float | None = None

    def set(self, points: list[tuple[float, float]], now: float) -> None:
        self.points = sorted(points)
        self.fetched_at = now

    def at(self, t: float) -> float:
        """Forecast temperature at `t`, linear between points and flat outside them."""
        before = self.points[0]
        for point in self.points:
            if point[0] >= t:
                span = point[0] - before[0]
                return point[1] if span <= 0 or t <= before[0] else before[1] + (point[1] - before[1]) * (t - before[0]) / span
            before = point
        return before[1]

    def change(self, now: float, hours: float, max_age_s: float = 3 * 3600.0) -> float | None:
        """Mean forecast change over the next `hours`, or None without a usable forecast."""
        if hours <= 0 or not self.points or self.fetched_at is None or now - self.fetched_at > max_age_s:
            return None
        if self.points[-1][0] <= now:
            return None
        n = max(1, round(hours * 3600 / SAMPLE_S))
        step = hours * 3600 / n
        base = self.at(now)
        return sum(self.at(now + (i + 0.5) * step) - base for i in range(n)) / n
