"""Source as a select entity.

The media player already supports source selection, but Home Assistant's media
player dialog hides the current source, and the activity log only records the
media player's on/off state. A select shows the current source directly and
logs every change.
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CXAConfigEntry
from .const import DOMAIN
from .entity import CXAEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CXAConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the source select."""
    async_add_entities([CXASourceSelect(entry)])


class CXASourceSelect(CXAEntity, SelectEntity):
    """The amplifier's input. Unknown in standby (the amplifier won't say)."""

    _attr_translation_key = "source"

    def __init__(self, entry: CXAConfigEntry) -> None:
        super().__init__(entry, "source")
        self._sources = self._client.sources  # code -> name
        self._codes = {name: code for code, name in self._sources.items()}
        self._attr_options = list(self._sources.values())

    @property
    def current_option(self) -> str | None:
        """Current source name, or unknown (standby, or an undocumented code)."""
        code = self._client.state.source
        return self._sources.get(code) if code is not None else None

    async def async_select_option(self, option: str) -> None:
        """Switch source. Fails (and changes nothing) if the amplifier rejects it."""
        code = self._codes.get(option)
        if code is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_source",
                translation_placeholders={"source": option},
            )
        await self._run(self._client.async_set_source(code))
