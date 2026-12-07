"""The ceiling panel and ring, native uploads and catalogue replies through Home Assistant."""

from copy import deepcopy
from typing import Any

import pytest
from homeassistant.const import STATE_ON, STATE_UNKNOWN
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.catalogue import studio
from custom_components.ha_govee_led_ble.models.h60a6 import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Cap
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.status import decode
from tests.fake_lamp import Speaks, frame
from tests.studio_client import apply_custom_effect, saved, ws

ENTITY = "light.govee_h60a6"
NAME = "ihoment_H60A6_EEFF"
WHOLE_COLOUR = {0x8803: bytes.fromhex("ec000101")}  # protocol 1/1: one colour for the whole lamp
PANEL, RING = f"{ENTITY}_panel", f"{ENTITY}_ring"
WIFI = (b"1.00.10", b"1.00.01")  # the Wi-Fi chip answers its own version queries
FACTS = studio(MODEL.folder)
assert FACTS is not None
TEMPLATES = FACTS["catalogue"]["templates"]
LAMP = pytest.mark.parametrize(
    "lamp",
    [Speaks(MODEL, "ihoment_H60A6_EEFF", b"1.00.41", b"1.04.03", "segments", 4, native=True, part_count=2, wifi=WIFI)],
    indirect=True,
)


@LAMP
async def test_parts_start_unknown_and_keep_their_existing_registry_ids(hass, setup_entry, lamp) -> None:
    lamp.power = True
    entry = await setup_entry(title="Govee H60A6", data={"model": MODEL.sku})
    assert entry.state.value == "loaded", entry.reason
    assert hass.states.get(PANEL).state == hass.states.get(RING).state == STATE_UNKNOWN
    registry = er.async_get(hass)
    for key in ("panel", "ring"):
        assert registry.async_get_entity_id("light", DOMAIN, f"aabbccddeeff_{key}") == f"{ENTITY}_{key}"
        switch = registry.async_get_entity_id("switch", DOMAIN, f"aabbccddeeff_{key}_enabled")
        assert switch is not None
        row = registry.async_get(switch)
        assert row is not None and row.hidden_by is er.RegistryEntryHider.INTEGRATION
    lamp.clients[-1].notify(frame(0xEE, 0x30, 1, 1, 1, 0))
    assert hass.states.get(PANEL).state == STATE_ON
    await hass.services.async_call("light", "turn_on", {"entity_id": RING, "rgb_color": [255, 0, 0]}, blocking=True)
    assert all(rgb == (255, 0, 0) for _level, rgb in lamp.segments[:12])
    assert lamp.segments[12][1] == (255, 255, 255)


