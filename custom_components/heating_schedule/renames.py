"""Follow entity id changes of thermostats and presence entities."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import CONF_CLIMATE_ENTITY, CONF_PRESENCE_ENTITIES, DOMAIN
from .store import ScheduleStore

_LOGGER = logging.getLogger(__name__)


@callback
def async_follow_renames(hass: HomeAssistant, store: ScheduleStore) -> None:
    """Update the entries when an entity they use gets a new id.

    Listens once for all entries, so disabled ones follow too. Schedules and statistics
    are keyed by entry id and need no change; a loaded entry reloads by its update listener.
    """

    @callback
    def _is_rename(data: er.EventEntityRegistryUpdatedData) -> bool:
        return data["action"] == "update" and "old_entity_id" in data

    @callback
    def _renamed(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        old: str = event.data["old_entity_id"]  # type: ignore[typeddict-item]
        new = event.data["entity_id"]
        for entry in hass.config_entries.async_entries(DOMAIN):
            changes: dict[str, Any] = {}
            if entry.data.get(CONF_CLIMATE_ENTITY) == old:
                changes["data"] = {**entry.data, CONF_CLIMATE_ENTITY: new}
                if entry.unique_id == old:
                    changes["unique_id"] = new
            presence = entry.options.get(CONF_PRESENCE_ENTITIES, [])
            if old in presence:
                changes["options"] = {
                    **entry.options,
                    CONF_PRESENCE_ENTITIES: [new if e == old else e for e in presence],
                }
                # Before the reload: a profile of other entities would be started anew.
                store.rename_profile_entity(entry.entry_id, old, new)
            if changes:
                _LOGGER.info("%s: %s is now %s", entry.title, old, new)
                hass.config_entries.async_update_entry(entry, **changes)

    hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _renamed, event_filter=_is_rename)
