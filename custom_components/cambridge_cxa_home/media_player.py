"""Media player entity for a CXA amplifier.

Exposes only what the serial protocol documents: power, mute, source.
No volume and no playback controls, because the protocol defines neither.
"""

from __future__ import annotations

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CXAConfigEntry
from .const import DOMAIN
from .entity import CXAEntity

# Commands are serialized in the client anyway; don't let HA fan them out.
PARALLEL_UPDATES = 1

SUPPORTED_FEATURES = (
    MediaPlayerEntityFeature.TURN_ON
    | MediaPlayerEntityFeature.TURN_OFF
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.SELECT_SOURCE
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CXAConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the amplifier entity."""
    async_add_entities([CXAMediaPlayer(entry)])


class CXAMediaPlayer(CXAEntity, MediaPlayerEntity):
    """The amplifier. All state comes from the amplifier's own replies."""

    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.RECEIVER
    _attr_supported_features = SUPPORTED_FEATURES

    def __init__(self, entry: CXAConfigEntry) -> None:
        super().__init__(entry, None)
        self._sources = self._client.sources  # code -> name
        self._codes = {name: code for code, name in self._sources.items()}
        self._attr_source_list = list(self._sources.values())

    # -- state --

    @property
    def state(self) -> MediaPlayerState | None:
        """On, off (standby), or unknown."""
        power = self._client.state.power
        if power is None:
            return None
        return MediaPlayerState.ON if power else MediaPlayerState.OFF

    @property
    def is_volume_muted(self) -> bool | None:
        """Mute state as last reported, or unknown."""
        return self._client.state.muted

    @property
    def source(self) -> str | None:
        """Current source name. Undocumented codes are reported as unknown."""
        code = self._client.state.source
        return self._sources.get(code) if code is not None else None

    # -- commands --

    async def async_turn_on(self) -> None:
        """Wake from standby."""
        await self._run(self._client.async_set_power(True))

    async def async_turn_off(self) -> None:
        """Go to standby."""
        await self._run(self._client.async_set_power(False))

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute or unmute."""
        await self._run(self._client.async_set_mute(mute))

    async def async_select_source(self, source: str) -> None:
        """Select a source by its display name."""
        code = self._codes.get(source)
        if code is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_source",
                translation_placeholders={"source": source},
            )
        await self._run(self._client.async_set_source(code))
