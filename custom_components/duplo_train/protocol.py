"""LEGO Wireless Protocol 3 frames for the DUPLO interactive train hub.

Pure Python with no Home Assistant imports, so it can be unit tested on its own.

Motor, light and horn frames come from two working open-source controllers for
set 10427 (micschr0/duplo-train-10427-ble2mqtt and stasfeelin/duplo-train, both
MIT). The port map and tile codes were read from a real 10427/10428-generation
hub (system type 0x21) on 2026-12-12.
"""

from __future__ import annotations

from dataclasses import dataclass

SERVICE_UUID = "00001623-1212-efde-1623-785feabcd123"
CHARACTERISTIC_UUID = "00001624-1212-efde-1623-785feabcd123"
LEGO_MANUFACTURER_ID = 0x0397

# Advertised system type byte: upper 3 bits are the system (0b001 = DUPLO).
SYSTEM_DUPLO = 0x20
SYSTEM_MASK = 0xE0
SYSTEM_TYPE_MODELS = {
    0x20: "DUPLO Train (10874/10875)",
    0x21: "DUPLO Interactive Train (10427/10428)",
}

# The hub's ports, as it reported them. It has no speaker port: sounds other
# than the horn are rejected with error 0x06.
PORT_MOTOR = 0x32  # POWER, SPEED (output)
PORT_TAG = 0x33  # tile reader; reports itself as output-only but delivers TAG values
PORT_MULTI = 0x34  # LED and horn commands; EVENTS input mode 1
PORT_VOLTAGE = 0x35  # VLT L (mode 0), millivolts
PORT_SPEEDOMETER = 0x36  # SPEED (mode 0), int8 percent

# (port, mode, delta) subscriptions sent after connecting.
SUBSCRIPTIONS = [
    (PORT_TAG, 0, 1),
    (PORT_MULTI, 1, 1),
    (PORT_SPEEDOMETER, 0, 1),
    (PORT_VOLTAGE, 0, 20),
]

MSG_HUB_PROPERTY = 0x01
MSG_HUB_ACTION = 0x02
MSG_HUB_ALERT = 0x03
MSG_HUB_ATTACHED_IO = 0x04
MSG_GENERIC_ERROR = 0x05
MSG_PORT_INFO_REQUEST = 0x21
MSG_PORT_MODE_INFO_REQUEST = 0x22
MSG_PORT_INPUT_FORMAT_SETUP = 0x41
MSG_PORT_INFO = 0x43
MSG_PORT_MODE_INFO = 0x44
MSG_PORT_VALUE = 0x45
MSG_PORT_INPUT_FORMAT = 0x47
MSG_PORT_OUTPUT_COMMAND = 0x81
MSG_PORT_OUTPUT_FEEDBACK = 0x82

PROPERTY_BATTERY = 0x06
# The hub's permanent address. It advertises a new random address at every power-on.
PROPERTY_PRIMARY_MAC = 0x0D
PROPERTY_SPEAKER_VOLUME = 0x12  # 0-100 %, the train keeps 50 by default
PROPERTY_OP_SET = 0x01
PROPERTY_OP_ENABLE_UPDATES = 0x02
PROPERTY_OP_REQUEST_UPDATE = 0x05
PROPERTY_OP_UPDATE = 0x06

ALERT_LOW_VOLTAGE = 0x01
ALERT_OP_ENABLE_UPDATES = 0x01
ALERT_OP_REQUEST_UPDATE = 0x03
ALERT_OP_UPDATE = 0x04

HUB_ACTION_WILL_SWITCH_OFF = 0x30
HUB_ACTION_WILL_DISCONNECT = 0x31
HUB_ACTION_BOOT_MODE = 0x32  # the hub is ready for an OAD upload

MSG_BOOT_MODE = 0x10

# What the train plays when it drives over the purple (star) tile, as the
# DUPLO app's SpecialActionBrickBehaviour names them. custom_sound plays the
# sound last sent to the train.
STAR_TILE_SOUNDS: dict[str, int] = {
    "default": 0,
    "beach": 1,
    "cafe": 2,
    "lullaby": 3,
    "birthday": 4,
    "weather_change": 5,
    "custom_sound": 6,
}

LIGHT_COLOURS: dict[str, int] = {
    "off": 0x00,
    "white": 0x01,
    "green": 0x07,
    "yellow": 0x08,
    "light_blue": 0x09,
    "purple": 0x0A,
    "light_pink": 0x0B,
    "red": 0x0C,
    "red_pink": 0x0D,
    "purple_pink": 0x0E,
    "dark_blue": 0x0F,
}

# Codes the tile reader (port 0x33) reports for each action tile, measured on
# 2026-12-12. 0 means nothing read yet.
TILE_CODES: dict[int, str] = {
    1: "lights",  # white, light bulb (10425 tunnel set)
    21: "stop",  # red, stop sign (10426 bridge set)
    353: "house",  # coral (10427)
    119: "tree",  # lime (10427)
    324: "star",  # lavender (10427, 10428)
    402: "clock",  # orange (10428)
    191: "wrench",  # yellow (10428)
    37: "lightning",  # green (10428)
    321: "water",  # blue, water drop (10428)
}
TILE_UNKNOWN = "unknown"
TILE_EVENT_TYPES = [*TILE_CODES.values(), TILE_UNKNOWN]


