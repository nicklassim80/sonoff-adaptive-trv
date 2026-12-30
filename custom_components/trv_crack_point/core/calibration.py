"""Active calibration: step the valve up 1 % per hold until flow is seen (pure).

Closes the valve fully until the radiator has cooled (its temperature is steady and near the room's, at
most the settle time), then holds one opening at a time, stepping up from a start opening. The first opening with flow becomes
the crack point: the temperature has risen by the flow threshold for `WARM_S`, or reached the onboard limit.
The rise counts from the lowest temperature of this step and the two before it, so slow heating over
several steps is seen, while a slow drift of the room is not. A hold that ends in the middle of a rise
goes on a little longer, so the flow is not blamed on the next opening. A hold without flow steps up. Reaching
the top opening without flow ends with no result.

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
COOL_WINDOW_S = 20 * 60  # cooled when the temperature moved less than COOL_DROP_K in this time
COOL_DROP_K = 0.2
COOL_ABOVE_ROOM_K = 3.0  # a radiator this much warmer than the room is still hot, however steady
VALVE_WAIT_S = 30 * 60  # give up when the TRV has not reported the commanded opening for this long
WARM_S = 5 * 60  # the rise must last this long, so one odd reading is no flow
RISE_STEPS = 3  # the rise counts from the lowest temperature of this many steps, the current one included
RESUME_GAP_S = 15 * 60  # a restart no longer than this does not disturb the measurement

RESULT_FOUND = "found"
RESULT_NO_FLOW = "no_flow"
RESULT_CANCELLED = "cancelled"
RESULT_ABORTED = "aborted"

REASON_STILL_HOT = "the radiator did not cool below the temperature limit"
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
    """Why an automatic calibration must not start now, or None if it may. Started by hand, a warm room is fine."""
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
        self.lows: list[float] = []  # lowest temperature of each of the last steps, the current one last
        self._warm_since: float | None = None
        self._cool_from: tuple[float, float] | None = None

    def _cooled(self, now: float, raw: float, room: float | None) -> bool:
        """Steady for the whole window. Level but hot (just closed) or still rising is not cooled."""
        if self._cool_from is None:
            self._cool_from = (now, raw)
        since, temp = self._cool_from
        if now - since < COOL_WINDOW_S:
            return False
        self._cool_from = (now, raw)
        return round(abs(temp - raw), 2) < COOL_DROP_K and (room is None or raw - room < COOL_ABOVE_ROOM_K)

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
        return {**{key: getattr(self, key) for key in self._STORED}, "cool_from": cool, "lows": self.lows}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, settings: CalibrationSettings | None = None) -> "Calibration | None":
        """A running calibration from storage, or None. Call `resume` before the first tick."""
        if not data or data.get("phase") not in (SETTLING, STEPPING):
            return None
        cal = cls(data["expected"], data["last_tick"], settings)
        for key in cls._STORED:
            setattr(cal, key, data[key])
        cal._cool_from = tuple(data["cool_from"]) if data["cool_from"] else None
        start = cal.step_start_temp  # stored without `lows` before 0.3.6
        cal.lows = list(data.get("lows") or ([] if start is None else [start]))
        return cal

    def cancel(self) -> CalibrationOutcome:
        return self._finish(RESULT_CANCELLED)

    def _begin_step(self, now: float, raw: float) -> None:
        self.step_start = now
        self.step_start_temp = raw
        self.lows = [*self.lows, raw][-RISE_STEPS:]
        self._warm_since = None

    def restart_rise(self) -> None:
        """Forget the temperatures so far: they no longer compare with the next ones."""
        self.step_start_temp = None
        self.lows = []
        self._warm_since = None

    def _wait(self, now: float, raw: float, limit: float) -> CalibrationOutcome | None:
        """The valve is not (known to be) where it should be: start the phase over once it is."""
        if self.waiting_since is None:
            self.waiting_since = now
        self.step_start = now
        self.restart_rise()
        self._cool_from = None
        too_hot = self.phase == STEPPING and raw >= limit  # hand the valve back to the temperature limit
        if too_hot or now - self.waiting_since >= VALVE_WAIT_S:
            return self._finish(RESULT_ABORTED, reason=REASON_NOT_CONFIRMED)
        return None

    def tick(
        self, now: float, raw: float | None, limit: float, in_place: bool = True, room: float | None = None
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
            late = now - self.step_start >= st.settle_time_s
            if self._cooled(now, raw, room) or late:
                if raw > limit - st.flow_threshold_k:  # the first opening would count as flow at once
                    return self._finish(RESULT_ABORTED, reason=REASON_STILL_HOT) if late else None
                self.phase = STEPPING
                self.opening = self.start_opening
                self._begin_step(now, raw)
            return None

        if self.step_start_temp is None:
            self.step_start_temp = raw
            self.lows = [raw]
        self.lows[-1] = min(self.lows[-1], raw)
        if raw >= limit:
            return self._flow(now)
        if round(raw - min(self.lows), 2) >= st.flow_threshold_k:
            if self._warm_since is None:
                self._warm_since = now
            return self._flow(now) if now - self._warm_since >= WARM_S else None
        self._warm_since = None
        held = now - self.step_start
        rising = round(raw - self.lows[-1], 2) >= st.flow_threshold_k / 2
        if held < st.hold_time_s or (rising and held < st.hold_time_s * 1.5):
            return None
        if self.opening >= self.max_opening:
            return self._finish(RESULT_NO_FLOW)
        self.dry_at = self.opening
        self.opening += 1
        if self.opening == self.flow_at:  # an earlier pass already saw flow here
            return self._finish(RESULT_FOUND, crack=self.opening)
        self._begin_step(now, raw)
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
