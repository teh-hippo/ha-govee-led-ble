from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_KIND
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Control, Read
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.intents import Colour, ColourTemp, Query, SegmentBrightness, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from custom_components.ha_govee_led_ble.studio import projection
from tests.fake_lamp import frame, lamp_for
from tests.identified import resolve_for
from tests.studio_client import apply_custom_effect, saved

MODEL = resolve_for(MODELS["H60A1"])


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "2/2"])
def test_startup_reads_panel_brightness(protocol: str) -> None:
    model = resolve_for(MODELS["H60A1"], protocol=protocol, firmware="1.02.20", hardware="1.02.00")
    assert Read.BRIGHTNESS in [step.read for step in model.status.connect]
    [query] = frames(model, Query(Read.BRIGHTNESS))
    assert query == frame(0xAA, 4)
    assert decode(model, frame(0xAA, 4, 50, 90)) == Reply(
        (Read.BRIGHTNESS, 0), {"brightness": 50, BRIGHTNESS_NUMBER: 50}
    )


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "2/2"])
def test_power_on_behaviour_is_not_offered(protocol: str) -> None:
    model = resolve_for(MODELS["H60A1"], protocol=protocol)
    assert Control.POWER_ON_BEHAVIOUR not in model.controls
    assert Read.POWER_ON_BEHAVIOUR not in model.status.reads


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "2/2"])
def test_segment_brightness_writes_the_static_level_and_reads_it_back(protocol: str) -> None:
    model = resolve_for(MODELS["H60A1"], protocol=protocol)
    [write] = frames(model, SegmentBrightness((1, 2, 14), 40))
    assert write == frame(0x33, 0x05, 0x15, 0x02, 40, 0x03, 0x20)
    reply = decode(model, frame(0xAA, 0xA5, 1, 40, 1, 2, 3, 50, 4, 5, 6, 60, 7, 8, 9, 70, 10, 11, 12))
    assert isinstance(reply, Reply)
    assert [reply.fields[("level", index)] for index in range(1, 5)] == [40, 50, 60, 70]


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "2/2"])
def test_a_temperature_and_a_picked_white_are_sent_alike(protocol: str) -> None:
    model = resolve_for(MODELS["H60A1"], protocol=protocol)
    sent = [frame(0x33, 0x05, 0x15, 0x01, 0xFF, 0xFF, 0xFF, 0x0B, 0xB8, 0xFF, 0xB9, 0x69, 0xFF, 0x3F)]
    assert frames(model, Colour((0xFF, 0xB9, 0x69))) == frames(model, ColourTemp(3000)) == sent


def test_basic_fade_whole_light_accepts_zero_speed_and_encodes_red() -> None:
    content = {
        "kind": PALETTE_KIND,
        "family": 0,
        "style": 0,
        "speed": 0,
        "palette": [[255, 0, 0]],
    }

    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    [(_, envelope)] = uploads(sent)
    assert sent[-1].startswith(bytes.fromhex("33 05 0a 25 00"))

    assert envelope[3:10] == bytes.fromhex("00000003ff0000")


def test_h60a1_palette_whole_label_music_and_chase_limit() -> None:
    projected = projection.catalogue(MODEL)["palette"]["effects"]
    assert all(effect["id"] != "music" for effect in projected)
    assert [effect["styles"][0]["label"] for effect in projected[:3]] == ["Whole"] * 3
    with pytest.raises(EffectError, match="4/8 is not in the catalogue"):
        compile_content(
            MODEL,
            {"kind": PALETTE_KIND, "family": 4, "style": 8, "speed": 50, "palette": [[255, 0, 0]]},
            diy_code=37,
        )
    compiled = compile_content(
        MODEL,
        {"kind": PALETTE_KIND, "family": 10, "style": 0, "speed": 50, "palette": [[255, 0, 0]] * 8},
        diy_code=37,
    )
    assert compiled.signature == "diy:37"
    with pytest.raises(EffectError, match="to 8 colours"):
        compile_content(
            MODEL,
            {"kind": PALETTE_KIND, "family": 10, "style": 0, "speed": 50, "palette": [[255, 0, 0]] * 9},
            diy_code=37,
        )


FIRMWARE_1_02_35 = replace(
    lamp_for("H60A1"),
    model=resolve_for(MODELS["H60A1"], firmware="1.02.35", hardware="1.04.03", protocol="2/2"),
    firmware=b"1.02.35",
    hardware=b"1.04.03",
    advertised={0x8803: bytes((0xEC, 0, 2, 2))},
)


@pytest.mark.parametrize("lamp", [FIRMWARE_1_02_35], indirect=True)
async def test_firmware_1_02_35_runs_a_saved_effect_from_both_actions(hass, setup_entry, lamp, hass_ws_client) -> None:
    entity = "light.govee_h60a1"
    lamp.power = True
    await setup_entry("H60A1")
    content = {"kind": PALETTE_KIND, "family": 0, "style": 0, "speed": 50, "palette": [[255, 0, 0]]}
    await saved(await hass_ws_client(hass), "Ambient red", content)

    for effect in ("Ambient red", "off"):
        await hass.services.async_call("light", "turn_on", {"entity_id": entity, "effect": effect}, blocking=True)
        assert hass.states.get(entity).attributes["effect"] == effect
    record = await apply_custom_effect(hass, entity, effect="Ambient red")
    assert record["phase"] == "confirmed"
