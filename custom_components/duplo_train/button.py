"""Stop and sound buttons for the DUPLO train."""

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


def _sound(name: str) -> DuploButtonDescription:
    return DuploButtonDescription(
        key=f"sound_{name}",
        translation_key=f"sound_{name}",
        press=lambda train: train.async_play_sound(name),
    )


BUTTONS = [
    DuploButtonDescription(key="stop", translation_key="stop", press=lambda t: t.async_stop()),
    DuploButtonDescription(key="horn", translation_key="horn", press=lambda t: t.async_horn()),
    _sound("steam"),
    _sound("brake"),
    _sound("station_departure"),
    _sound("water_refill"),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(DuploButton(entry.runtime_data, d) for d in BUTTONS)


class DuploButton(DuploTrainEntity, ButtonEntity):
    entity_description: DuploButtonDescription

    async def async_press(self) -> None:
        await self.entity_description.press(self.train)
