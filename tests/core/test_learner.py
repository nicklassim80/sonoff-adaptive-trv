"""specs/crack-point-learning: holds, evidence, bounds, cooldown, gating."""

from core.learner import (
    CAUSE_LEAK,
    CAUSE_NO_FLOW,
    CLOSED,
    EVENT_BOUND,
    EVENT_CHANGED,
    FLOW,
    INCONCLUSIVE,
    LEAK,
    NO_FLOW,
    Learner,
    LearnerSettings,
    Sample,
)

MIN = 60.0
HOUR = 3600.0
DAY = 24 * HOUR

ZERO_REST = LearnerSettings(resting_override_k=0.0)


def L0(expected: int = 21, crack: int | None = None) -> Learner:
    """Learner whose resting difference is fixed at 0 K (TRV reads like the room at rest)."""
    return Learner(expected, crack, ZERO_REST)


class Driver:
    """Feeds the learner one sample per minute."""

    def __init__(self, learner: Learner, t0: float = 0.0):
        self.l = learner
        self.t = t0
        self.events = []

    def run(
        self,
        minutes: int,
        applied: int,
        temp,  # float or callable(minute_index) -> float
        room: float = 20.0,
        target: float = 21.0,
        gate_ok: bool = True,
        heat_on: bool = True,
        offset: float = 0.0,
        closed: int | None = None,
    ):
        closed = self.l.crack - 1 if closed is None else closed
        for i in range(minutes + 1):
            raw = temp(i) if callable(temp) else temp
            s = Sample(self.t, applied, closed, raw, offset, room, target, gate_ok, heat_on=heat_on)
            self.events.extend(self.l.observe(s))
            if i < minutes:
                self.t += MIN
        return self

    def verdicts(self):
        return [e.data["result"] for e in self.events if e.kind == "hold_judged"]

    def changes(self):
        return [e.data for e in self.events if e.kind == EVENT_CHANGED]


def ramp(start: float, per_min: float):
    return lambda i: start + per_min * i


# ---- Flow detection at open positions


def test_flow_detected():
    d = Driver(L0(21))
    d.run(10, 20, 23.0, room=22.5)  # closed first, so 21 is entered from below
    d.run(30, 21, ramp(24.0, 1.4 / 30), room=22.5)  # cover starts within 2 K of room
    assert d.verdicts()[-1] == FLOW


def test_inconclusive_hold():
    d = Driver(L0(21))
    d.run(10, 20, 23.0, room=22.5)
    d.run(60, 21, ramp(24.0, 0.5 / 60), room=22.5)
    assert d.verdicts()[-1] == INCONCLUSIVE
    assert d.l.dead_count == 0 and d.l.leak_count == 0


def test_hold_entered_from_higher_opening_gives_no_evidence():
    d = Driver(L0(21))
    d.run(40, 22, 30.0)
    d.run(40, 21, 30.0)  # warm cover, no rise, but entered from above
    assert d.l.dead_count == 0


# ---- Leak detection at the closed position


def test_cover_still_warm_after_closing_no_judgement_yet():
    d = Driver(L0(21))
    d.run(45, 20, ramp(30.0, -0.05), room=21.0)
    assert d.verdicts() == []


def test_valve_leaks_when_closed():
    d = Driver(L0(21))
    d.run(121, 20, 24.5, room=21.0)
    assert d.verdicts() == [LEAK]
    assert d.l.leak_count == 1


def test_valve_truly_closed():
    d = Driver(L0(21))
    d.run(121, 20, 22.5, room=21.0)
    assert d.verdicts() == [CLOSED]
    assert d.l.leak_count == 0


def test_high_but_falling_waits_then_closed():
    d = Driver(L0(21))
    # Falls from 30 to ~22.6 over 3 h: still falling at 2 h -> no verdict; later within margin.
    d.run(180, 20, lambda i: max(22.6, 30.0 - 0.06 * i), room=21.0)
    assert d.verdicts() == [CLOSED]


# ---- Evidence -> crack changes


def leak_period(d: Driver, crack: int):
    d.run(130, crack - 1, 24.5, room=21.0)
    d.run(5, crack, 25.0)  # open a little to end the closed hold


def dead_period(d: Driver, crack: int):
    d.run(10, crack - 1, 22.0, room=20.4)
    d.run(61, crack, 22.0, room=20.4, target=21.0)


def test_three_leaks_lower_crack():
    d = Driver(L0(21))
    for _ in range(3):
        leak_period(d, 21)
    assert d.l.crack == 20
    assert d.changes()[-1]["cause"] == CAUSE_LEAK


