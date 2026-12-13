"""Websocket commands the cab card uses for the sound library."""

from __future__ import annotations

import base64
import binascii
import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr

from . import sound
from .const import DOMAIN, SOUND_UPLOAD_ENABLED
from .library import SoundLibrary
from .train import UPLOAD_SENDING, DuploTrain

_LOGGER = logging.getLogger(__name__)
# Base64 of the longest sound, with room to spare.
MAX_AUDIO_B64 = (sound.MAX_SAMPLES // 3 + 1) * 4 + 1024


@callback
def async_register(hass: HomeAssistant) -> None:
    for handler in (ws_list, ws_get, ws_add, ws_delete, ws_send):
        websocket_api.async_register_command(hass, handler)


def _library(hass: HomeAssistant) -> SoundLibrary:
    return hass.data[DOMAIN]


def _train(hass: HomeAssistant, device_id: str) -> DuploTrain | None:
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    entry_ids = [device.config_entry_id] if getattr(device, "config_entry_id", None) else device.config_entries
    for entry_id in entry_ids:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry and entry.domain == DOMAIN and isinstance(getattr(entry, "runtime_data", None), DuploTrain):
            return entry.runtime_data
    return None


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/sounds"})
@callback
def ws_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The library, with the limits the card needs to prepare a new sound."""
    connection.send_result(
        msg["id"],
        {
            "upload_enabled": SOUND_UPLOAD_ENABLED,
            "sounds": _library(hass).sounds(),
            "sample_rate": sound.SAMPLE_RATE,
            "max_samples": sound.MAX_SAMPLES,
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/sounds/get", vol.Required("sound_id"): str}
)
@websocket_api.async_response
async def ws_get(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """A sound as a WAV file, for the card's preview."""
    try:
        audio = await _library(hass).async_audio(msg["sound_id"])
    except KeyError:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such sound")
        return
    connection.send_result(msg["id"], {"wav": base64.b64encode(sound.to_wav(audio)).decode()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/sounds/add",
        vol.Required("name"): vol.All(str, vol.Length(max=200)),
        # Unsigned 8-bit samples at 22,050 Hz, base64.
        vol.Required("audio"): vol.All(str, vol.Length(min=4, max=MAX_AUDIO_B64)),
    }
)
@websocket_api.async_response
async def ws_add(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        audio = base64.b64decode(msg["audio"], validate=True)
        added = await _library(hass).async_add(msg["name"], audio)
    except (binascii.Error, ValueError) as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    connection.send_result(msg["id"], {"sound": added})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/sounds/delete", vol.Required("sound_id"): str}
)
@websocket_api.async_response
async def ws_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        await _library(hass).async_delete(msg["sound_id"])
    except KeyError:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such sound")
        return
    except ValueError as err:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_ALLOWED, str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/sounds/send",
        vol.Required("device_id"): str,
        vol.Required("sound_id"): str,
    }
)
@websocket_api.async_response
async def ws_send(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Start sending a sound to a train. Progress shows on its purple tile select."""
    if not SOUND_UPLOAD_ENABLED:
        # See SOUND_UPLOAD_ENABLED in const.py: a failed send left trains unusable.
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_ALLOWED,
            "Sending sounds from Home Assistant is turned off because it can leave the "
            "train unusable. Upload custom sounds with the LEGO DUPLO app.",
        )
        return
    library = _library(hass)
    train = _train(hass, msg["device_id"])
    if train is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such train")
        return
    if (name := library.name(msg["sound_id"])) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such sound")
        return
    if train.upload_state == UPLOAD_SENDING:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_ALLOWED, f"{train.name} is already receiving a sound")
        return
    if not train.connected:
        connection.send_error(
            msg["id"], websocket_api.ERR_HOME_ASSISTANT_ERROR,
            f"{train.name} is asleep. Press the green button underneath the train, between the wheels, to wake it.",
        )
        return
    audio = await library.async_audio(msg["sound_id"])

    async def send() -> None:
        try:
            await train.async_upload_sound(audio, name)
        except HomeAssistantError as err:
            _LOGGER.debug("%s", err)
            return
        await library.async_set_train_sound(train.key, msg["sound_id"], name)

    hass.async_create_background_task(send(), f"{DOMAIN} send sound {train.address}")
    connection.send_result(msg["id"])
