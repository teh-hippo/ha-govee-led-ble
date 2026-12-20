"""Protect behaviour that users rely on when moving from a released version."""

import asyncio
from datetime import timedelta
from unittest.mock import patch

import pytest
from bleak.exc import BleakError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util.dt import utcnow
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.ha_govee_led_ble.effects.content import Item
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime import link
from tests.fake_lamp import Domain, FakeClient


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
async def test_setup_retries_after_state_query_fails_and_disconnect_stalls(hass, setup_entry, lamp) -> None:
    write = FakeClient.write_gatt_char

    async def fail_state_query(client, characteristic, data, response=False):
        if data[:2] == bytes([QUERY_PREFIX, Domain.power]):
            raise BleakError("Bluetooth write failed")
        await write(client, characteristic, data, response=response)

    lamp.disconnect_gate = asyncio.Event()
    with (
        patch.object(FakeClient, "write_gatt_char", fail_state_query),
        patch.object(link, "DISCONNECT_TIMEOUT", 0),
    ):
        async with asyncio.timeout(5):
            entry = await setup_entry("H617A")

    assert entry.state.value == "setup_retry"
    assert entry.error_reason_translation_key == "update_communication_failed"
    assert lamp.clients[-1].disconnect_count == 1
    assert hass.states.get("light.govee_h617a") is None

    lamp.disconnect_gate.set()
    async_fire_time_changed(hass, utcnow() + timedelta(seconds=30))
    await hass.async_block_till_done(wait_background_tasks=True)

    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("light.govee_h617a").state == "off"


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
async def test_saved_scene_and_automation_names(hass, hass_storage, lamp, setup_entry) -> None:
    item = Item.new(
        "Morning",
        {"kind": "scene_builtin", "template": {"scene_id": 1011, "effect_id": 1073}, "speed_index": None},
    )
    key = "ha_govee_led_ble.effect_library"
    hass_storage[key] = {
        "key": key,
        "version": 2,
        "minor_version": 4,
        "data": {"generation": 1, "items": {item.id: item.to_dict()}},
    }
    lamp.power = True
    await setup_entry("H617A", options={"register_effect_studio": True})

    async def select(name: str) -> list[bytes]:
        lamp.written.clear()
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": "light.govee_h617a", "effect": name}, blocking=True
        )
        return [frame for frame in lamp.written if frame[0] != QUERY_PREFIX]

    expected = await select("Sunrise")
    assert expected
    for name in ("Scene: Sunrise", "Sunrise [Scene]", "Morning [Scene, Saved]"):
        assert await select(name) == expected
    built_in = await select("Morning [Scene, Built-in]")
    assert built_in and built_in != expected