def test_two_leaks_not_enough():
    d = Driver(L0(21))
    for _ in range(2):
        leak_period(d, 21)
    assert d.l.crack == 21


def test_three_dead_band_raise_crack():
    d = Driver(L0(21))
    for _ in range(3):
        dead_period(d, 21)
    assert d.verdicts().count(NO_FLOW) == 3
    assert d.l.crack == 22
    assert d.changes()[-1]["cause"] == CAUSE_NO_FLOW


def test_room_warm_no_dead_band_evidence():
    d = Driver(L0(21))
    d.run(10, 20, 22.0, room=21.3)
    d.run(61, 21, 22.0, room=21.3, target=21.0)
    assert d.verdicts()[-1] == NO_FLOW
    assert d.l.dead_count == 0


def test_mixed_evidence_resets():
    d = Driver(L0(21))
    leak_period(d, 21)
    assert d.l.leak_count == 1
    dead_period(d, 21)
    assert d.l.leak_count == 0 and d.l.dead_count == 1


def test_closed_verdict_breaks_leak_run():
    d = Driver(L0(21))
    leak_period(d, 21)
    leak_period(d, 21)
    d.run(130, 20, 22.0, room=21.0)  # truly closed
    d.run(5, 21, 22.0)
    leak_period(d, 21)
    assert d.l.crack == 21


# ---- Bounds and cooldown


def test_bound_reached():
    learner = L0(21, crack=24)
    d = Driver(learner)
    for _ in range(3):
        dead_period(d, 24)
    assert learner.crack == 24
    assert any(e.kind == EVENT_BOUND for e in d.events)
    assert learner.bound_reached


def test_cooldown_then_applied():
    learner = L0(21)
    learner.last_change_at = 0.0
    d = Driver(learner, t0=10 * HOUR - 3 * 136 * MIN)
    for _ in range(3):
        leak_period(d, 21)
    assert learner.crack == 21  # cooldown not over (~10 h since change)
    assert learner.leak_count == 3
    d.run(int((DAY - d.t) / MIN) + 2, 22, 25.0)  # wait above the crack point
    assert learner.crack == 20


def test_only_one_step_per_cooldown():
    d = Driver(L0(21))
    for _ in range(3):
        leak_period(d, 21)
    assert d.l.crack == 20
    for _ in range(3):
        leak_period(d, 20)
    assert d.l.crack == 20  # within 24 h of the last change


# ---- Gating


def test_gated_hold_discarded():
    d = Driver(L0(21))
    d.run(60, 20, 24.5, room=21.0)
    d.run(5, 20, 24.5, room=21.0, gate_ok=False)  # e.g. boiler off
    d.run(60, 20, 24.5, room=21.0)
    assert d.verdicts() == []  # restarted hold has not settled yet


def test_offset_change_discards_hold():
    d = Driver(L0(21))
    d.run(10, 20, 22.0)
    d.run(10, 21, 24.0, offset=0.0)
    d.run(25, 21, 26.0, offset=-2.0)
    assert FLOW not in d.verdicts()


# ---- Manual / expected / persistence


def test_manual_change_recorded_and_resets_evidence():
    learner = L0(21)
    learner.leak_count = 2
    event = learner.set_crack(22, 100.0, "manual")
    assert event.data["cause"] == "manual"
    assert learner.leak_count == 0
    assert learner.history[-1]["to"] == 22


def test_expected_change_recentres():
    learner = L0(21, crack=22)
    learner.set_expected(23, 0.0)
    assert learner.crack == 23
    assert learner.bounds == (20, 26)


def test_history_limited_to_10():
    learner = L0(21)
    for i in range(15):
        learner.set_crack(10 + (i % 2), float(i), "manual")
    assert len(learner.history) == 10


def test_roundtrip():
    learner = L0(21, crack=22)
    learner.leak_count = 1
    learner.set_crack(23, 5.0, "manual")
    again = Learner.from_dict(learner.to_dict(), LearnerSettings())
    assert again.crack == 23 and again.expected == 21
    assert again.history == learner.history


def test_warm_cover_at_start_no_flow_is_inconclusive():
    d = Driver(L0(21))
    d.run(10, 20, 28.0, room=20.4)  # cover still hot from earlier heating
    d.run(31, 21, ramp(28.0, -2.0 / 30), room=20.4)  # falling even if water flows
    assert d.verdicts()[-1] == INCONCLUSIVE
    assert d.l.dead_count == 0


