"""Exercise the sound library and its websocket commands inside the Home Assistant image.

Run: MSYS_NO_PATHCONV=1 docker run --rm -v <repo>:/repo -w /tmp --entrypoint python \
       ghcr.io/home-assistant/home-assistant:<version> /repo/tests/ha/sim_sounds.py
"""

import asyncio
import base64
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, "/repo")

from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant import bootstrap, config_entries, loader  # noqa: E402

from custom_components.duplo_train import sound, websocket  # noqa: E402
from custom_components.duplo_train.const import DOMAIN  # noqa: E402
from custom_components.duplo_train.library import BUILTIN_DIR, SoundLibrary  # noqa: E402


class Connection:
    def __init__(self) -> None:
        self.results: dict[int, object] = {}
        self.errors: dict[int, tuple[str, str]] = {}

    def send_result(self, msg_id, result=None):
        self.results[msg_id] = result

    def send_error(self, msg_id, code, message):
        self.errors[msg_id] = (code, message)

    def async_handle_exception(self, msg, err):
        raise err


async def main() -> None:
    config_dir = tempfile.mkdtemp()
    hass = HomeAssistant(config_dir)
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    await bootstrap.async_load_base_functionality(hass)
    library = SoundLibrary(hass)
    await library.async_load()
    hass.data[DOMAIN] = library
    conn = Connection()

    async def call(handler, msg_id, **msg):
        handler(hass, conn, {"id": msg_id, **msg})
        # Async commands answer from a background task.
        for _ in range(200):
            if msg_id in conn.results or msg_id in conn.errors:
                return
            await asyncio.sleep(0.01)
        raise AssertionError(f"no reply to {msg_id}")

    # Every built-in sound is listed, readable and within the train's limits.
    index = json.loads((BUILTIN_DIR / "index.json").read_text(encoding="utf-8"))
    assert index, "no built-in sounds"
    await call(websocket.ws_list, 1)
    listed = conn.results[1]["sounds"]
    assert [s["id"] for s in listed] == [e["id"] for e in index]
    assert conn.results[1]["max_samples"] == sound.MAX_SAMPLES
    for entry in index:
        assert entry["credit"] and entry["source"] and entry["license"], entry
        audio = await library.async_audio(entry["id"])
        assert 0 < len(audio) <= sound.MAX_SAMPLES, (entry["id"], len(audio))
        assert abs(entry["seconds"] - len(audio) / sound.SAMPLE_RATE) < 0.06, entry
    files = {p.name for p in BUILTIN_DIR.glob("*.wav")}
    assert files == {e["file"] for e in index}, files

    # Preview gives a WAV.
    await call(websocket.ws_get, 2, sound_id=index[0]["id"])
    wav = base64.b64decode(conn.results[2]["wav"])
    assert wav[:4] == b"RIFF" and sound.from_wav(wav) == await library.async_audio(index[0]["id"])
    await call(websocket.ws_get, 3, sound_id="nope")
    assert conn.errors[3][0] == "not_found"

    # Add a recording: trimmed to the limit, stored, listed after the built-ins.
    long = bytes([0x90]) * (sound.MAX_SAMPLES + 500)
    await call(websocket.ws_add, 4, name="  My   whistle ", audio=base64.b64encode(long).decode())
    added = conn.results[4]["sound"]
    assert added["name"] == "My whistle" and not added["builtin"], added
    assert len(await library.async_audio(added["id"])) == sound.MAX_SAMPLES
    assert library.sounds()[-1]["id"] == added["id"]
    await call(websocket.ws_add, 5, name="bad", audio="!!!!")
    assert conn.errors[5][0] == "invalid_format"

    # It survives a restart.
    await hass.async_block_till_done()
    await library._store.async_save(library._data)
    again = SoundLibrary(hass)
    await again.async_load()
    assert any(s["id"] == added["id"] for s in again.sounds())

    # Built-ins can't be deleted; recordings can.
    await call(websocket.ws_delete, 6, sound_id=index[0]["id"])
    assert conn.errors[6][0] == "not_allowed"
    await call(websocket.ws_delete, 7, sound_id=added["id"])
    assert 7 in conn.results and not any(s["id"] == added["id"] for s in library.sounds())
    assert not list(Path(config_dir, ".storage", DOMAIN, "sounds").glob("*.u8"))

    # Sending is turned off: refused before anything reaches a train.
    await call(websocket.ws_send, 20, device_id="x", sound_id=index[0]["id"])
    assert conn.errors[20][0] == "not_allowed" and "LEGO DUPLO app" in conn.errors[20][1], conn.errors[20]
    assert conn.results[1]["upload_enabled"] is False

    # With it turned on: unknown device, then a sleeping train.
    websocket.SOUND_UPLOAD_ENABLED = True
    await call(websocket.ws_send, 8, device_id="nope", sound_id=index[0]["id"])
    assert conn.errors[8][0] == "not_found"
    sleeping = SimpleNamespace(upload_state="idle", connected=False, name="Yellow")
    websocket._train = lambda hass, device_id: sleeping
    await call(websocket.ws_send, 9, device_id="x", sound_id=index[0]["id"])
    assert "asleep" in conn.errors[9][1], conn.errors[9]

    # Remembering what a train holds.
    await library.async_set_train_sound("train-key", index[0]["id"], index[0]["name"])
    assert library.train_sound("train-key") == index[0]["name"]

    await hass.async_stop(force=True)
    print("sounds ok")


asyncio.run(main())
