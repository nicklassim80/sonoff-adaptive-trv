"""Slow crack-point learning from the TRV's raw onboard temperature (pure, injected clock).

A *hold* is a period at one unchanged applied opening. It is judged once:
- at an open position (>= crack point), entered from a lower opening with the cover starting
  within the leak margin of room temperature + the TRV's resting difference, after `hold_time_s`: rise >= flow threshold ->
  flow, after `no_heat_time_s` (some radiators need 40 min) rise <= no-flow threshold -> no flow,
  else inconclusive;
- at the closed position, after `settle_time_s` (radiator covers keep heat): raw temperature
  >= room + resting difference + leak margin and not fallen over the last `slope_window_s` -> leak; within the margin
  of room -> closed; still high but falling -> wait. A long closed period is judged again after
  every further settle period.

Most valves rest above the crack point, so those openings are *watched* too: a TRV that has not warmed
for `no_heat_time_s` and still reads like a cold one (at most `cold_margin_k` over room + resting
difference and `cold_max_k` over the room) gets no water there, so the crack point is higher. This is
judged again every `no_heat_time_s`, and only while the heating is known to run (`heat_on`).

Leak evidence lowers the crack point, dead-band evidence (no flow at the crack point while the
room is not more than `room_tolerance_k` above target, or no heat above it) raises it. Changes are +-1, need `required_evidence` consecutive
evidences, at most one per cooldown, within +-`learning_range` of the learning centre.

The learning centre (`expected`) is the last calibrated or manually set crack point. Until a
crack point has been calibrated (`calibrated` False) the crack point is only provisional; the
caller pauses learning and runs a search calibration. Reaching a bound clears `calibrated`, so a
drift that learning can't follow leads to a new search instead of a stuck value.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

from .resting import RestingDifference

FLOW = "flow"
NO_FLOW = "no_flow"
INCONCLUSIVE = "inconclusive"
LEAK = "leak"
CLOSED = "closed"

CAUSE_LEAK = "leak"
CAUSE_NO_FLOW = "no flow"
CAUSE_CALIBRATION = "calibration"
CAUSE_MANUAL = "manual"
CAUSE_EXPECTED = "expected changed"

EVENT_CHANGED = "crack_changed"
EVENT_BOUND = "bound_reached"
EVENT_HOLD = "hold_judged"

HISTORY_LEN = 10
WATCH_GAP_S = 300.0  # samples further apart than this start the watch over


@dataclass(frozen=True)
class LearnerSettings:
    hold_time_s: float = 30 * 60
    no_heat_time_s: float = 3600
    cold_margin_k: float = 0.5
    cold_max_k: float = 2.0
    settle_time_s: float = 2 * 3600
    slope_window_s: float = 30 * 60
    flow_threshold_k: float = 1.0
    no_flow_threshold_k: float = 0.2
    leak_margin_k: float = 2.0
    room_tolerance_k: float = 0.2
    resting_override_k: float | None = None
    required_evidence: int = 3
    cooldown_s: float = 24 * 3600
    learning_range: int = 3


@dataclass(frozen=True)
class Sample:
    """Everything the learner needs at one moment."""

    now: float
    applied: int
    closed: int
    raw: float | None
    offset: float
    room: float | None
    target: float | None
    gate_ok: bool
    gate_reason: str | None = None
    heat_on: bool = False  # hot water is known to run: a cold TRV is not just the heating being off


@dataclass
class Watch:
    """An unchanged opening above the crack point, for one `no_heat_time_s` at a time."""

    opening: int
    offset: float
    since: float
    last: float
    low: float


@dataclass
class Hold:
    opening: int
    start: float
    start_temp: float | None
    offset: float
    from_below: bool
    start_room: float | None = None
    valid: bool = True
    judged: bool = False
    temps: deque = field(default_factory=lambda: deque(maxlen=720))


@dataclass
class Event:
    kind: str
    data: dict[str, Any]


class Learner:
    def __init__(
        self,
        expected: int,
        crack: int | None = None,
        settings: LearnerSettings | None = None,
        calibrated: bool = True,
        suggested: bool = False,
    ) -> None:
        self.expected = expected
        self.calibrated = calibrated
        # The user's guess from setup, not checked yet: calibrate around it before searching widely.
        self.suggested = suggested
        self.crack = expected if crack is None else crack
        self.settings = settings or LearnerSettings()
        self.leak_count = 0
        self.dead_count = 0
        self.dead_at: int | None = None  # highest opening among the no-flow evidence
        self.last_change_at: float | None = None
        self.bound_reached = False
        self.history: list[dict[str, Any]] = []
        self.last_hold: dict[str, Any] | None = None
        self.gate_reason: str | None = None
        self._hold: Hold | None = None
        self._watch: Watch | None = None
        self.resting = RestingDifference()

    # ------------------------------------------------------------------ public API

    @property
    def resting_value(self) -> float | None:
        """Resting difference in use: the manual override, else the measured value."""
        if self.settings.resting_override_k is not None:
            return self.settings.resting_override_k
        return self.resting.measured

    @property
    def bounds(self) -> tuple[int, int]:
        r = self.settings.learning_range
        return max(0, self.expected - r), min(99, self.expected + r)

    def observe(self, s: Sample) -> list[Event]:
        """Feed one sample; returns events (hold judged, crack changed, bound reached)."""
        events: list[Event] = []
        self.gate_reason = None if s.gate_ok else (s.gate_reason or "gated")

        usable = s.gate_ok and s.raw is not None
        hold = self._hold
        if hold is None or hold.opening != s.applied:
            from_below = hold is not None and s.applied > hold.opening
            self._start_hold(s, from_below)
        elif not hold.valid and usable and not hold.judged:
            # Gated period or offset change is over: start a fresh hold at this opening.
            # It no longer counts as entered from below.
            self._start_hold(s, False)
        elif not usable or s.offset != hold.offset:
            hold.valid = False
        hold = self._hold
        assert hold is not None

        if s.raw is not None:
            hold.temps.append((s.now, s.raw))
            # Only the reading from one slope window ago is ever looked up: drop older ones.
            while len(hold.temps) > 1 and hold.temps[1][0] <= s.now - self.settings.slope_window_s:
                hold.temps.popleft()
        self._sample_resting(s, usable)

        if hold.valid and not hold.judged:
            verdict = self._judge(hold, s)
            if verdict is not None:
                hold.judged = True
                events.append(self._record(hold, s, verdict))
                if hold.opening <= s.closed:
                    # A long closed period is judged again after every settle period: the leak
                    # test is absolute (excess over room), so repeated judgements are sound.
                    self._start_hold(s, False)
        events.extend(self._watch_above(s, usable))

        events.extend(self._maybe_apply(s.now))
        return events

    def set_crack(self, value: int, now: float, cause: str) -> Event | None:
        """Change the crack point from outside (manual, calibration, expected changed)."""
        value = max(0, min(99, int(value)))
        if value == self.crack:
            return None
        return self._change(value, now, cause)

    def recentre(self, value: int, now: float, cause: str) -> Event | None:
        """A calibrated or manual crack point: use it and centre the learning range on it."""
        value = max(0, min(99, int(value)))
        self.expected = value
        self.calibrated = True
        self.suggested = False
        self.bound_reached = False
        if value == self.crack:
            self.reset_evidence()
            self.restart_hold()
            return None
        return self._change(value, now, cause)

    def set_expected(self, expected: int, now: float) -> Event:
        """Expected crack point changed in options: re-centre and jump to it."""
        self.expected = expected
        return self._change(expected, now, CAUSE_EXPECTED)

    def reset_evidence(self) -> None:
        self.leak_count = 0
        self.dead_count = 0
        self.dead_at = None
        self.bound_reached = False

    def restart_hold(self) -> None:
        """Discard the current hold (e.g. after recalibration or calibration)."""
        self._hold = self._watch = None

    # ------------------------------------------------------------------ internals

    def _watch_above(self, s: Sample, usable: bool) -> list[Event]:
        """No-flow evidence at an opening above the crack point; heat there takes such evidence back."""
        w = self._watch
        if not usable or s.room is None or s.applied <= max(self.crack, s.closed):
            self._watch = None
            return []
        assert s.raw is not None
        if w is None or (w.opening, w.offset) != (s.applied, s.offset) or s.now - w.last > WATCH_GAP_S:
            w = self._watch = Watch(s.applied, s.offset, s.now, s.now, s.raw)
        w.last, w.low = s.now, min(w.low, s.raw)
        if s.now - w.since < self.settings.no_heat_time_s:
            return []
        st, rise, resting, diff = self.settings, s.raw - w.low, self.resting_value, s.raw - s.room
        w.since, w.low = s.now, s.raw
        if resting is None:
            return []
        heats = rise >= st.flow_threshold_k or diff >= resting + st.leak_margin_k
        if heats and self.dead_at is not None and w.opening <= self.dead_at:
            self.dead_count, self.dead_at = 0, None
        if (
            not s.heat_on
            or rise > st.no_flow_threshold_k
            or diff > min(resting + st.cold_margin_k, st.cold_max_k)
        ):
            return []
        self.last_hold = {"opening": w.opening, "result": NO_FLOW, "rise_k": round(rise, 2), "at": s.now}
        self._no_flow_at(w.opening)
        return [Event(EVENT_HOLD, dict(self.last_hold))]

    def _no_flow_at(self, opening: int) -> None:
        self.leak_count = 0
        self.dead_count += 1
        self.dead_at = max(opening, self.dead_at or 0)

    def _start_hold(self, s: Sample, from_below: bool) -> None:
        self._hold = Hold(
            opening=s.applied,
            start=s.now,
            start_temp=s.raw if s.gate_ok else None,
            offset=s.offset,
            from_below=from_below,
            start_room=s.room,
            valid=s.gate_ok and s.raw is not None,
        )

    def _sample_resting(self, s: Sample, usable: bool) -> None:
        """Sample onboard - room (any valve state, not gated); the low percentile is the rest gap."""
        if usable and s.room is not None:
            assert s.raw is not None
            self.resting.add(s.now, s.raw - s.room)

    @staticmethod
    def _temp_at_or_before(temps, t: float) -> float | None:
        best = None
        for ts, temp in temps:
            if ts <= t:
                best = temp
            else:
                break
        return best

    def _judge(self, hold: Hold, s: Sample) -> str | None:
        st = self.settings
        elapsed = s.now - hold.start
        if hold.opening <= s.closed:
            resting = self.resting_value
            if elapsed < st.settle_time_s or s.room is None or s.raw is None or resting is None:
                return None
            excess = s.raw - (s.room + resting)
            if excess < st.leak_margin_k:
                return CLOSED
            earlier = self._temp_at_or_before(hold.temps, s.now - st.slope_window_s)
            if earlier is not None and s.raw >= earlier:
                return LEAK
            return None  # still high but cooling: keep waiting

        if hold.opening == self.crack and not hold.from_below:
            return None if elapsed < st.hold_time_s else INCONCLUSIVE
        if elapsed < st.hold_time_s or hold.start_temp is None or s.raw is None:
            return None
        # Under a cover, a hold is only meaningful if the cover started cool (within the leak
        # margin of room + resting difference): a warm cover can keep rising (lag behind a hot
        # radiator) or fall (cooling) whatever the valve does now.
        resting = self.resting_value
        if (
            hold.start_room is None
            or resting is None
            or hold.start_temp - (hold.start_room + resting) > st.leak_margin_k
        ):
            return INCONCLUSIVE
        rise = s.raw - hold.start_temp
        if rise >= st.flow_threshold_k:
            return FLOW
        if elapsed < st.no_heat_time_s:
            return None  # it may still come
        if rise <= st.no_flow_threshold_k:
            return NO_FLOW
        return INCONCLUSIVE

    def _record(self, hold: Hold, s: Sample, verdict: str) -> Event:
        rise = None
        if hold.start_temp is not None and s.raw is not None:
            rise = round(s.raw - hold.start_temp, 2)
        self.last_hold = {
            "opening": hold.opening,
            "result": verdict,
            "rise_k": rise,
            "at": s.now,
        }
        if verdict == LEAK:
            self.dead_count, self.dead_at = 0, None
            self.leak_count += 1
        elif verdict == CLOSED:
            self.leak_count = 0  # breaks a run of consecutive leaks
        elif verdict == FLOW and hold.opening <= max(self.crack, self.dead_at or 0):
            self.dead_count, self.dead_at = 0, None  # breaks a run of consecutive no-flow holds
        elif (
            verdict == NO_FLOW
            and hold.opening == self.crack
            and s.room is not None
            and s.target is not None
            and s.room <= s.target + self.settings.room_tolerance_k
        ):
            self._no_flow_at(hold.opening)
        return Event(EVENT_HOLD, dict(self.last_hold))

    def _maybe_apply(self, now: float) -> list[Event]:
        st = self.settings
        if self.leak_count >= st.required_evidence:
            direction, cause = -1, CAUSE_LEAK
        elif self.dead_count >= st.required_evidence:
            direction, cause = 1, CAUSE_NO_FLOW
        else:
            return []
        if self.last_change_at is not None and now - self.last_change_at < st.cooldown_s:
            return []  # wait for cooldown; applied later if evidence is still current
        new = self.crack + direction
        low, high = self.bounds
        if new < low or new > high:
            self.leak_count = 0
            self.dead_count = 0
            self.bound_reached = True
            self.calibrated = False  # the centre is stale: ask for a new search
            return [Event(EVENT_BOUND, {"crack": self.crack, "wanted": new, "cause": cause})]
        return [self._change(new, now, cause)]

    def _change(self, new: int, now: float, cause: str) -> Event:
        old = self.crack
        self.crack = new
        self.last_change_at = now
        self.reset_evidence()
        self.restart_hold()
        entry = {"at": now, "from": old, "to": new, "cause": cause}
        self.history.append(entry)
        del self.history[:-HISTORY_LEN]
        return Event(EVENT_CHANGED, dict(entry))

    # ------------------------------------------------------------------ persistence

    def to_dict(self) -> dict[str, Any]:
        return {
            "expected": self.expected,
            "crack": self.crack,
            "calibrated": self.calibrated,
            "suggested": self.suggested,
            "leak_count": self.leak_count,
            "dead_count": self.dead_count,
            "dead_at": self.dead_at,
            "last_change_at": self.last_change_at,
            "bound_reached": self.bound_reached,
            "history": list(self.history),
            "last_hold": self.last_hold,
            "resting": self.resting.to_dict(),
        }

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], settings: LearnerSettings | None = None
    ) -> "Learner":
        # Stored before auto-calibration existed: the crack point came from the user, keep it.
        learner = cls(int(data["expected"]), int(data["crack"]), settings, bool(data.get("calibrated", True)))
        learner.suggested = bool(data.get("suggested", False))
        learner.leak_count = int(data.get("leak_count", 0))
        learner.dead_count = int(data.get("dead_count", 0))
        learner.dead_at = data.get("dead_at")
        learner.last_change_at = data.get("last_change_at")
        learner.bound_reached = bool(data.get("bound_reached", False))
        learner.history = list(data.get("history", []))[-HISTORY_LEN:]
        learner.last_hold = data.get("last_hold")
        learner.resting = RestingDifference.from_dict(data.get("resting"))
        return learner
