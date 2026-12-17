"""Light effect names distinguish saved and built-in scenes with the same name."""

import pytest

from custom_components.ha_govee_led_ble.effects.content import Item
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX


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
