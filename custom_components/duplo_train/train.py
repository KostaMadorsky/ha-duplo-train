"""Connection to one DUPLO train over Home Assistant's Bluetooth stack.

Home Assistant routes the connection through whichever adapter or ESPHome
Bluetooth proxy hears the train best, so the train can roam between proxies.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import logging
import time
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    establish_connection,
)

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from . import protocol as p, sound
from .const import (
    DOMAIN,
    FRAME_HISTORY,
    LOW_BATTERY_PERCENT,
    RECONNECT_INTERVAL,
    SETTLE_DELAY,
    SETUP_WRITE_GAP,
    SUBSCRIBE_CONFIRM_TIMEOUT,
    SUBSCRIBE_RETRIES,
    UPLOAD_BLOCK_TIMEOUT,
    UPLOAD_REPLY_TIMEOUT,
    UPLOAD_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class PortState:
    """A port the hub reported as attached, and its last value."""

    device_type: int | None = None
    last_value: str | None = None


UPLOAD_IDLE = "idle"
UPLOAD_SENDING = "sending"
UPLOAD_DONE = "done"
UPLOAD_FAILED = "failed"


class DuploTrain:
    """Keeps a connection to the train while it is awake and tracks its state."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        name: str,
        model: str,
        enabled: bool,
        key: str | None = None,
        on_hub_mac: Callable[[str], None] | None = None,
    ) -> None:
        self.hass = hass
        self.address = address
        # Stable id for entities and the device: the config entry's unique id.
        self.key = key or address
        self.hub_mac: str | None = None
        self._on_hub_mac = on_hub_mac
        self.name = name
        self.model = model
        self.enabled = enabled

        self.connected = False
        self.battery: int | None = None
        self.low_voltage_alert: bool | None = None
        self.speed_setpoint = 0
        self.light: str | None = None
        self.volume: int | None = None
        self.star_tile: str | None = None
        # The last custom sound sent from Home Assistant; the train can't say.
        self.custom_sound: str | None = None
        self.upload_state = UPLOAD_IDLE
        self.upload_progress = 0
        self.upload_error: str | None = None
        self.measured_speed: int | None = None
        self.motor: int | None = None
        self.voltage: int | None = None
        self.last_tile: str | None = None
        self.last_tile_code: int | None = None
        self.ports: dict[int, PortState] = {}

        self._client: BleakClient | None = None
        self._connect_lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()
        self._last_attempt = 0.0
        self._connect_task: asyncio.Task | None = None
        self._listeners: list[Callable[[], None]] = []
        self._tile_listeners: list[Callable[[str, int | None], None]] = []
        self._tiles = p.TileTracker()
        # (port, mode) pairs the hub has confirmed subscriptions for, this connection.
        self.subscribed: set[tuple[int, int]] = set()
        self._volume_read = False  # the hub has told us its volume this connection
        self._frames: deque[tuple[datetime, str, str]] = deque(maxlen=FRAME_HISTORY)
        self._shutdown = False
        self._boot_mode: asyncio.Event | None = None

    # Listeners -----------------------------------------------------------

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def async_add_tile_listener(
        self, handler: Callable[[str, int | None], None]
    ) -> Callable[[], None]:
        self._tile_listeners.append(handler)
        return lambda: self._tile_listeners.remove(handler)

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    @property
    def moving(self) -> bool:
        """The hub reports its own motor power, including tile routines."""
        if self.motor is not None:
            return self.motor != 0
        if self.measured_speed is not None:
            return self.measured_speed != 0
        return self.speed_setpoint != 0

    @property
    def battery_low(self) -> bool | None:
        """The hub's own alert, or the percentage when the hub hasn't sent one."""
        if self.low_voltage_alert:
            return True
        if self.battery is None:
            return self.low_voltage_alert
        return self.battery <= LOW_BATTERY_PERCENT

    # Connection ----------------------------------------------------------

    @callback
    def async_on_advertisement(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        """Connect whenever the awake train advertises and we are not connected."""
        if (
            not self.enabled
            or self.connected
            or self._shutdown
            or (self._connect_task and not self._connect_task.done())
            or time.monotonic() - self._last_attempt < RECONNECT_INTERVAL
        ):
            return
        self._connect_task = self.hass.async_create_background_task(
            self._try_connect(), f"{DOMAIN} connect {self.address}"
        )

    async def _try_connect(self) -> None:
        try:
            await self.async_ensure_connected()
        except HomeAssistantError as err:
            _LOGGER.debug("%s: connection attempt failed: %s", self.name, err)

    async def async_ensure_connected(self) -> None:
        if self.connected:
            return
        if not self.enabled:
            raise HomeAssistantError(
                f"Home Assistant control of {self.name} is turned off"
            )
        async with self._connect_lock:
            if self.connected:
                return
            self._last_attempt = time.monotonic()
            await self._connect()

    async def _connect(self) -> None:
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if ble_device is None:
            raise HomeAssistantError(
                f"{self.name} isn't in range of a Bluetooth proxy or is asleep. "
                "Press the green button underneath the train, between the wheels, to wake it."
            )
        _LOGGER.debug("%s: connecting via %s", self.name, ble_device.details)
        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                ble_device,
                self.name,
                disconnected_callback=self._on_disconnect,
                ble_device_callback=lambda: bluetooth.async_ble_device_from_address(
                    self.hass, self.address, connectable=True
                )
                or ble_device,
                max_attempts=3,
            )
        except (BleakError, TimeoutError) as err:
            raise HomeAssistantError(f"Couldn't connect to {self.name}: {err}") from err

        # The hub ignores every command until the link is bonded.
        try:
            await client.pair()
        except NotImplementedError:
            _LOGGER.warning(
                "%s: the Bluetooth adapter or proxy can't pair, so the train will "
                "ignore commands. Use an ESPHome proxy with active connections",
                self.name,
            )
        except (BleakError, TimeoutError) as err:
            # Already bonded on some backends; carry on and see if it responds.
            _LOGGER.debug("%s: pair() reported %s", self.name, err)

        try:
            await client.start_notify(p.CHARACTERISTIC_UUID, self._on_notification)
        except (BleakError, TimeoutError) as err:
            await client.disconnect()
            raise HomeAssistantError(
                f"{self.name} connected but notifications failed: {err}"
            ) from err

        self._client = client
        self.connected = True
        self.ports.clear()
        self.subscribed.clear()
        self._volume_read = False
        self._tiles = p.TileTracker()
        _LOGGER.info("%s: connected", self.name)
        self._notify()

        await asyncio.sleep(SETTLE_DELAY)
        # Fixed subscriptions: the tile reader reports itself as output-only, so
        # port discovery would never subscribe to it.
        setup = [
            p.battery_enable_updates(),
            p.battery_request(),
            p.low_voltage_alert_enable(),
            p.low_voltage_alert_request(),
            *(p.input_format_setup(port, mode, delta) for port, mode, delta in p.SUBSCRIPTIONS),
            p.hub_property_request(p.PROPERTY_PRIMARY_MAC),
            p.hub_property_request(p.PROPERTY_SPEAKER_VOLUME),
        ]
        for frame in setup:
            # Spaced out: a Bluetooth proxy dropped the end of the burst sent all at
            # once (the yellow train, 2026-12-13: no speedometer, voltage or volume).
            await self._write(frame)
            await asyncio.sleep(SETUP_WRITE_GAP)
        self.hass.async_create_background_task(
            self._confirm_subscriptions(client), f"{DOMAIN} {self.name} subscriptions"
        )

    async def _confirm_subscriptions(self, client: BleakClient) -> None:
        """Send again any subscription, or the volume request, the hub hasn't answered.

        The hub confirms each subscription with a port input format message. Through
        a Bluetooth proxy writes sometimes get lost: on 2026-12-13 the yellow train
        drove for minutes without a speedometer or voltage reading, and never
        reported its volume, because the end of the requests sent at connect
        never arrived.
        """
        def unconfirmed() -> list[bytes]:
            frames = [
                p.input_format_setup(port, mode, delta)
                for port, mode, delta in p.SUBSCRIPTIONS
                if (port, mode) not in self.subscribed
            ]
            if not self._volume_read:
                frames.append(p.hub_property_request(p.PROPERTY_SPEAKER_VOLUME))
            return frames

        for _ in range(SUBSCRIBE_RETRIES):
            await asyncio.sleep(SUBSCRIBE_CONFIRM_TIMEOUT)
            if self._client is not client or not (frames := unconfirmed()):
                return
            _LOGGER.debug(
                "%s: sending again what the train didn't answer: %s",
                self.name, ", ".join(frame.hex(" ") for frame in frames),
            )
            try:
                for frame in frames:
                    await self._write(frame)
                    await asyncio.sleep(SETUP_WRITE_GAP)
            except HomeAssistantError:
                return
        await asyncio.sleep(SUBSCRIBE_CONFIRM_TIMEOUT)
        if self._client is client and (frames := unconfirmed()):
            _LOGGER.warning(
                "%s: the train didn't answer %s; press Reconnect to try again",
                self.name, ", ".join(frame.hex(" ") for frame in frames),
            )

    @callback
    def _on_disconnect(self, client: BleakClient) -> None:
        if client is not self._client and self._client is not None:
            return
        _LOGGER.info("%s: disconnected", self.name)
        self._client = None
        self.connected = False
        self.measured_speed = None
        self.motor = None
        self.speed_setpoint = 0
        self._notify()

    async def async_disconnect(self) -> None:
        client, self._client = self._client, None
        self.connected = False
        if client is not None:
            try:
                await client.disconnect()
            except BleakError as err:
                _LOGGER.debug("%s: disconnect failed: %s", self.name, err)
        self._notify()

    async def async_reconnect(self) -> None:
        """Drop the connection, if any, and connect again now."""
        if not self.enabled:
            raise HomeAssistantError(
                f"Turn on Home Assistant control for {self.name} first"
            )
        if self.upload_state == UPLOAD_SENDING:
            raise HomeAssistantError(f"{self.name} is receiving a sound; wait for it to finish")
        if self._connect_task and not self._connect_task.done():
            self._connect_task.cancel()
        await self.async_disconnect()
        self._last_attempt = 0.0
        await self.async_ensure_connected()

    async def async_set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled:
            await self.async_disconnect()
        else:
            self._last_attempt = 0.0
            if info := bluetooth.async_last_service_info(
                self.hass, self.address, connectable=True
            ):
                self.async_on_advertisement(info, bluetooth.BluetoothChange.ADVERTISEMENT)
        self._notify()

    async def async_shutdown(self) -> None:
        self._shutdown = True
        if self._connect_task and not self._connect_task.done():
            self._connect_task.cancel()
        await self.async_disconnect()

    # Writing -------------------------------------------------------------

    async def _write(self, frame: bytes) -> None:
        client = self._client
        if client is None:
            raise HomeAssistantError(f"{self.name} isn't connected")
        async with self._write_lock:
            self._record("out", frame)
            try:
                await client.write_gatt_char(p.CHARACTERISTIC_UUID, frame, response=False)
            except (BleakError, TimeoutError) as err:
                raise HomeAssistantError(f"Couldn't send to {self.name}: {err}") from err

    async def _command(self, frame: bytes) -> None:
        await self.async_ensure_connected()
        await self._write(frame)

    async def async_set_speed(self, speed: int) -> None:
        await self._command(p.motor(speed))
        self.speed_setpoint = max(-100, min(100, int(speed)))
        self._notify()

    async def async_stop(self) -> None:
        await self.async_set_speed(0)

    async def async_set_light(self, colour: str) -> None:
        await self._command(p.light(colour))
        self.light = colour
        self._notify()

    async def async_horn(self) -> None:
        await self._command(p.horn())

    async def async_set_star_tile(self, name: str) -> None:
        await self._command(p.star_tile_sound(name))
        self.star_tile = name
        self._notify()

    async def async_set_volume(self, level: int) -> None:
        level = max(0, min(100, int(level)))
        await self._command(p.speaker_volume(level))
        self.volume = level
        self._notify()
        # Read it back, so the value shown is the one the train holds.
        await self._write(p.hub_property_request(p.PROPERTY_SPEAKER_VOLUME))

    # Custom sound --------------------------------------------------------

    async def async_upload_sound(self, pcm: bytes, name: str) -> None:
        """Send a sound to the train and make the purple tile play it.

        The exchange is the DUPLO app's: announce the sound, switch the hub to
        boot mode (it stays connected), then write the image over the TI OAD
        service, one block per request from the hub, and finally choose the
        custom sound for the purple tile. It takes about 20 seconds.
        """
        # Turned off in the user interface and the websocket command; see
        # SOUND_UPLOAD_ENABLED in const.py for why and what's needed first.
        if self.upload_state == UPLOAD_SENDING:
            raise HomeAssistantError(f"{self.name} is already receiving a sound")
        image = sound.build_image(pcm)
        await self.async_ensure_connected()
        client = self._client
        if client is None:
            raise HomeAssistantError(f"{self.name} isn't connected")
        self.upload_state = UPLOAD_SENDING
        self.upload_progress = 0
        self.upload_error = None
        self._notify()
        try:
            async with asyncio.timeout(UPLOAD_TIMEOUT):
                await self._upload(client, image)
        except (BleakError, TimeoutError, HomeAssistantError) as err:
            self.upload_state = UPLOAD_FAILED
            self.upload_error = str(err) or "The train stopped answering"
            _LOGGER.warning("%s: sending the sound failed: %s", self.name, self.upload_error)
            self._notify()
            raise HomeAssistantError(
                f"Couldn't send the sound to {self.name}: {self.upload_error}"
            ) from err
        finally:
            self._boot_mode = None
            for uuid in (sound.OAD_IDENTIFY_UUID, sound.OAD_CONTROL_UUID):
                try:
                    await client.stop_notify(uuid)
                except (BleakError, TimeoutError, ValueError, KeyError) as err:
                    _LOGGER.debug("%s: stop_notify %s: %s", self.name, uuid, err)
        self.custom_sound = name
        self.star_tile = "custom_sound"
        self.upload_state = UPLOAD_DONE
        self.upload_progress = 100
        self._notify()

    async def _upload(self, client: BleakClient, image: bytes) -> None:
        control: asyncio.Queue[bytes] = asyncio.Queue()
        identify: asyncio.Queue[bytes] = asyncio.Queue()

        def on_control(_sender: Any, data: bytearray) -> None:
            control.put_nowait(bytes(data))

        def on_identify(_sender: Any, data: bytearray) -> None:
            identify.put_nowait(bytes(data))

        async def write(uuid: str, data: bytes, record: bool = True) -> None:
            if record:
                self._record("out", data)
            async with self._write_lock:
                await client.write_gatt_char(uuid, data, response=False)

        async def reply(queue: asyncio.Queue[bytes], first: int | None = None) -> bytes:
            while True:
                data = await asyncio.wait_for(queue.get(), UPLOAD_REPLY_TIMEOUT)
                self._record("in", data)
                if first is None or (data and data[0] == first):
                    return data

        async def command(cmd: int) -> bytes:
            await write(sound.OAD_CONTROL_UUID, bytes([cmd]))
            return await reply(control, cmd)

        await client.start_notify(sound.OAD_IDENTIFY_UUID, on_identify)
        await client.start_notify(sound.OAD_CONTROL_UUID, on_control)

        self._boot_mode = asyncio.Event()
        await self._write(p.prepare_sound_upload())
        await self._write(p.boot_mode())
        try:
            await asyncio.wait_for(self._boot_mode.wait(), UPLOAD_REPLY_TIMEOUT)
        except TimeoutError as err:
            raise HomeAssistantError("The train didn't get ready for the sound") from err

        await command(sound.OAD_GET_SW_VERSION)
        size_reply = await command(sound.OAD_GET_BLOCK_SIZE)
        block_size = int.from_bytes(size_reply[1:3], "little")
        mtu = getattr(client, "mtu_size", None)
        _LOGGER.debug("%s: OAD block size %s, MTU %s", self.name, block_size, mtu)
        if block_size <= 4:
            raise HomeAssistantError(f"The train asked for {block_size}-byte blocks")
        if mtu and block_size > mtu - 3:
            # Some backends report the default MTU of 23 although the link is
            # larger (Windows did, and the train took 244-byte blocks), so
            # leave it to the train.
            _LOGGER.debug("%s: MTU %s reported smaller than the block size", self.name, mtu)

        await write(sound.OAD_IDENTIFY_UUID, sound.image_identify(image))
        accepted = await reply(identify)
        if accepted[:1] != b"\x00":
            raise HomeAssistantError(f"The train refused the sound (0x{accepted.hex()})")

        total = sound.block_count(image, block_size)
        await write(sound.OAD_CONTROL_UUID, bytes([sound.OAD_START]))
        while True:
            data = await asyncio.wait_for(control.get(), UPLOAD_BLOCK_TIMEOUT)
            # The hub asks for each block in turn and asks again after a lost
            # one, so answer only its latest request.
            while not control.empty():
                data = control.get_nowait()
            request = sound.parse_block_request(data)
            if request is None:
                continue
            status, number = request
            if status == sound.OAD_STATUS_COMPLETE:
                self._record("in", data)
                break
            if status != sound.OAD_STATUS_OK or number >= total:
                self._record("in", data)
                raise HomeAssistantError(
                    f"The train stopped the transfer (status 0x{status:02x}, block {number})"
                )
            await write(sound.OAD_BLOCK_UUID, sound.block(image, number, block_size), record=False)
            progress = number * 100 // total
            if progress >= self.upload_progress + 5:
                self.upload_progress = progress
                self._notify()

        enabled = await command(sound.OAD_ENABLE_IMAGE)
        if enabled[1:2] != b"\x00":
            raise HomeAssistantError(f"The train didn't accept the sound (0x{enabled.hex()})")
        await command(sound.OAD_FINISH)
        await self._write(p.star_tile_sound("custom_sound"))

    # Reading -------------------------------------------------------------

    def _record(self, direction: str, frame: bytes) -> None:
        self._frames.append((dt_util.utcnow(), direction, frame.hex(" ")))
        _LOGGER.debug("%s %s %s", self.name, "->" if direction == "out" else "<-", frame.hex(" "))

    def _send_soon(self, frame: bytes) -> None:
        async def send() -> None:
            try:
                await self._write(frame)
            except HomeAssistantError as err:
                _LOGGER.debug("%s: %s", self.name, err)

        self.hass.async_create_background_task(send(), f"{DOMAIN} write {self.address}")

    @callback
    def _on_notification(self, _sender: Any, data: bytearray) -> None:
        frame = bytes(data)
        self._record("in", frame)
        msg = p.parse(frame)

        if isinstance(msg, p.Battery):
            # The reading sags under motor load, so keep the last one taken at rest
            # (as the 10427 MQTT bridge does). The first reading is always kept.
            if 0 <= msg.percent <= 100 and (self.battery is None or not self.moving):
                self.battery = msg.percent
                self._notify()
        elif isinstance(msg, p.HubProperty):
            if msg.prop == p.PROPERTY_PRIMARY_MAC and (mac := p.format_mac(msg.value)):
                self.hub_mac = mac
                if self._on_hub_mac:
                    self._on_hub_mac(mac)
            elif msg.prop == p.PROPERTY_SPEAKER_VOLUME and msg.value:
                self.volume = msg.value[0]
                self._volume_read = True
                self._notify()
        elif isinstance(msg, p.HubAlert):
            if msg.alert == p.ALERT_LOW_VOLTAGE:
                self.low_voltage_alert = msg.active
                self._notify()
        elif isinstance(msg, p.AttachedIO):
            if msg.event == 0:
                self.ports.pop(msg.port, None)
            else:
                self.ports[msg.port] = PortState(device_type=msg.device_type)
        elif isinstance(msg, p.PortInputFormat):
            self.subscribed.add((msg.port, msg.mode))
        elif isinstance(msg, p.PortValue):
            self._on_port_value(msg)
        elif isinstance(msg, p.HubAction):
            if msg.action == p.HUB_ACTION_BOOT_MODE and self._boot_mode is not None:
                self._boot_mode.set()
            elif msg.action in (p.HUB_ACTION_WILL_SWITCH_OFF, p.HUB_ACTION_WILL_DISCONNECT):
                _LOGGER.info("%s: train is switching off", self.name)
        elif isinstance(msg, p.GenericError):
            _LOGGER.debug(
                "%s: hub rejected command 0x%02x with error 0x%02x",
                self.name, msg.command, msg.code,
            )

    def _on_port_value(self, msg: p.PortValue) -> None:
        self.ports.setdefault(msg.port, PortState()).last_value = msg.raw.hex(" ")
        if msg.port == p.PORT_TAG:
            code = p.decode_unsigned(msg.raw)
            if (name := self._tiles.update(code)) is not None:
                self.last_tile = name
                self.last_tile_code = code
                _LOGGER.debug("%s: tile %s (code %s)", self.name, name, code)
                for handler in list(self._tile_listeners):
                    handler(name, code)
                self._notify()
        elif msg.port == p.PORT_SPEEDOMETER:
            self.measured_speed = p.decode_signed(msg.raw[:1])
            self._notify()
        elif msg.port == p.PORT_VOLTAGE:
            self.voltage = p.decode_unsigned(msg.raw[:2])
            self._notify()
        elif msg.port == p.PORT_MULTI and (motor := p.motor_event(msg.raw)) is not None:
            self.motor = motor
            # The speedometer reports only changes, so a train that hasn't moved
            # since connecting never sends a reading. Its stopped motor says 0.
            if motor == 0 and self.measured_speed is None:
                self.measured_speed = 0
            self._notify()
        elif msg.port == p.PORT_MULTI and (star := p.star_tile_event(msg.raw)) is not None:
            self.star_tile = star
            self._notify()

    # Diagnostics ---------------------------------------------------------

    def as_diagnostics(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "model": self.model,
            "enabled": self.enabled,
            "connected": self.connected,
            "battery": self.battery,
            "low_voltage_alert": self.low_voltage_alert,
            "speed_setpoint": self.speed_setpoint,
            "measured_speed": self.measured_speed,
            "light": self.light,
            "volume": self.volume,
            "star_tile": self.star_tile,
            "custom_sound": self.custom_sound,
            "upload_state": self.upload_state,
            "upload_progress": self.upload_progress,
            "upload_error": self.upload_error,
            "last_tile": self.last_tile,
            "last_tile_code": self.last_tile_code,
            "motor": self.motor,
            "voltage_mv": self.voltage,
            "ports": {
                f"0x{port_id:02x}": {
                    "device_type": None if s.device_type is None else f"0x{s.device_type:04x}",
                    "last_value": s.last_value,
                }
                for port_id, s in sorted(self.ports.items())
            },
            "subscriptions_confirmed": [f"0x{port:02x} mode {mode}" for port, mode in sorted(self.subscribed)],
            "frames": [
                f"{when.isoformat()} {direction} {hexdata}"
                for when, direction, hexdata in self._frames
            ],
        }
