"""Fires when the train drives over an action tile."""

from __future__ import annotations

from homeassistant.components.event import EventEntity, EventEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from . import protocol as p
from .entity import DuploTrainEntity

TILE = EventEntityDescription(
    key="tile",
    translation_key="tile",
    event_types=p.TILE_EVENT_TYPES,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([DuploTileEvent(entry.runtime_data, TILE)])


class DuploTileEvent(DuploTrainEntity, EventEntity):
    """Event type is the tile; `code` is the reader's raw value.

    The reader reports only changes, so the same tile twice in a row fires once.
    """

    _always_available = True

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.train.async_add_tile_listener(self._on_tile))

    @callback
    def _on_tile(self, tile: str, code: int | None) -> None:
        self._trigger_event(tile, {"code": code})
        self.async_write_ha_state()
