"""Room setup and settings (specs: room-setup, trv-setup)."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.trv_crack_point.const import DOMAIN, GLOBAL_DEFAULTS, PRESET_DEFAULTS

from .helpers import A, B, C, ROOM_SENSOR, add_trv, set_room, setup_room, trv_of


async def _start(hass, trvs, **extra):
    set_room(hass, 20.5)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "room"})
    data = {"name": "Living room", "room_sensor": ROOM_SENSOR, "trvs": trvs, **extra}
    return await hass.config_entries.flow.async_configure(result["flow_id"], data)


async def test_room_with_two_trvs(hass: HomeAssistant):
    """Scenarios: Room with two TRVs; Crack point entered; Crack point left empty; Completion dialog."""
    add_trv(hass, A)
    add_trv(hass, B)
    result = await _start(hass, [A.climate, B.climate])
    assert result["step_id"] == "trv" and result["description_placeholders"]["trv"] == "Living room left"
    assert set(result["data_schema"].schema) == {"onboard_limit", "crack_point"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"onboard_limit": 30, "crack_point": 22})
    assert result["description_placeholders"]["trv"] == "Living room right"
    assert result["data_schema"]({}) == {} and result["description_placeholders"]["limit"] == "30"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"onboard_limit": 40})
    assert result["type"] == "create_entry" and result["title"] == "Living room"
    assert result["description_placeholders"]["thermostat"] == "climate.living_room"
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.version == 2
    a, b = trv_of(entry, A), trv_of(entry, B)
    assert a.learner.crack == 22 and a.learner.suggested and not a.learner.calibrated
    assert b.learner.crack == 5 and not b.learner.suggested
    assert a.limit == 30 and "onboard_limit" not in entry.options["trvs"][0]  # the same: follows the global one
    assert not b.learner.calibrated and b.limit == 40
    assert a.opening_entity == A.opening and a.closing_entity == B.closing.replace("right", "left")
    assert hass.states.get("climate.living_room") is not None


async def test_no_trv_picked(hass: HomeAssistant):
    result = await _start(hass, [])
    assert result["type"] == "form" and result["errors"] == {"trvs": "no_trv"}


async def test_opening_degree_disabled(hass: HomeAssistant):
    add_trv(hass, A, opening_disabled=True)
    result = await _start(hass, [A.climate])
    assert result["errors"] == {"base": "opening_disabled"}
    assert result["description_placeholders"]["trv"] == "Living room left"


async def test_valve_entities_not_found_asks(hass: HomeAssistant):
    add_trv(hass, A, with_valve_entities=False)
    result = await _start(hass, [A.climate])
    assert {"opening_entity", "closing_entity"} <= set(result["data_schema"].schema)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"onboard_limit": 35, "opening_entity": A.opening, "closing_entity": A.closing}
    )
    assert result["type"] == "create_entry"


async def test_trv_already_in_another_room(hass: HomeAssistant):
    """Scenario: TRV already in another room."""
    await setup_room(hass, name="Kitchen")
    result = await _start(hass, [A.climate])
    assert result["errors"] == {"base": "in_other_room"}
    assert result["description_placeholders"]["room"] == "Kitchen"


async def test_onboard_sensor_entities_found(hass: HomeAssistant):
    entry = await setup_room(hass)
    c = trv_of(entry)
    assert c.calibration_entity == A.calib and c.sensor_select_entity == A.select


# ---------------------------------------------------------------- options


async def _options(hass, entry, step):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == "menu" and result["menu_options"] == ["basic", "expert", "add_trv", "remove_trv"]
    return await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": step})


async def test_basic_settings_keep_crack_point(hass: HomeAssistant):
    """Scenario: Options saved (crack point kept)."""
    entry = await setup_room(hass)
    trv_of(entry).set_crack_manual(22)
    result = await _options(hass, entry, "basic")
    keys = {str(k) for k in result["data_schema"].schema}
    assert {"comfort_temperature", "eco_temperature", "away_temperature", "schedulers", "preheat_enabled", "use_outdoor", A.climate} <= keys
    assert "outdoor_sensor" not in keys
    assert "kp" not in keys
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "room_sensor": ROOM_SENSOR,
            "comfort_temperature": 21.5,
            "eco_temperature": 20,
            "away_temperature": 18,
            "helper_on_preset": "comfort",
            "helper_off_preset": "eco",
            "preheat_enabled": True,
            "use_outdoor": True,
            A.climate: 38,
        },
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert entry.options["trvs"][0]["onboard_limit"] == 38
    assert trv_of(entry).learner.crack == 22


async def test_expert_sections_and_reset(hass: HomeAssistant):
    """Scenarios: Opening expert settings; Reset to defaults."""
    entry = await setup_room(hass)
    trv_of(entry).set_crack_manual(23)
    result = await _options(hass, entry, "expert")
    schema = result["data_schema"].schema
    names = {str(k) for k in schema}
    assert {"valve_band", "learning", "regulation", "writes"} <= names and not {"preheat", "exercise"} & names
    sec = next(v for k, v in schema.items() if str(k) == "regulation")
    assert sec.options["collapsed"] is True
    values = {}
    for k, v in schema.items():
        if hasattr(v, "schema"):
            values[str(k)] = {str(ik): ik.default() for ik in v.schema.schema if hasattr(ik, "default") and callable(ik.default)}
    values["learning"]["hold_minutes"] = 45
    values["regulation"]["kp"] = 50
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    await hass.async_block_till_done()
    assert entry.options["hold_minutes"] == 45 and entry.runtime_data.options["kp"] == 50

    result = await _options(hass, entry, "expert")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**values, "reset_defaults": True})
    await hass.async_block_till_done()
    assert "hold_minutes" not in entry.options and entry.runtime_data.options["kp"] == 35.0
    assert entry.runtime_data.options["comfort_temperature"] == 21.0
    assert trv_of(entry).learner.crack == 23


async def test_add_third_trv(hass: HomeAssistant):
    """Scenario: Adding a third TRV."""
    entry = await setup_room(hass, (A, B), cracks={A: 20, B: 23})
    add_trv(hass, C)
    result = await _options(hass, entry, "add_trv")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"trv_climate": C.climate})
    assert result["step_id"] == "trv"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"onboard_limit": 35})
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert trv_of(entry, A).learner.crack == 20 and trv_of(entry, B).learner.crack == 23
    assert hass.states.get(C.ours("number", "crack_point")) is not None


async def test_add_trv_of_another_room_refused(hass: HomeAssistant):
    await setup_room(hass, name="Kitchen")
    entry = await setup_room(hass, (B,), name="Living room")
    result = await _options(hass, entry, "add_trv")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"trv_climate": A.climate})
    assert result["errors"] == {"base": "in_other_room"}


async def test_remove_trv(hass: HomeAssistant):
    """Scenario: Removing a TRV."""
    entry = await setup_room(hass, (A, B))
    room = entry.runtime_data
    room.model.cycles.append(__import__("custom_components.trv_crack_point.core.preheat", fromlist=["Cycle"]).Cycle(room._now(), 10, 1.0, 20, None))
    key_b = trv_of(entry, B).key
    result = await _options(hass, entry, "remove_trv")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"remove": B.climate})
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert hass.states.get(B.ours("number", "crack_point")) is None
    assert dr.async_get(hass).async_get_device(identifiers={(DOMAIN, key_b)}) is None
    assert await Store(hass, 1, f"{DOMAIN}.{key_b}").async_load() is None
    assert len(entry.runtime_data.model.cycles) == 1
    await setup_room(hass, (B,), name="Bedroom")  # it can join another room


async def test_old_vtherm_entry(hass: HomeAssistant, hass_storage):
    """Scenario: Upgrade with an old entry."""
    old = MockConfigEntry(domain=DOMAIN, version=1, title="Living room left", data={"trv_climate": A.climate})
    old.add_to_hass(hass)
    hass_storage[f"{DOMAIN}.{old.entry_id}"] = {"version": 1, "key": f"{DOMAIN}.{old.entry_id}", "data": {"learner": {"crack": 22}}}
    assert await hass.config_entries.async_setup(old.entry_id)
    await hass.async_block_till_done()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"vtherm_mode_removed_{old.entry_id}")
    assert issue is not None and issue.translation_placeholders == {"name": "Living room left", "crack": "22"}
    assert er.async_entries_for_config_entry(er.async_get(hass), old.entry_id) == []


# ---------------------------------------------------------------- global outdoor sensor


async def test_global_settings_once(hass: HomeAssistant):
    from .helpers import OUTDOOR, set_outdoor

    set_outdoor(hass, 4.0)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "menu" and result["menu_options"] == ["global_settings", "room"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "global_settings"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"outdoor_sensor": OUTDOOR, "window": {}, "sun": {}, "preheat": {}, "boost": {}, "exercise": {}})
    assert result["type"] == "create_entry"
    assert result["options"] == {"outdoor_sensor": OUTDOOR, "frost_temperature": 7.0, "onboard_limit": 30.0, **PRESET_DEFAULTS, **GLOBAL_DEFAULTS}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form" and result["step_id"] == "room"  # straight to adding a room


async def test_room_uses_global_outdoor_or_not(hass: HomeAssistant, freezer):
    from .helpers import B, OUTDOOR, early_morning, tick

    early_morning(hass, freezer)
    living = await setup_room(hass, outdoor=4.0)
    bedroom = await setup_room(hass, (B,), name="Bedroom", use_outdoor=False)
    await tick(hass, freezer, 5)
    assert living.runtime_data.outdoor == 4.0 and living.runtime_data.regulator.parts()["outdoor"] == 17.0
    assert bedroom.runtime_data.outdoor is None and bedroom.runtime_data.regulator.parts()["outdoor"] == 0.0
    assert bedroom.runtime_data.outdoor_reading == 4.0  # still used for valve exercise

    # Switching it on in basic settings applies without a reload.
    room = bedroom.runtime_data
    hass.config_entries.async_update_entry(bedroom, options={**bedroom.options, "use_outdoor": True})
    await hass.async_block_till_done()
    assert bedroom.runtime_data is room and room.outdoor == 4.0

    # Changing the global sensor reloads the rooms with the new one.
    hass.states.async_set("sensor.garden", "-3", {"device_class": "temperature"})
    glob = next(e for e in hass.config_entries.async_entries(DOMAIN) if e.data.get("kind") == "global")
    result = await hass.config_entries.options.async_init(glob.entry_id)
    assert result["step_id"] == "global_settings"
    await hass.config_entries.options.async_configure(result["flow_id"], {"outdoor_sensor": "sensor.garden", "window": {"window_detection": True, "window_pause": 45}, "sun": {}, "preheat": {"max_anticipation": 480}, "boost": {"boost_minutes": 45}, "exercise": {"daily_exercise": False}})
    await hass.async_block_till_done()
    assert living.runtime_data.outdoor == -3.0
    assert living.runtime_data.outdoor_entity == "sensor.garden" != OUTDOOR
    for entry in (living, bedroom):  # preheat and exercise settings are shared by all rooms
        assert entry.runtime_data.options["max_anticipation"] == 480
        assert entry.runtime_data.options["daily_exercise"] is False
        assert entry.runtime_data.window_settings.enabled and entry.runtime_data.window_settings.pause_s == 45 * 60
    # A room cannot have its own open window settings.
    hass.config_entries.async_update_entry(bedroom, options={**bedroom.options, "window_detection": False})
    await hass.async_block_till_done()
    assert bedroom.runtime_data.window_settings.enabled


async def test_device_pages_link_to_the_settings(hass: HomeAssistant):
    from homeassistant.helpers import device_registry as dr

    entry = await setup_room(hass)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 2
    for device in devices:
        assert device.configuration_url.startswith("homeassistant://config/integrations/integration/trv_crack_point")


async def test_preset_temperatures_are_global_with_room_override(hass: HomeAssistant):
    """Scenarios: Shared preset temperature; A room's own temperature; Back to the shared temperature."""
    from .helpers import add_global

    glob = add_global(hass)
    entry = await setup_room(hass)
    room = {
        "room_sensor": ROOM_SENSOR, "helper_on_preset": "comfort", "helper_off_preset": "eco",
        "preheat_enabled": True, "use_outdoor": True, A.climate: 35,
    }

    async def save(**own):
        result = await _options(hass, entry, "basic")
        result = await hass.config_entries.options.async_configure(result["flow_id"], {**room, **own})
        assert result["type"] == "create_entry"
        await hass.async_block_till_done()

    async def shared(**temps):
        hass.config_entries.async_update_entry(glob, options={**glob.options, **temps})
        await hass.async_block_till_done()

    await save()
    assert not PRESET_DEFAULTS.keys() & entry.options.keys()
    entry.runtime_data.set_preset("comfort")
    await shared(comfort_temperature=22.0, eco_temperature=19.0)
    assert entry.runtime_data.target == 22.0
    result = await _options(hass, entry, "basic")
    assert result["description_placeholders"]["comfort_temperature"] == "22"
    hass.config_entries.options.async_abort(result["flow_id"])

    await save(comfort_temperature=20.5)
    assert entry.runtime_data.target == 20.5
    await shared(comfort_temperature=23.0)
    assert entry.runtime_data.target == 20.5 and entry.runtime_data.options["eco_temperature"] == 19.0

    await save()  # emptied: back to the global one
    assert entry.runtime_data.target == 23.0


