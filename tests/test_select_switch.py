"""Source select and mute switch: state, push updates, commands, standby, outage."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from homeassistant.components.select import (
    ATTR_OPTION,
    ATTR_OPTIONS,
    SERVICE_SELECT_OPTION,
)
from homeassistant.components.select import DOMAIN as SELECT_DOMAIN
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cambridge_cxa_home.const import DOMAIN
from tools.mock_amplifier import MockAmplifier

from .conftest import ENTITY_ID, UNIQUE_ID, wait_for

pytestmark = pytest.mark.usefixtures("socket_enabled", "fast_client")

SOURCE_ID = "select.cambridge_audio_cxa81_source"
MUTE_ID = "switch.cambridge_audio_cxa81_mute"


@pytest.fixture
async def loaded(
    hass: HomeAssistant, amp: MockAmplifier, entry: MockConfigEntry
) -> AsyncIterator[MockConfigEntry]:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    yield entry
    await hass.config_entries.async_unload(entry.entry_id)


def _state(hass: HomeAssistant, entity_id: str):
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state


async def _select(hass: HomeAssistant, option: str) -> None:
    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: SOURCE_ID, ATTR_OPTION: option},
        blocking=True,
    )


async def _mute(hass: HomeAssistant, on: bool) -> None:
    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_ON if on else SERVICE_TURN_OFF,
        {ATTR_ENTITY_ID: MUTE_ID},
        blocking=True,
    )


async def test_entities_share_the_amplifier_device(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    ent_reg = er.async_get(hass)
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, UNIQUE_ID), loaded.entry_id)
    assert device is not None
    ids = {e.entity_id for e in er.async_entries_for_device(ent_reg, device.id)}
    assert ids == {ENTITY_ID, SOURCE_ID, MUTE_ID}
    # The media player keeps the bare ID, so existing installs keep their entity.
    assert ent_reg.async_get(ENTITY_ID).unique_id == UNIQUE_ID  # type: ignore[union-attr]
    assert ent_reg.async_get(SOURCE_ID).unique_id == f"{UNIQUE_ID}_source"  # type: ignore[union-attr]
    assert ent_reg.async_get(MUTE_ID).unique_id == f"{UNIQUE_ID}_mute"  # type: ignore[union-attr]


async def test_initial_state(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    source = _state(hass, SOURCE_ID)
    assert source.state == "A1 Balanced"
    assert source.attributes[ATTR_OPTIONS][0] == "A1"
    assert "MP3" not in source.attributes[ATTR_OPTIONS]  # CXA61 only
    assert _state(hass, MUTE_ID).state == STATE_OFF


async def test_select_source(
    hass: HomeAssistant, amp: MockAmplifier, loaded: MockConfigEntry
) -> None:
    await _select(hass, "D1")
    assert amp.state.source == "04"
    assert _state(hass, SOURCE_ID).state == "D1"
    assert _state(hass, ENTITY_ID).attributes["source"] == "D1"  # same state, both views


async def test_select_unknown_option_sends_nothing(
    hass: HomeAssistant, amp: MockAmplifier, loaded: MockConfigEntry
) -> None:
    with pytest.raises(ServiceValidationError):
        await _select(hass, "MP3")
    assert not any(line.startswith(b"#3,04") for line in amp.received)


async def test_mute_switch(
    hass: HomeAssistant, amp: MockAmplifier, loaded: MockConfigEntry
) -> None:
    await _mute(hass, True)
    assert amp.state.muted is True
    assert _state(hass, MUTE_ID).state == STATE_ON
    await _mute(hass, False)
    assert amp.state.muted is False
    assert _state(hass, MUTE_ID).state == STATE_OFF


async def test_remote_changes_are_pushed(
    hass: HomeAssistant, amp: MockAmplifier, loaded: MockConfigEntry
) -> None:
    await amp.front_panel(source="14", muted=True)
    await wait_for(lambda: _state(hass, SOURCE_ID).state == "Bluetooth")
    await wait_for(lambda: _state(hass, MUTE_ID).state == STATE_ON)


async def test_standby_like_real_cxa81(
    hass: HomeAssistant, amp: MockAmplifier, entry: MockConfigEntry
) -> None:
    """In standby the amplifier won't report mute or source: show unknown, not a guess."""
    amp.state.power = False
    amp.behaviour.standby_mode = "observed_cxa81"
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    try:
        assert _state(hass, SOURCE_ID).state == STATE_UNKNOWN
        assert _state(hass, MUTE_ID).state == STATE_UNKNOWN
        with pytest.raises(HomeAssistantError, match="rejected"):
            await _mute(hass, True)
        assert amp.state.muted is False
        # Waking (here from the remote) brings source and mute back.
        await amp.front_panel(power=True)
        await wait_for(lambda: _state(hass, SOURCE_ID).state == "A1 Balanced")
        await wait_for(lambda: _state(hass, MUTE_ID).state == STATE_OFF)
    finally:
        await hass.config_entries.async_unload(entry.entry_id)


async def test_outage_makes_entities_unavailable(
    hass: HomeAssistant, amp: MockAmplifier, loaded: MockConfigEntry
) -> None:
    port = amp.port  # type: ignore[attr-defined]
    await amp.stop()
    await wait_for(lambda: _state(hass, SOURCE_ID).state == STATE_UNAVAILABLE)
    assert _state(hass, MUTE_ID).state == STATE_UNAVAILABLE
    amp.state.source = "05"
    await amp.start("127.0.0.1", port)
    await wait_for(lambda: _state(hass, SOURCE_ID).state == "D2", timeout=3)
    assert not any(line.startswith((b"#1,04", b"#3,04")) for line in amp.received)
