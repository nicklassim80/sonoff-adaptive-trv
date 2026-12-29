"""Offline model of one room with two covered radiators of different size and crack point.

Drives the integration's pure core exactly as the room runtime does: PI regulation
(core/regulation.py), calm stepping (core/mapping.py), the onboard limit (core/limiter.py) and
morning preheats learned online (core/preheat.py). One step per minute. Schedule: comfort 21 °C
from 06:30, eco 20 °C from 22:00. Physical parameters are assumptions (see sim/README.md).

    python sim/room_sim.py            # default settings
    python sim/room_sim.py --ranges   # valves that need 2, 6 and 12 % above the crack point
    python sim/room_sim.py --forecast # regulation and preheat with a 0, 2 and 6 h forecast
    python sim/room_sim.py --sun      # sunny days with and without less heat ahead of the sun
    python sim/room_sim.py --tune     # grid search over Kp, Ki, Ko and the default slope
"""

from __future__ import annotations

import bisect
import math
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "trv_crack_point"))

from core.forecast import Forecast  # noqa: E402
from core.limiter import Limiter  # noqa: E402
from core.mapping import Band, CalmStepper  # noqa: E402
from core.preheat import CycleTracker, PreheatModel, PreheatPlan, PreheatSettings  # noqa: E402
from core.regulation import RegulationSettings, Regulator  # noqa: E402
from core.sun import SunForecast, SunHold, SunSettings  # noqa: E402
from core.valverange import KEPT, STARTED, RangeSettings, ValveRange  # noqa: E402

MIN = 60.0
COMFORT, ECO = 21.0, 20.0
COMFORT_AT, ECO_AT = 6.5, 22.0  # hours
LIMIT = 35.0


@dataclass
class Radiator:
    crack: int
    k_flow: float  # radiator heating per minute at full flow
    k_room_heat: float  # room heated by this radiator per minute per K
    valve_range: int = 2  # full flow this far above the crack point
    k_rad_loss: float = 0.01
    k_cover: float = 0.1
    cover_coupling: float = 0.7
    rad: float = 20.0
    cover: float = 20.0

    def flow(self, opening: int) -> float:
        if opening < self.crack:
            return 0.0
        return min(1.0, (opening - self.crack + 1) / (self.valve_range + 1))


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
    limited: bool = False
    moves: list = field(default_factory=list)  # minute of each move
    range: ValveRange = field(default_factory=ValveRange)
    kept: list = field(default_factory=list)  # (day, range) each time it widened
    trials: int = 0


@dataclass
class Outcome:
    rms: float
    mean_offset: float
    preheat_errors: list
    max_over_limit: float
    moves_per_day_steady: list
    cycles: int
    slope: float
    withdrawn: int = 0
    ranges: list = field(default_factory=list)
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


