"""LEGO DUPLO Train integration."""

from __future__ import annotations

import json
from pathlib import Path

from homeassistant.components import bluetooth
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType

from . import protocol as p, websocket
from .const import (
    CONF_COLOUR,
    CONF_ENABLED,
    CONF_HUB_MAC,
    CONF_SYSTEM_TYPE,
    DOMAIN,
    TRAIN_COLOURS,
)
from .library import SoundLibrary
from .train import DuploTrain

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARD_URL = f"/{DOMAIN}/duplo-train-card.js"
CARD_FILE = Path(__file__).parent / "frontend" / "duplo-train-card.js"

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


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the cab card, load it on every dashboard, and open the sound library."""
    library = SoundLibrary(hass)
    await library.async_load()
    hass.data[DOMAIN] = library
    websocket.async_register(hass)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_FILE), cache_headers=False)]
    )
    manifest = await hass.async_add_executor_job(
        (Path(__file__).parent / "manifest.json").read_text
    )
    # The version in the URL makes browsers fetch the card again after an update.
    add_extra_js_url(hass, f"{CARD_URL}?v={json.loads(manifest)['version']}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: DuploConfigEntry) -> bool:
    address = entry.data[CONF_ADDRESS]
    system = entry.data.get(CONF_SYSTEM_TYPE)

    @callback
    def remember_hub_mac(mac: str) -> None:
        # Lets discovery recognise this train after it changes its Bluetooth address.
        if entry.data.get(CONF_HUB_MAC) != mac:
            hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_HUB_MAC: mac})

    train = DuploTrain(
        hass,
        address,
        entry.title,
        p.SYSTEM_TYPE_MODELS.get(system, "DUPLO Train"),
        enabled=entry.options.get(CONF_ENABLED, True),
        key=entry.unique_id or address,
        on_hub_mac=remember_hub_mac,
    )
    train.custom_sound = hass.data[DOMAIN].train_sound(train.key)
    if CONF_COLOUR not in entry.options:
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, CONF_COLOUR: _guess_colour(hass, entry, train.key)}
        )
    entry.runtime_data = train

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_keep_current_address(hass, train.key, address)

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


def _guess_colour(hass: HomeAssistant, entry: ConfigEntry, key: str) -> str:
    """For a train added before colours: the colour its name mentions, like "DUPLO Train - Yellow"."""
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, key)})
    names = [entry.title, device and device.name_by_user, device and device.name]
    words = " ".join(name for name in names if name).lower().replace("-", " ").split()
    return next((colour for colour in TRAIN_COLOURS[1:] if colour in words), "none")


@callback
def async_keep_current_address(hass: HomeAssistant, key: str, address: str) -> None:
    """Keep only the train's current Bluetooth address on its device.

    The train advertises a new random address at every power-on, and the
    entities' device info adds each one, so without this the device page lists
    every address the train ever used.
    """
    registry = dr.async_get(hass)
    device = registry.async_get_device(identifiers={(DOMAIN, key)})
    wanted = {(dr.CONNECTION_BLUETOOTH, address)}
    if device is not None and device.connections != wanted:
        registry.async_update_device(device.id, new_connections=wanted)


async def async_unload_entry(hass: HomeAssistant, entry: DuploConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_shutdown()
    return unloaded
