"""Per-TRV runtime inside a room: mapping, calm stepping, limit, learning, calibration, exercise."""

from __future__ import annotations

import asyncio
import re
import logging
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import (
    BOOST_AHEAD_S,
    BOOST_ABOVE,
    BOOST_MARGIN_K,
    CALIBRATION_LIFT,
    LIFT_S,
    CONF_CALIBRATION,
    CONF_CLOSED_OFFSET,
    CONF_CLOSING,
    CONF_COOLDOWN_H,
    CONF_CRACK,
    CONF_DAILY_EXERCISE,
    CONF_EVIDENCE,
    CONF_EXERCISE_OUTDOOR_C,
    CONF_EXERCISE_TIME,
    CONF_FLOW_K,
    CONF_HEAT_SOURCE,
    CONF_HOLD_MIN,
    CONF_HYSTERESIS,
    CONF_LEAK_K,
    CONF_LIMIT,
    CONF_LIMIT_MARGIN,
    CONF_LIMIT_SETTLE_MIN,
    CONF_MIN_MOVE_MIN,
    CONF_NO_FLOW_K,
    CONF_OPEN_SPAN,
    CONF_OPENING,
    CONF_RANGE,
    CONF_RANGE_GAIN_K,
    CONF_RANGE_MAX,
    CONF_RECAL_DELAY_S,
    CONF_RESTING_OVERRIDE,
    CONF_RETRY_MIN,
    CONF_ROOM_TOL_K,
    CONF_SEARCH_MAX,
    CONF_SEARCH_START,
    CONF_SENSOR_SELECT,
    CONF_SETTLE_MIN,
    CONF_TRV,
    CONF_TRVS,
    DOMAIN,
    EVENT_CRACK_CHANGED,
    HEAT_SOURCE_ON_STATES,
    ISSUE_EXTERNAL,
    ISSUE_NO_FLOW,
    ISSUE_VALVE,
    TRV_PLAN_C,
    TRV_PLAN_RETRY_S,
    STATUS_BOUND,
    STATUS_CALIBRATING,
    STATUS_GATED,
    STATUS_IDLE,
    STATUS_LIMITING,
    STATUS_OBSERVING,
)
from .core.calibration import (
    REASON_NOT_CONFIRMED,
    RESULT_ABORTED,
    RESULT_CANCELLED,
    RESULT_FOUND,
    RESULT_NO_FLOW,
    Calibration,
    CalibrationSettings,
    REFUSE_ROOM_WARM,
    refuse_reason,
)
from .core.exercise import DAILY, STROKE, ExercisePlanner, ExerciseSettings
from .core.gating import LIMITING, GateInputs, gate
from .core.learner import CAUSE_CALIBRATION, CAUSE_MANUAL, EVENT_BOUND, EVENT_CHANGED, Learner, LearnerSettings, Sample
from .core.limiter import Limiter
from .core.mapping import (
    CAUSE_CALIBRATION as MOVE_CALIBRATION,
    CAUSE_EXERCISE,
    CAUSE_LIMIT,
    CAUSE_REGULATION,
    CAUSE_SETTING,
    Band,
    CalmStepper,
    MoveCounter,
    WriteGate,
    pair_reported,
    valve_pair,
)
from .core.onboard import OnboardReading
from .core.valverange import KEPT, NO_GAIN, STARTED, RangeSettings, ValveRange
from .discovery import discover, entity_name
from .saver import Saver

if TYPE_CHECKING:
    from .room import RoomController

_LOGGER = logging.getLogger(__name__)

AUTO_RETRY_NO_FLOW_S = 24 * 3600
AUTO_RETRY_ABORTED_S = 3600
RESUME_WAIT_S = 10 * 60  # after a restart, for Zigbee2MQTT to report the TRV again
HEAT_SEEN_K = 4.0  # another TRV this far above its room: the heating runs
RANGE_WARM_K = 2.0  # onboard at least this far above the room: the radiator really gets hot water


def _float(state: State | None, attribute: str | None = None) -> float | None:
    if state is None:
        return None
    raw = state.attributes.get(attribute) if attribute else state.state
    if raw in (None, STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def available(state: State | None) -> bool:
    return state is not None and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)


HAND_MANUAL = "manual"
HAND_OFF = "off"


def _low_plan(plan: str) -> str:
    """A day of the TRV's weekly plan ("00:00/16 07:00/19 …") with the same times and TRV_PLAN_C everywhere."""
    times = re.findall(r"\d\d:\d\d(?=/)", plan) or ["00:00", "04:00", "08:00", "12:00", "16:00", "20:00"]
    return " ".join(f"{time}/{TRV_PLAN_C}" for time in times)


def parse_time(value: str) -> tuple[int, int]:
    parts = str(value).split(":")
    return int(parts[0]), int(parts[1]) if len(parts) > 1 else 0


