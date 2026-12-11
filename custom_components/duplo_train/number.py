"""Drive speed for the DUPLO train."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from .entity import DuploTrainEntity

SPEED = NumberEntityDescription(
    key="speed",
    translation_key="speed",
    native_min_value=-100,
    native_max_value=100,
    native_step=10,
    native_unit_of_measurement=PERCENTAGE,
    mode=NumberMode.SLIDER,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([DuploSpeed(entry.runtime_data, SPEED)])


class DuploSpeed(DuploTrainEntity, NumberEntity):
    """Negative values drive backwards. The value is the last speed set."""

    @property
    def native_value(self) -> float:
        return self.train.speed_setpoint

    async def async_set_native_value(self, value: float) -> None:
        await self.train.async_set_speed(round(value))
