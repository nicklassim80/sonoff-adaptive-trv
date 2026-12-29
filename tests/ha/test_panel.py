"""The status page: its data, its place in the sidebar and its script (spec: room-setup, Status page)."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.trv_crack_point.const import DOMAIN
from custom_components.trv_crack_point.panel import URL_PATH, status

from .helpers import A, B, CLIMATE, OPENING, ROOM_SENSOR, add_global, early_morning, follow_writes, set_onboard, setup_room, tick, trv_of


def _battery(hass, trv, value):
    reg = er.async_get(hass)
    climate = reg.async_get(trv.climate)
    entry = reg.async_get_or_create(
        "sensor", "mqtt", f"{trv.ieee}_battery", suggested_object_id=f"{trv.slug}_battery",
        device_id=climate.device_id, original_device_class="battery",
    )  # fmt: skip
    hass.states.async_set(entry.entity_id, value)


async def test_status_of_a_calibrating_trv(hass: HomeAssistant, freezer):
    """Scenario: Calibration running."""
    follow_writes(hass)
    entry = await setup_room(hass, (A, B), calibrated=False, cracks={A: 21, B: 21}, onboard=18.8, room=18.5)
    follow_writes(hass)
    await tick(hass, freezer, 22)
    set_onboard(hass, 19.4)
    _battery(hass, A, "9")
    _battery(hass, B, "unavailable")
    await tick(hass, freezer, 1)

    data = status(hass)
    room = data["rooms"][0]
    assert (room["name"], room["temperature"], room["target"], room["preset"]) == ("Living room", 18.5, 21.0, "comfort")
    a, b = room["trvs"]
    assert a["name"] == "Living room left" and a["status"] == "calibrating"
    assert (a["opening"], a["before"], a["now"], a["limit"]) == (19, 18.8, 19.4, 35.0)
    assert a["temperature_entity"] == A.ours("sensor", "onboard_temperature")
    cal = a["calibration"]
    assert (cal["phase"], cal["opening"], cal["max"]) == ("stepping", 19, 40)
    assert cal["step_end"] - cal["step_start"] == 30 * 60 and a["since"] == cal["step_start"]
    assert a["battery"] == 9 and a["problems"] == ["battery"]
    assert b["battery"] is None and b["problems"] == []
    assert data["log"][0]["at"] >= data["log"][-1]["at"]
    assert any("the radiator has cooled" in line["message"] for line in data["log"])

    hass.states.async_set(OPENING, "unavailable")
    await hass.async_block_till_done()
    assert "unavailable" in status(hass)["rooms"][0]["trvs"][0]["problems"]
    assert trv_of(entry, A).calibration is not None


async def test_before_is_the_temperature_when_the_valve_moved(hass: HomeAssistant):
    entry = await setup_room(hass, onboard=22.0)
    follow_writes(hass)
    trv_of(entry).set_crack_manual(24)
    set_onboard(hass, 23.5)
    await hass.async_block_till_done()
    shown = lambda: status(hass)["rooms"][0]["trvs"][0]  # noqa: E731
    before = shown()
    assert (before["before"], before["now"]) == (22.0, 23.5) and before["since"] is not None
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (shown()["before"], shown()["since"]) == (22.0, before["since"])  # kept over a restart


async def test_websocket_command(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token):
    """View only, so every user may see it. Global settings are no room."""
    add_global(hass)
    await setup_room(hass)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/status"})
    reply = await client.receive_json()
    assert reply["success"] and len(reply["result"]["rooms"]) == 1


@pytest.fixture
async def web(hass: HomeAssistant):
    """The web interface, without its files (they are not installed for the tests)."""
    assert await async_setup_component(hass, "http", {})
    hass.config.components.add("frontend")


async def test_page_in_the_sidebar_and_its_script(hass: HomeAssistant, web, hass_client):
    """Scenario: Last room deleted."""
    first = await setup_room(hass)
    second = await setup_room(hass, (B,), name="Bedroom")
    panels = hass.data["frontend_panels"]
    panel = panels[URL_PATH]
    assert panel.sidebar_title == "TRV status" and not panel.require_admin
    url = panel.config["_panel_custom"]["module_url"]
    response = await (await hass_client()).get(url)
    assert response.status == 200 and panel.config["_panel_custom"]["name"] in await response.text()

    await hass.config_entries.async_remove(first.entry_id)
    assert URL_PATH in panels
    await hass.config_entries.async_remove(second.entry_id)
    assert URL_PATH not in panels
    await setup_room(hass)  # and it comes back with a new room
    assert URL_PATH in panels


async def test_no_page_without_the_web_interface(hass: HomeAssistant):
    await setup_room(hass)
    assert "frontend_panels" not in hass.data


async def test_links_values_and_reasons(hass: HomeAssistant, freezer):
    """Scenario: Changing a value. Every value has its entity, every room and TRV its device."""
    early_morning(hass, freezer)
    entry = await setup_room(hass, outdoor=4.0)
    follow_writes(hass)
    await tick(hass, freezer, 6)
    hass.config_entries.async_update_entry(entry, title="Library heat")
    data = status(hass)
    room, trv = data["rooms"][0], data["rooms"][0]["trvs"][0]
    reg = er.async_get(hass)
    assert room["name"] == "Library heat"  # as renamed, not as first created
    assert room["device"] == reg.async_get(CLIMATE).device_id and room["sensor"] == ROOM_SENSOR
    assert trv["limit_entity"] == A.ours("number", "onboard_temperature_limit")
    assert hass.states.get(trv["crack_entity"]) and hass.states.get(trv["range_entity"])
    assert trv["trv_device"] == reg.async_get(A.climate).device_id != trv["device"] is not None
    assert data["home"]["outdoor"] == {"now": 4.0, "hours": None, "later": None}
    parts = room["parts"]
    assert sum(parts[k] for k in ("p", "i", "outdoor", "sun")) == pytest.approx(room["demand"], abs=1)
    assert room["preheat_model"] == {"slope": 1.0, "learned": False, "dead": 15, "cycles": 0}
    assert trv["moves"]["today"] >= 0 and trv["last_stroke"] is None
    entry.runtime_data.start_boost()
    assert status(hass)["rooms"][0]["parts"] is None  # the regulator does not decide now