def _frame(*body: int) -> bytes:
    """Build a short frame: length, hub id 0, then the body."""
    return bytes([len(body) + 2, 0x00, *body])


def motor(speed: int) -> bytes:
    """Set the drive motor, -100 (full reverse) to 100 (full forward)."""
    speed = max(-100, min(100, int(speed)))
    return _frame(MSG_PORT_OUTPUT_COMMAND, PORT_MOTOR, 0x11, 0x51, 0x00, speed & 0xFF)


def light(colour: str) -> bytes:
    """Set the front light colour (a key of LIGHT_COLOURS)."""
    return _frame(
        MSG_PORT_OUTPUT_COMMAND, PORT_MULTI, 0x11, 0x51, 0x01, 0x04, 0x01,
        LIGHT_COLOURS[colour], 0x00,
    )


def horn() -> bytes:
    """Sound the horn through the multi port, as the official app does."""
    return _frame(
        MSG_PORT_OUTPUT_COMMAND, PORT_MULTI, 0x11, 0x51, 0x01, 0x07, 0x01, 0x00, 0x00
    )


def _multi(sub: int, a: int, b: int) -> bytes:
    """A command to the multi port: sub-command, then two bytes."""
    return _frame(MSG_PORT_OUTPUT_COMMAND, PORT_MULTI, 0x11, 0x51, 0x01, sub, 0x01, a, b)


def star_tile_sound(name: str) -> bytes:
    """Choose what the purple tile plays (a key of STAR_TILE_SOUNDS)."""
    return _multi(0x06, STAR_TILE_SOUNDS[name], 0x00)


def prepare_sound_upload() -> bytes:
    """Tell the hub a sound is coming, as the app does before boot mode."""
    return _multi(0x05, 0xFE, 0xCA)


def boot_mode() -> bytes:
    """Open the hub's OAD service for an upload. The hub stays connected."""
    return _frame(MSG_BOOT_MODE, *b"LPF2-Boot")


def battery_enable_updates() -> bytes:
    return _frame(MSG_HUB_PROPERTY, PROPERTY_BATTERY, PROPERTY_OP_ENABLE_UPDATES)


def battery_request() -> bytes:
    return _frame(MSG_HUB_PROPERTY, PROPERTY_BATTERY, PROPERTY_OP_REQUEST_UPDATE)


def hub_property_request(prop: int) -> bytes:
    return _frame(MSG_HUB_PROPERTY, prop, PROPERTY_OP_REQUEST_UPDATE)


def speaker_volume(level: int) -> bytes:
    """Set how loud the train plays the horn and its tile sounds, 0-100 %."""
    return _frame(MSG_HUB_PROPERTY, PROPERTY_SPEAKER_VOLUME, PROPERTY_OP_SET, max(0, min(100, int(level))))


def format_mac(value: bytes) -> str | None:
    return ":".join(f"{b:02X}" for b in value) if len(value) == 6 else None


def low_voltage_alert_enable() -> bytes:
    """Ask the hub to report its own low-battery alert when it changes."""
    return _frame(MSG_HUB_ALERT, ALERT_LOW_VOLTAGE, ALERT_OP_ENABLE_UPDATES)


def low_voltage_alert_request() -> bytes:
    return _frame(MSG_HUB_ALERT, ALERT_LOW_VOLTAGE, ALERT_OP_REQUEST_UPDATE)


def port_info_request(port: int) -> bytes:
    """Ask for a port's mode count and input/output mode bitmasks."""
    return _frame(MSG_PORT_INFO_REQUEST, port, 0x01)


def port_mode_name_request(port: int, mode: int) -> bytes:
    """Ask for the name of one of a port's modes."""
    return _frame(MSG_PORT_MODE_INFO_REQUEST, port, mode, 0x00)


def input_format_setup(port: int, mode: int, delta: int = 1, notify: bool = True) -> bytes:
    """Subscribe to value notifications for one mode of a port."""
    return _frame(
        MSG_PORT_INPUT_FORMAT_SETUP, port, mode, *delta.to_bytes(4, "little"), int(notify)
    )


@dataclass(frozen=True)
class Battery:
    percent: int


@dataclass(frozen=True)
class HubProperty:
    prop: int
    value: bytes


@dataclass(frozen=True)
class HubAlert:
    alert: int
    active: bool


@dataclass(frozen=True)
class AttachedIO:
    port: int
    event: int  # 0 detached, 1 attached, 2 attached virtual
    device_type: int | None


@dataclass(frozen=True)
class PortInfo:
    port: int
    capabilities: int
    mode_count: int
    input_modes: int
    output_modes: int


@dataclass(frozen=True)
class PortModeName:
    port: int
    mode: int
    name: str


@dataclass(frozen=True)
class PortValue:
    port: int
    raw: bytes


