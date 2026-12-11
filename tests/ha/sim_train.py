"""Drive DuploTrain with a fake Bleak client inside the Home Assistant image.

Run: docker run --rm -v <repo>:/repo -w /tmp --entrypoint python \
       ghcr.io/home-assistant/home-assistant:<version> /repo/tests/ha/sim_train.py
"""

import asyncio
import sys
import tempfile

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
    train.async_add_tile_listener(lambda c, v: tiles.append((c, v)))
    updates = []
    train.async_add_listener(lambda: updates.append(1))

    async def feed(*frames: str) -> None:
        for frame in frames:
            train._on_notification(None, h(frame))
        await hass.async_block_till_done()

    # Commands.
    await train.async_set_speed(50)
    await train.async_set_light("red")
    await train.async_horn()
    await train.async_play_sound("steam")
    assert client.writes == [
        p.motor(50), p.light("red"), p.horn(), p.sound("steam")
    ], client.writes
    assert train.speed_setpoint == 50 and train.light == "red"
    client.writes.clear()

    # Battery: readings while moving are ignored (sag under load).
    await feed("06 00 01 06 06 4b")
    assert train.battery == 75
    assert train.moving  # speed 50 was set above
    await feed("06 00 01 06 06 3c")
    assert train.battery == 75
    assert train.battery_low is False
    train.speed_setpoint = 0
    await feed("06 00 01 06 06 12")
    assert train.battery == 18 and train.battery_low is True
    await feed("06 00 01 06 06 50")
    assert train.battery_low is False
    await feed("06 00 03 01 04 ff")  # hub's own low-voltage alert wins
    assert train.battery_low is True
    await feed("06 00 03 01 04 00")
    assert train.battery_low is False
    train.speed_setpoint = 50

    # Colour sensor attached on 0x12: info -> names -> subscribe to C TAG.
    await feed("0f 00 04 12 01 2b 00 00 00 00 10 00 00 00 10")
    assert client.writes == [p.port_info_request(0x12)], client.writes
    await feed("0b 00 43 12 01 07 03 07 00 00 00")
    assert client.writes[1:] == [
        p.port_mode_name_request(0x12, 0),
        p.port_mode_name_request(0x12, 1),
        p.port_mode_name_request(0x12, 2),
    ], client.writes
    await feed(
        "0c 00 44 12 00 00 43 4f 4c 4f 52 00",  # COLOR
        "0c 00 44 12 01 00 43 20 54 41 47 00",  # C TAG
    )
    assert train.ports[0x12].kind is None  # waits for every name
    await feed("0c 00 44 12 02 00 52 45 46 4c 54 00")  # REFLT
    assert client.writes[-1] == p.input_format_setup(0x12, 1), client.writes
    assert train.ports[0x12].kind == "tile"

    # Speedometer on 0x36.
    await feed(
        "0f 00 04 36 01 2c 00 00 00 00 10 00 00 00 10",
        "0b 00 43 36 01 07 02 03 00 00 00",
        "0c 00 44 36 00 00 53 50 45 45 44 00",
        "0c 00 44 36 01 00 43 4f 55 4e 54 00",
    )
    assert client.writes[-1] == p.input_format_setup(0x36, 0), client.writes
    await feed("06 00 45 36 2a 00")
    assert train.measured_speed == 42

    # Tiles: one event per tile, none for "no colour".
    await feed("05 00 45 12 ff", "05 00 45 12 09", "05 00 45 12 09", "05 00 45 12 ff",
               "05 00 45 12 06")
    assert tiles == [("red", 9), ("green", 6)], tiles
    assert train.last_tile == "green"

    # Values on a port we didn't subscribe to are kept for diagnostics only.
    await feed("05 00 45 77 01")

    # Disconnect resets connection state.
    train._on_disconnect(client)
    assert not train.connected and train.speed_setpoint == 0
    diag = train.as_diagnostics()
    assert diag["ports"]["0x12"]["subscribed"] == {"kind": "tile", "mode": 1}
    assert diag["ports"]["0x12"]["mode_names"] == {0: "COLOR", 1: "C TAG", 2: "REFLT"}
    assert any(" in 05 00 45 12 06" in f for f in diag["frames"])

    # Commands while asleep fail with a clear message, not a crash.
    from unittest.mock import patch
    try:
        with patch(
            "custom_components.duplo_train.train.bluetooth.async_ble_device_from_address",
            return_value=None,
        ):
            await train.async_set_speed(30)
    except Exception as err:  # HomeAssistantError
        assert "asleep" in str(err) or "range" in str(err), err
    else:
        raise AssertionError("expected an error")

    await hass.async_stop(force=True)
    print("sim ok:", len(updates), "updates")


asyncio.run(main())
