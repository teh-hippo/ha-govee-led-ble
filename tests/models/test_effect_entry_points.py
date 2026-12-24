"""Equivalent catalogue choices through the light and Studio."""

import pytest

from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from tests.studio_client import ws


@pytest.mark.parametrize(
    ("lamp", "name"), [("H66A0", "Fire"), ("H6006", "Forest"), ("H6099", "Separation")], indirect=["lamp"]
)
async def test_named_and_studio_effect_writes_match(hass, setup_entry, lamp, hass_ws_client, name) -> None:
    lamp.power = True
    sku = lamp.speaks.model.product.sku
    if sku == "H6099":
        lamp.white_balance_position = bytes([50])
    entry = await setup_entry(sku)
    client = await hass_ws_client(hass)
    target = {"config_entry_id": entry.entry_id}
    if sku != "H6099":
        scenes = entry.runtime_data.resolved.scenes
        assert scenes is not None
        scene = scenes.by_name[name.casefold()]
        assert scene.template is not None
        scene_id, effect_id = scene.template
        detail = await ws(client, "scene/catalogue/get", **target, scene_id=scene_id, effect_id=effect_id)
        assert detail["success"], detail
        content = detail["result"]["content"]
    else:
        content = {"kind": "music", "mode": "separation", "sensitivity": 99}
    lamp.written.clear()
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": f"light.govee_{sku.lower()}", "effect": name}, blocking=True
    )
    expected = [data for data in lamp.written if data[0] != QUERY_PREFIX]
    assert expected
    lamp.written.clear()
    result = await ws(client, "apply", **target, name=name, content=content, updated_at="2026-12-01T00:00:00Z")
    assert result["success"], result
    assert [data for data in lamp.written if data[0] != QUERY_PREFIX] == expected
