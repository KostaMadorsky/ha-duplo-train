"""The sound library: built-in train sounds and the household's own recordings.

Built-in sounds ship with the integration in ``sounds/`` (8-bit mono 22,050 Hz
WAV files, listed in ``sounds/index.json`` with their credits). Recordings and
uploads are kept under ``.storage/duplo_train/sounds`` as raw audio in the
same format, with their names in the ``duplo_train.sounds`` store.
"""

from __future__ import annotations

import json
from pathlib import Path
import secrets
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import STORAGE_DIR, Store
from homeassistant.util import dt as dt_util

from . import sound
from .const import DOMAIN

BUILTIN_DIR = Path(__file__).parent / "sounds"
STORE_VERSION = 1
MAX_NAME = 40
MAX_SOUNDS = 50


class SoundLibrary:
    """Lists, stores and reads sounds, and remembers what each train holds."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.sounds")
        self._dir = Path(hass.config.path(STORAGE_DIR, DOMAIN, "sounds"))
        self._builtin: dict[str, dict[str, Any]] = {}
        self._data: dict[str, Any] = {"sounds": {}, "trains": {}}

    async def async_load(self) -> None:
        def read_index() -> list[dict[str, Any]]:
            return json.loads((BUILTIN_DIR / "index.json").read_text(encoding="utf-8"))

        self._builtin = {
            entry["id"]: entry for entry in await self.hass.async_add_executor_job(read_index)
        }
        if stored := await self._store.async_load():
            self._data = {"sounds": {}, "trains": {}, **stored}

    def sounds(self) -> list[dict[str, Any]]:
        """Built-in sounds in their listed order, then recordings, newest first."""
        builtin = [
            {
                "id": sound_id,
                "name": entry["name"],
                "builtin": True,
                "seconds": entry.get("seconds"),
                "credit": entry.get("credit"),
            }
            for sound_id, entry in self._builtin.items()
        ]
        own = sorted(
            (
                {
                    "id": sound_id,
                    "name": entry["name"],
                    "builtin": False,
                    "seconds": round(entry["samples"] / sound.SAMPLE_RATE, 1),
                    "created": entry.get("created"),
                }
                for sound_id, entry in self._data["sounds"].items()
            ),
            key=lambda s: s.get("created") or "",
            reverse=True,
        )
        return builtin + own

    def name(self, sound_id: str) -> str | None:
        entry = self._builtin.get(sound_id) or self._data["sounds"].get(sound_id)
        return entry["name"] if entry else None

    async def async_audio(self, sound_id: str) -> bytes:
        """The sound's audio: unsigned 8-bit 22,050 Hz samples."""
        if entry := self._builtin.get(sound_id):
            path = BUILTIN_DIR / entry["file"]
            data = await self.hass.async_add_executor_job(path.read_bytes)
            return sound.from_wav(data)
        if sound_id in self._data["sounds"]:
            return await self.hass.async_add_executor_job(self._path(sound_id).read_bytes)
        raise KeyError(sound_id)

    async def async_add(self, name: str, audio: bytes) -> dict[str, Any]:
        name = " ".join(name.split())[:MAX_NAME] or "My sound"
        audio = bytes(audio[: sound.MAX_SAMPLES])
        if not audio:
            raise ValueError("The sound is empty")
        if len(self._data["sounds"]) >= MAX_SOUNDS:
            raise ValueError(f"The library is full ({MAX_SOUNDS} sounds). Delete one first.")
        sound_id = secrets.token_hex(6)
        path = self._path(sound_id)

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(audio)

        await self.hass.async_add_executor_job(write)
        self._data["sounds"][sound_id] = {
            "name": name,
            "samples": len(audio),
            "created": dt_util.utcnow().isoformat(),
        }
        await self._store.async_save(self._data)
        return next(s for s in self.sounds() if s["id"] == sound_id)

    async def async_delete(self, sound_id: str) -> None:
        if sound_id in self._builtin:
            raise ValueError("Built-in sounds can't be deleted")
        if self._data["sounds"].pop(sound_id, None) is None:
            raise KeyError(sound_id)
        await self.hass.async_add_executor_job(self._path(sound_id).unlink, True)
        await self._store.async_save(self._data)

    def train_sound(self, train_key: str) -> str | None:
        """The name of the sound last sent to a train."""
        return self._data["trains"].get(train_key, {}).get("name")

    async def async_set_train_sound(self, train_key: str, sound_id: str, name: str) -> None:
        self._data["trains"][train_key] = {
            "sound_id": sound_id,
            "name": name,
            "sent": dt_util.utcnow().isoformat(),
        }
        await self._store.async_save(self._data)

    def _path(self, sound_id: str) -> Path:
        return self._dir / f"{sound_id}.u8"