def front_weather(seed: int, days: int):
    """Changeable weather: every 6-30 h the level moves to a new value (-8..10 °C) within 2-6 h."""
    rng = random.Random(seed)
    levels, t, level = [(0.0, 4.0)], 0.0, 4.0
    while t < (days + 2) * 24:
        t += rng.uniform(6, 30)
        levels.append((t, level))
        level = rng.uniform(-8, 10)
        t += rng.uniform(2, 6)
        levels.append((t, level))

    def at(minute: float) -> float:
        h = minute / 60
        i = bisect.bisect_right(levels, (h, 99.0))
        (h0, a), (h1, b) = levels[i - 1], levels[i]
        return a + (b - a) * (h - h0) / (h1 - h0) + 2.0 * math.sin((h % 24 - 9) / 24 * 2 * math.pi)

    return at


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
    valve_range: int = 2,
    auto_range: bool = True,
    forecast_h: float = 0.0,
    forecast_use: str = "both",  # regulation | preheat | both
    fronts: int | None = None,  # seed for changeable weather instead of the calm weeks
    range_settings: RangeSettings | None = None,
    sun_at=None,  # sun strength (0..1) by minute
    sun_gain: float = 0.0,  # room warmed by the full sun, K per minute
    sun: SunSettings | None = None,
    sun_told=None,  # what the forecast says, if it is wrong
) -> Outcome:
    reg = reg or RegulationSettings()
    pre = pre or PreheatSettings()
    house = House()
    weather = front_weather(fronts, days) if fronts is not None else lambda m: outdoor_at(m / 1440, (m / 60) % 24)
    trvs = [
        Trv(Radiator(crack=20, k_flow=0.020, k_room_heat=0.0008, valve_range=valve_range)),  # large radiator
        Trv(Radiator(crack=24, k_flow=0.025, k_room_heat=0.0005, valve_range=valve_range)),  # small radiator
    ]
    for tr in trvs:
        tr.range.auto = auto_range
    range_settings = range_settings or RangeSettings()
    regulator = Regulator()
    sun = sun or SunSettings()
    sun_fc, sun_hold = SunForecast(), SunHold()
    model = PreheatModel()
    tracker = CycleTracker()
    plan = PreheatPlan()
    room = 20.0
    target = last_sched = ECO
    demand = 0.0
    out = Outcome(0, 0, [], -99, [], 0, 0)
    errs: list[float] = []
    reached: dict[int, int] = {}
    for m in range(days * 1440):
        t = m * MIN
        day = m / 1440.0
        hour = (m / 60.0) % 24
        outdoor = weather(m)
        used = outdoor
        if forecast_h:
            hours = [(m // 60 + i) * 60 for i in range(int(forecast_h) + 3)]
            fc = Forecast([(h * MIN, weather(h)) for h in hours], t)
            used = outdoor + (fc.change(t, forecast_h) or 0.0)
        sched = scheduled(hour)
        cause_bypass = False
        if sched != last_sched:  # the schedule acts only at its own times, so a preheat runs undisturbed
            last_sched = sched
            if sched != target:
                target = sched
                cause_bypass = True
                plan.stop()
        sensed = round(room / house.sensor_step) * house.sensor_step

        if sun.enabled and m % 30 == 0:
            told = sun_told or sun_at
            sun_fc.set([(h * 60 * MIN, told(h * 60)) for h in range(m // 60, m // 60 + 12)], t)
        less = 0.0
        if m % cycle_min == 0 or cause_bypass:
            if sun.enabled:
                less = sun_hold.reduction(sensed, target, sun_fc.rise(t, sun.hours), sun)
            when, nxt = next_change(m)
            ant = model.anticipation_min(sensed, nxt, used if forecast_use != "regulation" else outdoor, pre)
            regulate_with = used if forecast_use != "preheat" else outdoor
            if not plan.active and nxt > target and plan.should_start(t, when * MIN, ant):
                plan.start(t, when * MIN, nxt)
                target = nxt
                cause_bypass = True
            elif plan.active and plan.should_withdraw(t, plan.slot_time, ant, pre):
                plan.stop()
                out.withdrawn += 1
                target = scheduled(hour)
                cause_bypass = True
            if plan.active:
                if sensed >= target - pre.handover_k or t > plan.slot_time + 3600:
                    plan.stop()
                    cause_bypass = True
                    demand = regulator.update(t, sensed, target, regulate_with, reg, sun=less)
                else:
                    demand = 100.0
                    regulator.last_at = t
            else:
                demand = regulator.update(t, sensed, target, regulate_with, reg, sun=less)
            limited = any(tr.limited for tr in trvs)
            cycle = tracker.feed(t, sensed, target, outdoor, demand, True, limited, pre)
            if cycle is not None:
                model.add(cycle, t, pre)

        heat = 0.0
        for tr in trvs:
            r = tr.radiator
            band = Band(r.crack, open_span=tr.range.current(2))
            mapped = tr.stepper.update(demand, band, t, hysteresis, min_move_min * 60, bypass=cause_bypass)
            raw = round(r.cover / house.sensor_step) * house.sensor_step
            applied = tr.limiter.update(t, raw, LIMIT, 2.0, 2700.0, mapped, band)
            tr.limited = applied < mapped
            if tr.limiter.too_hot is not None:
                tr.range.too_hot(t, (tr.limiter.ceiling or 0) - r.crack, 2, range_settings)
            eligible = demand >= 100 and applied == band.full and not tr.limited and raw - sensed >= 2 and (tr.range.trial is not None or raw < LIMIT - 2)
            event = tr.range.tick(t, raw, eligible, 2, range_settings)
            if event is not None:
                if event == STARTED:
                    tr.trials += 1
                    tr.stepper.index = tr.range.trial
                    tr.stepper.last_move_at = t
                elif event == KEPT:
                    model.output_changed(t)
                    tr.kept.append((round(day, 1), tr.range.span))
                applied = tr.stepper.opening(Band(r.crack, open_span=tr.range.current(2)))
                applied = min(applied, r.crack + tr.range.current(2))
            if applied != tr.applied:
                if tr.applied is not None:
                    tr.moves.append(m)
                tr.applied = applied
            f = r.flow(applied)
            r.rad += r.k_flow * f * (house.supply_c - r.rad) - r.k_rad_loss * (r.rad - room)
            r.cover += r.k_cover * (room + r.cover_coupling * (r.rad - room) - r.cover)
            heat += r.k_room_heat * (r.rad - room)
            out.max_over_limit = max(out.max_over_limit, r.cover - LIMIT)
        if sun_at is not None:
            heat += sun_gain * sun_at(m)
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
    out.ranges = [(tr.kept, tr.trials) for tr in trvs]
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
        f"withdrawn {o.withdrawn}  cycles {o.cycles} slope@0°C {o.slope:.2f}"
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


def ranges() -> None:
    for width in (2, 6, 12):
        for auto in (False, True):
            o = simulate(valve_range=width, auto_range=auto)
            print(summary(f"valve needs {width} %, {'automatic' if auto else 'fixed 2 %'}", o))
            if auto:
                for name, (kept, trials) in zip("AB", o.ranges):
                    print(f"    TRV {name}: {trials} trials, widened (day, range) {kept}")


def forecasts() -> None:
    for hours in (0, 2, 3, 6):
        print(summary(f"calm weather, forecast {hours} h", simulate(forecast_h=hours)))
        runs = [simulate(forecast_h=hours, fronts=seed) for seed in range(1, 6)]
        errs = [e for o in runs for e in o.preheat_errors if e is not None]
        print(
            f"  5 runs with fronts: RMS {sum(o.rms for o in runs) / 5:.2f} K, preheat within 10 min "
            f"{sum(abs(e) <= 10 for e in errs)}/{sum(len(o.preheat_errors) for o in runs)}, mean error {sum(map(abs, errs)) / len(errs):.1f} min"
        )


def sunny(minute: float) -> float:
    """Clear sky 09-16 every second day, overcast on the others."""
    h = minute / 60 % 24
    return 0.0 if minute // 1440 % 2 else max(0.0, min(1.0, h - 8.5, 16.5 - h))


def suns() -> None:
    rooms = {"sunny room": (sunny, 0.02, None), "room without sun": (sunny, 0.0, None), "sun fails to come": (lambda m: 0.0, 0.0, sunny)}
    for name, (at, gain, told) in rooms.items():
        for label, s in (("off", SunSettings()), ("on", SunSettings(enabled=True))):
            o = simulate(keep_series=True, sun_at=at, sun_gain=gain, sun=s, sun_told=told)
            days = {m // 1440 for m in o.minutes if m >= 7 * 1440 and m // 1440 % 2 == 0}
            pick = [(m, r, a) for m, r, a in zip(o.minutes, o.room, o.demand) if m // 1440 in days]
            peak = sum(max(r for m, r, _ in pick if m // 1440 == d) for d in days) / len(days)
            low = min(r for m, r, _ in pick if 7 * 60 <= m % 1440 < 22 * 60)
            over = sum(5 for _, r, _ in pick if r > COMFORT + 0.5) / 60 / len(days)
            heat = sum(a for *_, a in pick) / len(pick)
            print(f"{name:<18} sun {label:<3} mean daily peak {peak:.2f} C  above 21.5: {over:.1f} h/day  coldest 07-22 {low:.2f}  demand {heat:.1f} %  moves {o.moves_per_day_steady}")


def main() -> None:
    if "--sun" in sys.argv:
        suns()
        return
    if "--ranges" in sys.argv:
        ranges()
        return
    if "--forecast" in sys.argv:
        forecasts()
        return
    if "--tune" in sys.argv:
        tune()
        return
    o = simulate(keep_series=True)
    print(summary("defaults", o))
    plot("room_defaults", o)


if __name__ == "__main__":
    main()
