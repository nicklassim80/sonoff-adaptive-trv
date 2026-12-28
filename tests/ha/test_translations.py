"""Every form field, expert section, entity and repair issue has a translation (task 5.4)."""

import json
from pathlib import Path

from homeassistant.core import HomeAssistant

from custom_components.trv_crack_point.const import (
    BASIC_DEFAULTS,
    EXPERT_OPTIONAL,
    EXPERT_SECTIONS,
    GLOBAL_SECTIONS,
    ISSUE_EXTERNAL,
    ISSUE_NO_FLOW,
    ISSUE_ROOM_SENSOR,
    ISSUE_VALVE,
    ISSUE_VTHERM_REMOVED,
    STATUSES,
)
from homeassistant.helpers import entity_registry as er

from .helpers import A, B, setup_room

ROOT = Path(__file__).resolve().parents[2] / "custom_components" / "trv_crack_point"
STRINGS = json.loads((ROOT / "strings.json").read_text(encoding="utf-8"))


def test_en_matches_strings():
    assert json.loads((ROOT / "translations" / "en.json").read_text(encoding="utf-8")) == STRINGS


def test_expert_sections_fully_translated():
    sections = STRINGS["options"]["step"]["expert"]["sections"]
    for name, defaults in EXPERT_SECTIONS.items():
        keys = set(defaults) | set(EXPERT_OPTIONAL.get(name, []))
        assert set(sections[name]["data"]) == keys, name
        assert set(sections[name]["data_description"]) == keys, name


def test_global_sections_fully_translated():
    for part in ("config", "options"):
        step = STRINGS[part]["step"]["global_settings"]
        assert set(step["sections"]) == set(GLOBAL_SECTIONS)
        for name, defaults in GLOBAL_SECTIONS.items():
            assert set(step["sections"][name]["data"]) == set(defaults), name
            assert set(step["sections"][name]["data_description"]) == set(defaults), name


def test_basic_fields_translated():
    basic = STRINGS["options"]["step"]["basic"]
    for key in [*BASIC_DEFAULTS, "room_sensor", "schedulers"]:
        assert key in basic["data"] and key in basic["data_description"], key


def test_issues_and_statuses():
    for issue in (ISSUE_EXTERNAL, ISSUE_NO_FLOW, ISSUE_VALVE, ISSUE_ROOM_SENSOR, ISSUE_VTHERM_REMOVED):
        assert {"title", "description"} <= set(STRINGS["issues"][issue])
    assert set(STRINGS["entity"]["sensor"]["learning_status"]["state"]) == set(STATUSES)


async def test_every_entity_has_a_name(hass: HomeAssistant):
    entry = await setup_room(hass, (A, B))
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if e.domain == "climate":
            continue  # named after the room device
        assert e.translation_key in STRINGS["entity"][e.domain], e.entity_id
