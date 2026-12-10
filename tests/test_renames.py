"""Entity id changes of the thermostat and of presence entities."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.heating_schedule.const import (
    CONF_CLIMATE_ENTITY,
    CONF_PRESENCE_ENTITIES,
    DOMAIN,
)
from custom_components.heating_schedule.profile import Profile
from custom_components.heating_schedule.schedule import DAYS

OLD, NEW = "climate.office", "climate.study"
DESK, DESK_NEW = "binary_sensor.desk", "binary_sensor.study_desk"
SOFA = "binary_sensor.sofa"
ATTRS = {"temperature": 18, "min_temp": 5, "max_temp": 30, "target_temp_step": 1}


@pytest.fixture
async def entry(hass: HomeAssistant) -> MockConfigEntry:
    registry = er.async_get(hass)
    for entity_id in (OLD, DESK, SOFA, "climate.other"):
        domain, object_id = entity_id.split(".")
        registry.async_get_or_create(domain, "test", object_id, suggested_object_id=object_id)
    hass.states.async_set(OLD, "heat", ATTRS)
    hass.states.async_set(DESK, "off")
    hass.states.async_set(SOFA, "off")
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=OLD,
        data={CONF_CLIMATE_ENTITY: OLD},
        options={CONF_PRESENCE_ENTITIES: [DESK, SOFA], "band_below": 0.5},
        title="Office",
    )
    entry.add_to_hass(hass)
    return entry


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _rename(hass: HomeAssistant, old: str, new: str) -> None:
    """As Home Assistant does it: the state moves along with the id."""
    state = hass.states.get(old)
    er.async_get(hass).async_update_entity(old, new_entity_id=new)
    hass.states.async_remove(old)
    if state:
        hass.states.async_set(new, state.state, state.attributes)
    await hass.async_block_till_done()


async def test_thermostat_renamed(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    calls = async_mock_service(hass, "climate", "set_temperature")
    await _setup(hass, entry)
    days = {day: [{"time": "00:00", "temp": 21}] for day in DAYS}
    await entry.runtime_data.async_update(days=days)
    entry.runtime_data.stats.suggestions["marker"] = "kept"
    entry.runtime_data._save_stats()
    calls.clear()

    await _rename(hass, OLD, NEW)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.data[CONF_CLIMATE_ENTITY] == NEW
    assert entry.unique_id == NEW
    assert entry.runtime_data.climate_entity == NEW
    assert entry.runtime_data.days["mon"] == days["mon"]
    assert entry.runtime_data.stats.suggestions["marker"] == "kept"
    assert calls
    assert all(call.data["entity_id"] == NEW for call in calls)

    # and the schedule keeps controlling the renamed thermostat
    calls.clear()
    await entry.runtime_data.async_update(
        days={day: [{"time": "00:00", "temp": 23}] for day in DAYS}
    )
    assert [(c.data["entity_id"], c.data["temperature"]) for c in calls] == [(NEW, 23)]


async def test_presence_entity_renamed_keeps_profile(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    async_mock_service(hass, "climate", "set_temperature")
    await _setup(hass, entry)
    profile = Profile()
    profile.avg[0][30] = 0.75
    store = hass.data[DOMAIN]
    store.set_profile(entry.entry_id, {**profile.as_dict(), "entities": [DESK, SOFA]})

    await _rename(hass, DESK, DESK_NEW)

    assert entry.options == {CONF_PRESENCE_ENTITIES: [DESK_NEW, SOFA], "band_below": 0.5}
    assert entry.data[CONF_CLIMATE_ENTITY] == OLD
    assert entry.runtime_data.presence_entities == [DESK_NEW, SOFA]
    assert entry.runtime_data.profile.avg[0][30] == 0.75
    assert store.get_profile(entry.entry_id)["entities"] == [DESK_NEW, SOFA]

    hass.states.async_set(DESK_NEW, "on")
    await hass.async_block_till_done()
    assert entry.runtime_data.room.present is True


async def test_other_changes_do_not_reload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    async_mock_service(hass, "climate", "set_temperature")
    await _setup(hass, entry)
    controller = entry.runtime_data
    await _rename(hass, "climate.other", "climate.another")
    er.async_get(hass).async_update_entity(OLD, name="New name")
    await hass.async_block_till_done()
    assert entry.runtime_data is controller
    assert entry.data[CONF_CLIMATE_ENTITY] == OLD


async def test_disabled_entry_follows(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    async_mock_service(hass, "climate", "set_temperature")
    await _setup(hass, entry)
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await _rename(hass, OLD, NEW)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert entry.data[CONF_CLIMATE_ENTITY] == NEW
