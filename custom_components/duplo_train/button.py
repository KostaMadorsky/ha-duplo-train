"""Stop, horn and reconnect buttons for the DUPLO train.

The hub has no speaker port, so its other sounds can't be played directly; it
plays them itself for each action tile.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from .entity import DuploTrainEntity
from .train import DuploTrain


@dataclass(frozen=True, kw_only=True)
class DuploButtonDescription(ButtonEntityDescription):
    press: Callable[[DuploTrain], Awaitable[None]]


BUTTONS = [
    DuploButtonDescription(key="stop", translation_key="stop", press=lambda t: t.async_stop()),
    DuploButtonDescription(key="horn", translation_key="horn", press=lambda t: t.async_horn()),
]
RECONNECT = DuploButtonDescription(
    key="reconnect", translation_key="reconnect", press=lambda t: t.async_reconnect()
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [*(DuploButton(entry.runtime_data, d) for d in BUTTONS), DuploReconnect(entry.runtime_data, RECONNECT)]
    )


class DuploButton(DuploTrainEntity, ButtonEntity):
    entity_description: DuploButtonDescription

    async def async_press(self) -> None:
        await self.entity_description.press(self.train)


class DuploReconnect(DuploButton):
    """Drops the connection and connects again. Usable while disconnected."""

    _always_available = True
