"""Front light colour for the DUPLO train."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from . import protocol as p
from .entity import DuploTrainEntity

LIGHT = SelectEntityDescription(
    key="light",
    translation_key="light",
    options=list(p.LIGHT_COLOURS),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([DuploLight(entry.runtime_data, LIGHT)])


class DuploLight(DuploTrainEntity, SelectEntity):
    """The train doesn't report its light, so this is the last colour set."""

    @property
    def current_option(self) -> str | None:
        return self.train.light

    async def async_select_option(self, option: str) -> None:
        await self.train.async_set_light(option)
