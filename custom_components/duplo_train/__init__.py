"""LEGO DUPLO Train integration."""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant

from . import protocol as p
from .const import CONF_ENABLED, CONF_SYSTEM_TYPE
from .train import DuploTrain

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

type DuploConfigEntry = ConfigEntry[DuploTrain]


async def async_setup_entry(hass: HomeAssistant, entry: DuploConfigEntry) -> bool:
    address = entry.data[CONF_ADDRESS]
    system = entry.data.get(CONF_SYSTEM_TYPE)
    train = DuploTrain(
        hass,
        address,
        entry.title,
        p.SYSTEM_TYPE_MODELS.get(system, "DUPLO Train"),
        enabled=entry.options.get(CONF_ENABLED, True),
    )
    entry.runtime_data = train

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            train.async_on_advertisement,
            bluetooth.BluetoothCallbackMatcher(address=address, connectable=True),
            bluetooth.BluetoothScanningMode.ACTIVE,
        )
    )
    if info := bluetooth.async_last_service_info(hass, address, connectable=True):
        train.async_on_advertisement(info, bluetooth.BluetoothChange.ADVERTISEMENT)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DuploConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_shutdown()
    return unloaded
