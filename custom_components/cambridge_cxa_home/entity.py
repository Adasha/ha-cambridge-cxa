"""Shared base for all entities of one amplifier.

Every entity reads the same client state and belongs to the same device. State
comes only from the amplifier's own replies; commands never report success
unless the amplifier confirmed them.
"""

from __future__ import annotations

from collections.abc import Awaitable

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from . import CXAConfigEntry
from .client import (
    AmplifierState,
    CXAClient,
    CXAError,
    CXANotConfirmedError,
    CXANotConnectedError,
    CXARejectedError,
    CXATimeoutError,
)
from .const import DOMAIN, MANUFACTURER


class CXAEntity(Entity):
    """Device info, availability, push updates and error mapping."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: CXAConfigEntry, key: str | None) -> None:
        self._client: CXAClient = entry.runtime_data
        assert entry.unique_id is not None
        # The media player keeps the bare entry ID (key None) so existing installs
        # keep their entity; the other entities get a suffix.
        self._attr_unique_id = entry.unique_id if key is None else f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=self._client.model.value,
            sw_version=self._client.state.firmware_version,
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to pushed state changes."""
        self.async_on_remove(self._client.add_listener(self._on_state))

    @callback
    def _on_state(self, state: AmplifierState) -> None:
        self._update_firmware(state.firmware_version)
        self.async_write_ha_state()

    def _update_firmware(self, firmware: str | None) -> None:
        if not firmware or self.device_entry is None or self.device_entry.sw_version == firmware:
            return
        dr.async_get(self.hass).async_update_device(self.device_entry.id, sw_version=firmware)

    @property
    def available(self) -> bool:
        """Unavailable means no synced connection; standby is not unavailable."""
        return self._client.state.available

    async def _run(self, command: Awaitable[None]) -> None:
        """Turn client errors into user-facing HA errors. Never report false success."""
        try:
            await command
        except CXANotConnectedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_connected"
            ) from err
        except CXATimeoutError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="timeout") from err
        except CXARejectedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="rejected",
                translation_placeholders={"reason": err.error.description},
            ) from err
        except CXANotConfirmedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_confirmed"
            ) from err
        except CXAError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
