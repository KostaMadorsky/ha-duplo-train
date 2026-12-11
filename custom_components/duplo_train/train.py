"""Connection to one DUPLO train over Home Assistant's Bluetooth stack.

Home Assistant routes the connection through whichever adapter or ESPHome
Bluetooth proxy hears the train best, so the train can roam between proxies.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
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

from . import protocol as p
from .const import (
    DOMAIN,
    FRAME_HISTORY,
    LOW_BATTERY_PERCENT,
    RECONNECT_INTERVAL,
    SETTLE_DELAY,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class PortState:
    """What the hub told us about one of its ports."""

    device_type: int | None = None
    mode_count: int = 0
    input_modes: int = 0
    output_modes: int = 0
    mode_names: dict[int, str] = field(default_factory=dict)
    kind: str | None = None
    mode: int | None = None
    last_value: str | None = None

    @property
    def names_complete(self) -> bool:
        wanted = {m for m in range(self.mode_count) if self.input_modes >> m & 1}
        return bool(wanted) and wanted <= self.mode_names.keys()


class DuploTrain:
    """Keeps a connection to the train while it is awake and tracks its state."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        name: str,
        model: str,
        enabled: bool,
    ) -> None:
        self.hass = hass
        self.address = address
        self.name = name
        self.model = model
        self.enabled = enabled

        self.connected = False
        self.battery: int | None = None
        self.low_voltage_alert: bool | None = None
        self.speed_setpoint = 0
        self.light: str | None = None
        self.measured_speed: int | None = None
        self.last_tile: str | None = None
        self.last_tile_value: int | None = None
        self.ports: dict[int, PortState] = {}

        self._client: BleakClient | None = None
        self._connect_lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()
        self._last_attempt = 0.0
        self._connect_task: asyncio.Task | None = None
        self._listeners: list[Callable[[], None]] = []
        self._tile_listeners: list[Callable[[str, int], None]] = []
        self._tiles = p.TileTracker()
        self._frames: deque[tuple[datetime, str, str]] = deque(maxlen=FRAME_HISTORY)
        self._shutdown = False

    # Listeners -----------------------------------------------------------

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def async_add_tile_listener(
        self, handler: Callable[[str, int], None]
    ) -> Callable[[], None]:
        self._tile_listeners.append(handler)
        return lambda: self._tile_listeners.remove(handler)

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    @property
    def moving(self) -> bool:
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
                "Press the button on top of the train to wake it."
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
        self._tiles = p.TileTracker()
        _LOGGER.info("%s: connected", self.name)
        self._notify()

        await asyncio.sleep(SETTLE_DELAY)
        await self._write(p.battery_enable_updates())
        await self._write(p.battery_request())
        await self._write(p.low_voltage_alert_enable())
        await self._write(p.low_voltage_alert_request())

    @callback
    def _on_disconnect(self, client: BleakClient) -> None:
        if client is not self._client and self._client is not None:
            return
        _LOGGER.info("%s: disconnected", self.name)
        self._client = None
        self.connected = False
        self.measured_speed = None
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

    async def async_play_sound(self, name: str) -> None:
        await self._command(p.sound(name))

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
        elif isinstance(msg, p.HubAlert):
            if msg.alert == p.ALERT_LOW_VOLTAGE:
                self.low_voltage_alert = msg.active
                self._notify()
        elif isinstance(msg, p.AttachedIO):
            if msg.event == 0:
                self.ports.pop(msg.port, None)
            else:
                self.ports[msg.port] = PortState(device_type=msg.device_type)
                self._send_soon(p.port_info_request(msg.port))
        elif isinstance(msg, p.PortInfo):
            port = self.ports.setdefault(msg.port, PortState())
            port.mode_count = msg.mode_count
            port.input_modes = msg.input_modes
            port.output_modes = msg.output_modes
            for mode in range(msg.mode_count):
                if msg.input_modes >> mode & 1:
                    self._send_soon(p.port_mode_name_request(msg.port, mode))
        elif isinstance(msg, p.PortModeName):
            port = self.ports.setdefault(msg.port, PortState())
            port.mode_names[msg.mode] = msg.name
            if port.kind is None and port.names_complete:
                self._subscribe(msg.port, port)
        elif isinstance(msg, p.PortValue):
            self._on_port_value(msg)
        elif isinstance(msg, p.HubAction):
            if msg.action in (p.HUB_ACTION_WILL_SWITCH_OFF, p.HUB_ACTION_WILL_DISCONNECT):
                _LOGGER.info("%s: train is switching off", self.name)
        elif isinstance(msg, p.GenericError):
            _LOGGER.debug(
                "%s: hub rejected command 0x%02x with error 0x%02x",
                self.name, msg.command, msg.code,
            )

    def _subscribe(self, port_id: int, port: PortState) -> None:
        choice = p.choose_subscription(port.mode_names)
        _LOGGER.debug(
            "%s: port 0x%02x type %s modes %s -> %s",
            self.name, port_id, port.device_type, port.mode_names, choice,
        )
        if choice is None:
            return
        port.kind, port.mode = choice
        self._send_soon(p.input_format_setup(port_id, port.mode))

    def _on_port_value(self, msg: p.PortValue) -> None:
        port = self.ports.get(msg.port)
        if port is None:
            return
        port.last_value = msg.raw.hex(" ")
        if port.kind == "speed":
            self.measured_speed = p.decode_signed(msg.raw)
            self._notify()
        elif port.kind == "tile" and msg.raw:
            value = msg.raw[0]
            if (colour := self._tiles.update(value)) is not None:
                self.last_tile = colour
                self.last_tile_value = value
                for handler in list(self._tile_listeners):
                    handler(colour, value)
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
            "last_tile": self.last_tile,
            "last_tile_value": self.last_tile_value,
            "ports": {
                f"0x{port_id:02x}": {
                    "device_type": None if s.device_type is None else f"0x{s.device_type:04x}",
                    "mode_count": s.mode_count,
                    "input_modes": f"{s.input_modes:#06x}",
                    "output_modes": f"{s.output_modes:#06x}",
                    "mode_names": s.mode_names,
                    "subscribed": s.kind and {"kind": s.kind, "mode": s.mode},
                    "last_value": s.last_value,
                }
                for port_id, s in sorted(self.ports.items())
            },
            "frames": [
                f"{when.isoformat()} {direction} {hexdata}"
                for when, direction, hexdata in self._frames
            ],
        }
