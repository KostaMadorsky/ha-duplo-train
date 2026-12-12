"""Base entity for a DUPLO train."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription

from .const import DOMAIN
from .train import DuploTrain


class DuploTrainEntity(Entity):
    """Controls are available only while Home Assistant is connected to the train."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _always_available = False

    def __init__(self, train: DuploTrain, description: EntityDescription) -> None:
        self.train = train
        self.entity_description = description
        # The key never changes, though the train's Bluetooth address does.
        self._attr_unique_id = f"{train.key}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, train.key)},
            connections={(CONNECTION_BLUETOOTH, train.address)},
            name=train.name,
            manufacturer="LEGO",
            model=train.model,
        )

    @property
    def available(self) -> bool:
        return self._always_available or self.train.connected

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.train.async_add_listener(self.async_write_ha_state))
