"""Battery, measured speed and last tile for the DUPLO train."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from . import protocol as p
from .entity import DuploTrainEntity
from .train import DuploTrain


@dataclass(frozen=True, kw_only=True)
class DuploSensorDescription(SensorEntityDescription):
    value: Callable[[DuploTrain], Any]


SENSORS = [
    DuploSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda t: t.battery,
    ),
    DuploSensorDescription(
        key="measured_speed",
        translation_key="measured_speed",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda t: t.measured_speed,
    ),
    DuploSensorDescription(
        key="last_tile",
        translation_key="last_tile",
        device_class=SensorDeviceClass.ENUM,
        options=p.TILE_EVENT_TYPES,
        value=lambda t: t.last_tile,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DuploConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(DuploSensor(entry.runtime_data, d) for d in SENSORS)


class DuploSensor(DuploTrainEntity, SensorEntity):
    entity_description: DuploSensorDescription

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.train)
