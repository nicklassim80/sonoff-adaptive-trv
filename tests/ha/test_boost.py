"""Preset boost (spec: room-regulation, requirement Boost)."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.trv_crack_point.const import BOOST_AHEAD_S, BOOST_MARGIN_K
from custom_components.trv_crack_point.core.limiter import Limiter
from custom_components.trv_crack_point.core.mapping import Band
from custom_components.trv_crack_point.panel import status

from .helpers import (
    A,
    B,
    CLIMATE,
    DEMAND,
    early_morning,
    follow_climate,
    follow_writes,
    openings,
    set_onboard,
    set_room,
    setup_room,
    tick,
    trv_of,
    window_on,
)


async def choose(hass: HomeAssistant, preset: str) -> None:
    await hass.services.async_call(
        "climate", "set_preset_mode", {"entity_id": CLIMATE, "preset_mode": preset}, blocking=True
    )
    await hass.async_block_till_done()


async def eco_room(hass: HomeAssistant, freezer, trvs=(A,), room: float = 20.0):
    early_morning(hass, freezer)
    entry = await setup_room(hass, trvs, room=room)
    calls = follow_writes(hass)
    follow_climate(hass)
    await choose(hass, "eco")
    return entry, entry.runtime_data, calls


async def test_full_time_then_back(hass: HomeAssistant, freezer):
    """Scenario: Boost for its full time. Every valve goes 3 % above its crack point at once."""
    entry, room, calls = await eco_room(hass, freezer, (A, B))
    integral = room.regulator.integral
    calls.clear()
    await choose(hass, "boost")
    state = hass.states.get(CLIMATE)
    assert state.attributes["preset_mode"] == "boost" and state.attributes["temperature"] == 22.0
    assert room.demand == 100
    assert openings(calls, A) == [24] and openings(calls, B) == [24]
    assert hass.states.get(DEMAND).attributes["boost_until"] is not None
    assert status(hass)["rooms"][0]["boost_until"] == room.boost_until
    await tick(hass, freezer, 28)
    assert room.boosting and room.demand == 100
    await tick(hass, freezer, 2)
    assert not room.boosting and room.preset == "eco" and room.target == 20.0
    assert room.demand < 100 and room.regulator.integral == pytest.approx(integral, abs=0.5)
    assert room.model.cycles == []


@pytest.mark.parametrize(("valve_range", "opening"), [(1, 24), (2, 24), (3, 24), (6, 27)])
async def test_opening_for_every_range(hass: HomeAssistant, freezer, valve_range, opening):
    """3 % above the crack point (21), but never less than normal heating may open."""
    entry, room, calls = await eco_room(hass, freezer)
    trv_of(entry).set_range_manual(valve_range)
    await choose(hass, "boost")
    assert trv_of(entry).applied == opening and openings(calls)[-1] == opening


async def test_ends_when_the_room_is_warm(hass: HomeAssistant, freezer):
    """Scenario: Boosted room gets warm; noticed within a minute and the valve closes."""
    entry, room, calls = await eco_room(hass, freezer)
    await choose(hass, "boost")
    set_room(hass, 22.0)
    await tick(hass, freezer, 1)
    assert not room.boosting and room.preset == "eco" and room.demand == 0
    assert openings(calls)[-1] == 20


async def test_room_warmer_than_its_target(hass: HomeAssistant, freezer):
    entry, room, _ = await eco_room(hass, freezer, room=22.6)
    await choose(hass, "boost")
    assert room.target == 24.5 and room.demand == 100


async def test_manual_target_comes_back(hass: HomeAssistant, freezer):
    entry, room, _ = await eco_room(hass, freezer)
    room.set_target(20.5)
    await choose(hass, "boost")
    await choose(hass, "none")
    assert not room.boosting and room.preset == "none" and room.target == 20.5


async def test_again_restarts_the_time_only(hass: HomeAssistant, freezer):
    entry, room, _ = await eco_room(hass, freezer)
    await choose(hass, "boost")
    await tick(hass, freezer, 20)
    await choose(hass, "boost")
    assert room.target == 22.0
    await tick(hass, freezer, 20)
    assert room.boosting
    await tick(hass, freezer, 11)
    assert room.preset == "eco"


async def test_other_preset_or_target_ends_it(hass: HomeAssistant, freezer):
    """Scenario: Schedule during a boost."""
    entry, room, _ = await eco_room(hass, freezer)
    await choose(hass, "boost")
    await choose(hass, "comfort")
    assert not room.boosting and room.preset == "comfort" and room.target == 21.0
    await choose(hass, "boost")
    room.set_target(19.0)
    assert not room.boosting and room.preset == "none" and room.target == 19.0
    await tick(hass, freezer, 31)
    assert room.target == 19.0


async def test_onboard_limit_applies(hass: HomeAssistant, freezer):
    """Scenario: Boost at the onboard limit. What the limiter learned before is neither used nor changed."""
    entry, room, _ = await eco_room(hass, freezer)
    c = trv_of(entry)
    c.limiter.ceiling = 22
    await choose(hass, "boost")
    assert c.applied == 24 and not c.limited
    set_onboard(hass, 35.0)
    await tick(hass, freezer, 1)
    assert room.boosting and c.limited and c.applied < 24
    set_onboard(hass, 36.0)
    await tick(hass, freezer, 1)
    assert c.applied <= c.band.closed
    await choose(hass, "none")
    assert c.boost_limiter is None and c.limiter.ceiling == 22


def test_heats_closer_to_the_limit_than_normal():
    """Scenario: Boost near the onboard limit. The same rise throttles normal heating, but not yet a boost."""
    applied = {}
    for preset in ("comfort", "boost"):
        limiter = Limiter() if preset == "comfort" else Limiter(ahead_s=BOOST_AHEAD_S)
        band = Band(21, open_span=2)
        margin = 2.0 if preset == "comfort" else BOOST_MARGIN_K
        for minute, raw in ((0, 32.0), (10, 32.5), (20, 33.0), (30, 33.5)):
            applied[preset] = limiter.update(minute * 60, raw, 35.0 - 0.5, margin, 2700, band.full, band)
    assert applied["comfort"] < 23 and applied["boost"] == 23


async def test_limit_applies_with_an_open_window(hass: HomeAssistant, freezer):
    entry, room, _ = await eco_room(hass, freezer)
    window_on(entry)
    await choose(hass, "boost")
    await tick(hass, freezer, 2)
    set_room(hass, 18.0)
    await tick(hass, freezer, 1)
    assert room.boosting and not room.boost_heating and trv_of(entry).applied == 20


async def test_restart(hass: HomeAssistant, freezer):
    entry, _, _ = await eco_room(hass, freezer)
    await choose(hass, "boost")
    await tick(hass, freezer, 15)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    room = entry.runtime_data
    assert room.boosting and room.target == 22.0 and room.demand == 100
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(3600)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    room = entry.runtime_data
    assert not room.boosting and room.preset == "eco" and room.target == 20.0


async def test_refused_while_off_and_ended_by_off(hass: HomeAssistant, freezer):
    entry, room, _ = await eco_room(hass, freezer)
    await choose(hass, "boost")
    room.set_hvac_mode("off")
    assert not room.boosting and room.preset == "eco" and room.demand == 0
    with pytest.raises(ServiceValidationError):
        await choose(hass, "boost")
    assert room.preset == "eco"


async def test_calibration_and_boost_exclude_each_other(hass: HomeAssistant, freezer):
    entry, room, _ = await eco_room(hass, freezer, room=19.5)
    c = trv_of(entry)
    await choose(hass, "boost")
    c.press_calibrate()
    assert c.calibration is None and c.calibration_note == "not started: boost running"
    c.learner.calibrated = False
    await tick(hass, freezer, 5)
    assert c.calibration is None and c.applied == c.band.full + 1
    await choose(hass, "none")
    await tick(hass, freezer, 1)
    assert c.calibration is not None
    with pytest.raises(ServiceValidationError):
        await choose(hass, "boost")


async def test_open_window_pauses_the_heat(hass: HomeAssistant, freezer):
    entry, room, _ = await eco_room(hass, freezer)
    window_on(entry)
    await choose(hass, "boost")
    await tick(hass, freezer, 2)
    set_room(hass, 18.0)
    await tick(hass, freezer, 1)
    assert room.window.open and room.boosting and room.demand == 0


async def test_ends_a_preheat(hass: HomeAssistant, freezer):
    entry, room, _ = await eco_room(hass, freezer)
    room.plan.start(room._now(), room._now() + 3600, 20.0)
    await choose(hass, "boost")
    assert not room.plan.active and room.boosting
