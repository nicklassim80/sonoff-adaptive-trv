"""Few disk writes, without losing what a power cut must not lose."""

from datetime import timedelta
from unittest.mock import patch

from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE, MATCH_ALL
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers.entity import Entity
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.trv_crack_point.saver import Saver

from .helpers import A, CLIMATE, DEMAND, follow_climate, follow_writes, set_onboard, setup_room, trv_of, turn


async def _pass(hass, seconds):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


async def test_routine_saves_wait_and_are_not_postponed(hass: HomeAssistant, hass_storage):
    saver = Saver(hass, "probe", lambda: {"x": 1})
    with patch.object(hass.loop, "time", return_value=(start := hass.loop.time())) as clock:
        saver.routine()
        due = saver._due
        clock.return_value = start + 1800
        saver.routine()
        assert saver._due == due  # still the first hour
        saver.soon()
        assert saver._due == start + 1810
        saver.routine()
        assert saver._due == start + 1810  # a routine save doesn't delay it


async def test_soon_is_written_after_seconds(hass: HomeAssistant, hass_storage):
    saver = Saver(hass, "probe", lambda: {"x": 1})
    saver.routine()
    await _pass(hass, 15)
    assert "probe" not in hass_storage
    saver.soon()
    await _pass(hass, 15)
    assert hass_storage["probe"]["data"] == {"x": 1}
    assert saver._due is None


async def test_pending_routine_data_is_written_when_home_assistant_stops(hass: HomeAssistant, hass_storage):
    Saver(hass, "probe", lambda: {"x": 2}).routine()
    hass.set_state(CoreState.final_write)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    assert hass_storage["probe"]["data"] == {"x": 2}


async def test_settings_survive_a_power_cut(hass: HomeAssistant, hass_storage):
    entry = await setup_room(hass)
    follow_writes(hass)
    follow_climate(hass)
    entry.runtime_data.set_preset("eco")
    trv = trv_of(entry)
    trv.set_crack_manual(23)
    turn(hass, A, "auto")
    await hass.async_block_till_done()
    await _pass(hass, 15)
    stored_trv = hass_storage[f"trv_crack_point.{trv.key}"]["data"]
    assert hass_storage[f"trv_crack_point.room_{entry.entry_id}"]["data"]["preset"] == "eco"
    assert stored_trv["learner"]["crack"] == 23
    assert stored_trv["to_auto"] is False  # else a TRV in manual would be put back in auto


async def test_unrelated_trv_reports_do_not_recompute(hass: HomeAssistant):
    entry = await setup_room(hass)
    trv = trv_of(entry)
    state = hass.states.get(A.climate)
    with patch.object(trv, "evaluate") as evaluate:
        hass.states.async_set(A.climate, state.state, {**state.attributes, "battery": 80})
        await hass.async_block_till_done()
        assert not evaluate.called
        set_onboard(hass, 25.0)
        await hass.async_block_till_done()
        assert evaluate.called


async def test_only_the_thermostat_records_its_attributes(hass: HomeAssistant):
    await setup_room(hass)
    skipped = lambda entity: hass.states.get(entity).state_info["unrecorded_attributes"]  # noqa: E731
    assert MATCH_ALL in skipped(DEMAND) and MATCH_ALL in skipped(A.ours("sensor", "learning_status"))
    assert not {MATCH_ALL, "current_temperature", "temperature", "hvac_action"} & skipped(CLIMATE)


async def test_only_changed_entities_are_updated(hass: HomeAssistant):
    entry = await setup_room(hass)
    room = entry.runtime_data
    room.notify()
    trv_of(entry).notify()
    with patch.object(Entity, "_async_write_ha_state", autospec=True) as write:
        room.notify()
        trv_of(entry).notify()
        assert not write.called
        room.demand = 77.0
        room.notify()
        assert [c.args[0].entity_id for c in write.call_args_list] == [DEMAND]