@dataclass(frozen=True)
class PortInputFormat:
    port: int
    mode: int
    delta: int
    notify: bool


@dataclass(frozen=True)
class HubAction:
    action: int


@dataclass(frozen=True)
class GenericError:
    command: int
    code: int


@dataclass(frozen=True)
class OutputFeedback:
    port: int
    flags: int


@dataclass(frozen=True)
class Unknown:
    message_type: int | None
    raw: bytes


Message = (
    Battery | HubProperty | HubAlert | AttachedIO | PortInfo | PortModeName | PortValue | PortInputFormat
    | HubAction | GenericError | OutputFeedback | Unknown
)


def parse(data: bytes) -> Message:
    """Decode one notification frame from the hub."""
    data = bytes(data)
    if len(data) >= 2 and data[0] & 0x80:
        # Two-byte length: drop the second byte so the offsets below still hold.
        data = data[:1] + data[2:]
    if len(data) < 3:
        return Unknown(None, data)
    kind = data[2]
    try:
        if kind == MSG_HUB_PROPERTY and data[3] == PROPERTY_BATTERY and data[4] == PROPERTY_OP_UPDATE:
            return Battery(data[5])
        if kind == MSG_HUB_PROPERTY and data[4] == PROPERTY_OP_UPDATE:
            return HubProperty(data[3], data[5:])
        if kind == MSG_HUB_ALERT and data[4] == ALERT_OP_UPDATE:
            return HubAlert(data[3], data[5] != 0)
        if kind == MSG_HUB_ATTACHED_IO:
            device_type = (
                int.from_bytes(data[5:7], "little") if data[4] != 0 and len(data) >= 7 else None
            )
            return AttachedIO(data[3], data[4], device_type)
        if kind == MSG_PORT_INFO and data[4] == 0x01:
            return PortInfo(
                port=data[3],
                capabilities=data[5],
                mode_count=data[6],
                input_modes=int.from_bytes(data[7:9], "little"),
                output_modes=int.from_bytes(data[9:11], "little"),
            )
        if kind == MSG_PORT_MODE_INFO and data[5] == 0x00:
            name = data[6:].split(b"\x00", 1)[0].decode("ascii", "replace").strip()
            return PortModeName(data[3], data[4], name)
        if kind == MSG_PORT_VALUE:
            return PortValue(data[3], data[4:])
        if kind == MSG_PORT_INPUT_FORMAT:
            return PortInputFormat(
                data[3], data[4], int.from_bytes(data[5:9], "little"), bool(data[9])
            )
        if kind == MSG_HUB_ACTION:
            return HubAction(data[3])
        if kind == MSG_GENERIC_ERROR:
            return GenericError(data[3], data[4])
        if kind == MSG_PORT_OUTPUT_FEEDBACK:
            return OutputFeedback(data[3], data[4])
    except IndexError:
        pass
    return Unknown(kind, data)


def decode_unsigned(raw: bytes) -> int | None:
    """First dataset of a port value as a little-endian unsigned integer."""
    if not raw:
        return None
    size = 4 if len(raw) >= 4 else 2 if len(raw) >= 2 else 1
    return int.from_bytes(raw[:size], "little")


def decode_signed(raw: bytes) -> int | None:
    """First dataset of a port value as a little-endian signed integer."""
    if not raw:
        return None
    size = 4 if len(raw) >= 4 else 2 if len(raw) >= 2 else 1
    return int.from_bytes(raw[:size], "little", signed=True)


def star_tile_event(raw: bytes) -> str | None:
    """The purple tile's sound from an EVENTS value on port 0x34, e.g. 02 a0 06 00."""
    if len(raw) >= 3 and raw[0] == 0x02 and raw[1] == 0xA0:
        for name, value in STAR_TILE_SOUNDS.items():
            if value == raw[2]:
                return name
    return None


def motor_event(raw: bytes) -> int | None:
    """The hub's own motor power from an EVENTS value on port 0x34, -100..100.

    Values are opcode 0xA001 then 100 + power, e.g. 01 a0 a9 00 is +69.
    """
    if len(raw) >= 4 and raw[0] == 0x01 and raw[1] == 0xA0:
        return int.from_bytes(raw[2:4], "little") - 100
    return None


def system_type(manufacturer_data: bytes | None) -> int | None:
    """The system type byte from LEGO's advertised manufacturer data."""
    if manufacturer_data is None or len(manufacturer_data) < 2:
        return None
    return manufacturer_data[1]


def is_duplo(system: int | None) -> bool:
    return system is not None and system & SYSTEM_MASK == SYSTEM_DUPLO


class TileTracker:
    """Turns tile-reader values into one event per tile.

    The reader holds the last code and reports only when it changes, so the
    same tile twice in a row gives one event.
    """

    def __init__(self) -> None:
        self._last: int | None = None

    def update(self, code: int | None) -> str | None:
        """Return the tile's name when a new tile is read, else None."""
        if code == self._last:
            return None
        self._last = code
        if not code:
            return None
        return TILE_CODES.get(code, TILE_UNKNOWN)
