"""Mute as a switch entity.

Home Assistant's media player dialog only shows a mute button next to a volume
control, and this protocol has no volume. A switch makes mute visible and
logs every change.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CXAConfigEntry
from .entity import CXAEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CXAConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the mute switch."""
    async_add_entities([CXAMuteSwitch(entry)])


class CXAMuteSwitch(CXAEntity, SwitchEntity):
    """On means muted. Unknown in standby (the amplifier won't say)."""

    _attr_translation_key = "mute"

    def __init__(self, entry: CXAConfigEntry) -> None:
        super().__init__(entry, "mute")

    @property
    def is_on(self) -> bool | None:
        """Muted as last reported, or unknown."""
        return self._client.state.muted

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Mute."""
        await self._run(self._client.async_set_mute(True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Unmute."""
        await self._run(self._client.async_set_mute(False))