def test_long_closed_period_judged_repeatedly():
    d = Driver(L0(21))
    d.run(3 * 121 + 5, 20, 24.5, room=21.0)  # one leak per settle period
    assert d.verdicts().count(LEAK) == 3
    assert d.l.crack == 20


def test_room_at_target_within_tolerance_counts():
    d = Driver(L0(21))
    d.run(10, 20, 22.0, room=21.1)
    d.run(61, 21, 22.0, room=21.1, target=21.0)
    assert d.l.dead_count == 1



# ---- No heat above the crack point


def test_slow_radiator_is_not_judged_after_30_minutes():
    """Measured 29 December 2026 (TV room left): the first rise came 34 min after the valve opened."""
    d = Driver(L0(21))
    d.run(10, 20, 21.0)
    d.run(45, 21, lambda i: 21.0 if i < 34 else 21.0 + 0.1 * (i - 33))
    assert d.verdicts() == [FLOW]


def test_cold_above_the_crack_point_raises_it():
    """Measured the same day (TV room right): 6 h at 22 % with crack point 20, and no heat."""
    d = Driver(L0(20))
    d.run(150, 22, 20.2, room=20.0, target=19.0)  # a room above its target doesn't matter here
    assert d.l.dead_count == 2 and d.l.crack == 20
    d.run(60, 22, 20.2, room=20.0, target=19.0)
    assert d.l.crack == 21 and d.changes()[-1]["cause"] == CAUSE_NO_FLOW


def test_one_step_a_day_when_still_cold():
    d = Driver(L0(20))
    d.run(20 * 60, 23, 20.2)
    assert d.l.crack == 21


def test_steady_heat_is_not_cold():
    d = Driver(L0(12))
    d.run(420, 14, 24.5, room=19.4)
    assert d.l.dead_count == 0
    d = Driver(Learner(12, settings=LearnerSettings(resting_override_k=5.0)))  # it always heats, so it rests high
    d.run(420, 14, 24.5, room=19.4)
    assert d.l.dead_count == 0


def test_no_evidence_when_the_heating_may_be_off():
    d = Driver(L0(20))
    d.run(600, 22, 20.2, heat_on=False)
    assert d.l.dead_count == 0


def test_warming_up_is_not_cold():
    d = Driver(L0(20))
    d.run(180, 22, ramp(18.0, 0.4 / 60), room=20.0)
    assert d.l.dead_count == 0


def test_heat_at_that_opening_takes_the_evidence_back():
    d = Driver(L0(20))
    d.run(125, 22, 20.2)
    assert d.l.dead_count == 2 and d.l.dead_at == 22
    d.run(61, 23, 24.0)  # heat further open agrees with it
    assert d.l.dead_count == 2
    d.run(61, 22, 24.0)
    assert d.l.dead_count == 0


def test_a_clear_rise_takes_the_evidence_back():
    """Measured the same day (bedroom): cold for an hour after airing, then 1.5 K up in the next."""
    d = Driver(L0(9))
    d.run(65, 11, 18.0, room=18.0)
    assert d.l.dead_count == 1
    d.run(60, 11, ramp(18.0, 1.5 / 60), room=18.0)
    assert d.l.dead_count == 0


def test_pause_or_missing_samples_start_the_watch_over():
    d = Driver(L0(20))
    d.run(50, 22, 20.2)
    d.run(5, 22, 20.2, gate_ok=False)
    d.run(50, 22, 20.2)
    d.t += HOUR
    d.run(50, 22, 20.2)
    assert d.l.dead_count == 0


def test_no_heat_evidence_survives_a_restart():
    d = Driver(L0(20))
    d.run(61, 22, 20.2)
    again = Learner.from_dict(d.l.to_dict(), ZERO_REST)
    assert (again.dead_count, again.dead_at) == (1, 22)


# ---- Resting difference per TRV


def cold_wall_closed(d: Driver, minutes: int, onboard: float, room: float = 21.0):
    d.run(minutes, 20, onboard, room=room)


def test_cold_wall_resting_difference_measured():
    d = Driver(Learner(21))  # no override: must measure
    cold_wall_closed(d, 4 * 60, 18.0)  # one sample every 30 min
    assert d.l.resting.measured == -3.0
    assert d.l.resting_value == -3.0


def test_heating_samples_do_not_raise_it():
    d = Driver(Learner(21))
    for _ in range(10):  # mostly heating (warm cover), a quarter of the time resting
        d.run(90, 22, 27.0, room=21.0)
        d.run(30, 20, 18.0, room=21.0)
    assert d.l.resting.measured == -3.0


