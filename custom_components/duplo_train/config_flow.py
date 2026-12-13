"""Config flow: one entry per train, found through Bluetooth discovery.

A train advertises a new random address every time it's switched on. Discovery
connects briefly to read its permanent address (hub MAC) and, if the train is already
set up, moves that entry to the new address instead of offering a new train.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from . import protocol as p
from .const import CONF_COLOUR, CONF_HUB_MAC, CONF_SYSTEM_TYPE, DOMAIN, TRAIN_COLOURS
from .identity import async_read_hub_mac

CONF_TRAIN = "train"
NEW_TRAIN = "new"


def _system(info: BluetoothServiceInfoBleak) -> int | None:
    return p.system_type(info.manufacturer_data.get(p.LEGO_MANUFACTURER_ID))


def _is_train(info: BluetoothServiceInfoBleak) -> bool:
    """A DUPLO hub. Other Powered Up hubs share the service UUID, so they're skipped."""
    if p.LEGO_MANUFACTURER_ID in info.manufacturer_data:
        return p.is_duplo(_system(info))
    return p.SERVICE_UUID in info.service_uuids


def _title(mac: str) -> str:
    # Both trains advertise the same name, so add the end of the permanent address.
    return f"DUPLO Train {mac[-5:].replace(':', '')}"


class DuploTrainConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._info: BluetoothServiceInfoBleak | None = None
        self._mac: str | None = None
        self._discovered: dict[str, BluetoothServiceInfoBleak] = {}

    def _entry_at(self, address: str) -> ConfigEntry | None:
        for entry in self._async_current_entries(include_ignore=False):
            if entry.data.get(CONF_ADDRESS) == address:
                return entry
        return None

    def _legacy_entries(self) -> list[ConfigEntry]:
        """Trains added before identities were read: their permanent address is unknown."""
        return [
            entry
            for entry in self._async_current_entries(include_ignore=False)
            if CONF_HUB_MAC not in entry.data
        ]

    def _move(self, entry: ConfigEntry, reason: str) -> ConfigFlowResult:
        """Point an existing train at its new address and reload it."""
        assert self._info is not None and self._mac is not None
        self.hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_ADDRESS: self._info.address, CONF_HUB_MAC: self._mac},
        )
        self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return self.async_abort(reason=reason)

    async def _async_identify(self, info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        mac = await async_read_hub_mac(self.hass, info.address)
        if mac is None:
            return self.async_abort(reason="cannot_connect")
        self._info, self._mac = info, mac
        for entry in self._async_current_entries(include_ignore=True):
            if mac in (entry.data.get(CONF_HUB_MAC), entry.unique_id):
                if entry.source == SOURCE_IGNORE:
                    return self.async_abort(reason="already_configured")
                return self._move(entry, "already_configured")
        await self.async_set_unique_id(mac, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"name": _title(mac)}
        if self._legacy_entries():
            return await self.async_step_link()
        return await self.async_step_bluetooth_confirm()

    def _create(self, colour: str = "none") -> ConfigFlowResult:
        assert self._info is not None and self._mac is not None
        return self.async_create_entry(
            options={CONF_COLOUR: colour},
            title=_title(self._mac),
            data={
                CONF_ADDRESS: self._info.address,
                CONF_SYSTEM_TYPE: _system(self._info),
                CONF_HUB_MAC: self._mac,
            },
        )

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        if not _is_train(discovery_info):
            return self.async_abort(reason="not_supported")
        if self._entry_at(discovery_info.address):
            return self.async_abort(reason="already_configured")
        return await self._async_identify(discovery_info)

    async def async_step_link(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask whether this is a new train or one added before identities were read."""
        assert self._mac is not None
        legacy = {entry.entry_id: entry for entry in self._legacy_entries()}
        if user_input is not None:
            choice = user_input[CONF_TRAIN]
            if choice in legacy:
                return self._move(legacy[choice], "linked")
            return await self.async_step_bluetooth_confirm()
        options = {NEW_TRAIN: f"A new train ({_title(self._mac)})"}
        options.update({entry_id: entry.title for entry_id, entry in legacy.items()})
        return self.async_show_form(
            step_id="link",
            data_schema=vol.Schema({vol.Required(CONF_TRAIN, default=NEW_TRAIN): vol.In(options)}),
            description_placeholders={"name": _title(self._mac)},
        )

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._mac is not None
        if user_input is not None:
            return self._create(user_input.get(CONF_COLOUR, "none"))
        return self.async_show_form(
            step_id="bluetooth_confirm",
            data_schema=vol.Schema(
                {vol.Required(CONF_COLOUR, default="none"): SelectSelector(
                    SelectSelectorConfig(
                        options=TRAIN_COLOURS,
                        translation_key="colour",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )}
            ),
            description_placeholders={"name": _title(self._mac)},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return await self._async_identify(self._discovered[user_input[CONF_ADDRESS]])

        for info in async_discovered_service_info(self.hass, connectable=True):
            if _is_train(info) and not self._entry_at(info.address):
                self._discovered[info.address] = info
        if not self._discovered:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(
                        {
                            address: f"DUPLO train ({address})"
                            for address in self._discovered
                        }
                    )
                }
            ),
        )