class TrvController:
    """Runtime for one TRV of a room. Driven by the room's tick and demand."""

    def __init__(self, room: RoomController, key: str, cfg: dict[str, Any]) -> None:
        self.room = room
        self.hass = room.hass
        self.key = key
        self.cfg = cfg
        self.trv: str = cfg[CONF_TRV]
        self.opening_entity: str = cfg[CONF_OPENING]
        self.closing_entity: str | None = cfg.get(CONF_CLOSING)
        self.calibration_entity: str | None = cfg.get(CONF_CALIBRATION)
        self.sensor_select_entity: str | None = cfg.get(CONF_SENSOR_SELECT)

        self._saver = Saver(self.hass, f"{DOMAIN}.{key}", self._as_dict)
        initial = cfg.get(CONF_CRACK)
        self.learner = Learner(
            int(initial) if initial is not None else int(self.opt(CONF_SEARCH_START)),
            settings=self._learner_settings(),
            calibrated=False,
            suggested=initial is not None,
        )
        self.limiter = Limiter()
        self.boost_limiter: Limiter | None = None  # only while a boost heats; what it learns ends with it
        self.stepper = CalmStepper()
        self.moves = MoveCounter()
        self.exercise = ExercisePlanner()
        self.range = ValveRange()
        self.write_gate = WriteGate(retry_interval_s=self.opt(CONF_RETRY_MIN) * 60)
        self.learning_on = True

        self.mapped: int | None = None
        self.applied: int | None = None
        self.moved_to: int | None = None  # the opening now, since when, and the onboard temperature then
        self.moved_at: float | None = None
        self.moved_temp: float | None = None
        self.reading = OnboardReading(None, 0.0, False)
        self.calibration: Calibration | None = None
        self.calibration_note: str | None = None
        self.calibration_auto = False
        self._resume_until: float | None = None  # a stored calibration waits for the TRV's states until then
        self.auto_retry_at: float | None = None
        self.recalibrating = False
        self.exercising: str | None = None
        self.exercise_note: str | None = None
        self.gate_reason: str | None = None
        self._was_limiting = False
        self._was_external = False
        self._last_sent: int | None = None
        self.hand: str | None = None  # manual or off, chosen on the TRV itself
        self._to_auto = True  # until the TRV has been in auto once
        self._mode_sent_at: float | None = None
        self.window_switch: str | None = None
        self._window_off_at: float | None = None
        self.lock_switch: str | None = None
        self._lock_sent_at: float | None = None
        self._unlock = False
        self.plan_entities: list[str] = []
        self.plan_low = False
        self._plan_sent_at: float | None = None

        self._unsubs: list[Callable[[], None]] = []
        self._listeners: list[Callable[[], None]] = []
        self._tasks: set[asyncio.Task] = set()
        self._lift_to: int | None = None  # open to this first, then down to the position
        self._lift_timer: Callable[[], None] | None = None  # the valve is up there now

    # ------------------------------------------------------------------ settings

    def opt(self, key: str) -> Any:
        return self.room.options[key]

    @property
    def limit(self) -> float:
        """This TRV's own onboard limit, else the one from the global settings."""
        own = self.cfg.get(CONF_LIMIT)
        return float(own if own is not None else self.opt(CONF_LIMIT))

    @property
    def name(self) -> str:
        return entity_name(self.hass, self.trv)

    def _learner_settings(self) -> LearnerSettings:
        o = self.room.options
        return LearnerSettings(
            hold_time_s=o[CONF_HOLD_MIN] * 60,
            settle_time_s=o[CONF_SETTLE_MIN] * 60,
            flow_threshold_k=o[CONF_FLOW_K],
            no_flow_threshold_k=o[CONF_NO_FLOW_K],
            leak_margin_k=o[CONF_LEAK_K],
            room_tolerance_k=o[CONF_ROOM_TOL_K],
            required_evidence=int(o[CONF_EVIDENCE]),
            cooldown_s=o[CONF_COOLDOWN_H] * 3600,
            learning_range=int(o[CONF_RANGE]),
            resting_override_k=o.get(CONF_RESTING_OVERRIDE),
        )

    def _calibration_settings(self) -> CalibrationSettings:
        o = self.room.options
        return CalibrationSettings(
            settle_time_s=o[CONF_SETTLE_MIN] * 60,
            hold_time_s=o[CONF_HOLD_MIN] * 60,
            flow_threshold_k=o[CONF_FLOW_K],
            learning_range=int(o[CONF_RANGE]),
            search_start=int(o[CONF_SEARCH_START]),
            search_max=int(o[CONF_SEARCH_MAX]),
        )

    def _exercise_settings(self) -> ExerciseSettings:
        hour, minute = parse_time(self.opt(CONF_EXERCISE_TIME))
        return ExerciseSettings(
            hour=hour,
            minute=minute,
            outdoor_threshold_c=float(self.opt(CONF_EXERCISE_OUTDOOR_C)),
            daily_on=bool(self.opt(CONF_DAILY_EXERCISE)),
        )

    @property
    def valve_range(self) -> int:
        """How far this TRV opens above its crack point: learned, set by hand, or the room's setting."""
        return self.range.current(int(self.opt(CONF_OPEN_SPAN)))

    @property
    def band(self) -> Band:
        return Band(self.learner.crack, int(self.opt(CONF_CLOSED_OFFSET)), self.valve_range)

    # ------------------------------------------------------------------ lifecycle

    async def async_start(self) -> None:
        stored = await self._saver.load()
        if stored:
            self.learner = Learner.from_dict(stored["learner"], self._learner_settings())
            self.limiter = Limiter.from_dict(stored.get("limiter"))
            self.stepper = CalmStepper.from_dict(stored.get("stepper"))
            self.moves = MoveCounter.from_dict(stored.get("moves"))
            self.exercise = ExercisePlanner.from_dict(stored.get("exercise"))
            self.range = ValveRange.from_dict(stored.get("range"))
            self.learning_on = bool(stored.get("learning_on", True))
            self.auto_retry_at = stored.get("auto_retry_at")
            self.calibration = Calibration.from_dict(stored.get("calibration"), self._calibration_settings())
            if self.calibration is not None:
                self.calibration_auto = bool(stored.get("calibration_auto"))
                self.calibration_note = "waiting for the TRV after a restart"
                self._resume_until = self._now() + RESUME_WAIT_S
            self.moved_to, self.moved_at, self.moved_temp = stored.get("moved") or (None, None, None)
            self.hand = stored.get("hand")
            self._to_auto = bool(stored.get("to_auto", True))
            self.plan_low = bool(stored.get("plan_low", False))
        tracked = [e for e in (self.trv, self.opening_entity, self.closing_entity, self.calibration_entity, self.sensor_select_entity) if e]
        self._unsubs.append(async_track_state_change_event(self.hass, tracked, self._on_state_event))
        self._unsubs.append(self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._on_ha_stop))
        found = discover(self.hass, self.trv)
        self.window_switch = found.open_window if found.open_window not in found.disabled else None
        self.lock_switch = found.child_lock
        self.plan_entities = found.weekly_plan
        self.read_onboard()

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._lift_timer is not None:  # don't leave the valve up there
            self._lift_timer()
            self._lift_timer = None
            if self.applied is not None:
                await self._send_pair(self.applied, CAUSE_REGULATION)
        for task in list(self._tasks):
            task.cancel()
        kept = [c.get(CONF_TRV) for c in self.room.entry.options.get(CONF_TRVS, [])]
        if self.trv in kept:
            await self._saver.save_now()
        else:  # removed from the room: forget its learning state
            await self._saver.remove()

    # ------------------------------------------------------------------ listeners

    @callback
    def add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)

        def remove() -> None:
            self._listeners.remove(update)

        return remove

    @callback
    def notify(self) -> None:
        for update in list(self._listeners):
            update()

    # ------------------------------------------------------------------ inputs from entities

    @callback
    def set_crack_manual(self, value: int) -> None:
        """A crack point set by hand counts as calibrated: learning re-centres on it."""
        if self.calibration is not None and self.calibration.active:
            self._end_calibration_now("cancelled: crack point set by hand")
        event = self.learner.recentre(int(value), self._now(), CAUSE_MANUAL)
        if event is not None:
            self._crack_changed(event.data)
        self._update_issue(ISSUE_NO_FLOW, False)
        self._save()
        self.evaluate(observe=False)

    @callback
    def set_learning(self, on: bool) -> None:
        self.learning_on = on
        if not on and self.calibration is not None and self.calibration.active:
            self._end_calibration_now("cancelled")
        self._save()
        self.evaluate(observe=False)

    @callback
    def set_range_manual(self, value: int) -> None:
        """A range set by hand is used exactly and turns automatic widening off."""
        self.range.set_manual(value)
        self._log(f"valve range set to {int(value)} %; automatic valve range off")
        self._range_changed()

    @callback
    def set_auto_range(self, on: bool) -> None:
        self.range.set_auto(on)
        self._range_changed()

    def _range_changed(self) -> None:
        self.stepper.index = None  # follow the new band right away
        self.room.heat_output_changed()
        self._save()
        self.evaluate(observe=False)

    @callback
    def set_limit(self, value: float) -> None:
        self.room.set_trv_limit(self, float(value))
        self.evaluate(observe=False)

    @callback
    def press_calibrate(self) -> None:
        if self.calibration is not None and self.calibration.active:
            self._end_calibration_now("cancelled")
            if not self.learner.calibrated:
                self.auto_retry_at = self._now() + AUTO_RETRY_NO_FLOW_S
                self._save()
            self.evaluate(observe=False)
            return
        # A warm room only stops an automatic start: the valve closes to cool first, and the target is not used after that.
        reason = refuse_reason(self.room.room_temperature, self.room.target)
        if reason == REFUSE_ROOM_WARM:
            reason = None
        if self.room.window.open:
            reason = "open window"
        if self.room.boosting:
            reason = "boost running"
        if self.hand is not None:
            reason = "the TRV is not in auto"
        if reason is not None:
            self.calibration_note = f"not started: {reason}"
            self._log(f"calibration not started: {reason}")
            self.notify()
            return
        self._start_calibration(auto=False)
        self.evaluate(observe=False)

    @callback
    def press_recalibrate(self) -> None:
        if self.recalibrating or self.exercising or self._lift_timer is not None or self.hand is not None:
            return
        self._spawn(self._recalibrate())

    # ------------------------------------------------------------------ events

    @callback
    def _on_state_event(self, event: Event) -> None:
        before = self.reading
        self.read_onboard()
        if event.data.get("entity_id") == self.trv:
            old, new = event.data.get("old_state"), event.data.get("new_state")
            self.follow_mode()
            if self.hand is None and self.reading == before and available(old) == available(new):
                return  # setpoint, battery and the like: nothing for the valve
        self.evaluate(observe=False)

    # ------------------------------------------------------------------ core loop

    def _now(self) -> float:
        return dt_util.utcnow().timestamp()

    @property
    def busy(self) -> bool:
        """Calibrating, searching, recalibrating or exercising (exercise is postponed then)."""
        return (
            (self.calibration is not None and self.calibration.active)
            or self.recalibrating
            or self.exercising is not None
        )

    @property
    def trv_available(self) -> bool:
        return available(self.hass.states.get(self.opening_entity))

    def read_onboard(self) -> None:
        trv = self.hass.states.get(self.trv)
        reported = _float(trv, "current_temperature") if available(trv) else None
        offset = _float(self.hass.states.get(self.calibration_entity)) if self.calibration_entity else None
        select = self.hass.states.get(self.sensor_select_entity) if self.sensor_select_entity else None
        before = self.reading.offset
        self.reading = OnboardReading.from_states(reported, offset, select.state if select else None)
        if self.reading.offset != before and self.calibration is not None:
            self.calibration.restart_rise()
        self._update_issue(ISSUE_EXTERNAL, self.reading.external)
        if self.reading.external != self._was_external:
            self._was_external = self.reading.external
            self._log(
                "learning paused: the TRV uses an external temperature sensor"
                if self.reading.external
                else "learning resumed: the TRV uses its internal sensor again"
            )

    def _heat_source_on(self) -> bool | None:
        entity = self.room.options.get(CONF_HEAT_SOURCE)
        if not entity:
            return None
        st = self.hass.states.get(entity)
        if not available(st):
            return False
        assert st is not None
        return st.state.lower() in HEAT_SOURCE_ON_STATES

    def _heating_seen(self) -> bool:
        """Hot water runs in the house: the heat source says so, else another TRV is clearly hot."""
        return self._heat_source_on() is True or any(
            trv is not self
            and trv.reading.usable
            and room.room_temperature is not None
            and trv.reading.raw - room.room_temperature >= HEAT_SEEN_K
            for room in self.room.home.rooms
            for trv in room.trvs.values()
        )

    @property
    def cap(self) -> int | None:
        limiter = self.boost_limiter if self.room.boost_heating else self.limiter
        return None if limiter is None else limiter.cap(self.band)

    @property
    def limited(self) -> bool:
        return self.mapped is not None and self.applied is not None and self.applied < self.mapped

    def _start_calibration(self, auto: bool) -> None:
        self.room.calibration_started(self)
        centre = self.learner.crack if self.learner.calibrated or self.learner.suggested else None
        self.calibration = Calibration(centre, self._now(), self._calibration_settings())
        self.calibration_auto = auto
        self.calibration_note = "running"
        self._resume_until = None
        self._save()
        kind = "searching for the crack point" if self.calibration.search else "checking the crack point"
        self._log(
            f"{'automatic ' if auto else ''}calibration started ({kind}): valve closed to cool, then "
            f"{self.calibration.start_opening} % and up until water flows, at most {self.calibration.max_opening} %"
        )
        self.learner.restart_hold()

    def _end_calibration_now(self, note: str) -> None:
        assert self.calibration is not None
        self.calibration.cancel()
        self.calibration = None
        self.calibration_note = note
        self._save()
        self._log(f"calibration {note}")

    @callback
    def window_opened(self) -> None:
        """A cold draught would spoil the measurement. An automatic one starts again after the pause."""
        if self.calibration is not None and self.calibration.active:
            self._end_calibration_now("stopped: open window")

    def _maybe_auto_calibrate(self, now: float) -> None:
        room, target = self.room.room_temperature, self.room.target
        if (
            self.learner.calibrated
            or not self.learning_on
            or self.recalibrating
            or self.exercising
            or (self.calibration is not None and self.calibration.active)
            or (self.auto_retry_at is not None and now < self.auto_retry_at)
            or not self.room.heating
            or self.room.window.open
            or self.room.boosting  # it would close the valve
            or not self.reading.usable
            or self._heat_source_on() is False
            or refuse_reason(room, target) is not None
        ):
            return
        self.auto_retry_at = None
        self._start_calibration(auto=True)

    def _resume_calibration(self, now: float, raw: float | None) -> bool:
        """Go on with a calibration from before a restart; False while the TRV's states are not back."""
        assert self.calibration is not None and self._resume_until is not None
        if (raw is None or not self.trv_available) and now < self._resume_until:
            return False
        self._resume_until = None
        self.calibration_note = "running"
        opening = self.calibration.opening
        if self.calibration.resume(now):
            self._log(f"calibration goes on after the restart at {opening} %")
        else:
            self._log(
                "calibration goes on after a long restart: valve closed to cool, "
                f"then from {self.calibration.start_opening} %"
            )
        self._save()
        return True

    @callback
    def evaluate(self, observe: bool) -> None:
        """Run one step. `observe` once per minute (room tick): learning and calibration advance."""
        if self.recalibrating or self.exercising:
            self.notify()
            return
        now = self._now()
        band = self.band
        raw = self.reading.raw if self.reading.usable else None
        room, target, heating = self.room.room_temperature, self.room.target, self.room.heating and not self.room.window.open

        if observe:
            self._keep_window_detection_off(now)
            self._keep_plan_low(now)
            self.keep_child_lock(now)
        if self.hand is not None:
            self._run_by_hand(now)
            return
        self._maybe_auto_calibrate(now)  # at once, so a new TRV closes without opening first

        if self.calibration is not None and self.calibration.active:
            if self._resume_until is not None and not self._resume_calibration(now, raw):
                self.mapped = self.applied = self.calibration.opening
                self.notify()
                return
            if observe:
                step = (self.calibration.phase, self.calibration.opening, self.calibration.start_opening)
                start = self.calibration.start_opening
                waited = self.calibration.waiting_since is not None
                before = self.calibration.step_start_temp
                lows = self.calibration.lows
                in_place = self._valve_at(self.calibration.opening)
                outcome = self.calibration.tick(now, raw, self.limit, in_place, room)
                waiting = outcome is None and self.calibration.waiting_since is not None
                if waiting != waited and outcome is None:
                    self.calibration_note = (
                        f"waiting for the TRV to confirm {self.calibration.opening} %" if waiting else "running"
                    )
                if in_place:
                    self._update_issue(ISSUE_VALVE, False)
                if self.calibration.start_opening < start:
                    self._log(
                        f"water already flows at {start} %: valve closed to cool, "
                        f"then again from {self.calibration.start_opening} %"
                    )
                if outcome is not None:
                    if outcome.crack == step[1] and lows:
                        self._log(f"water flows at {step[1]} % (onboard {min(lows):.1f} → {raw:.1f} °C)")
                    self._finish_calibration(outcome)
                elif step != (self.calibration.phase, self.calibration.opening, self.calibration.start_opening):
                    if self.calibration.opening > step[1]:
                        why = f"no flow at {step[1]} %" if step[1] else "the radiator has cooled"
                        change = f"{raw:.1f}" if before is None else f"{before:.1f} → {raw:.1f}"
                        self._log(f"{why} (onboard {change} °C): valve opens to {self._top_of_step()} %, then back to {self.calibration.opening} %")
                    self._save()
            if self.calibration is not None and self.calibration.active:
                self.mapped = self.applied = self.calibration.opening
                self._write(self.applied, now, MOVE_CALIBRATION)
                self.notify()
                return
            band = self.band

        demand = self.room.demand
        if demand is None:
            self.mapped = None
            self.notify()
            return

        cause = self.room.demand_cause
        bypass = cause != CAUSE_REGULATION or self.stepper.index is None
        self.mapped = self.stepper.update(
            demand,
            band,
            now,
            float(self.opt(CONF_HYSTERESIS)),
            float(self.opt(CONF_MIN_MOVE_MIN)) * 60,
            bypass=bypass,
        )
        if self.room.others_calibrating(self):  # as little heat as possible while they measure
            self.mapped = min(self.mapped, band.crack_clamped)
        margin = float(self.opt(CONF_LIMIT_MARGIN))
        settle_s = float(self.opt(CONF_LIMIT_SETTLE_MIN)) * 60
        if self.room.boost_heating:  # closer to the onboard limit than usual, but not past it
            if self.boost_limiter is None:
                self.boost_limiter = Limiter(ahead_s=BOOST_AHEAD_S, trend=self.limiter.trend)
            self.mapped = min(100, max(band.crack + BOOST_ABOVE, band.full))
            self.limiter.suspend(now, raw)
            applied = self.boost_limiter.update(now, raw, self.limit, BOOST_MARGIN_K, settle_s, self.mapped, band)
        else:
            self.boost_limiter = None
            applied = self.limiter.update(now, raw, self.limit, margin, settle_s, self.mapped, band)
        if self.limiter.too_hot is not None:
            self._too_hot(self.limiter.too_hot, now, band, raw)
        limiting = applied < self.mapped
        move_cause = CAUSE_LIMIT if limiting and applied != self.applied else cause
        self.applied = applied
        if limiting != self._was_limiting:
            self._was_limiting = limiting
            raw_text = f"{raw:.1f} °C" if raw is not None else "unknown"
            self._log(
                f"limiting started: onboard {raw_text}, limit {self.limit:.1f} °C, valve capped at {self.applied} %"
                if limiting
                else f"limiting released: onboard {raw_text}"
            )
        if observe and self._range_tick(now, demand, raw, band, limiting):
            self.evaluate(observe=False)
            return
        if self.applied >= band.full:
            self.exercise.at_top(now)

        ok, reason = gate(
            GateInputs(
                learning_on=self.learning_on,
                thermostat_heating=heating,
                room=room,
                target=target,
                raw=self.reading.raw,
                external_sensor=self.reading.external,
                limiting=limiting,
                heat_source_on=self._heat_source_on(),
                calibrating=False,
                recalibrating=False,
                calibrated=self.learner.calibrated,
            )
        )
        self.gate_reason = reason
        if observe:
            sample = Sample(now, self.applied, band.closed, raw, self.reading.offset, room, target, ok, reason, self._heating_seen())
            for event in self.learner.observe(sample):
                if event.kind == EVENT_CHANGED:
                    self._crack_changed(event.data)
                elif event.kind == EVENT_BOUND:
                    self._log(
                        f"learning bound reached: wanted crack point {event.data['wanted']}; "
                        "searching for the crack point again"
                    )
            if self.learner.crack != band.crack:
                self.evaluate(observe=False)
                return
            self._saver.routine()
        self._write(self.applied, now, move_cause)
        self.notify()

    def _range_settings(self) -> RangeSettings:
        return RangeSettings(
            hold_time_s=float(self.opt(CONF_HOLD_MIN)) * 60,
            gain_k=float(self.opt(CONF_RANGE_GAIN_K)),
            max_span=min(int(self.opt(CONF_RANGE_MAX)), 100 - self.learner.crack),
        )

    def _too_hot(self, opening: int, now: float, band: Band, raw: float | None) -> None:
        """The limiter found an opening that heats the TRV to its limit, or is about to."""
        self._log(f"{opening} % is too hot (onboard {raw:.1f} °C, limit {self.limit:.1f} °C): at most {self.limiter.ceiling} %")
        allowed = (self.limiter.ceiling or 0) - band.crack_clamped
        if self.range.too_hot(now, allowed, int(self.opt(CONF_OPEN_SPAN)), self._range_settings()):
            self._log(f"valve range back to {self.valve_range} %")
            self.room.heat_output_changed()
        self._save()

    def _range_tick(self, now: float, demand: float, raw: float | None, band: Band, limiting: bool) -> bool:
        """Widen the valve range by trial at full demand; True when the band in use changed."""
        room = self.room.room_temperature
        eligible = (
            demand >= 100.0
            and self.room.heating
            and self.learner.calibrated
            and self.trv_available
            and not limiting
            and self.applied == band.full
            and raw is not None
            and room is not None
            and raw - room >= RANGE_WARM_K
            and (self.range.trial is not None or raw < self.limit - float(self.opt(CONF_LIMIT_MARGIN)))
            and self._heat_source_on() is not False
        )
        settings = self._range_settings()
        before = band.open_span
        event = self.range.tick(now, raw, eligible, int(self.opt(CONF_OPEN_SPAN)), settings)
        if event is None:
            return False
        if event == STARTED:
            self.stepper.index = self.valve_range
            self.stepper.last_move_at = now
            self._log(f"valve range: trying {self.valve_range} % instead of {before} %")
        elif event == KEPT:
            self._log(f"valve range widened to {self.valve_range} %: the radiator got warmer")
            self.room.heat_output_changed()
        elif event == NO_GAIN:
            self._log(f"valve range stays {self.valve_range} %: opening further gave no more heat")
        else:
            self._log(f"valve range trial stopped: back to {self.valve_range} %")
        self._save()
        return self.valve_range != before

    def _top_of_step(self) -> int:
        assert self.calibration is not None
        return min(100, self.calibration.opening + CALIBRATION_LIFT)

    def _finish_calibration(self, outcome) -> None:
        assert self.calibration is not None
        self.calibration = None
        now = self._now()
        if outcome.result == RESULT_FOUND and outcome.crack is not None:
            self.calibration_note = f"found crack point {outcome.crack}"
            event = self.learner.recentre(outcome.crack, now, CAUSE_CALIBRATION)
            if event is not None:
                self._crack_changed(event.data)
            self.auto_retry_at = None
            self._update_issue(ISSUE_NO_FLOW, False)
        elif outcome.result == RESULT_NO_FLOW:
            self.calibration_note = "no flow found"
            self.learner.calibrated = self.learner.suggested = False
            self.auto_retry_at = now + AUTO_RETRY_NO_FLOW_S
            self._update_issue(ISSUE_NO_FLOW, True)
        else:
            self.calibration_note = outcome.reason or outcome.result
            if outcome.reason == REASON_NOT_CONFIRMED:
                self._update_issue(ISSUE_VALVE, True)
            if outcome.result == RESULT_ABORTED:
                self.auto_retry_at = now + AUTO_RETRY_ABORTED_S
            elif outcome.result == RESULT_CANCELLED:
                self.auto_retry_at = now + AUTO_RETRY_NO_FLOW_S
        self._log(f"calibration finished: {self.calibration_note}")
        self.learner.restart_hold()
        self._save()
        if outcome.result == RESULT_FOUND:
            self.room.calibration_found(self)

    def _crack_changed(self, data: dict[str, Any]) -> None:
        self.hass.bus.async_fire(EVENT_CRACK_CHANGED, {"room": self.room.entry.entry_id, "trv": self.trv, **data})
        self._log(f"crack point {data['from']} → {data['to']} ({data['cause']})")
        self._save()

    def _log(self, message: str) -> None:
        self.room.log(message, source=self.name, trv=self)

    @property
    def log_entity_id(self) -> str:
        """Where log lines show: our own device page with the crack point, else (sensor removed) the TRV's."""
        own = er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{self.key}_learning_status")
        return own or self.trv

    # ------------------------------------------------------------------ exercise

    @callback
    def exercise_tick(self, local, outdoor: float | None) -> str | None:
        """Called every minute by the room; returns the kind of exercise started, if any."""
        now = self._now()
        busy = self.busy or self._lift_timer is not None or self.hand is not None or self.room.window.open or not self.trv_available or not self.room.exercise_slot_free(self)
        kind = self.exercise.due(local, now, outdoor, self._exercise_settings(), busy)
        if kind is None:
            self.exercise_note = self._exercise_note()
            return None
        self.room.exercise_started(self)
        self._spawn(self._run_exercise(kind))
        return kind

    def _exercise_note(self) -> str | None:
        if self.exercise.skipped_month:
            return f"full stroke skipped in {self.exercise.skipped_month}: not below the outdoor threshold"
        if self.exercise.postponed:
            return f"{self.exercise.postponed} postponed: TRV busy or unavailable"
        return None

    async def _run_exercise(self, kind: str) -> None:
        self.exercising = kind
        self.learner.restart_hold()
        self.notify()
        delay = float(self.opt(CONF_RECAL_DELAY_S))
        before = self.applied if self.applied is not None else self.band.closed
        try:
            if kind == STROKE:
                await self._send_pair(100, CAUSE_EXERCISE)
                await asyncio.sleep(delay)
                await self._send_pair(0, CAUSE_EXERCISE)
                self._log("monthly full stroke (100 % → 0 %)")
                self.room.preheat_invalidate()
                await asyncio.sleep(delay)  # time to close all the way
                if self.band.closed < before < self.band.full:
                    await self._send_pair(self.band.full, CAUSE_EXERCISE)
                    await asyncio.sleep(LIFT_S)
            else:
                top = self.band.full
                cap = self.cap
                if cap is not None:
                    top = min(top, cap)
                await self._send_pair(top, CAUSE_EXERCISE)
                await asyncio.sleep(LIFT_S)
                self._log(f"daily move to the top of the band ({top} %) and back to {before} %")
            await self._send_pair(before, CAUSE_EXERCISE)
            self.exercise.done(kind, self._now())
        finally:
            self.exercising = None
            self.write_gate.reset()
            self.learner.restart_hold()
            self.room.exercise_ended(self)
            self._save()
            self.evaluate(observe=False)

    # ------------------------------------------------------------------ the TRV's own mode: auto, manual, off

    @callback
    def follow_mode(self) -> None:
        """Auto is normal operation. Manual and off are chosen on the TRV and last until it is in auto again.

        A temperature must never be written: that switches the TRV to manual.
        """
        st = self.hass.states.get(self.trv)
        if not available(st):
            return
        assert st is not None
        if "auto" not in (st.attributes.get("hvac_modes") or ("auto",)):
            return
        if self._to_auto:
            if st.state == "auto":
                self._to_auto = False
                self._save()
            else:
                self._send_auto()
            return
        hand = {"auto": None, "off": HAND_OFF}.get(st.state, HAND_MANUAL)
        if hand == self.hand:
            return
        before, self.hand = self.hand, hand
        if hand is not None and self.calibration is not None and self.calibration.active:
            self._end_calibration_now("stopped: the TRV is not in auto")
        self.learner.restart_hold()
        self.stepper.index = None
        self._save()
        if hand == HAND_MANUAL:
            self._log("manual on the TRV: it follows its own temperature sensor and knob until it is in auto again")
        elif hand is None:
            self._log("back in auto: the room controls the valve again")
        self.room.trv_mode_changed(self, before)

    @callback
    def return_to_auto(self) -> None:
        self.hand = None
        self._to_auto = True
        self._mode_sent_at = None
        self.stepper.index = None
        self._save()
        self._send_auto()

    def _send_auto(self) -> None:
        now = self._now()
        if self._mode_sent_at is None or now - self._mode_sent_at >= float(self.opt(CONF_RETRY_MIN)) * 60:
            self._mode_sent_at = now
            self._spawn(self._call("climate", "set_hvac_mode", {"entity_id": self.trv, "hvac_mode": "auto"}))

    def _keep_plan_low(self, now: float) -> None:
        """In auto the TRV would open by itself below the temperatures of its own weekly plan."""
        if self._to_auto or self.hand is not None or len(self.plan_entities) != 7:
            return
        states = [self.hass.states.get(e) for e in self.plan_entities]
        trv = _float(self.hass.states.get(self.trv), "temperature")
        if trv is None or any(st is None or st.state == "unavailable" for st in states):
            return  # not known now: keep what was found last
        todo = {st.entity_id: _low_plan(st.state) for st in states if st is not None and st.state != _low_plan(st.state)}
        self.plan_low = not todo and trv <= TRV_PLAN_C
        if not todo or (self._plan_sent_at is not None and now - self._plan_sent_at < TRV_PLAN_RETRY_S):
            return
        if self._plan_sent_at is None:
            self._log(f"the TRV's own weekly plan set to {TRV_PLAN_C} °C, so it doesn't open by itself in auto")
        self._plan_sent_at = now
        self._spawn(self._send_plan(todo))

    async def _send_plan(self, todo: dict[str, str]) -> None:
        for entity_id, value in todo.items():
            await self._call("text", "set_value", {"entity_id": entity_id, "value": value})

    def _run_by_hand(self, now: float) -> None:
        """The TRV's own thermostat opens to the top of the band or closes; only an open window keeps it closed."""
        st = self.hass.states.get(self.trv)
        heating = self.hand == HAND_MANUAL and st is not None and st.attributes.get("hvac_action") == "heating"
        self.mapped = None
        self.applied = self._pair(0)[0] if heating else 0
        self.gate_reason = f"{self.hand} on the TRV"
        self._was_limiting = False
        self._write(self.applied, now, CAUSE_SETTING)
        self.notify()

    def _pair(self, opening: int) -> tuple[int, int]:
        """Opening and closing degree for a valve at `opening`.

        The TRV goes to its opening degree while it calls for heat and to 100 - closing degree while it doesn't.
        In auto with the low weekly plan it never calls, so the closing degree alone places the valve. The opening
        degree is then free for manual mode: turned up by hand, the TRV heats even without Home Assistant.
        """
        by_hand = self.band.full
        if self.closing_entity is None:
            return valve_pair(opening if self.hand is None else by_hand)
        if self.hand is not None:
            return (0 if self.room.window.open else by_hand), 100
        if self.plan_low and not self._to_auto:
            return by_hand, valve_pair(opening)[1]
        return valve_pair(opening)

    # ------------------------------------------------------------------ child lock

    @callback
    def child_lock_changed(self) -> None:
        self._unlock = not self.room.child_lock
        self._lock_sent_at = None
        self.keep_child_lock(self._now())

    def keep_child_lock(self, now: float) -> None:
        """Lock again when someone unlocked it on the TRV. Without the room's lock, the TRV's own is left alone."""
        st = self.hass.states.get(self.lock_switch) if self.lock_switch else None
        if not available(st) or not (self.room.child_lock or self._unlock):
            return
        assert st is not None
        want = "on" if self.room.child_lock else "off"
        if st.state == want:
            self._unlock = False
            self._lock_sent_at = None
            return
        if self._lock_sent_at is not None and now - self._lock_sent_at < float(self.opt(CONF_RETRY_MIN)) * 60:
            return
        self._lock_sent_at = now
        self._spawn(self._call("switch", f"turn_{want}", {"entity_id": self.lock_switch}))

    # ------------------------------------------------------------------ writing the TRV

    def _spawn(self, coro) -> None:
        task = self.hass.async_create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception:  # noqa: BLE001 - a TRV write failing must not stop the room
            _LOGGER.debug("%s.%s failed for %s", domain, service, self.trv, exc_info=True)

    def _valve_at(self, opening: int) -> bool:
        """The TRV reports this opening, so the write has arrived."""
        closing = _float(self.hass.states.get(self.closing_entity)) if self.closing_entity else None
        return pair_reported(self._pair(opening), _float(self.hass.states.get(self.opening_entity)), closing)

    def _keep_window_detection_off(self, now: float) -> None:
        """The TRV would take a cooling radiator for an open window and close the valve by itself."""
        st = self.hass.states.get(self.window_switch) if self.window_switch else None
        if st is None or st.state != "on":
            return
        if self._window_off_at is not None and now - self._window_off_at < float(self.opt(CONF_RETRY_MIN)) * 60:
            return
        if self._window_off_at is None:
            self._log("the TRV's open window detection turned off")
        self._window_off_at = now
        self._spawn(self._call("switch", "turn_off", {"entity_id": self.window_switch}))

    def _write(self, opening: int | None, now: float, cause: str) -> None:
        if opening is not None and opening != self.moved_to:
            self._lift_to = self._lift(self.moved_to, opening, cause)
            self.moved_to, self.moved_at, self.moved_temp = opening, now, self.reading.raw
            self._save()
        if opening is None or self._lift_timer is not None:  # lifted: `_lower` goes to the newest opening
            return
        op_state = self.hass.states.get(self.opening_entity)
        if not available(op_state):
            return
        reported_open = _float(op_state)
        reported_close = _float(self.hass.states.get(self.closing_entity)) if self.closing_entity else None
        if not self.write_gate.should_write(self._pair(opening), reported_open, reported_close, now):
            self._lift_to = None
            return
        top, self._lift_to = self._lift_to, None
        if top is not None and self.hand is None:
            self._lift_timer = async_call_later(self.hass, LIFT_S, partial(self._lower, cause))
            self._spawn(self._send_pair(top, cause))
            return
        self.write_gate.mark_written(self._pair(opening), now)
        self._spawn(self._send_pair(opening, cause))

    def _lift(self, before: int | None, opening: int, cause: str) -> int | None:
        """How far to open first on the way up, so a sticky pin comes loose and the position is reached from above.

        Out of the closed position: to the top of the band. In a calibration: `CALIBRATION_LIFT` above every step up.
        """
        if before is None or opening <= before:
            return None
        if cause == MOVE_CALIBRATION:
            return min(100, opening + CALIBRATION_LIFT)
        band = self.band
        return band.full if before <= band.closed < opening < band.full else None

    @callback
    def _lower(self, cause: str, _now: Any = None) -> None:
        self._lift_timer = None
        if self.applied is None or self.recalibrating or self.exercising:
            return  # those place the valve themselves
        self.write_gate.mark_written(self._pair(self.applied), self._now())
        self._spawn(self._send_pair(self.applied, cause))

    def _count(self, opening: int, cause: str) -> None:
        if opening != self._last_sent:
            self._last_sent = opening
            self.moves.record(dt_util.now().date().isoformat(), cause)

    async def _send_pair(self, opening: int, cause: str = CAUSE_REGULATION) -> None:
        self._count(opening, cause)
        open_value, close_value = self._pair(opening)
        if open_value == opening or _float(self.hass.states.get(self.opening_entity)) != open_value:
            await self._call("number", "set_value", {"entity_id": self.opening_entity, "value": open_value})
        if self.closing_entity:
            await self._call("number", "set_value", {"entity_id": self.closing_entity, "value": close_value})

    async def _recalibrate(self) -> None:
        self.recalibrating = True
        self.notify()
        try:
            await self._send_pair(100, MOVE_CALIBRATION)
            await asyncio.sleep(float(self.opt(CONF_RECAL_DELAY_S)))
            await self._send_pair(0, MOVE_CALIBRATION)
            await asyncio.sleep(float(self.opt(CONF_RECAL_DELAY_S)))  # time to close all the way
            self._log("valve recalibrated (100 % → 0 %)")
            self.moved_to = 0  # so the way back up is a lift
        finally:
            self.recalibrating = False
            self.write_gate.reset()
            self.stepper.last_move_at = None
            self.learner.reset_evidence()
            self.learner.restart_hold()
            self._save()
            self.evaluate(observe=False)

    # ------------------------------------------------------------------ status & storage

    @property
    def status(self) -> str:
        if self.calibration is not None and self.calibration.active:
            return STATUS_CALIBRATING
        if not self.learning_on:
            return STATUS_IDLE
        if self.recalibrating or self.exercising or self.reading.external:
            return STATUS_GATED
        if self.gate_reason == LIMITING:
            return STATUS_LIMITING
        if self.gate_reason is not None:
            return STATUS_GATED
        if self.learner.bound_reached:
            return STATUS_BOUND
        return STATUS_OBSERVING

    @property
    def searching(self) -> bool:
        return self.calibration is not None and self.calibration.active and self.calibration.search

    def status_attributes(self) -> dict[str, Any]:
        def ts(value: float | None) -> str | None:
            return dt_util.utc_from_timestamp(value).isoformat() if value else None

        last_hold = dict(self.learner.last_hold) if self.learner.last_hold else None
        if last_hold:
            last_hold["at"] = ts(last_hold.get("at"))
        return {
            "reason": "exercise running" if self.exercising else ("recalibrating" if self.recalibrating else self.gate_reason),
            "leak_evidence": self.learner.leak_count,
            "no_flow_evidence": self.learner.dead_count,
            "last_hold": last_hold,
            "last_change": ts(self.learner.last_change_at),
            "history": [{**h, "at": ts(h.get("at"))} for h in self.learner.history],
            "calibrated": self.learner.calibrated,
            "learning_centre": self.learner.expected,
            "learning_bounds": list(self.learner.bounds),
            "resting_difference": self.learner.resting_value,
            "resting_samples": len(self.learner.resting.samples),
            "calibration": self.calibration_note,
            "calibration_kind": (
                None
                if self.calibration is None
                else ("search" if self.calibration.search else "check") + (" (automatic)" if self.calibration_auto else "")
            ),
            "next_automatic_calibration": ts(self.auto_retry_at) if not self.learner.calibrated else None,
            "calibration_opening": self.calibration.opening if self.calibration else None,
            "mapped_opening": self.mapped,
            "valve_range": self.valve_range,
            "valve_range_trial": self.range.trial is not None,
            "next_valve_range_trial": ts(self.range.next_trial_at),
            "cap": self.cap,
            "valve_moves": self.moves.summary(dt_util.now().date().isoformat()),
            "last_full_stroke": ts(self.exercise.last_stroke_at),
            "last_daily_move": ts(self.exercise.last_daily_at),
            "exercise": self.exercise_note,
        }

    def log_line(self) -> dict[str, Any]:
        return {
            "trv": self.name,
            "crack": self.learner.crack,
            "range": self.valve_range,
            "mapped": self.mapped,
            "applied": self.applied,
            "onboard": None if self.reading.raw is None else round(self.reading.raw, 1),
            "cap": self.cap,
            "status": self.status,
        }

    def diagnostics(self) -> dict[str, Any]:
        return {"trv": self.trv, "key": self.key, **self._as_dict(), "status": self.status}

    def _as_dict(self) -> dict[str, Any]:
        return {
            "learner": self.learner.to_dict(),
            "limiter": self.limiter.to_dict(),
            "stepper": self.stepper.to_dict(),
            "moves": self.moves.to_dict(),
            "exercise": self.exercise.to_dict(),
            "range": self.range.to_dict(),
            "learning_on": self.learning_on,
            "auto_retry_at": self.auto_retry_at,
            "calibration": self.calibration.to_dict() if self.calibration and self.calibration.active else None,
            "calibration_auto": self.calibration_auto,
            "hand": self.hand,
            "to_auto": self._to_auto,
            "plan_low": self.plan_low,
            "moved": [self.moved_to, self.moved_at, self.moved_temp],
        }

    @callback
    def _on_ha_stop(self, _event: Event) -> None:
        """Store when the calibration last ran, or a short restart would look like a long one."""
        if self.calibration is not None and self.calibration.active:
            self._save()  # Home Assistant writes it before it exits

    def _save(self) -> None:
        """Write soon: something that must survive a power cut changed."""
        self._saver.soon()

    def has_issue(self, issue: str) -> bool:
        return ir.async_get(self.hass).async_get_issue(DOMAIN, f"{issue}_{self.key}") is not None

    def _update_issue(self, issue: str, active: bool, placeholders: dict[str, str] | None = None) -> None:
        issue_id = f"{issue}_{self.key}"
        if active:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=issue,
                translation_placeholders={"name": self.name, **(placeholders or {})},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
