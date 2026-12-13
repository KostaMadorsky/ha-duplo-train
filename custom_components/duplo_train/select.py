"""Front light colour and the purple tile's sound for the DUPLO train."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from .const import CONF_COLOUR, TRAIN_COLOURS
from . import protocol as p
from .entity import DuploTrainEntity

LIGHT = SelectEntityDescription(
    key="light",
    translation_key="light",
    options=list(p.LIGHT_COLOURS),
)

STAR_TILE = SelectEntityDescription(
    key="star_tile",
    translation_key="star_tile",
    options=list(p.STAR_TILE_SOUNDS),
    entity_category=EntityCategory.CONFIG,
)


COLOUR = SelectEntityDescription(
    key="colour",
    translation_key="colour",
    options=TRAIN_COLOURS,
    entity_category=EntityCategory.CONFIG,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [
            DuploLight(entry.runtime_data, LIGHT),
            DuploStarTile(entry.runtime_data, STAR_TILE),
            DuploColour(entry),
        ]
    )


class DuploLight(DuploTrainEntity, SelectEntity):
    """The train doesn't report its light, so this is the last colour set."""

    @property
    def current_option(self) -> str | None:
        return self.train.light

    async def async_select_option(self, option: str) -> None:
        await self.train.async_set_light(option)


class DuploStarTile(DuploTrainEntity, SelectEntity):
    """What the purple tile plays. The train reports it whenever it changes.

    The attributes say which custom sound the train holds and how sending a new
    one is going, for the cab card.
    """

    @property
    def current_option(self) -> str | None:
        return self.train.star_tile

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "custom_sound": self.train.custom_sound,
            "upload": self.train.upload_state,
            "upload_progress": self.train.upload_progress,
            "upload_error": self.train.upload_error,
        }

    async def async_select_option(self, option: str) -> None:
        await self.train.async_set_star_tile(option)


class DuploColour(DuploTrainEntity, SelectEntity):
    """The train's body colour, which tints its cab card. A setting, not sent to the train."""

    _always_available = True

    def __init__(self, entry: DuploConfigEntry) -> None:
        super().__init__(entry.runtime_data, COLOUR)
        self._entry = entry

    @property
    def current_option(self) -> str | None:
        return self._entry.options.get(CONF_COLOUR, "none")

    async def async_select_option(self, option: str) -> None:
        self.hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, CONF_COLOUR: option}
        )
        self.async_write_ha_state()
