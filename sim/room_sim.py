"""Offline model of one room with two covered radiators of different size and crack point.

Drives the integration's pure core exactly as the room runtime does: PI regulation
(core/regulation.py), calm stepping (core/mapping.py), the onboard limit (core/limiter.py) and
morning preheats learned online (core/preheat.py). One step per minute. Schedule: comfort 21 °C
from 06:30, eco 20 °C from 22:00. Physical parameters are assumptions (see sim/README.md).

    python sim/room_sim.py            # default settings
    python sim/room_sim.py --tune     # grid search over Kp, Ki, Ko and the default slope
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "trv_crack_point"))

from core.limiter import Limiter  # noqa: E402
from core.mapping import Band, CalmStepper, apply_cap  # noqa: E402
from core.preheat import CycleTracker, PreheatModel, PreheatPlan, PreheatSettings  # noqa: E402
from core.regulation import RegulationSettings, Regulator  # noqa: E402

MIN = 60.0
COMFORT, ECO = 21.0, 20.0
COMFORT_AT, ECO_AT = 6.5, 22.0  # hours
LIMIT = 35.0


@dataclass
class Radiator:
    crack: int
    k_flow: float  # radiator heating per minute at full flow
    k_room_heat: float  # room heated by this radiator per minute per K
    k_rad_loss: float = 0.01
    k_cover: float = 0.1
    cover_coupling: float = 0.7
    rad: float = 20.0
    cover: float = 20.0

    def flow(self, opening: int) -> float:
        if opening < self.crack:
            return 0.0
        return min(1.0, (opening - self.crack + 1) / 3.0)


@dataclass
class House:
    supply_c: float = 55.0
    k_room_loss: float = 0.0006
    sensor_step: float = 0.1


@dataclass
class Trv:
    radiator: Radiator
    stepper: CalmStepper = field(default_factory=CalmStepper)
    limiter: Limiter = field(default_factory=Limiter)
    applied: int | None = None
    moves: list = field(default_factory=list)  # minute of each move


@dataclass
class Outcome:
    rms: float
    mean_offset: float
    preheat_errors: list
    max_over_limit: float
    moves_per_day_steady: list
    cycles: int
    slope: float
    minutes: list = field(default_factory=list)
    room: list = field(default_factory=list)
    target: list = field(default_factory=list)
    outdoor: list = field(default_factory=list)
    demand: list = field(default_factory=list)
    applied: list = field(default_factory=list)
    covers: list = field(default_factory=list)


def outdoor_at(day: float, hour: float) -> float:
    """Week 1 mild (≈6 °C), week 2 cold (≈−2 °C), week 3 colder (≈−6 °C), week 4 steady 2 °C."""
    if day >= 21:
        return 2.0
    mean = 6.0 if day < 7 else (-2.0 if day < 14 else -6.0)
    return mean + 3.0 * math.sin((hour - 9) / 24 * 2 * math.pi)


def scheduled(hour: float) -> float:
    return COMFORT if COMFORT_AT <= hour < ECO_AT else ECO


def next_change(minute: int) -> tuple[int, float]:
    """(minute of the next scheduled change, its target)."""
    day = minute // 1440
    for d in (day, day + 1):
        for at, tgt in ((COMFORT_AT, COMFORT), (ECO_AT, ECO)):
            m = int(d * 1440 + at * 60)
            if m > minute:
                return m, tgt
    raise AssertionError


def simulate(
    days: int = 28,
    reg: RegulationSettings | None = None,
    pre: PreheatSettings | None = None,
    hysteresis: float = 10.0,
    min_move_min: float = 30.0,
    cycle_min: int = 5,
    keep_series: bool = False,
) -> Outcome:
    reg = reg or RegulationSettings()
    pre = pre or PreheatSettings()
    house = House()
    trvs = [
        Trv(Radiator(crack=20, k_flow=0.020, k_room_heat=0.0008)),  # large radiator
        Trv(Radiator(crack=24, k_flow=0.025, k_room_heat=0.0005)),  # small radiator
    ]
    regulator = Regulator()
    model = PreheatModel()
    tracker = CycleTracker()
    plan = PreheatPlan()
    room = 20.0
    target = ECO
    demand = 0.0
    out = Outcome(0, 0, [], -99, [], 0, 0)
    errs: list[float] = []
    reached: dict[int, int] = {}
    for m in range(days * 1440):
        t = m * MIN
        day = m / 1440.0
        hour = (m / 60.0) % 24
        outdoor = outdoor_at(day, hour)
        sched = scheduled(hour)
        cause_bypass = False
        if sched != target and not (plan.active and sched == plan.target):
            target = sched
            cause_bypass = True
            if plan.active and target != plan.target:
                plan.stop()
        sensed = round(room / house.sensor_step) * house.sensor_step

        if m % cycle_min == 0 or cause_bypass:
            when, nxt = next_change(m)
            ant = model.anticipation_min(sensed, nxt, outdoor, pre)
            if not plan.active and nxt > target and plan.should_start(t, when * MIN, ant):
                plan.start(t, when * MIN, nxt)
                target = nxt
                cause_bypass = True
            elif plan.active and plan.should_withdraw(t, plan.slot_time, ant, pre):
                plan.stop()
                target = scheduled(hour)
                cause_bypass = True
            if plan.active:
                if sensed >= target - pre.handover_k or t > plan.slot_time + 3600:
                    plan.stop()
                    cause_bypass = True
                    demand = regulator.update(t, sensed, target, outdoor, reg)
                else:
                    demand = 100.0
                    regulator.last_at = t
            else:
                demand = regulator.update(t, sensed, target, outdoor, reg)
            limited = any(tr.limiter.is_limiting(tr.stepper.opening(Band(tr.radiator.crack)) or 0) for tr in trvs)
            cycle = tracker.feed(t, sensed, target, outdoor, demand, True, limited, pre)
            if cycle is not None:
                model.add(cycle, t, pre)

        heat = 0.0
        for tr in trvs:
            r = tr.radiator
            band = Band(r.crack)
            mapped = tr.stepper.update(demand, band, t, hysteresis, min_move_min * 60, bypass=cause_bypass)
            raw = round(r.cover / house.sensor_step) * house.sensor_step
            cap = tr.limiter.update(t, raw, LIMIT, 2.0, 600.0, mapped, band.closed)
            applied = apply_cap(mapped, cap)
            if applied != tr.applied:
                if tr.applied is not None:
                    tr.moves.append(m)
                tr.applied = applied
            f = r.flow(applied)
            r.rad += r.k_flow * f * (house.supply_c - r.rad) - r.k_rad_loss * (r.rad - room)
            r.cover += r.k_cover * (room + r.cover_coupling * (r.rad - room) - r.cover)
            heat += r.k_room_heat * (r.rad - room)
            out.max_over_limit = max(out.max_over_limit, r.cover - LIMIT)
        room += heat - house.k_room_loss * (room - outdoor)

        # Metrics
        if day >= 2 and 8 <= hour < 22:
            errs.append(room - scheduled(hour))
        d = int(day)
        if d >= 7 and d not in reached and 5 <= hour < 9 and room >= COMFORT - 0.2:
            reached[d] = m - int(d * 1440 + COMFORT_AT * 60)
        if keep_series and m % 5 == 0:
            out.minutes.append(m)
            out.room.append(room)
            out.target.append(target)
            out.outdoor.append(outdoor)
            out.demand.append(demand)
            out.applied.append([tr.applied for tr in trvs])
            out.covers.append([tr.radiator.cover for tr in trvs])

    out.rms = math.sqrt(sum(e * e for e in errs) / len(errs))
    out.mean_offset = sum(errs) / len(errs)
    out.preheat_errors = [reached.get(d) for d in range(7, days)]
    for tr in trvs:
        per_day = [0] * days
        for mm in tr.moves:
            per_day[mm // 1440] += 1
        out.moves_per_day_steady.append(max(per_day[22:days]) if days > 22 else max(per_day))
    out.cycles = len(model.cycles)
    out.slope = model.slope(20.0, 0.0, pre)[0]
    return out


def summary(name: str, o: Outcome) -> str:
    errs = [e for e in o.preheat_errors if e is not None]
    missed = sum(1 for e in o.preheat_errors if e is None)
    worst = max((abs(e) for e in errs), default=float("nan"))
    within = sum(1 for e in errs if abs(e) <= 10)
    return (
        f"{name:<34} RMS {o.rms:4.2f} K  offset {o.mean_offset:+.2f} K  "
        f"preheat ±10 min {within}/{len(o.preheat_errors)} (worst {worst:.0f} min, missed {missed})  "
        f"onboard max {o.max_over_limit:+.1f} K vs limit  moves/day (steady) {o.moves_per_day_steady}  "
        f"cycles {o.cycles} slope@0°C {o.slope:.2f}"
    )


def plot(name: str, o: Outcome) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    outdir = Path(__file__).resolve().parent / "out"
    outdir.mkdir(exist_ok=True)
    days = [m / 1440 for m in o.minutes]
    fig, ax = plt.subplots(4, 1, figsize=(14, 10), sharex=True)
    ax[0].plot(days, o.room, label="room")
    ax[0].plot(days, o.target, label="target", linestyle="--")
    ax[0].set_ylabel("°C")
    ax[0].legend(loc="upper right")
    ax[1].plot(days, o.outdoor, label="outdoor")
    ax[1].set_ylabel("°C")
    ax[1].legend(loc="upper right")
    ax[2].plot(days, o.demand, label="demand %")
    ax[2].plot(days, [a[0] for a in o.applied], label="TRV A opening (crack 20)")
    ax[2].plot(days, [a[1] for a in o.applied], label="TRV B opening (crack 24)")
    ax[2].legend(loc="upper right")
    ax[3].plot(days, [c[0] for c in o.covers], label="A onboard")
    ax[3].plot(days, [c[1] for c in o.covers], label="B onboard")
    ax[3].axhline(LIMIT, color="red", linestyle=":", label="limit")
    ax[3].set_xlabel("day")
    ax[3].legend(loc="upper right")
    fig.suptitle(name)
    fig.tight_layout()
    fig.savefig(outdir / f"{name}.png", dpi=80)
    plt.close(fig)


def tune() -> None:
    results = []
    for kp in (20.0, 35.0, 50.0):
        for ki in (5.0, 10.0, 20.0):
            for ko in (0.5, 1.0, 2.0):
                o = simulate(reg=RegulationSettings(kp=kp, ki=ki, ko=ko))
                results.append(((kp, ki, ko), o))
    def score(o: Outcome) -> float:
        return o.rms + abs(o.mean_offset) + 0.02 * max(o.moves_per_day_steady)
    for (kp, ki, ko), o in sorted(results, key=lambda r: score(r[1]))[:8]:
        print(summary(f"Kp {kp:g} Ki {ki:g} Ko {ko:g}", o))
    print()
    for slope in (0.5, 1.0, 2.0):
        o = simulate(pre=PreheatSettings(default_slope_k_per_h=slope))
        print(summary(f"default slope {slope}", o))


def main() -> None:
    if "--tune" in sys.argv:
        tune()
        return
    o = simulate(keep_series=True)
    print(summary("defaults", o))
    plot("room_defaults", o)


if __name__ == "__main__":
    main()
