"""Offline model: room + radiator + covered TRV, driven by a TPI-like demand.

Runs the integration's pure core (mapping, limiter, learner, gating) against a valve whose
true crack point drifts. One step per minute. Parameters are assumptions until fitted to real
HA history (see sim/README.md); every one of them is in `Params`.
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "trv_crack_point"))

from core.gating import GateInputs, gate  # noqa: E402
from core.learner import EVENT_CHANGED, Learner, LearnerSettings, Sample  # noqa: E402
from core.limiter import Limiter  # noqa: E402
from core.mapping import Band, apply_cap, map_demand  # noqa: E402

MIN = 60.0


@dataclass
class Params:
    supply_c: float = 55.0  # flow temperature
    k_flow: float = 0.08  # radiator heating per minute at full flow
    k_rad_loss: float = 0.01  # radiator -> room loss per minute
    k_cover: float = 0.1  # cover air follows radiator (1/min)
    cover_coupling: float = 0.7  # cover air sits this fraction between room and radiator
    rest_offset_c: float = 0.0  # TRV reads this much off the room sensor at rest (cold wall: < 0)
    k_room_heat: float = 0.0012  # room heated by radiator per minute
    k_room_loss: float = 0.0006  # room loss to outdoors per minute
    leak_fraction_below_crack: float = 0.0  # flow one step below the true crack point
    sensor_step: float = 0.1  # TRV temperature resolution
    out_mean_c: float = 3.0
    out_swing_c: float = 3.0
    target_c: float = 21.0
    night_target_c: float = 19.0
    tpi_coef_int: float = 0.6
    tpi_coef_ext: float = 0.01
    tpi_cycle_min: int = 5


@dataclass
class Result:
    minutes: list = field(default_factory=list)
    room: list = field(default_factory=list)
    target: list = field(default_factory=list)
    cover: list = field(default_factory=list)
    radiator: list = field(default_factory=list)
    applied: list = field(default_factory=list)
    crack_learned: list = field(default_factory=list)
    crack_true: list = field(default_factory=list)
    changes: list = field(default_factory=list)
    resting: float | None = None


def flow_fraction(opening: int, true_crack: int, p: Params) -> float:
    if opening < true_crack - 1:
        return 0.0
    if opening == true_crack - 1:
        return p.leak_fraction_below_crack
    return min(1.0, (opening - true_crack + 1) / 3.0)


def simulate(
    days: float,
    true_crack_at,  # callable(day) -> int
    expected: int = 21,
    learning: bool = True,
    limit_c: float = 35.0,
    p: Params | None = None,
    settings: LearnerSettings | None = None,
) -> Result:
    p = p or Params()
    learner = Learner(expected, settings=settings)
    limiter = Limiter()
    res = Result()
    room, rad, cover = 20.0, 20.0, 20.0 + p.rest_offset_c
    demand = 0.0
    for m in range(int(days * 24 * 60)):
        t = m * MIN
        day = m / 1440.0
        hour = (m / 60.0) % 24
        out = p.out_mean_c + p.out_swing_c * math.sin((hour - 9) / 24 * 2 * math.pi)
        target = p.target_c if 6 <= hour < 22 else p.night_target_c
        true_crack = true_crack_at(day)

        if m % p.tpi_cycle_min == 0:
            demand = 100 * max(
                0.0,
                min(1.0, p.tpi_coef_int * (target - room) + p.tpi_coef_ext * (target - out)),
            )

        band = Band(learner.crack)
        raw = round(cover / p.sensor_step) * p.sensor_step
        mapped = map_demand(demand, band)
        cap = limiter.update(t, raw, limit_c, 2.0, 600.0, mapped, band.closed)
        applied = apply_cap(mapped, cap)

        ok, reason = gate(
            GateInputs(
                learning_on=learning,
                thermostat_heating=True,
                room=room,
                target=target,
                raw=raw,
                external_sensor=False,
                limiting=limiter.is_limiting(mapped),
                heat_source_on=None,
                calibrating=False,
                recalibrating=False,
            )
        )
        for ev in learner.observe(Sample(t, applied, band.closed, raw, 0.0, room, target, ok, reason)):
            if ev.kind == EVENT_CHANGED:
                res.changes.append({"day": day, **ev.data})

        f = flow_fraction(applied, true_crack, p)
        rad += p.k_flow * f * (p.supply_c - rad) - p.k_rad_loss * (rad - room)
        cover_eq = room + p.rest_offset_c + p.cover_coupling * (rad - room)
        cover += p.k_cover * (cover_eq - cover)
        room += p.k_room_heat * (rad - room) - p.k_room_loss * (room - out)

        if m % 5 == 0:
            res.minutes.append(m)
            res.room.append(room)
            res.target.append(target)
            res.cover.append(cover)
            res.radiator.append(rad)
            res.applied.append(applied)
            res.crack_learned.append(learner.crack)
            res.crack_true.append(true_crack)
    res.resting = learner.resting_value
    return res


def room_error(res: Result, skip_days: float = 1.0) -> tuple[float, float]:
    """(RMS error, max overshoot) of room vs target, daytime only, after `skip_days`."""
    errs, over = [], 0.0
    for m, r, tg in zip(res.minutes, res.room, res.target):
        hour = (m / 60.0) % 24
        if m / 1440.0 < skip_days or not (8 <= hour < 22):
            continue
        errs.append(r - tg)
        over = max(over, r - tg)
    rms = math.sqrt(sum(e * e for e in errs) / len(errs)) if errs else 0.0
    return rms, over
