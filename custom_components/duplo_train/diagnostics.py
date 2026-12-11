"""Diagnostics: port map, mode names and the last frames exchanged with the train."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import DuploConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: DuploConfigEntry
) -> dict[str, Any]:
    return {"entry": dict(entry.data), "train": entry.runtime_data.as_diagnostics()}
