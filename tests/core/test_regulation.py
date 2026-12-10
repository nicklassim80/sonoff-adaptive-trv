"""specs/room-regulation: Room demand, Steady demand near target."""

from core.regulation import RegulationSettings, Regulator

S = RegulationSettings()
CYCLE = 300.0


def run(reg, rooms, target=21.0, outdoor=None, t0=0.0, freeze=False):
    t = t0
    out = []
    for r in rooms:
        out.append(reg.update(t, r, target, outdoor, S, freeze))
        t += CYCLE
    return out, t


def test_room_well_below_target_is_100():
    assert Regulator().update(0.0, 18.0, 21.0, None, S) == 100.0


def test_lasting_offset_raises_demand():
    reg = Regulator()
    out, _ = run(reg, [20.7] * 25)  # 0.3 K below for 2 h
    assert out[-1] > out[0] + 5


def test_colder_outside_raises_demand_while_held():
    reg = Regulator(integral=30.0)
    out, t = run(reg, [21.0] * 4, outdoor=5.0)
    steady = out[-1]
    assert reg.held
    d = reg.update(t, 21.0, 21.0, -5.0, S)
    assert d > steady


def test_no_windup_after_long_saturation():
    reg = Regulator()
    out, t = run(reg, [17.0] * 72)  # 6 h pinned at 100 %
    assert out[-1] == 100.0 and reg.integral == 0.0
    d = reg.update(t, 21.0, 21.0, None, S)
    assert d < 100.0


def test_deadband_holds_demand():
    reg = Regulator(integral=45.0)
    run(reg, [21.0])
    held = reg.demand
    out, _ = run(reg, [20.9, 21.1, 20.95, 21.05] * 9, t0=CYCLE)
    assert all(d == held for d in out)


def test_leaving_deadband_raises_demand():
    reg = Regulator(integral=45.0)
    out, t = run(reg, [21.0, 21.0])
    d = reg.update(t, 20.7, 21.0, None, S)
    assert d > out[-1]


def test_target_change_recomputes():
    reg = Regulator(integral=20.0)
    out, t = run(reg, [21.0, 21.0])
    d = reg.update(t, 21.0, 21.2, None, S)  # still within band of the new target, but changed
    assert d != out[-1]


def test_freeze_keeps_integral():
    reg = Regulator(integral=10.0)
    run(reg, [20.5] * 10, freeze=True)
    assert reg.integral == 10.0


def test_roundtrip():
    reg = Regulator(integral=12.5, demand=40.0)
    again = Regulator.from_dict(reg.to_dict())
    assert again.integral == 12.5 and again.demand == 40.0