async def test_stored_default_presets_follow_the_global_settings(hass: HomeAssistant):
    """2.1 stored all three in every room; only those the user changed stay with the room."""
    entry = MockConfigEntry(
        domain=DOMAIN, version=2, minor_version=1, title="Old", data={"name": "Old"},
        options={"comfort_temperature": 22.5, "eco_temperature": 20.0, "away_temperature": 18.0, "trvs": []},
    )
    entry.add_to_hass(hass)
    from custom_components.trv_crack_point import async_migrate_entry

    assert await async_migrate_entry(hass, entry)
    assert entry.options == {"comfort_temperature": 22.5, "trvs": []} and entry.minor_version == 2


async def test_onboard_limit_is_global_with_trv_override(hass: HomeAssistant):
    """Scenarios: Shared onboard limit; A TRV's own limit; Back to the shared limit."""
    from .helpers import add_global

    glob = add_global(hass)
    entry = await setup_room(hass, (A, B))  # both set to 35 in their room
    limits = lambda: (trv_of(entry, A).limit, trv_of(entry, B).limit)  # noqa: E731
    room = {
        "room_sensor": ROOM_SENSOR, "helper_on_preset": "comfort", "helper_off_preset": "eco",
        "preheat_enabled": True, "use_outdoor": True,
    }

    async def save(**own):
        result = await _options(hass, entry, "basic")
        await hass.config_entries.options.async_configure(result["flow_id"], {**room, **own})
        await hass.async_block_till_done()

    async def shared(value):
        hass.config_entries.async_update_entry(glob, options={**glob.options, "onboard_limit": value})
        await hass.async_block_till_done()

    await save(**{A.climate: 35})  # B emptied
    assert limits() == (35.0, 30.0)
    await shared(26.0)
    assert limits() == (35.0, 26.0)
    await shared(35.0)  # equal to A's own limit: A follows from now on
    await shared(27.0)
    assert limits() == (27.0, 27.0)
    number = {"entity_id": A.ours("number", "onboard_temperature_limit")}
    await hass.services.async_call("number", "set_value", {**number, "value": 32}, blocking=True)
    await hass.async_block_till_done()
    assert limits() == (32.0, 27.0)
    await hass.services.async_call("number", "set_value", {**number, "value": 27}, blocking=True)
    await hass.async_block_till_done()
    assert "onboard_limit" not in entry.options["trvs"][0]