@LAMP
async def test_native_live_cancel_restores_the_static_appearance(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.brightness = True, 60
    lamp.segments = [(100, (0, 255, 0))] * 13
    entry = await setup_entry(title="Govee H60A6", data={"model": MODEL.sku})
    client = await hass_ws_client(hass)
    result = await ws(
        client,
        "preview/apply_snapshot",
        session_id="11111111-1111-1111-1111-111111111111",
        sequence=1,
        config_entry_id=entry.entry_id,
        updated_at="2026-12-01T00:00:00+00:00",
        name="Draft",
        content=TEMPLATES[0]["content"],
    )
    assert result["success"], result
    await hass.async_block_till_done()
    assert lamp.mode is not None
    cancelled = await ws(client, "preview/cancel", session_id="11111111-1111-1111-1111-111111111111")
    await hass.async_block_till_done()
    assert [device["outcome"] for device in cancelled["result"]["devices"]] == ["restored"], cancelled
    assert lamp.segments == [(100, (0, 255, 0))] * 13
    assert (lamp.power, lamp.brightness) == (True, 60)


async def _preview_then_cancel(hass, entry, client) -> dict[str, Any]:
    session = "22222222-2222-2222-2222-222222222222"
    result = await ws(
        client,
        "preview/apply_snapshot",
        session_id=session,
        sequence=1,
        config_entry_id=entry.entry_id,
        updated_at="2026-12-01T00:00:00+00:00",
        name="Draft",
        content=TEMPLATES[0]["content"],
    )
    assert result["success"], result
    await hass.async_block_till_done(wait_background_tasks=True)  # the Live write runs in the background
    cancelled = await ws(client, "preview/cancel", session_id=session)
    await hass.async_block_till_done()
    return cancelled["result"]["devices"][0]


@LAMP
async def test_cancel_puts_back_the_known_panel_and_ring_flags(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.report_parts_in_bulk, lamp.parts = True, True, [1, 0]
    entry = await setup_entry(title="Govee H60A6", data={"model": MODEL.sku})
    client = await hass_ws_client(hass)
    session = "22222222-2222-2222-2222-222222222222"
    await ws(
        client,
        "preview/apply_snapshot",
        session_id=session,
        sequence=1,
        config_entry_id=entry.entry_id,
        updated_at="2026-12-01T00:00:00+00:00",
        name="Draft",
        content=TEMPLATES[0]["content"],
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    lamp.parts = [0, 1]  # the preview left the panel off and the ring on
    cancelled = await ws(client, "preview/cancel", session_id=session)
    await hass.async_block_till_done()
    assert cancelled["result"]["devices"][0]["outcome"] == "restored"
    assert list(lamp.parts) == [1, 0]


@pytest.mark.parametrize(
    "lamp",
    [
        Speaks(
            MODEL, "ihoment_H60A6_EEFF", b"1.00.42", b"1.04.03", "segments", 4, native=True, part_count=2, wifi=WIFI
        ),
        Speaks(MODEL, NAME, b"1.00.41", b"1.04.03", "segments", 4, WHOLE_COLOUR, native=True, part_count=2, wifi=WIFI),
    ],
    indirect=True,
    ids=["no-colour", "whole-colour"],
)
async def test_a_lamp_that_cannot_be_put_back_previews_live_only(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(title="Govee H60A6", data={"model": MODEL.sku})
    assert entry.state.value == "loaded", entry.reason
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    assert device["live_restore"] is False
    outcome = await _preview_then_cancel(hass, entry, client)
    assert outcome["outcome"] == "live_only"
    assert lamp.mode is not None  # the effect stays on the lamp
    if entry.runtime_data.resolved.caps & {Cap.RGB, Cap.COLOUR_TEMP}:
        return
    await hass.services.async_call("light", "turn_off", {"entity_id": ENTITY}, blocking=True)
    mark = len(lamp.written)
    with pytest.raises(ServiceValidationError):  # no colour to leave the effect with: nothing is sent, not even power
        await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "off"}, blocking=True)
    assert all(data[0] == QUERY_PREFIX for data in lamp.written[mark:])


@LAMP
@pytest.mark.parametrize("content", [t["content"] for t in TEMPLATES])
async def test_every_shipped_native_template_runs_as_saved_content(
    hass, setup_entry, lamp, hass_ws_client, content
) -> None:
    lamp.power = True
    entry = await setup_entry(title="Govee H60A6", data={"model": MODEL.sku})
    assert entry.state.value == "loaded", entry.reason
    client = await hass_ws_client(hass)
    original = deepcopy(content)
    item = await saved(client, "Ceiling programme", content)
    assert "Ceiling programme" not in hass.states.get(ENTITY).attributes["effect_list"]  # it runs from Studio
    record = await apply_custom_effect(hass, ENTITY, effect_id=item["id"])
    assert (record["phase"], record["diy_code"]) == ("confirmed", 254)
    assert hass.states.get(ENTITY).attributes["effect"] == "off"  # an unlisted effect has no name to report
    assert content == original


@LAMP
async def test_scene_browser_describes_native_scenes_and_their_speed_options(
    hass, setup_entry, lamp, hass_ws_client
) -> None:
    lamp.power = True
    entry = await setup_entry(title="Govee H60A6", data={"model": MODEL.sku})
    assert entry.state.value == "loaded", entry.reason
    client = await hass_ws_client(hass)
    result = await ws(client, "scene/catalogue/list", config_entry_id=entry.entry_id)
    assert result["success"], result
    scenes = result["result"]["catalogue"]["scenes"]
    native = [s for s in scenes if s["scene_type"] == 5]
    assert native and all(s["parameter_kind"] == "layers" for s in native)  # editable, as master offered them
    assert any(
        s["speed"]["option_count"] == 3 and s["speed"]["default_index"] == 1 and len(s["speed"]["layer_speeds"]) == 3
        for s in native
        if s["speed"]
    )


@pytest.mark.parametrize(
    ("lamp", "protocol"),
    [
        (
            Speaks(
                MODEL,
                "ihoment_H60A6_EEFF",
                b"1.00.41",
                b"1.04.03",
                "segments",
                4,
                {0x8803: bytes([0xEC, 0, 1, code])},
                native=True,
                part_count=2,
                wifi=WIFI,
            ),
            code,
        )
        for code in (1, 2, 3)
    ],
    indirect=["lamp"],
)
async def test_geometry_and_part_colour_modes_come_from_the_complete_identity(
    hass, setup_entry, lamp, protocol
) -> None:
    lamp.power = True
    entry = await setup_entry(title="Govee H60A6", data={"model": MODEL.sku})
    assert entry.state.value == "loaded", entry.reason
    assert entry.runtime_data.resolved.commands.segments == (1 if protocol == 1 else 13)
    ring_modes = hass.states.get(RING).attributes["supported_color_modes"]
    assert ("color_temp" in ring_modes) == (protocol == 3)
    assert ("rgb" in ring_modes) == (protocol >= 2)
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "rgb_color": [255, 0, 0]}, blocking=True)
    colour_frames = [f for f in lamp.written if f[:2] == bytes([0x33, 5])]
    assert colour_frames[-1][2] == (0x0D if protocol == 1 else 0x15)
    # Listed IDs with sections read them in the combined read, as the reference does; never page by page.
    assert not [f for f in lamp.written if f[:2] == bytes([0xAA, 0xA5])]
    combined = [f for f in lamp.written if f[:2] == bytes([0xAC, 3])]
    assert combined and (0xA5 in combined[0][3 : 3 + combined[0][2]]) == (protocol >= 2)


def test_the_schema_admits_only_the_report_domains_this_lamp_sends() -> None:
    assert decode(MODEL, frame(0xEE, 0x20, 50)) is not None
    assert decode(MODEL, frame(0xEE, 0x30, 1, 1, 1, 0)) is not None
    assert decode(MODEL, frame(0xEE, 0x40)) is None
    assert decode(MODEL, frame(0xEE, 0x60, 1, 1)) is None
