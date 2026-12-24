"""Studio palette, saved effect and fallback colour behaviour."""

import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.ha_govee_led_ble.effects.content import PALETTE_KIND
from tests.e2e.test_studio import PAINT, check_saved_effect_selection, compact_live_status
from tests.fake_lamp import frame
from tests.studio_client import SESSION, apply_custom_effect, live, saved, ws


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
@pytest.mark.parametrize("mode", ["0a3200", "049201"])
async def test_reported_custom_playback(hass, setup_entry, lamp, mode) -> None:
    lamp.power = True
    lamp.mode = bytes.fromhex(mode)
    await setup_entry("H617A")
    attrs = hass.states.get("light.govee_h617a").attributes
    assert (attrs["effect"], attrs["color_mode"]) == ("External Edit", "brightness")
    assert "External Edit" in attrs["effect_list"]


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
async def test_reported_diy_is_not_recallable(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    lamp.mode = bytes.fromhex("0a0100")
    entry = await setup_entry("H617A")
    client = await hass_ws_client(hass)
    entity = "light.govee_h617a"
    await saved(client, "First", PAINT)
    await apply_custom_effect(hass, entity, effect="First", diy_code=2)
    assert await hass.config_entries.async_reload(entry.entry_id)
    attrs = hass.states.get(entity).attributes
    assert attrs["effect"] == "External Edit"
    assert not any(name.startswith("Govee #") for name in attrs["effect_list"])
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("light", "turn_on", {"entity_id": entity, "effect": "Govee #1"}, blocking=True)
    await apply_custom_effect(hass, entity, effect="First", diy_code=1)
    assert hass.states.get(entity).attributes["effect"] == "First"


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
async def test_stopped_preview_is_not_a_discovered_effect(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry("H617A")
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT, diy_code=24))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    assert (await ws(client, "preview/stop", session_id=SESSION, sequence=1))["success"]
    assert (await ws(client, "preview/release", session_id=SESSION))["success"]
    await entry.runtime_data.async_refresh()
    assert await hass.config_entries.async_reload(entry.entry_id)
    attrs = hass.states.get("light.govee_h617a").attributes
    assert "Govee #24" not in attrs["effect_list"]
    assert attrs["effect"] == "External Edit"


@pytest.mark.parametrize("lamp", ["H600A", "H600B", "H601C"], indirect=True)
async def test_bulb_breathe_saved_in_both_editors(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    sku = lamp.speaks.model.sku
    await setup_entry(sku)
    client = await hass_ws_client(hass)
    catalogue = (await ws(client, "devices"))["result"]["devices"][0]["catalogue"]
    assert {effect["family"] for effect in catalogue["palette"]["effects"]} == {0, 1, 2, 5}
    breathe = {"family": 5, "variant": 0}
    for choice in ({"kind": PALETTE_KIND, **breathe}, {"kind": "palette_combined", "effects": [breathe]}):
        item = await saved(client, choice["kind"], {**choice, "speed": 50, "palette": [[0, 0, 255]]})
        record = await apply_custom_effect(hass, f"light.govee_{sku.lower()}", effect=item["name"])
        assert (record["item_id"], record["phase"]) == (item["id"], "confirmed")


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
async def test_fallback_colour_cannot_confirm_a_static_snapshot(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry("H617A")
    client = await hass_ws_client(hass)
    reply = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        name="Static corner",
        content={"kind": "static_rgb", "segments": [[255, 0, 0]] + [None] * 14, "rgb_scale": 100},
        updated_at="2026-12-01T00:00:00Z",
    )
    assert reply["result"]["deployment"]["phase"] == "confirmed"
    assert hass.states.get("light.govee_h617a").attributes["effect"] == "External Edit"
    device = entry.runtime_data.device
    before = device.static_snapshot()
    assert before is not None
    for kelvin in (0, 4000):
        lamp.clients[-1].notify(frame(0xAA, 5, 0x0B, 1, kelvin.to_bytes(2)))
        assert hass.states.get("light.govee_h617a").attributes["effect"] == "off"
        assert device.static_snapshot() == before


@pytest.mark.parametrize("lamp", ["H617A", "H618A"], indirect=True)
async def test_a_saved_effect_is_listed_and_selected_from_the_light(
    hass, setup_entry, lamp, hass_ws_client, quick_reads
) -> None:
    await check_saved_effect_selection(hass, setup_entry, lamp, hass_ws_client)
