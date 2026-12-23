"""Preheat learning and planning, after Intelligent Heating Pilot (pure, injected clock).

Learning only uses heating at 100 % demand: then every calibrated TRV sits at the top of its
narrow band, so heat output is the same from one cycle to the next. A cycle:

- starts when demand is 100 % and the room is at least `start_below_k` below target;
- dead time lasts until the room is `dead_rise_k` above its start temperature;
- ends when demand leaves 100 %, the room reaches target, or it gains less than
  `plateau_k` in `plateau_s` (after the dead time);
- slope = rise after the dead time / time after the dead time (K per hour).

Cycles are discarded when marked invalid (calibration, search, uncalibrated TRV, fallback, a full
stroke), when the target is lowered, or when they heated < 5 min after the dead time or rose less
than the dead-time rise. Cycles with a throttling onboard limit are kept and flagged.

Slope prediction: with >= `fit_min_cycles` cycles that have an outdoor temperature spanning
>= `fit_min_spread_k` of (room - outdoor), slope = a - b * (room - outdoor) by least squares,
with b >= 0; otherwise the mean slope; otherwise the default.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class PreheatSettings:
    default_slope_k_per_h: float = 1.0
    default_dead_min: float = 15.0
    margin_min: float = 5.0
    min_anticipation_min: float = 10.0
    max_anticipation_min: float = 360.0
    retention_days: float = 30.0
    replan_delta_min: float = 15.0
    handover_k: float = 0.2
    start_below_k: float = 0.3
    dead_rise_k: float = 0.2
    plateau_k: float = 0.1
    plateau_s: float = 3600.0
    min_effective_s: float = 300.0
    fit_min_cycles: int = 6
    fit_min_spread_k: float = 5.0
    min_slope_k_per_h: float = 0.1


@dataclass
class Cycle:
    at: float
    dead_min: float
    slope: float
    room: float
    outdoor: float | None
    limited: bool = False


@dataclass
class _Run:
    start: float
    start_temp: float
    target: float
    dead_end: float | None = None
    dead_end_temp: float | None = None
    last: float = 0.0
    last_temp: float = 0.0
    rooms: list = field(default_factory=list)
    outdoors: list = field(default_factory=list)
    temps: list = field(default_factory=list)  # (t, room) after dead time
    limited: bool = False
    invalid: bool = False


class CycleTracker:
    """Detects full-demand heating cycles; returns a Cycle when one ends usefully."""

    def __init__(self) -> None:
        self.run: _Run | None = None

    @property
    def active(self) -> bool:
        return self.run is not None

    def feed(
        self,
        now: float,
        room: float | None,
        target: float,
        outdoor: float | None,
        demand: float,
        valid: bool,
        limited: bool,
        settings: PreheatSettings,
    ) -> Cycle | None:
        run = self.run
        if run is None:
            if room is not None and valid and demand >= 100.0 and room <= target - settings.start_below_k:
                self.run = _Run(now, room, target, last=now, last_temp=room)
            return None

        if room is None or not valid:
            run.invalid = True
        if target < run.target:
            run.invalid = True  # target lowered
        run.target = max(run.target, target)
        if room is not None:
            run.rooms.append(room)
            run.last, run.last_temp = now, room
            if outdoor is not None:
                run.outdoors.append(outdoor)
            run.limited = run.limited or limited
            if run.dead_end is None and room >= run.start_temp + settings.dead_rise_k:
                run.dead_end, run.dead_end_temp = now, room
            if run.dead_end is not None:
                run.temps.append((now, room))

        end = demand < 100.0 or (room is not None and room >= run.target) or run.invalid
        if not end and run.dead_end is not None and run.temps:
            earlier = [temp for t, temp in run.temps if t <= now - settings.plateau_s]
            if earlier and room is not None and room - earlier[-1] < settings.plateau_k:
                end = True
        if not end:
            return None
        self.run = None
        return self._finish(run, settings)

    def abort(self) -> None:
        self.run = None

    @staticmethod
    def _finish(run: _Run, settings: PreheatSettings) -> Cycle | None:
        if run.invalid or run.dead_end is None or run.dead_end_temp is None:
            return None
        effective = run.last - run.dead_end
        if effective < settings.min_effective_s:
            return None
        rise = run.last_temp - run.dead_end_temp
        slope = rise / (effective / 3600.0)
        if slope <= 0:
            return None
        outdoor = sum(run.outdoors) / len(run.outdoors) if run.outdoors else None
        return Cycle(
            at=run.last,
            dead_min=(run.dead_end - run.start) / 60.0,
            slope=slope,
            room=sum(run.rooms) / len(run.rooms),
            outdoor=outdoor,
            limited=run.limited,
        )


@dataclass
class PreheatModel:
    cycles: list[Cycle] = field(default_factory=list)
    output_changed_at: float | None = None  # a valve range widened: earlier cycles heated slower

    @property
    def used(self) -> list[Cycle]:
        """Cycles since the heat output last changed; the older ones until there is a newer one."""
        if self.output_changed_at is None:
            return self.cycles
        return [c for c in self.cycles if c.at > self.output_changed_at] or self.cycles

    def output_changed(self, now: float) -> None:
        self.output_changed_at = now

    def add(self, cycle: Cycle, now: float, settings: PreheatSettings) -> None:
        self.cycles.append(cycle)
        self.prune(now, settings)

    def prune(self, now: float, settings: PreheatSettings) -> None:
        cutoff = now - settings.retention_days * 86400
        self.cycles = [c for c in self.cycles if c.at >= cutoff]

    def reset(self) -> None:
        self.cycles = []
        self.output_changed_at = None

    def fit(self, settings: PreheatSettings) -> tuple[float, float] | None:
        """(a, b) of slope = a - b * (room - outdoor), or None when not usable."""
        pts = [(c.room - c.outdoor, c.slope) for c in self.used if c.outdoor is not None]
        if len(pts) < settings.fit_min_cycles:
            return None
        xs = [x for x, _ in pts]
        if max(xs) - min(xs) < settings.fit_min_spread_k:
            return None
        n = len(pts)
        mx = sum(xs) / n
        my = sum(y for _, y in pts) / n
        sxx = sum((x - mx) ** 2 for x in xs)
        sxy = sum((x - mx) * (y - my) for x, y in pts)
        slope_of_fit = sxy / sxx
        b = max(0.0, -slope_of_fit)
        a = my + b * mx
        return a, b

    def slope(self, room: float | None, outdoor: float | None, settings: PreheatSettings) -> tuple[float, str]:
        """(predicted slope K/h, source: fit | mean | default)."""
        if outdoor is not None and room is not None:
            ab = self.fit(settings)
            if ab is not None:
                a, b = ab
                return max(settings.min_slope_k_per_h, a - b * (room - outdoor)), "fit"
        if self.used:
            mean = sum(c.slope for c in self.used) / len(self.used)
            return max(settings.min_slope_k_per_h, mean), "mean"
        return settings.default_slope_k_per_h, "default"

    def dead_min(self, settings: PreheatSettings) -> float:
        if not self.used:
            return settings.default_dead_min
        return sum(c.dead_min for c in self.used) / len(self.used)

    def anticipation_min(
        self, room: float, target: float, outdoor: float | None, settings: PreheatSettings
    ) -> float:
        slope, _ = self.slope(room, outdoor, settings)
        # The room already rises dead_rise_k during the dead time, and regulation takes over at
        # target - handover_k: only the rest is heated at the learned slope.
        rise = max(0.0, target - settings.handover_k - room - settings.dead_rise_k)
        minutes = self.dead_min(settings) + rise / slope * 60.0 + settings.margin_min
        return max(settings.min_anticipation_min, min(settings.max_anticipation_min, minutes))

    def to_dict(self) -> dict[str, Any]:
        return {"cycles": [asdict(c) for c in self.cycles], "output_changed_at": self.output_changed_at}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "PreheatModel":
        data = data or {}
        return cls([Cycle(**c) for c in data.get("cycles", [])], data.get("output_changed_at"))


@dataclass
class PreheatPlan:
    """Decides when a preheat for the next scheduled change starts or is withdrawn."""

    started_at: float | None = None
    slot_time: float | None = None
    target: float | None = None

    @property
    def active(self) -> bool:
        return self.started_at is not None

    def should_start(self, now: float, slot_time: float, anticipation_min: float) -> bool:
        return not self.active and now >= slot_time - anticipation_min * 60.0 and now < slot_time

    def should_withdraw(
        self, now: float, slot_time: float, anticipation_min: float, settings: PreheatSettings
    ) -> bool:
        """The new prediction, from the room as it is now, could start at least `replan_delta_min` later.

        As the room warms on track, the remaining anticipation shrinks with the remaining time,
        so a preheat that is on track is kept.
        """
        if self.started_at is None:
            return False
        new_start = slot_time - anticipation_min * 60.0
        return new_start - now >= settings.replan_delta_min * 60.0

    def start(self, now: float, slot_time: float, target: float) -> None:
        self.started_at, self.slot_time, self.target = now, slot_time, target

    def stop(self) -> None:
        self.started_at = self.slot_time = self.target = None
