"""Open window detection from the room temperature (pure).

A window counts as open when the room is `drop_k` colder than its warmest reading of the last
`period_s`. The pause then lasts `pause_s`, or until the room is `rise_k` warmer
than its coldest reading in the pause: the window is closed again (0 = always the whole pause). Afterwards measuring starts afresh, so a window that is
still open is only detected again if the room keeps getting colder.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

OPENED = "opened"
ENDED = "ended"
WARMER = "warmer"  # ended early


@dataclass(frozen=True)
class WindowSettings:
    enabled: bool = False
    drop_k: float = 1.0
    period_s: float = 10 * 60
    pause_s: float = 30 * 60
    rise_k: float = 0.5


class WindowDetector:
    def __init__(self) -> None:
        self.until: float | None = None
        self.drop: float | None = None  # what the last detection measured
        self._coldest: float | None = None  # in the pause
        self._readings: deque[tuple[float, float]] = deque()

    @property
    def open(self) -> bool:
        return self.until is not None

    def tick(self, now: float, room: float | None, settings: WindowSettings) -> str | None:
        """One step per minute; `room` is None while there is nothing to judge (sensor away, mode off)."""
        if not settings.enabled:
            return ENDED if self.stop() else None
        if self.until is not None:
            if now >= self.until:
                self.stop()
                return ENDED
            if room is None:
                return None
            if self._coldest is None or room < self._coldest:
                self._coldest = room
            if settings.rise_k <= 0 or room - self._coldest < settings.rise_k - 1e-6:
                return None
            self.stop()
            return WARMER
        if room is None:
            self._readings.clear()
            return None
        self._readings.append((now, room))
        while self._readings[0][0] < now - settings.period_s:
            self._readings.popleft()
        drop = max(value for _, value in self._readings) - room
        if drop < settings.drop_k - 1e-6:
            return None
        self.drop = drop
        self.until = now + settings.pause_s
        self._coldest = room
        self._readings.clear()
        return OPENED

    def stop(self) -> bool:
        """End a pause and forget the readings; True if there was a pause."""
        was_open = self.open
        self.until = None
        self._coldest = None
        self._readings.clear()
        return was_open
