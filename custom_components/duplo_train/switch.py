"""Lets Home Assistant release the train so the LEGO app can connect."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from .const import CONF_ENABLED
from .entity import DuploTrainEntity
from .train import DuploTrain

CONTROL = SwitchEntityDescription(
    key="control",
    translation_key="control",
    entity_category=EntityCategory.CONFIG,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([DuploControl(entry, entry.runtime_data)])


class DuploControl(DuploTrainEntity, SwitchEntity):
    """On: connect whenever the train is awake. Off: stay disconnected."""

    _always_available = True

    def __init__(self, entry: DuploConfigEntry, train: DuploTrain) -> None:
        super().__init__(train, CONTROL)
        self._entry = entry

    @property
    def is_on(self) -> bool:
        return self.train.enabled

    async def _set(self, enabled: bool) -> None:
        self.hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, CONF_ENABLED: enabled}
        )
        await self.train.async_set_enabled(enabled)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