def test_not_yet_measured_no_leak_judgement():
    d = Driver(Learner(21))
    cold_wall_closed(d, 85, 24.0)  # only 3 samples
    assert d.l.resting.measured is None
    assert LEAK not in d.verdicts()


def test_not_yet_measured_open_hold_inconclusive():
    d = Driver(Learner(21))
    d.run(10, 20, 21.0, room=21.0)
    d.run(31, 21, ramp(21.0, 1.5 / 30), room=21.0)
    assert d.verdicts()[-1] == INCONCLUSIVE


def test_leak_on_trv_that_normally_reads_colder():
    d = Driver(Learner(21, settings=LearnerSettings(resting_override_k=-3.0)))
    d.run(130, 20, 20.5, room=21.0)  # leak: 2.5 K above its normal 18.0
    assert d.verdicts()[-1] == LEAK


def test_cold_wall_truly_closed_is_not_a_leak():
    d = Driver(Learner(21, settings=LearnerSettings(resting_override_k=-3.0)))
    d.run(130, 20, 19.5, room=21.0)  # 1.5 K above normal: within the margin
    assert d.verdicts()[-1] == CLOSED


def test_cold_wall_leak_after_measuring():
    d = Driver(Learner(21))
    cold_wall_closed(d, 4 * 60, 18.0)  # learn -3.0
    d.run(5, 21, 18.0)
    d.run(130, 20, 21.5, room=21.0)  # 3.5 K above normal
    assert d.verdicts()[-1] == LEAK


def test_warm_leak_samples_do_not_raise_it():
    from core.resting import RestingDifference

    rd = RestingDifference()
    t = 0.0
    for _ in range(7 * 48 - 48):
        rd.add(t, -3.0)
        t += 1800
    for _ in range(48):
        rd.add(t, 0.5)
        t += 1800
    assert rd.measured == -3.0


def test_resting_window_and_spacing():
    from core.resting import RestingDifference

    rd = RestingDifference()
    assert rd.add(0, -1.0) is True
    assert rd.add(600, -2.0) is False  # within 30 min
    for i in range(1, 400):
        rd.add(i * 1800.0, -1.0)
    assert rd.samples[0][0] >= 399 * 1800 - 7 * 24 * 3600


def test_manual_override_wins():
    learner = Learner(21, settings=LearnerSettings(resting_override_k=-2.5))
    d = Driver(learner)
    cold_wall_closed(d, 4 * 60, 18.0)
    assert learner.resting.measured == -3.0
    assert learner.resting_value == -2.5


def test_gated_not_sampled():
    d = Driver(Learner(21))
    d.run(4 * 60, 20, 18.0, gate_ok=False)
    assert d.l.resting.samples == []


def test_resting_roundtrip():
    d = Driver(Learner(21))
    cold_wall_closed(d, 4 * 60, 18.0)
    again = Learner.from_dict(d.l.to_dict())
    assert again.resting.measured == -3.0


# ---- Calibration state


def test_recentre_sets_crack_bounds_and_calibrated():
    learner = Learner(21, settings=ZERO_REST, calibrated=False)
    learner.leak_count = 2
    event = learner.recentre(17, 5.0, "calibration")
    assert learner.calibrated and learner.crack == 17 and learner.bounds == (14, 20)
    assert event.data == {"at": 5.0, "from": 21, "to": 17, "cause": "calibration"}
    assert learner.leak_count == 0


def test_recentre_same_value_marks_calibrated_without_change():
    learner = Learner(21, settings=ZERO_REST, calibrated=False)
    assert learner.recentre(21, 5.0, "calibration") is None
    assert learner.calibrated and learner.history == []


def test_bound_reached_asks_for_new_search():
    learner = L0(21, crack=24)
    d = Driver(learner)
    for _ in range(3):
        dead_period(d, 24)
    assert not learner.calibrated


def test_calibrated_flag_persists_and_defaults_true_for_old_data():
    learner = Learner(21, settings=ZERO_REST, calibrated=False)
    assert not Learner.from_dict(learner.to_dict()).calibrated
    old = learner.to_dict()
    del old["calibrated"]
    assert Learner.from_dict(old).calibrated


def test_long_hold_keeps_one_slope_window_of_readings():
    lr = Learner(21, settings=LearnerSettings())
    for m in range(600):
        lr.observe(Sample(m * 60.0, 22, 20, 25.0 + m / 100, 0.0, 20.0, 21.0, True))
    temps = lr._hold.temps
    assert len(temps) == 31
    assert temps[0] == (569 * 60.0, 25.0 + 5.69)  # still the reading from 30 minutes ago
