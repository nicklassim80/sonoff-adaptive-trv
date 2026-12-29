"""Finds how far above the crack point a valve still gives more heat (pure, injected clock).

The range starts at the room's setting and only widens. While `eligible` (full demand, valve at
the top of its range, not limited) and the onboard temperature has been level for the hold time,
a trial opens a third further. If the onboard temperature then rises by `gain_k` within the hold
time the wider range is kept; if not, the old range returns and the next trial waits a week.
A trial that is cut short changes nothing, unless the gain was already reached. A range that heats the
TRV to its onboard limit is taken back at once, and the next trial waits a week.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

STARTED = "started"
KEPT = "kept"
NO_GAIN = "no_gain"
STOPPED = "stopped"

MAX_GAP_S = 300.0  # ticks further apart than this (calibration, exercise) end a trial


@dataclass(frozen=True)
class RangeSettings:
    hold_time_s: float = 30 * 60
    level_k: float = 0.2
    gain_k: float = 0.3
    retry_s: float = 7 * 86400.0
    max_span: int = 30


@dataclass
class ValveRange:
    span: int | None = None  # confirmed or set by hand; None = the room's setting
    auto: bool = True
    next_trial_at: float | None = None
    trial: int | None = None  # range being tried; not stored, so a restart drops it
    _base: float = 0.0
    _since: float | None = None
    _last: float | None = None
    _temps: deque = field(default_factory=lambda: deque(maxlen=720))

    def current(self, default: int) -> int:
        if self.trial is not None:
            return self.trial
        if self.span is None:
            return default
        return max(default, self.span) if self.auto else self.span

    def set_manual(self, span: int) -> None:
        self.span = int(span)
        self.auto = False
        self._reset()

    def set_auto(self, on: bool) -> None:
        self.auto = on
        self.next_trial_at = None
        self._reset()

    def tick(
        self, now: float, raw: float | None, eligible: bool, default: int, settings: RangeSettings
    ) -> str | None:
        """Advance; returns an event when the range in use changes or a trial ends."""
        gap = self._last is not None and now - self._last > MAX_GAP_S
        self._last = now
        if raw is None or not eligible or not self.auto or gap:
            return self._stop(raw, settings)

        if self.trial is not None:
            assert self._since is not None
            if raw - self._base >= settings.gain_k:
                return self._keep()
            if now - self._since >= settings.hold_time_s:
                self._reset()
                self.next_trial_at = now + settings.retry_s
                return NO_GAIN
            return None

        self._temps.append((now, raw))
        while len(self._temps) > 1 and self._temps[1][0] <= now - settings.hold_time_s:
            self._temps.popleft()
        if self.next_trial_at is not None and now < self.next_trial_at:
            return None
        start, _ = self._temps[0]
        values = [t for _, t in self._temps]
        if now - start < settings.hold_time_s or max(values) - min(values) > settings.level_k + 1e-6:
            return None
        span = self.current(default)
        wider = min(settings.max_span, span + max(1, span // 3))
        if wider <= span:
            return None
        self.trial, self._base, self._since = wider, raw, now
        self._temps.clear()
        return STARTED

    def too_hot(self, now: float, allowed: int, default: int, settings: RangeSettings) -> bool:
        """The top of the range reached the onboard limit: go back to `allowed`. True when the range changed."""
        before = self.current(default)
        if not self.auto or allowed >= before or before <= default:
            return False
        if self.span is not None:
            self.span = max(default, min(self.span, allowed))
        self._reset()
        self.next_trial_at = now + settings.retry_s
        return self.current(default) != before

    def _stop(self, raw: float | None, settings: RangeSettings) -> str | None:
        if self.trial is None:
            self._temps.clear()
            return None
        if self.auto and raw is not None and raw - self._base >= settings.gain_k:
            return self._keep()
        self._reset()
        return STOPPED

    def _keep(self) -> str:
        self.span = self.trial
        self.next_trial_at = None
        self._reset()
        return KEPT

    def _reset(self) -> None:
        self.trial = None
        self._since = None
        self._temps.clear()

    def to_dict(self) -> dict[str, Any]:
        return {"span": self.span, "auto": self.auto, "next_trial_at": self.next_trial_at}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ValveRange":
        data = data or {}
        return cls(span=data.get("span"), auto=bool(data.get("auto", True)), next_trial_at=data.get("next_trial_at"))
