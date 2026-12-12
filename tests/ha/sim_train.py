"""Drive DuploTrain with a fake Bleak client inside the Home Assistant image.

Uses frames captured from a real 10427/10428-generation hub on 2026-12-12.
Run: MSYS_NO_PATHCONV=1 docker run --rm -v <repo>:/repo -w /tmp --entrypoint python \
       ghcr.io/home-assistant/home-assistant:<version> /repo/tests/ha/sim_train.py
"""

import asyncio
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, "/repo")

from homeassistant.core import HomeAssistant  # noqa: E402

from custom_components.duplo_train import protocol as p  # noqa: E402
from custom_components.duplo_train.train import DuploTrain  # noqa: E402


class FakeClient:
    def __init__(self) -> None:
        self.writes: list[bytes] = []

    async def write_gatt_char(self, uuid, data, response=False):
        assert uuid == p.CHARACTERISTIC_UUID and response is False
        self.writes.append(bytes(data))

    async def disconnect(self):
        pass


def h(text: str) -> bytearray:
    return bytearray.fromhex(text)


async def main() -> None:
    hass = HomeAssistant(tempfile.mkdtemp())
    train = DuploTrain(hass, "AA:BB:CC:DD:EE:FF", "Test train", "model", enabled=True)
    client = FakeClient()
    train._client = client
    train.connected = True
    tiles: list[tuple[str, int]] = []
    train.async_add_tile_listener(lambda t, c: tiles.append((t, c)))

    async def feed(*frames: str) -> None:
        for frame in frames:
            train._on_notification(None, h(frame))
        await hass.async_block_till_done()

    # Commands.
    await train.async_set_speed(50)
    await train.async_set_light("red")
    await train.async_horn()
    assert client.writes == [p.motor(50), p.light("red"), p.horn()], client.writes
    client.writes.clear()

    # Volume: set, then read back; the hub's answer is what counts.
    await train.async_set_volume(105)
    assert client.writes == [h("06 00 01 12 01 64"), h("05 00 01 12 05")], client.writes
    assert train.volume == 100
    await feed("06 00 01 12 06 32")
    assert train.volume == 50
    client.writes.clear()

    # Attached ports as the real hub reports them: no discovery traffic.
    await feed(
        "0f 00 04 32 01 29 00 01 00 00 00 01 00 00 00",
        "0f 00 04 33 01 5b 00 01 00 00 00 01 00 00 00",
        "0f 00 04 35 01 14 00 01 00 00 00 01 00 00 00",
        "0f 00 04 36 01 2c 00 01 00 00 00 01 00 00 00",
        "0f 00 04 34 01 5a 00 01 00 00 00 01 00 00 00",
    )
    assert client.writes == [], client.writes
    assert set(train.ports) == {0x32, 0x33, 0x34, 0x35, 0x36}

    # Battery: the first reading is kept; readings while moving are ignored.
    await feed("06 00 01 06 06 64")
    assert train.battery == 100
    await feed("08 00 45 34 01 a0 a9 00")  # hub motor +69
    assert train.motor == 69 and train.moving
    await feed("06 00 01 06 06 3c")
    assert train.battery == 100
    await feed("08 00 45 34 01 a0 64 00")  # hub motor 0
    assert not train.moving
    await feed("06 00 01 06 06 12")
    assert train.battery == 18 and train.battery_low is True
    await feed("06 00 01 06 06 50", "06 00 03 01 04 ff")
    assert train.battery_low is True  # hub's own alert wins
    await feed("06 00 03 01 04 00")
    assert train.battery_low is False

    # Voltage and speedometer.
    await feed("06 00 45 35 b3 17", "05 00 45 36 f0")
    assert train.voltage == 6067 and train.measured_speed == -16

    # Tiles, in the order of the real run; the reader reports only changes.
    await feed(*(f"06 00 45 33 {c & 0xFF:02x} {c >> 8:02x}" for c in
                 (1, 21, 21, 353, 119, 324, 402, 191, 37, 321, 999)))
    assert [t for t, _ in tiles] == [
        "lights", "stop", "house", "tree", "star", "clock", "wrench",
        "lightning", "water", "unknown",
    ], tiles
    assert train.last_tile == "unknown" and train.last_tile_code == 999

    # Disconnect resets connection state.
    train._on_disconnect(client)
    assert not train.connected and train.speed_setpoint == 0 and train.motor is None
    diag = train.as_diagnostics()
    assert diag["ports"]["0x33"]["last_value"] == "e7 03"
    assert any(" in 06 00 45 33 41 01" in f for f in diag["frames"])

    # Commands while asleep fail with a clear message.
    try:
        with patch(
            "custom_components.duplo_train.train.bluetooth.async_ble_device_from_address",
            return_value=None,
        ):
            await train.async_set_speed(30)
    except Exception as err:  # HomeAssistantError
        assert "asleep" in str(err), err
    else:
        raise AssertionError("expected an error")

    await hass.async_stop(force=True)
    print("sim ok")


asyncio.run(main())
