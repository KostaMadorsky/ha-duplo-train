"""Drive speed for the DUPLO train."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from .entity import DuploTrainEntity

SPEED = NumberEntityDescription(
    key="speed",
    translation_key="speed",
    native_min_value=-100,
    native_max_value=100,
    native_step=1,
    native_unit_of_measurement=PERCENTAGE,
    mode=NumberMode.SLIDER,
)

VOLUME = NumberEntityDescription(
    key="volume",
    translation_key="volume",
    native_min_value=0,
    native_max_value=100,
    native_step=5,
    native_unit_of_measurement=PERCENTAGE,
    mode=NumberMode.SLIDER,
    entity_category=EntityCategory.CONFIG,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    train = entry.runtime_data
    async_add_entities([DuploSpeed(train, SPEED), DuploVolume(train, VOLUME)])


class DuploSpeed(DuploTrainEntity, NumberEntity):
    """Negative values drive backwards.

    Shows the power the hub is actually applying, so a push start (+69 %) or a
    tile routine shows up; falls back to the last speed set.
    """

    @property
    def native_value(self) -> float:
        if self.train.motor is not None:
            return self.train.motor
        return self.train.speed_setpoint

    async def async_set_native_value(self, value: float) -> None:
        await self.train.async_set_speed(round(value))


class DuploVolume(DuploTrainEntity, NumberEntity):
    """Speaker volume for the horn and tile sounds. The train itself stores it."""

    @property
    def native_value(self) -> float | None:
        return self.train.volume

    async def async_set_native_value(self, value: float) -> None:
        await self.train.async_set_volume(round(value))
