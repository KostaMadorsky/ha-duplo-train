"""Read a train's permanent address over a short connection.

The hub advertises a new random Bluetooth address every time it's switched on, so the
address can't identify a train. Its primary MAC (hub property 0x0D) doesn't change.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from . import protocol as p

_LOGGER = logging.getLogger(__name__)
REPLY_TIMEOUT = 5.0


async def async_read_hub_mac(hass: HomeAssistant, address: str) -> str | None:
    """Connect, ask for the hub's primary MAC and disconnect. None if it can't be read."""
    device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
    if device is None:
        return None
    reply: asyncio.Future[str] = hass.loop.create_future()

    def on_notification(_sender: Any, data: bytearray) -> None:
        msg = p.parse(bytes(data))
        if (
            isinstance(msg, p.HubProperty)
            and msg.prop == p.PROPERTY_PRIMARY_MAC
            and (mac := p.format_mac(msg.value))
            and not reply.done()
        ):
            reply.set_result(mac)

    try:
        client = await establish_connection(
            BleakClientWithServiceCache, device, f"DUPLO train {address}", max_attempts=2
        )
    except (BleakError, TimeoutError) as err:
        _LOGGER.debug("%s: couldn't connect to read its identity: %s", address, err)
        return None
    try:
        try:
            await client.pair()  # the hub ignores commands until the link is bonded
        except (BleakError, TimeoutError, NotImplementedError) as err:
            _LOGGER.debug("%s: pair() reported %s", address, err)
        await client.start_notify(p.CHARACTERISTIC_UUID, on_notification)
        await client.write_gatt_char(
            p.CHARACTERISTIC_UUID, p.hub_property_request(p.PROPERTY_PRIMARY_MAC), response=False
        )
        return await asyncio.wait_for(reply, REPLY_TIMEOUT)
    except (BleakError, TimeoutError) as err:
        _LOGGER.debug("%s: couldn't read its identity: %s", address, err)
        return None
    finally:
        try:
            await client.disconnect()
        except BleakError:
            pass
