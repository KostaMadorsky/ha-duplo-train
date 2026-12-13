"""Drive the discovery flow inside the Home Assistant image with faked identities.

Trains advertise a new random address at every power-on; the flow must follow a known
train to its new address instead of offering it again.
Run: MSYS_NO_PATHCONV=1 docker run --rm -v <repo>:/repo -w /tmp --entrypoint python \
       ghcr.io/home-assistant/home-assistant:<version> /repo/tests/ha/sim_flow.py
"""

import asyncio
import os
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, "/repo")

from bleak.backends.device import BLEDevice  # noqa: E402

from homeassistant import bootstrap, config_entries, loader  # noqa: E402
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402


DOMAIN = "duplo_train"
YELLOW_MAC = "9C:9A:C0:12:34:56"
GREEN_MAC = "11:22:33:44:55:66"


def info(address: str) -> BluetoothServiceInfoBleak:
    return BluetoothServiceInfoBleak(
        name="DUPLO Train   ",
        address=address,
        rssi=-60,
        manufacturer_data={919: bytes.fromhex("002102ff0100")},
        service_data={},
        service_uuids=[],
        source="local",
        device=BLEDevice(address, "DUPLO Train   ", {}),
        advertisement=None,
        connectable=True,
        time=0,
        tx_power=None,
    )


async def main() -> None:
    config_dir = tempfile.mkdtemp()
    os.symlink("/repo/custom_components", os.path.join(config_dir, "custom_components"))
    hass = HomeAssistant(config_dir)
    hass.config.skip_pip = True
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    await bootstrap.async_load_base_functionality(hass)  # config entries and registries

    legacy = config_entries.ConfigEntry(
        data={"address": "72:10:20:30:56:78", "system_type": 33},
        discovery_keys={},
        domain=DOMAIN,
        minor_version=1,
        options={},
        source="bluetooth",
        title="DUPLO Train 5678",
        unique_id="72:10:20:30:56:78",
        version=1,
        subentries_data=None,
    )
    await hass.config_entries.async_add(legacy)

    macs = {"7A:55:66:77:88:02": YELLOW_MAC, "62:01:02:03:04:05": YELLOW_MAC,
            "6A:11:22:33:44:01": GREEN_MAC, "55:00:00:00:00:01": None}

    async def read_mac(_hass, address):
        return macs[address]

    async def discover(address):
        return await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "bluetooth"}, data=info(address)
        )

    with (
        patch("custom_components.duplo_train.config_flow.async_read_hub_mac", read_mac),
        # The flow needs none of the integration's dependencies (Bluetooth, HTTP, frontend).
        patch("homeassistant.config_entries.async_process_deps_reqs", return_value=None),
        patch("custom_components.duplo_train.async_setup", return_value=True),
        patch("custom_components.duplo_train.async_setup_entry", return_value=True),
        patch("custom_components.duplo_train.async_unload_entry", return_value=True),
    ):
        # 1. The yellow train wakes at a new address. Its old entry has no identity yet,
        #    so the flow asks whether it's new or that train.
        result = await discover("7A:55:66:77:88:02")
        assert result["type"] == "form" and result["step_id"] == "link", result
        options = result["data_schema"].schema["train"].container
        assert set(options) == {"new", legacy.entry_id}, options
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"train": legacy.entry_id}
        )
        assert result["type"] == "abort" and result["reason"] == "linked", result
        await hass.async_block_till_done()
        assert legacy.data["address"] == "7A:55:66:77:88:02", legacy.data
        assert legacy.data["hub_mac"] == YELLOW_MAC
        assert legacy.unique_id == "72:10:20:30:56:78", "unique id must stay: entities key on it"

        # 2. Switched off and on again: yet another address. It's followed silently.
        result = await discover("62:01:02:03:04:05")
        assert result["type"] == "abort" and result["reason"] == "already_configured", result
        await hass.async_block_till_done()
        assert legacy.data["address"] == "62:01:02:03:04:05", legacy.data

        # 3. Its current address is already known: nothing to do, no connection.
        result = await discover("62:01:02:03:04:05")
        assert result["type"] == "abort" and result["reason"] == "already_configured", result

        # 4. A second train: no legacy entries remain, so it's offered as new.
        result = await discover("6A:11:22:33:44:01")
        assert result["type"] == "form" and result["step_id"] == "bluetooth_confirm", result
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["type"] == "create_entry", result
        assert result["title"] == "DUPLO Train 5566", result["title"]
        assert result["result"].unique_id == GREEN_MAC
        assert result["data"]["hub_mac"] == GREEN_MAC
        assert result["options"] == {"colour": "none"}, result["options"]

        # 5. A train that can't be read (asleep, or connected to the LEGO app).
        result = await discover("55:00:00:00:00:01")
        assert result["type"] == "abort" and result["reason"] == "cannot_connect", result

    # 6. The device keeps only the current address, dropping the ones from earlier wakes.
    from homeassistant.helpers import device_registry as dr
    from custom_components.duplo_train import async_keep_current_address

    registry = dr.async_get(hass)
    old = {(dr.CONNECTION_BLUETOOTH, a) for a in ("72:10:20:30:56:78", "7A:55:66:77:88:02")}
    device = registry.async_get_or_create(
        config_entry_id=legacy.entry_id, identifiers={(DOMAIN, legacy.unique_id)}, connections=old
    )
    async_keep_current_address(hass, legacy.unique_id, "62:01:02:03:04:05")
    device = registry.async_get(device.id)
    assert device.connections == {(dr.CONNECTION_BLUETOOTH, "62:01:02:03:04:05")}, device.connections

    # 7. A train added before colours takes the colour its name mentions.
    from custom_components.duplo_train import _guess_colour

    assert _guess_colour(hass, legacy, legacy.unique_id) == "none"
    registry.async_update_device(device.id, name_by_user="DUPLO Train - Yellow")
    assert _guess_colour(hass, legacy, legacy.unique_id) == "yellow"

    await hass.async_stop(force=True)
    print("flow ok")


asyncio.run(main())
