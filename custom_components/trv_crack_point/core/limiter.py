"""Onboard temperature limit: go straight to an opening the radiator can hold (pure).

A radiator answers a valve move only after 20-60 min, so stepping the valve while it is hot (or
cold) always goes too far. The limiter therefore makes few, direct moves and remembers them:

- The limit is a maximum, so the limiter acts on where the temperature is heading: the last report
  plus its rise over the next `AHEAD_S`. If that reaches the limit, the opening in use is too hot. The
  valve goes at once to the next lower one, which becomes the ceiling: demand can't open further.
- Brake: only while it heads for `OVER_K` or more above the limit does a lower opening come too late,
  and the valve closes. Heat still on its way after a move down does not count against the new opening.
- Backstop: the valve also closes at `BRAKE_K` above the limit, or still at the limit one settle time
  after the move. In the second case that opening was too hot as well, and the ceiling drops again.
- At or below limit - margin, and no longer rising, the brake is released straight to the ceiling.
- Reaching the limit never takes the ceiling below the crack point; there, only closing helps.
- A valve can get more sensitive, so that its closed position (crack point - 1) still lets water
  through. If the TRV is `SHUT_K` above the limit there, or still at the limit one settle time later,
  the valve goes to 0 %. The ceiling then goes below the crack point: at once in the second case, and
  the second time in a row in the first, since a single overshoot can be heat from before.
- An opening that leaves the TRV below limit - margin for `RETRY_S` gives too little heat: one opening
  more is allowed again. Where one opening is too cold and the next too hot, the valve thus changes
  slowly between the two; otherwise it rests.
- A boost has a limiter of its own that looks less far ahead, so it heats closer to the limit. Meanwhile
  this one only follows the trend. Heat from then can close the valve afterwards,
  but does not count against an opening before that one has had its settle time.
- A new crack point or limit clears what was learned. An unknown temperature changes nothing.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

from .mapping import Band, apply_cap

BRAKE_K = 0.5  # the TRV reports in steps of 0.5 K
SHUT_K = 1.0
AHEAD_S = 25 * 60.0  # the TRV keeps warming about this long after the valve closes
OVER_K = 1.5  # heading this far above the limit, a lower opening is not enough: close
REPORT_K = 0.5  # the TRV reports its temperature when it has changed this much
REPORT_S = 3600.0  # and at least this often, so no change for this long means level
RATE_S = 600.0  # rise measured over at least this long


class Trend:
    """Where the onboard temperature is heading, from its coarse and irregular reports."""

    def __init__(self) -> None:
        self.reports: deque[tuple[float, float]] = deque(maxlen=30)

    def add(self, now: float, raw: float) -> None:
        if not self.reports or raw != self.reports[-1][1]:
            self.reports.append((now, raw))

    def rate(self, now: float) -> float:
        """Rise in K/s (0 while falling or unknown)."""
        if len(self.reports) < 2:
            return 0.0
        at, raw = self.reports[-1]
        for t, value in reversed(self.reports):
            if at - t >= RATE_S:
                rate = max(0.0, (raw - value) / (at - t))
                break
        else:
            return 0.0
        silent = now - at
        if silent >= REPORT_S:
            return 0.0
        # No report since: it has risen less than one step.
        return min(rate, REPORT_K / silent) if silent > 0 else rate

    def ahead(self, now: float, seconds: float) -> float:
        """Expected temperature after `seconds` if it keeps rising as now."""
        at, raw = self.reports[-1]
        rate = self.rate(now)
        return raw + rate * (now - at + seconds)
REARM_K = 0.5  # expected this far below the limit, reaching it again counts as a new event
RETRY_S = 2 * 3600.0


@dataclass
class Limiter:
    ceiling: int | None = None  # highest opening allowed; None = not limited
    braking: bool = False
    shut: bool = False  # braking at 0 %, not just at the closed position
    shuts: int = 0  # times in a row that the closed position was not enough
    cold_since: float | None = None  # at the ceiling and below the release temperature since
    hot: bool = False  # the limit was reached and the temperature has not dropped since
    crack: int | None = None  # crack point and limit the ceiling was learned with
    limit: float | None = None
    opening: int | None = None  # the opening in use, and since when
    since: float | None = None
    trend: Trend = field(default_factory=Trend, compare=False, repr=False)
    ahead_s: float = AHEAD_S  # not stored
    lowered: bool = False  # the last move was down
    too_hot: int | None = None  # the opening found too hot by the last update, if any

    def update(self, now: float, raw: float | None, limit: float, margin: float, settle_s: float, mapped: int, band: Band) -> int:
        """Advance to the current time and temperature; return the opening to use."""
        self.too_hot = None
        if (self.crack, self.limit) != (band.crack, limit):
            self.ceiling, self.cold_since, self.shuts = None, None, 0
            self.braking = self.shut = self.hot = False
            self.crack, self.limit = band.crack, limit
        if raw is not None:
            self._learn(now, raw, limit, margin, settle_s, mapped, band)
        opening = apply_cap(mapped, self.cap(band))
        if opening != self.opening:
            self.lowered = self.opening is not None and opening < self.opening
            self.opening, self.since = opening, now
        return opening

    def suspend(self, now: float, raw: float | None) -> None:
        """Another limiter decides now: forget the opening in use and the brake, keep the ceiling."""
        if raw is not None:
            self.trend.add(now, raw)
        self.too_hot = self.opening = self.since = self.cold_since = None
        self.braking = self.shut = self.lowered = False
        self.shuts = 0
        self.hot = True  # so the first readings afterwards are not a new event

    def _learn(self, now: float, raw: float, limit: float, margin: float, settle_s: float, mapped: int, band: Band) -> None:
        self.trend.add(now, raw)
        expected = self.trend.ahead(now, self.ahead_s)
        far = expected >= limit + OVER_K
        if raw >= limit or expected >= limit:
            current = mapped if self.opening is None else self.opening
            settled = self.since is not None and now - self.since >= settle_s
            if current <= band.closed:
                self.braking = True  # later demand can't reopen it
                if raw < limit:
                    pass  # closed already, and not too hot yet
                elif current > 0 and (settled or (not self.hot and current == self.ceiling)):
                    self._lower(current, current - 1)
                    self.shut = settled and self.hot  # stayed at the limit; not just reached it again
                elif raw >= limit + SHUT_K and not self.shut:
                    self.shut = True
                    self.shuts += 1
                    if self.shuts >= 2 and self.ceiling:
                        self._lower(self.ceiling, self.ceiling - 1)
            elif not self.hot and not (self.lowered and not settled):
                self._too_hot(current, band)
                self.braking = self.braking or far
            elif far or raw >= limit + BRAKE_K:
                self.braking = True
            elif raw >= limit and settled:
                self._too_hot(current, band)
                self.braking = True
            self.hot = True
            return
        if expected <= limit - REARM_K:
            self.hot = False
        if expected <= limit - margin:  # cool, and no longer rising
            self.braking = self.shut = False
        if raw <= limit - margin:
            if self.ceiling is None or self.opening != self.ceiling or self.since is None:
                return
            if self.cold_since is None:
                self.cold_since = now
            if now - max(self.since, self.cold_since) >= RETRY_S:
                self.ceiling += _step(band)
                self.cold_since, self.shuts = None, 0
                if self.ceiling >= band.full:
                    self.ceiling = None
        else:
            self.cold_since = None

    def _too_hot(self, opening: int, band: Band) -> None:
        self._lower(opening, max(band.crack_clamped, opening - _step(band)))
        if opening <= band.crack_clamped:
            self.braking = True

    def _lower(self, too_hot: int, ceiling: int) -> None:
        if ceiling != self.ceiling:
            self.shuts = 0
        self.too_hot, self.ceiling, self.cold_since = too_hot, ceiling, None

    def cap(self, band: Band) -> int | None:
        if not self.braking:
            return self.ceiling
        if self.shut:
            return 0
        return band.closed if self.ceiling is None else max(0, min(band.closed, self.ceiling - 1))

    def to_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in _STORED}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Limiter":
        """State stored before 0.3.6 (a stepping cap) is dropped: the ceiling is learned anew."""
        return cls(**{k: v for k, v in (data or {}).items() if k in _STORED})


_STORED = ("ceiling", "braking", "shut", "shuts", "cold_since", "hot", "crack", "limit", "opening", "since")


def _step(band: Band) -> int:
    """1 %, more for a wide valve range, where 1 % changes little."""
    return max(1, (band.full - band.crack_clamped + 1) // 4)
