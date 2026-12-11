"""Connection and low battery for the DUPLO train."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from .entity import DuploTrainEntity

CONNECTED = BinarySensorEntityDescription(
    key="connected",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
    entity_category=EntityCategory.DIAGNOSTIC,
)

BATTERY_LOW = BinarySensorEntityDescription(
    key="battery_low",
    translation_key="battery_low",
    device_class=BinarySensorDeviceClass.BATTERY,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    train = entry.runtime_data
    async_add_entities([DuploConnected(train, CONNECTED), DuploBatteryLow(train, BATTERY_LOW)])


class DuploConnected(DuploTrainEntity, BinarySensorEntity):
    _always_available = True

    @property
    def is_on(self) -> bool:
        return self.train.connected


class DuploBatteryLow(DuploTrainEntity, BinarySensorEntity):
    """On when the hub raises its low-voltage alert or the battery is at 20% or less.

    It keeps its last value while the train is asleep, so a flat train still shows.
    """

    _always_available = True

    @property
    def is_on(self) -> bool | None:
        return self.train.battery_low
