"""The ceiling panel and ring, native uploads and catalogue replies through Home Assistant."""

import pytest
from homeassistant.const import STATE_ON, STATE_UNKNOWN
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.vocab import Capability
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.status import decode
from custom_components.ha_govee_led_ble.studio import projection as studio
from tests.fake_lamp import Speaks, frame
from tests.lamps import NATIVE as MODEL
from tests.studio_client import cancel, live, ws

ENTITY = "light.govee_hnative"
NAME = "ihoment_NATIVE_EEFF"
WHOLE_COLOUR = {0x8803: bytes.fromhex("ec000101")}  # protocol 1/1: one colour for the whole lamp
PANEL, RING = f"{ENTITY}_panel", f"{ENTITY}_ring"
WIFI = (b"1.00.10", b"1.00.01")  # the Wi-Fi chip answers its own version queries
TEMPLATE = next(iter(studio.templates(MODEL).values()))
LAMP = pytest.mark.parametrize(
    "lamp",
    [Speaks(MODEL, "ihoment_NATIVE_EEFF", b"1.00.41", b"1.04.03", "segments", 4, native=True, part_count=2, wifi=WIFI)],
    indirect=True,
)


@LAMP
async def test_parts_start_unknown_and_keep_their_existing_registry_ids(hass, setup_entry, lamp) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku, title="Govee NATIVE")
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
    entry = await setup_entry(MODEL.sku, title="Govee NATIVE")
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, TEMPLATE))["success"]
    await hass.async_block_till_done()
    assert lamp.mode is not None
    cancelled = await cancel(client)
    await hass.async_block_till_done()
    assert [device["outcome"] for device in cancelled] == ["restored"], cancelled
    assert lamp.segments == [(100, (0, 255, 0))] * 13
    assert (lamp.power, lamp.brightness) == (True, 60)


@LAMP
async def test_cancel_puts_back_the_known_panel_and_ring_flags(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.report_parts_in_bulk, lamp.parts = True, True, [1, 0]
    entry = await setup_entry(MODEL.sku, title="Govee NATIVE")
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, TEMPLATE))["success"]
    await hass.async_block_till_done(wait_background_tasks=True)
    lamp.parts = [0, 1]  # the preview left the panel off and the ring on
    cancelled = await cancel(client)
    await hass.async_block_till_done()
    assert cancelled[0]["outcome"] == "restored"
    assert list(lamp.parts) == [1, 0]


@pytest.mark.parametrize(
    "lamp",
    [
        Speaks(
            MODEL, "ihoment_NATIVE_EEFF", b"1.00.42", b"1.04.03", "segments", 4, native=True, part_count=2, wifi=WIFI
        ),
        Speaks(MODEL, NAME, b"1.00.41", b"1.04.03", "segments", 4, WHOLE_COLOUR, native=True, part_count=2, wifi=WIFI),
    ],
    indirect=True,
    ids=["no-colour", "whole-colour"],
)
async def test_a_lamp_that_cannot_be_put_back_previews_live_only(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku, title="Govee NATIVE")
    assert entry.state.value == "loaded", entry.reason
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    assert device["live_restore"] is False
    assert (await live(client, entry, 1, TEMPLATE))["success"]
    await hass.async_block_till_done(wait_background_tasks=True)  # the Live write runs in the background
    (outcome,) = await cancel(client)
    await hass.async_block_till_done()
    assert outcome["outcome"] == "live_only"
    assert lamp.mode is not None  # the effect stays on the lamp
    if entry.runtime_data.resolved.capabilities & {Capability.RGB, Capability.COLOUR_TEMP}:
        return
    await hass.services.async_call("light", "turn_off", {"entity_id": ENTITY}, blocking=True)
    mark = len(lamp.written)
    with pytest.raises(ServiceValidationError):  # no colour to leave the effect with: nothing is sent, not even power
        await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "off"}, blocking=True)
    assert all(data[0] == QUERY_PREFIX for data in lamp.written[mark:])


@LAMP
async def test_scene_browser_describes_native_scenes_and_their_speed_options(
    hass, setup_entry, lamp, hass_ws_client
) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku, title="Govee NATIVE")
    assert entry.state.value == "loaded", entry.reason
    client = await hass_ws_client(hass)
    result = await ws(client, "scene/catalogue/list", config_entry_id=entry.entry_id)
    assert result["success"], result
    listed = result["result"]["catalogue"]["scenes"]
    assert listed and all("scene_type" not in item and "layer_speeds" not in (item["speed"] or {}) for item in listed)
    axis = entry.runtime_data.resolved.scenes
    assert axis is not None
    native = [scene for scene in axis.by_name.values() if scene.scene_type == 5 and axis.accepts(scene)]
    assert native
    assert any(
        scene.speed_options == 3 and scene.speed_default == 1 and len(scene.native_speeds) == 3 for scene in native
    )


@pytest.mark.parametrize(
    ("lamp", "protocol"),
    [
        (
            Speaks(
                MODEL,
                "ihoment_NATIVE_EEFF",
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
    entry = await setup_entry(MODEL.sku, title="Govee NATIVE")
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
