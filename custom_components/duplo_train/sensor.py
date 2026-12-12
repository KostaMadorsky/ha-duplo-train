"""Battery, voltage, speed, motor and last tile for the DUPLO train."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfElectricPotential
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DuploConfigEntry
from . import protocol as p
from .entity import DuploTrainEntity
from .train import DuploTrain


@dataclass(frozen=True, kw_only=True)
class DuploSensorDescription(SensorEntityDescription):
    value: Callable[[DuploTrain], Any]
    # Keep showing the last value while the train sleeps, and across restarts.
    keep_last: bool = False


SENSORS = [
    DuploSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda t: t.battery,
        keep_last=True,
    ),
    DuploSensorDescription(
        key="voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        suggested_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=2,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda t: t.voltage,
    ),
    DuploSensorDescription(
        key="motor",
        translation_key="motor",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda t: t.motor,
    ),
    DuploSensorDescription(
        key="measured_speed",
        translation_key="measured_speed",
        native_unit_of_measurement=PERCENTAGE,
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


class DuploSensor(DuploTrainEntity, RestoreSensor):
    entity_description: DuploSensorDescription
    _restored: Any = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self.entity_description.keep_last and (
            last := await self.async_get_last_sensor_data()
        ):
            self._restored = last.native_value

    @property
    def available(self) -> bool:
        return self.entity_description.keep_last or super().available

    @property
    def native_value(self) -> Any:
        value = self.entity_description.value(self.train)
        if value is None and self.entity_description.keep_last:
            return self._restored
        return value
