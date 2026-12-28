"""H60A4 protocol 1/2, confirmed on firmware 1.00.36 and hardware 1.04.03."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read
from custom_components.ha_govee_led_ble.protocol.transport import BulkAssembly
from custom_components.ha_govee_led_ble.runtime.intents import (
    ColourTemp,
    Query,
    Scene,
    SegmentBrightness,
    SegmentColour,
    frames,
    restore,
)
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.conftest import call
from tests.fake_lamp import lamp_for

MODEL = MODELS["H60A4"].resolve(protocol="1/2", advertised=True, firmware="1.00.36", hardware="1.04.03")

# Hardware observations with identifying device-info bytes replaced by zeros.
RGB_STATUS = (
    bytes.fromhex("ac000a00010300010101040119050415010000ac"),
    bytes.fromhex("ac010707060000000000000711100000000000ad"),
    bytes.fromhex("ac020000000100240104030000070d1100000096"),
    bytes.fromhex("ac030000000100240104031104001e0f0f120792"),
    bytes.fromhex("ac04ff640000800f00231000000080000000808f"),
    bytes.fromhex("ac05000000800000008041020201a5110128ff8b"),
    bytes.fromhex("ac060000640050ff640050ff640050ffa51102d7"),
    bytes.fromhex("ac07640050ff640050ff640050ff640050ffa50e"),
    bytes.fromhex("ac081103640050ff640050ff640050ff0000007d"),
    bytes.fromhex("acff000000000000000000000000000000000053"),
)

WHITE_STATUS = (
    bytes.fromhex("ac000a00010300010101040119050415010fa003"),
    bytes.fromhex("ac010707060000000000000711100000000000ad"),
    bytes.fromhex("ac020000000100240104030000070d1100000096"),
    bytes.fromhex("ac030000000100240104031104001e0f0f120792"),
    bytes.fromhex("ac04ff640000800f00231000000080000000808f"),
    bytes.fromhex("ac05000000800000008041020201a5110128ff8b"),
    bytes.fromhex("ac060000640050ff640050ff640050ffa51102d7"),
    bytes.fromhex("ac07640050ff640050ff640050ff640050ffa50e"),
    bytes.fromhex("ac081103640050ff640050ff640050ff0000007d"),
    bytes.fromhex("acff000000000000000000000000000000000053"),
)

SCENE_STATUS = (
    bytes.fromhex("ac0009001103000101010401190503047b3507e1"),
    bytes.fromhex("ac010706000000000000071110000000000000aa"),
    bytes.fromhex("ac0200000100240104030000070d110000000096"),
    bytes.fromhex("ac0300000100240104031104001e0f0f1207ff6d"),
    bytes.fromhex("ac04640000800f00231000000080000000800070"),
    bytes.fromhex("ac050000800000008041020201a5110128ff008b"),
    bytes.fromhex("ac0600640050ff640050ff640050ffa5110264b3"),
    bytes.fromhex("ac070050ff640050ff640050ff640050ffa5117b"),
    bytes.fromhex("acff03640050ff640050ff640050ff000000009b"),
)


@pytest.mark.parametrize(
    ("packets", "mode", "kelvin"),
    [(RGB_STATUS, "static", 0), (WHITE_STATUS, "static", 4000), (SCENE_STATUS, "scene", 13691)],
)
def test_combined_readback(packets, mode, kelvin) -> None:
    bulk = BulkAssembly()
    for packet in packets[:-1]:
        assert decode(MODEL, packet, bulk) is None
    reply = decode(MODEL, packets[-1], bulk)
    assert isinstance(reply, Reply)
    assert reply.fields["power"] is True
    assert reply.fields["brightness"] == 25
    assert reply.fields["mode"] == (mode, kelvin)
    assert reply.fields[("level", 1)] == 40
    assert reply.fields[("colour", 1)] == (kelvin if mode == "static" and kelvin else (255, 0, 0))
    assert reply.fields[("colour", 11)] == (kelvin if mode == "static" and kelvin else (0, 80, 255))
    assert ("colour", 12) not in reply.fields


def test_status_selectors_match_hardware_query() -> None:
    expected = bytes.fromhex("ac03034130a50000000000000000000000000078")
    for read in (Read.BULK_STATUS, Read.POWER, Read.COLOUR_MODE, Read.SEGMENTS):
        assert frames(MODEL, Query(read)) == [expected]


def test_section_mask_does_not_address_a_twelfth_section() -> None:
    with pytest.raises(ValueError, match="segment 12 out of range"):
        frames(MODEL, SegmentColour((((12,), (255, 0, 0)),)))


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H60A4"), advertised={0x8843: bytes.fromhex("ec0001020100")})],
    indirect=True,
)
async def test_encrypted_discovery_and_builtin_scenes(hass, setup_entry, lamp):
    lamp.encryption = 1
    await setup_entry("H60A4")
    entity = "light.govee_h60a4"
    assert lamp.clients[-1].v1_key is not None
    state = await call(hass, entity, brightness_pct=27)
    assert state.attributes["brightness"] == round(27 * 255 / 100)
    for name in ("Sunrise", "Rainbow"):
        state = await call(hass, entity, effect=name)
        assert state.attributes["effect"] == name
        assert not state.attributes.get("assumed_state")
    state = await call(hass, entity, color_temp_kelvin=4000)
    assert state.attributes["color_temp_kelvin"] == 4000
    assert not state.attributes.get("unconfirmed_state_fields")
    assert state.attributes["segment_state_source"] == "observed"
    await call(hass, entity, effect="Rainbow")
    state = await call(hass, entity, effect="off")
    assert state.attributes["color_temp_kelvin"] == 4000
    assert not state.attributes.get("unconfirmed_state_fields")
    assert (await call(hass, entity, "turn_off")).state == "off"


def test_scene_selectors_and_uploads():
    assert MODEL.scenes is not None
    assert len(MODEL.scenes.by_name) == 107
    for name, scene in MODEL.scenes.by_name.items():
        packets = frames(MODEL, Scene(name))
        assert packets[-1][0:3] == bytes.fromhex("330504")
        assert int.from_bytes(packets[-1][3:5], "little") == scene.code
        if scene.param:
            assert packets[0][:2] == bytes.fromhex("a300")
            assert packets[-2][:2] == bytes.fromhex("a3ff")
            assert packets[0][4] == 2
        else:
            assert len(packets) == 1


def test_put_back_levels_before_global_white() -> None:
    # Hardware selects RGB whenever a relative section level is written. Keep the
    # previous section levels but restore the global white mode last.
    baseline = {(field, n): value for n in range(1, 12) for field, value in (("colour", 4000), ("level", 100))}
    assert restore(MODEL, baseline) == [SegmentBrightness(tuple(range(1, 12)), 100, reported=True), ColourTemp(4000)]
