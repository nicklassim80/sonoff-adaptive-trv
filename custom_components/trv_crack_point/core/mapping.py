"""Control band and demand-to-opening mapping (pure, no Home Assistant imports)."""

from __future__ import annotations

from dataclasses import dataclass


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


@dataclass(frozen=True)
class Band:
    """Control band around a crack point C: closed = C - closed_offset, full = C + open_span."""

    crack: int
    closed_offset: int = 1
    open_span: int = 1

    @property
    def crack_clamped(self) -> int:
        return _clamp(self.crack, 0, 100)

    @property
    def closed(self) -> int:
        return _clamp(self.crack - self.closed_offset, 0, 100)

    @property
    def full(self) -> int:
        return _clamp(self.crack + self.open_span, 0, 100)

    @property
    def move_step(self) -> int:
        """Largest single move: a third of the openings, so a wide band takes as many moves as a narrow one."""
        return max(1, (self.full - self.crack_clamped + 1) // 3)


def map_demand(demand: float | None, band: Band) -> int:
    """Map VTherm demand (0-100 %) to a whole-percent valve opening.

    0 % -> closed position. Any demand above 0 % -> one of the openings C..C+open_span,
    with the demand range (0, 100] split into equal-width steps, rising with demand.
    """
    if demand is None or demand <= 0:
        return band.closed
    demand = min(float(demand), 100.0)
    low = band.crack_clamped
    steps = band.full - low + 1
    if steps <= 1:
        return low
    index = min(steps - 1, int(demand / 100.0 * steps))
    return low + index


def apply_cap(mapped: int, cap: int | None) -> int:
    """Applied opening = the lower of the mapped opening and the limiter cap."""
    if cap is None:
        return mapped
    return min(mapped, cap)


def as_pair(intended: int | tuple[int, int]) -> tuple[int, int]:
    return intended if isinstance(intended, tuple) else valve_pair(intended)


def pair_reported(intended: int | tuple[int, int], opening: float | None, closing: float | None) -> bool:
    """Whether the TRV reports the pair for `intended` (an unknown closing degree is accepted)."""
    want_open, want_close = as_pair(intended)
    return opening is not None and round(opening) == want_open and (closing is None or round(closing) == want_close)


def valve_pair(opening: int) -> tuple[int, int]:
    """Opening and closing degree written together: (O, 100 - O)."""
    opening = _clamp(int(opening), 0, 100)
    return opening, 100 - opening


@dataclass
class WriteGate:
    """Decides whether the TRV needs a write, suppressing redundant ones.

    A write is needed when the TRV's reported opening (or closing) differs from the intended
    pair. If we already wrote the same intended opening and the TRV still differs, we retry at
    most once per retry interval.
    """

    retry_interval_s: float = 300.0
    last_written: tuple[int, int] | None = None
    last_write_at: float | None = None

    def should_write(
        self,
        intended: int | tuple[int, int],
        reported_opening: float | None,
        reported_closing: float | None,
        now: float,
    ) -> bool:
        if pair_reported(intended, reported_opening, reported_closing):
            return False
        if self.last_written == as_pair(intended) and self.last_write_at is not None:
            return now - self.last_write_at >= self.retry_interval_s
        return True

    def mark_written(self, intended: int | tuple[int, int], now: float) -> None:
        self.last_written = as_pair(intended)
        self.last_write_at = now

    def reset(self) -> None:
        self.last_written = None
        self.last_write_at = None


# ---------------------------------------------------------------- calm opening changes

# Causes of a valve move. Everything except CAUSE_REGULATION bypasses the calm rules.
CAUSE_REGULATION = "regulation"
CAUSE_LIMIT = "limit"
CAUSE_CALIBRATION = "calibration"
CAUSE_EXERCISE = "exercise"
CAUSE_PREHEAT = "preheat"
CAUSE_SETTING = "mode, preset or target"
CAUSE_WINDOW = "open window"
CAUSE_BOOST = "boost"
MOVE_CAUSES = (
    CAUSE_REGULATION,
    CAUSE_LIMIT,
    CAUSE_CALIBRATION,
    CAUSE_EXERCISE,
    CAUSE_PREHEAT,
    CAUSE_SETTING,
    CAUSE_WINDOW,
    CAUSE_BOOST,
)


def demand_index(demand: float | None, band: Band) -> int:
    """Step index for a demand: -1 = closed, 0 = crack point ... span = fully open."""
    if demand is None or demand <= 0:
        return -1
    return map_demand(demand, band) - band.crack_clamped


def _opening(index: int, band: Band) -> int:
    return band.closed if index < 0 else _clamp(band.crack_clamped + index, 0, band.full)


@dataclass
class CalmStepper:
    """Moves a TRV by at most a third of its band at a time, with hysteresis and a minimum time between moves.

    The position is kept as a band index, so a crack point change moves the opening with it.
    """

    index: int | None = None
    last_move_at: float | None = None

    def opening(self, band: Band) -> int | None:
        return None if self.index is None else _opening(self.index, band)

    def update(
        self,
        demand: float | None,
        band: Band,
        now: float,
        hysteresis: float,
        min_interval_s: float,
        bypass: bool = False,
    ) -> int:
        span = band.full - band.crack_clamped
        wanted = demand_index(demand, band)
        if self.index is None or bypass:
            if self.index != wanted:
                self.last_move_at = now
            self.index = wanted
            return _opening(self.index, band)
        self.index = max(-1, min(span, self.index))
        if wanted == self.index:
            return _opening(self.index, band)
        if self.last_move_at is not None and now - self.last_move_at < min_interval_s:
            return _opening(self.index, band)
        d = 0.0 if demand is None else float(demand)
        width = 100.0 / (span + 1)
        # Narrow steps get more hysteresis, so a wide band rests as long as the default 3-step band.
        hysteresis += max(0.0, 100.0 / 3 - width) / 2
        if wanted > self.index:
            upper = 0.0 if self.index < 0 else (self.index + 1) * width
            if d > upper + hysteresis or d >= 100.0:
                self.index = min(wanted, self.index + band.move_step)
                self.last_move_at = now
        else:
            if d <= 0 or (self.index > 0 and d < self.index * width - hysteresis):
                self.index = max(wanted, self.index - band.move_step)
                self.last_move_at = now
        return _opening(self.index, band)

    def to_dict(self) -> dict:
        return {"index": self.index, "last_move_at": self.last_move_at}

    @classmethod
    def from_dict(cls, data: dict | None) -> "CalmStepper":
        data = data or {}
        return cls(index=data.get("index"), last_move_at=data.get("last_move_at"))


@dataclass
class MoveCounter:
    """Valve moves sent per local day, by cause."""

    day: str | None = None
    today: dict | None = None
    yesterday: dict | None = None

    def _roll(self, day: str) -> None:
        if self.day != day:
            self.yesterday = self.today if self.day is not None else None
            self.today = {}
            self.day = day

    def record(self, day: str, cause: str) -> None:
        self._roll(day)
        assert self.today is not None
        self.today[cause] = self.today.get(cause, 0) + 1

    def summary(self, day: str) -> dict:
        self._roll(day)
        today = dict(self.today or {})
        yesterday = dict(self.yesterday or {})
        return {
            "today": sum(today.values()),
            "today_by_cause": today,
            "yesterday": sum(yesterday.values()),
            "yesterday_by_cause": yesterday,
        }

    def to_dict(self) -> dict:
        return {"day": self.day, "today": self.today, "yesterday": self.yesterday}

    @classmethod
    def from_dict(cls, data: dict | None) -> "MoveCounter":
        data = data or {}
        return cls(day=data.get("day"), today=data.get("today"), yesterday=data.get("yesterday"))
