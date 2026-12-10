"""Active calibration: step the valve up 1 % per hold until flow is seen (pure).

Holds the opening at a start opening for the settle time (so a radiator cover cools), then
judges one hold per opening, stepping up from below. The first opening with flow (rise >= flow
threshold, or raw temperature reaching the onboard limit) becomes the crack point. Inconclusive
or no-flow holds step up. Reaching the top opening without flow ends with no result.

Two kinds:
- a *check* around a known crack point C: from C - 2 up to C + learning range;
- a *search* when no crack point is known (new TRV, or learning drifted to its bound): from
  `search_start` up to `search_max` (defaults 10..40 %), so no expected value is needed.
"""

from __future__ import annotations

from dataclasses import dataclass

SETTLING = "settling"
STEPPING = "stepping"
DONE = "done"

RESULT_FOUND = "found"
RESULT_NO_FLOW = "no_flow"
RESULT_CANCELLED = "cancelled"
RESULT_ABORTED = "aborted"

REFUSE_ROOM_WARM = "room at or above target"
REFUSE_NO_TEMPS = "room or target temperature unavailable"


@dataclass(frozen=True)
class CalibrationSettings:
    settle_time_s: float = 2 * 3600
    hold_time_s: float = 30 * 60
    flow_threshold_k: float = 1.0
    learning_range: int = 3
    search_start: int = 10
    search_max: int = 40


@dataclass
class CalibrationOutcome:
    result: str
    crack: int | None = None
    reason: str | None = None


def refuse_reason(room: float | None, target: float | None) -> str | None:
    """Why calibration must not start now, or None if it may."""
    if room is None or target is None:
        return REFUSE_NO_TEMPS
    if room >= target:
        return REFUSE_ROOM_WARM
    return None


class Calibration:
    def __init__(
        self,
        expected: int | None,
        now: float,
        settings: CalibrationSettings | None = None,
    ):
        """Check around `expected`, or search the whole range when `expected` is None."""
        self.settings = settings or CalibrationSettings()
        self.expected = expected
        self.search = expected is None
        if expected is None:
            self.start_opening = max(0, self.settings.search_start)
            self.max_opening = min(99, max(self.start_opening, self.settings.search_max))
        else:
            self.start_opening = max(0, expected - 2)
            self.max_opening = min(99, expected + self.settings.learning_range)
        self.phase = SETTLING
        self.opening = self.start_opening
        self.step_start = now
        self.step_start_temp: float | None = None
        self.outcome: CalibrationOutcome | None = None

    @property
    def active(self) -> bool:
        return self.phase != DONE

    def cancel(self) -> CalibrationOutcome:
        return self._finish(RESULT_CANCELLED)

    def tick(self, now: float, raw: float | None, limit: float) -> CalibrationOutcome | None:
        """Advance; returns an outcome when calibration ends."""
        if not self.active:
            return self.outcome
        if raw is None:
            return self._finish(RESULT_ABORTED, reason="onboard temperature unavailable")

        st = self.settings
        if self.phase == SETTLING:
            if now - self.step_start >= st.settle_time_s:
                self.phase = STEPPING
                self.step_start = now
                self.step_start_temp = raw
            return None

        if self.step_start_temp is None:
            self.step_start_temp = raw
        if raw >= limit:
            return self._finish(RESULT_FOUND, crack=self.opening)
        if now - self.step_start < st.hold_time_s:
            return None
        if raw - self.step_start_temp >= st.flow_threshold_k:
            return self._finish(RESULT_FOUND, crack=self.opening)
        if self.opening >= self.max_opening:
            return self._finish(RESULT_NO_FLOW)
        self.opening += 1
        self.step_start = now
        self.step_start_temp = raw
        return None

    def _finish(self, result: str, crack: int | None = None, reason: str | None = None):
        self.phase = DONE
        self.outcome = CalibrationOutcome(result, crack, reason)
        return self.outcome
