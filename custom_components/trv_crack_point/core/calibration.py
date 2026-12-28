"""Active calibration: step the valve up 1 % per hold until flow is seen (pure).

Closes the valve fully until the radiator has cooled (it stops getting colder, at most the settle
time), then judges one hold per opening, stepping up from a start opening. The first opening with flow (rise >= flow threshold, or
raw temperature reaching the onboard limit) becomes the crack point. Inconclusive or no-flow holds
step up. Reaching the top opening without flow ends with no result.

Flow at the start opening itself only says that the crack point is there or lower. The valve then
closes and cools again, and a new pass starts `LOWER_STEP` further down.

A phase only counts while the TRV reports the commanded opening: until then its clock starts over,
so a TRV that does not answer is not mistaken for a cold radiator or a valve without flow.

It survives a restart: the TRV keeps its opening meanwhile, so after a short gap the clocks simply go
on. After a longer one the radiator cools first, and stepping goes on from the opening it had reached.

Two kinds:
- a *check* around a known crack point C: from C - 2 up until flow, at most `search_max`.
  Below C - 2 is not searched after no flow: an opening under a dry one is dry too;
- a *search* when no crack point is known (new TRV, or learning drifted to its bound): from
  `search_start` up to `search_max` (defaults 5..40 %), so no expected value is needed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

SETTLING = "settling"
STEPPING = "stepping"
DONE = "done"

LOWER_STEP = 5  # how much lower the next pass starts after flow at the start opening
LOWEST_START = 1
COOL_WINDOW_S = 20 * 60  # cooled when the temperature fell less than COOL_DROP_K in this time
COOL_DROP_K = 0.2
VALVE_WAIT_S = 30 * 60  # give up when the TRV has not reported the commanded opening for this long
RESUME_GAP_S = 15 * 60  # a restart no longer than this does not disturb the measurement

RESULT_FOUND = "found"
RESULT_NO_FLOW = "no_flow"
RESULT_CANCELLED = "cancelled"
RESULT_ABORTED = "aborted"

REASON_NOT_CONFIRMED = "the TRV did not confirm its valve opening"

REFUSE_ROOM_WARM = "room at or above target"
REFUSE_NO_TEMPS = "room or target temperature unavailable"


@dataclass(frozen=True)
class CalibrationSettings:
    settle_time_s: float = 2 * 3600
    hold_time_s: float = 30 * 60
    flow_threshold_k: float = 1.0
    learning_range: int = 3
    search_start: int = 5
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
            self.max_opening = min(99, max(expected + self.settings.learning_range, self.settings.search_max))
        self.flow_at: int | None = None  # flow seen here at the start of an earlier pass
        self.dry_at: int | None = None  # highest opening judged without flow
        self.last_tick = now
        self.waiting_since: float | None = None  # the TRV does not report the commanded opening
        self._settle(now)
        self.outcome: CalibrationOutcome | None = None

    def _settle(self, now: float) -> None:
        self.phase = SETTLING
        self.opening = 0
        self.step_start = now
        self.step_start_temp: float | None = None
        self._cool_from: tuple[float, float] | None = None

    def _cooled(self, now: float, raw: float) -> bool:
        if self._cool_from is None:
            self._cool_from = (now, raw)
        since, temp = self._cool_from
        if now - since < COOL_WINDOW_S:
            return False
        self._cool_from = (now, raw)
        return temp - raw < COOL_DROP_K

    @property
    def active(self) -> bool:
        return self.phase != DONE

    def resume(self, now: float) -> bool:
        """Go on after a restart; False if it took so long that the radiator must cool again."""
        self.waiting_since = None
        if 0 <= now - self.last_tick <= RESUME_GAP_S:
            return True
        if self.phase == STEPPING:
            self.start_opening = self.opening
        self._settle(now)
        return False

    _STORED = (
        "expected", "start_opening", "max_opening", "flow_at", "dry_at", "last_tick",
        "phase", "opening", "step_start", "step_start_temp",
    )  # fmt: skip

    def to_dict(self) -> dict[str, Any]:
        cool = list(self._cool_from) if self._cool_from is not None else None
        return {**{key: getattr(self, key) for key in self._STORED}, "cool_from": cool}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, settings: CalibrationSettings | None = None) -> "Calibration | None":
        """A running calibration from storage, or None. Call `resume` before the first tick."""
        if not data or data.get("phase") not in (SETTLING, STEPPING):
            return None
        cal = cls(data["expected"], data["last_tick"], settings)
        for key in cls._STORED:
            setattr(cal, key, data[key])
        cal._cool_from = tuple(data["cool_from"]) if data["cool_from"] else None
        return cal

    def cancel(self) -> CalibrationOutcome:
        return self._finish(RESULT_CANCELLED)

    def _wait(self, now: float, raw: float, limit: float) -> CalibrationOutcome | None:
        """The valve is not (known to be) where it should be: start the phase over once it is."""
        if self.waiting_since is None:
            self.waiting_since = now
        self.step_start = now
        self.step_start_temp = None
        self._cool_from = None
        too_hot = self.phase == STEPPING and raw >= limit  # hand the valve back to the temperature limit
        if too_hot or now - self.waiting_since >= VALVE_WAIT_S:
            return self._finish(RESULT_ABORTED, reason=REASON_NOT_CONFIRMED)
        return None

    def tick(
        self, now: float, raw: float | None, limit: float, in_place: bool = True
    ) -> CalibrationOutcome | None:
        """Advance; returns an outcome when calibration ends. `in_place`: the TRV reports `opening`."""
        if not self.active:
            return self.outcome
        if raw is None:
            return self._finish(RESULT_ABORTED, reason="onboard temperature unavailable")
        self.last_tick = now

        if not in_place:
            return self._wait(now, raw, limit)
        self.waiting_since = None

        st = self.settings
        if self.phase == SETTLING:
            if self._cooled(now, raw) or now - self.step_start >= st.settle_time_s:
                self.phase = STEPPING
                self.opening = self.start_opening
                self.step_start = now
                self.step_start_temp = raw
            return None

        if self.step_start_temp is None:
            self.step_start_temp = raw
        if raw >= limit:
            return self._flow(now)
        if now - self.step_start < st.hold_time_s:
            return None
        if raw - self.step_start_temp >= st.flow_threshold_k:
            return self._flow(now)
        if self.opening >= self.max_opening:
            return self._finish(RESULT_NO_FLOW)
        self.dry_at = self.opening
        self.opening += 1
        if self.opening == self.flow_at:  # an earlier pass already saw flow here
            return self._finish(RESULT_FOUND, crack=self.opening)
        self.step_start = now
        self.step_start_temp = raw
        return None

    def _flow(self, now: float) -> CalibrationOutcome | None:
        if self.dry_at == self.opening - 1 or self.opening <= LOWEST_START:
            return self._finish(RESULT_FOUND, crack=self.opening)
        self.flow_at = self.opening
        self.start_opening = max(LOWEST_START, self.opening - LOWER_STEP)
        self._settle(now)
        return None

    def _finish(self, result: str, crack: int | None = None, reason: str | None = None):
        self.phase = DONE
        self.outcome = CalibrationOutcome(result, crack, reason)
        return self.outcome
