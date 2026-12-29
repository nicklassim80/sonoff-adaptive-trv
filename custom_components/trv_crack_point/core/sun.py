"""Less heating ahead of sunny hours, from the cloud cover in the hourly forecast (pure).

Sun strength is 0 (dark or overcast) to 1 (clear sky, sun at least 10 degrees up: a low sun already
shines straight into a window). Only the sun still to come lowers the demand. Once it has shone for
an hour, the room sensor shows what it does, and a room that gets no sun heats normally again.
"""

from __future__ import annotations

from dataclasses import dataclass

from .forecast import Forecast

FULL_ELEVATION = 10.0  # degrees
SHONE_S = 3600.0  # sun this old is left to the room sensor
KEEP_S = 2 * 3600.0
MIN_RISE = 0.1  # less than this is not worth a valve move

# Cloud cover (%) for weather services that only give a condition; every other condition is overcast.
CONDITION_CLOUD = {"sunny": 0.0, "clear-night": 0.0, "windy": 25.0, "partlycloudy": 50.0}


def strength(cloud: float, elevation: float) -> float:
    """Sun strength (0..1) at a cloud cover (%) and an elevation of the sun (degrees)."""
    return max(0.0, min(1.0, 1.0 - cloud / 100.0)) * max(0.0, min(1.0, elevation / FULL_ELEVATION))


class SunForecast(Forecast):
    """Hourly sun strength instead of temperature."""

    def set(self, points: list[tuple[float, float]], now: float) -> None:
        """A new forecast starts about now; the last hours of the old one are kept."""
        first = min(t for t, _ in points)
        super().set([p for p in self.points if now - KEEP_S <= p[0] < first] + points, now)

    def rise(self, now: float, hours: float, max_age_s: float = 3 * 3600.0) -> float:
        """How much stronger the sun gets within `hours` than it was an hour ago (0..1)."""
        if hours <= 0 or not self.points or self.fetched_at is None or now - self.fetched_at > max_age_s:
            return 0.0
        if self.points[-1][0] <= now:
            return 0.0
        end = now + hours * 3600.0
        peak = max([self.at(now), self.at(end), *(v for t, v in self.points if now < t < end)])
        rise = peak - self.at(now - SHONE_S)
        return rise if rise >= MIN_RISE else 0.0


@dataclass(frozen=True)
class SunSettings:
    enabled: bool = False
    hours: float = 3.0
    reduction: float = 30.0  # % of demand taken off for the full sun
    below_k: float = 1.0  # the room may get this much colder than its target


@dataclass
class SunHold:
    too_cold: bool = False  # heats normally until halfway back to the target

    def reduction(self, room: float, target: float, rise: float, settings: SunSettings) -> float:
        """Demand (%) to take off now."""
        if not settings.enabled or rise <= 0:
            self.too_cold = False
            return 0.0
        below = target - room
        if below >= settings.below_k:
            self.too_cold = True
        elif below <= settings.below_k / 2:
            self.too_cold = False
        return 0.0 if self.too_cold else rise * settings.reduction
