"""Run the simulation scenarios and print a summary; plots go to sim/out/.

    python sim/run.py
"""

from __future__ import annotations

from pathlib import Path

from radiator import Params, room_error, simulate

OUT = Path(__file__).resolve().parent / "out"


def drift_up(day: float) -> int:
    return 21 if day < 3 else 22


def drift_down(day: float) -> int:
    return 21 if day < 3 else 20


def steady(day: float) -> int:
    return 21


def first_change_after(res, day: float):
    for c in res.changes:
        if c["day"] >= day:
            return c
    return None


def summarize(name, res, drift_day=None):
    rms, over = room_error(res)
    max_cover = max(res.cover)
    line = f"{name:<34} room RMS {rms:4.2f} K  max over {over:4.2f} K  max cover {max_cover:4.1f} °C"
    if drift_day is not None:
        c = first_change_after(res, drift_day)
        lag = f"{c['day'] - drift_day:4.1f} d ({c['from']}->{c['to']}, {c['cause']})" if c else "none"
        line += f"  adapted after {lag}"
    line += f"  changes {len(res.changes)}"
    if res.resting is not None:
        line += f"  resting {res.resting:+.1f} K"
    print(line)
    return res


def plot(name, res):
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    OUT.mkdir(exist_ok=True)
    days = [m / 1440 for m in res.minutes]
    fig, ax = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
    ax[0].plot(days, res.room, label="room")
    ax[0].plot(days, res.target, label="target", linestyle="--")
    ax[0].set_ylabel("°C")
    ax[0].legend(loc="upper right")
    ax[1].plot(days, res.cover, label="TRV onboard (under cover)")
    ax[1].plot(days, res.radiator, label="radiator", alpha=0.5)
    ax[1].axhline(35, color="red", linestyle=":", label="limit")
    ax[1].legend(loc="upper right")
    ax[2].plot(days, res.applied, label="applied opening", alpha=0.6)
    ax[2].plot(days, res.crack_learned, label="learned crack point")
    ax[2].plot(days, res.crack_true, label="true crack point", linestyle="--")
    ax[2].set_xlabel("day")
    ax[2].legend(loc="upper right")
    fig.suptitle(name)
    fig.tight_layout()
    fig.savefig(OUT / f"{name}.png", dpi=80)
    plt.close(fig)


def main():
    p = Params()
    cold = Params(rest_offset_c=-3.0)
    runs = [
        ("fixed band, crack drifts up", simulate(10, drift_up, learning=False, p=p), 3),
        ("fixed band, crack drifts down", simulate(10, drift_down, learning=False, p=p), 3),
        ("learning, crack drifts up", simulate(10, drift_up, p=p), 3),
        ("learning, crack drifts down", simulate(10, drift_down, p=p), 3),
        ("learning, no drift (30 d)", simulate(30, steady, p=p), None),
        ("cold wall -3 K, drifts up", simulate(10, drift_up, p=cold), 3),
        ("cold wall -3 K, drifts down", simulate(10, drift_down, p=cold), 3),
        ("cold wall -3 K, no drift (30 d)", simulate(30, steady, p=cold), None),
    ]
    for name, res, drift_day in runs:
        summarize(name, res, drift_day)
        plot(name.replace(" ", "_").replace(",", ""), res)


if __name__ == "__main__":
    main()
