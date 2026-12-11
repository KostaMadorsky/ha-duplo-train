"""Fires when the train drives over a coloured action tile."""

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
    """Event type is the tile colour; `value` is the raw reading."""

    _always_available = True

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.train.async_add_tile_listener(self._on_tile))

    @callback
    def _on_tile(self, colour: str, value: int) -> None:
        self._trigger_event(colour, {"value": value})
        self.async_write_ha_state()
