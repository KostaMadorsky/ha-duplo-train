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

from custom_components.duplo_train import protocol as p, sound  # noqa: E402
from custom_components.duplo_train.train import DuploTrain  # noqa: E402


class FakeClient:
    """LWP3 writes are recorded. The OAD service answers like the real hub did
    in the capture of the DUPLO app sending a sound, and keeps what it gets."""

    mtu_size = 247

    def __init__(self) -> None:
        self.writes: list[bytes] = []
        self.train: DuploTrain | None = None
        self.notify: dict[str, object] = {}
        self.received: dict[int, bytes] = {}
        self.image_length = 0
        self.drop_block: int | None = None

    def _send(self, uuid: str, data: str) -> None:
        asyncio.get_running_loop().call_soon(self.notify[uuid], None, h(data))

    async def start_notify(self, uuid, callback):
        self.notify[uuid] = callback

    async def stop_notify(self, uuid):
        self.notify.pop(uuid, None)

    async def write_gatt_char(self, uuid, data, response=False):
        assert response is False
        data = bytes(data)
        if uuid == p.CHARACTERISTIC_UUID:
            self.writes.append(data)
            if data == p.boot_mode():
                asyncio.get_running_loop().call_soon(self.train._on_notification, None, h("04 00 02 32"))
        elif uuid == sound.OAD_CONTROL_UUID:
            reply = {0x10: "10 09 04 16 ff", 0x01: "01 f4 00", 0x03: "12 00 00 00 00 00",
                     0x04: "04 00", 0x05: "05 05"}[data[0]]
            self._send(uuid, reply)
        elif uuid == sound.OAD_IDENTIFY_UUID:
            assert len(data) == 22
            self.image_length = int.from_bytes(data[14:18], "little")
            self._send(uuid, "00")
        elif uuid == sound.OAD_BLOCK_UUID:
            number = int.from_bytes(data[:4], "little")
            if number == self.drop_block:
                self.drop_block = None  # lost: ask again, as the hub does after 0.5 s
                self._send(sound.OAD_CONTROL_UUID, f"12 00 {number.to_bytes(4, 'little').hex()}")
                return
            self.received[number] = data[4:]
            if sum(map(len, self.received.values())) >= self.image_length:
                self._send(sound.OAD_CONTROL_UUID, "12 0e 00 00 00 00")
            else:
                self._send(sound.OAD_CONTROL_UUID, f"12 00 {(number + 1).to_bytes(4, 'little').hex()}")
        else:
            raise AssertionError(uuid)

    async def disconnect(self):
        pass


def h(text: str) -> bytearray:
    return bytearray.fromhex(text)


async def main() -> None:
    hass = HomeAssistant(tempfile.mkdtemp())
    train = DuploTrain(hass, "AA:BB:CC:DD:EE:FF", "Test train", "model", enabled=True)
    client = FakeClient()
    client.train = train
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

    # Purple tile: chosen, and reported back by the hub on the EVENTS mode.
    await train.async_set_star_tile("lullaby")
    assert client.writes == [h("0b 00 81 34 11 51 01 06 01 03 00")], client.writes
    await feed("08 00 45 34 02 a0 06 00")
    assert train.star_tile == "custom_sound"
    client.writes.clear()

    # Sending a sound: block 5 is lost once and asked for again.
    audio = bytes((128 + (i % 50) - 25) & 0xFF for i in range(30000))
    client.drop_block = 5
    await train.async_upload_sound(audio, "Test beep")
    image = sound.build_image(audio)
    got = b"".join(client.received[n] for n in sorted(client.received))
    assert got == image, (len(got), len(image))
    assert client.writes == [p.prepare_sound_upload(), p.boot_mode(), p.star_tile_sound("custom_sound")], client.writes
    assert train.upload_state == "done" and train.upload_progress == 100
    assert train.custom_sound == "Test beep" and train.star_tile == "custom_sound"
    assert sound.OAD_CONTROL_UUID not in client.notify and sound.OAD_IDENTIFY_UUID not in client.notify
    client.writes.clear()

    # A hub that never gets ready: the send fails with a clear state.
    async def silent_write(uuid, data, response=False):
        client.writes.append(bytes(data))
    real_write = client.write_gatt_char
    client.write_gatt_char = silent_write
    with patch("custom_components.duplo_train.train.UPLOAD_REPLY_TIMEOUT", 0.05):
        try:
            await train.async_upload_sound(audio, "Never")
        except Exception as err:  # HomeAssistantError
            assert "ready" in str(err), err
        else:
            raise AssertionError("expected an error")
    assert train.upload_state == "failed" and train.custom_sound == "Test beep"
    client.write_gatt_char = real_write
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

    # Reconnect: drops the link and tries again; refuses while control is off.
    train._client = client
    train.connected = True
    with patch(
        "custom_components.duplo_train.train.bluetooth.async_ble_device_from_address",
        return_value=None,
    ):
        try:
            await train.async_reconnect()
        except Exception as err:  # HomeAssistantError
            assert "asleep" in str(err), err
        else:
            raise AssertionError("expected an error")
    assert not train.connected and train._client is None
    train.enabled = False
    try:
        await train.async_reconnect()
    except Exception as err:
        assert "control" in str(err), err
    else:
        raise AssertionError("expected an error")

    # Subscriptions the hub doesn't confirm are sent again: the speedometer's
    # first one is lost, as happened through a Bluetooth proxy.
    sub_client = FakeClient()
    sub_client.train = train
    lost = {p.input_format_setup(0x36, 0, 1)}

    async def acking_write(uuid, data, response=False):
        data = bytes(data)
        sub_client.writes.append(data)
        if data in lost:
            lost.discard(data)
        elif data[2] == 0x41:
            reply = bytes([10, 0, 0x47]) + data[3:10]
            asyncio.get_running_loop().call_soon(train._on_notification, None, bytearray(reply))
    sub_client.write_gatt_char = acking_write
    train._client = sub_client
    train.subscribed.clear()
    train._volume_read = True
    for port, mode, delta in p.SUBSCRIPTIONS:
        await acking_write(p.CHARACTERISTIC_UUID, p.input_format_setup(port, mode, delta))
    with patch("custom_components.duplo_train.train.SUBSCRIBE_CONFIRM_TIMEOUT", 0.02):
        await train._confirm_subscriptions(sub_client)
    assert train.subscribed == {s[:2] for s in p.SUBSCRIPTIONS}, train.subscribed
    assert sub_client.writes.count(p.input_format_setup(0x36, 0, 1)) == 2, sub_client.writes
    assert len(sub_client.writes) == len(p.SUBSCRIPTIONS) + 1, sub_client.writes

    # The volume request was lost too: it's asked again until the hub answers.
    sub_client.writes.clear()
    train._volume_read = False
    volume_request = p.hub_property_request(p.PROPERTY_SPEAKER_VOLUME)
    real_ack = sub_client.write_gatt_char

    async def volume_write(uuid, data, response=False):
        await real_ack(uuid, data, response)
        if bytes(data) == volume_request:
            asyncio.get_running_loop().call_soon(train._on_notification, None, h("06 00 01 12 06 28"))
    sub_client.write_gatt_char = volume_write
    with patch("custom_components.duplo_train.train.SUBSCRIBE_CONFIRM_TIMEOUT", 0.02):
        await train._confirm_subscriptions(sub_client)
    assert sub_client.writes == [volume_request], sub_client.writes
    assert train.volume == 40 and train._volume_read
    train._client = None

    await hass.async_stop(force=True)
    print("sim ok")


asyncio.run(main())
