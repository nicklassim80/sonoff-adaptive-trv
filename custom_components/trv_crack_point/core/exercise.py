"""Valve exercise planning against sticking (pure, local wall-clock time injected).

- Monthly full stroke: on the 1st at the exercise time, when it is below the outdoor threshold.
  A mild 1st (or no outdoor reading) skips that month. A stroke postponed past its day (TRV busy
  or unavailable) stays pending and runs at a later exercise time that is cold enough.
- Daily move to the top of the band: at the exercise time when it is below the threshold, unless
  the TRV was at the top of its band in the last 24 h. A stroke day needs no daily move.
- Busy or unavailable at the exercise time: postponed, and run as soon as that ends on the same
  day. A postponed daily move is dropped at midnight.

The planner only decides; the caller runs the moves and reports them with `done()`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

STROKE = "stroke"
DAILY = "daily"


@dataclass(frozen=True)
class ExerciseSettings:
    hour: int = 9
    minute: int = 0
    outdoor_threshold_c: float = 10.0
    daily_on: bool = True


@dataclass
class ExercisePlanner:
    last_stroke_at: float | None = None
    last_daily_at: float | None = None
    last_top_at: float | None = None
    stroke_pending: bool = False
    skipped_month: str | None = None
    checked_day: str | None = None
    postponed: str | None = None
    postponed_day: str | None = None

    def at_top(self, now: float) -> None:
        """The TRV is at (or above) the top of its band now."""
        self.last_top_at = now

    def due(
        self,
        local: datetime,
        now: float,
        outdoor: float | None,
        settings: ExerciseSettings,
        busy: bool,
    ) -> str | None:
        """What to run now, if anything. Call every minute; `busy` includes unavailable."""
        day = local.date().isoformat()
        if self.postponed is not None and self.postponed_day != day:
            if self.postponed == STROKE:
                self.stroke_pending = True
            self.postponed = None
        if self.postponed is not None:
            if busy:
                return None
            kind, self.postponed = self.postponed, None
            return kind

        exercise_time = local.replace(hour=settings.hour, minute=settings.minute, second=0, microsecond=0)
        if self.checked_day == day or local < exercise_time:
            return None
        self.checked_day = day
        kind = self._decide(local, now, outdoor, settings)
        if kind is None:
            return None
        if busy:
            self.postponed, self.postponed_day = kind, day
            return None
        return kind

    def _decide(self, local: datetime, now: float, outdoor: float | None, settings: ExerciseSettings) -> str | None:
        cold = outdoor is not None and outdoor < settings.outdoor_threshold_c
        month = local.strftime("%Y-%m")
        if local.day == 1 and not cold:
            self.skipped_month = month
            self.stroke_pending = False
        if (local.day == 1 or self.stroke_pending) and cold:
            return STROKE
        if not cold or not settings.daily_on:
            return None
        if self.last_top_at is not None and now - self.last_top_at < 24 * 3600:
            return None
        return DAILY

    def done(self, kind: str, now: float) -> None:
        if kind == STROKE:
            self.last_stroke_at = now
            self.stroke_pending = False
        self.last_daily_at = now  # a stroke counts as that day's move
        self.last_top_at = now

    def to_dict(self) -> dict[str, Any]:
        return {
            "last_stroke_at": self.last_stroke_at,
            "last_daily_at": self.last_daily_at,
            "last_top_at": self.last_top_at,
            "stroke_pending": self.stroke_pending,
            "skipped_month": self.skipped_month,
            "checked_day": self.checked_day,
            "postponed": self.postponed,
            "postponed_day": self.postponed_day,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ExercisePlanner":
        data = data or {}
        return cls(**{k: data.get(k) for k in cls.__dataclass_fields__ if k in data})
