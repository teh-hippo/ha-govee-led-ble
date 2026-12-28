"""The square ceiling light: its combined read, sections, power memory and own effect bodies."""

from collections.abc import Mapping
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.vocab import Capability
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import (
    Colour,
    Query,
    SegmentBrightness,
    SegmentColour,
    SetRegister,
    frames,
)
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import ADDRESS, frame, heard
from tests.identified import resolve_for

PRODUCT = MODELS["H60A4"]
MODEL = resolve_for(PRODUCT, protocol="1/2")
PALETTE = [[1, 2, 3], [4, 5, 6]]
COLOURS = "02 010203 040506"


def _sent(intent: Any) -> list[str]:
    return [packet[:-1].hex() for packet in frames(MODEL, intent)]


def _packet(text: str) -> str:
    return bytes.fromhex(text).ljust(19, b"\0").hex()


@pytest.mark.parametrize("protocol", ["1/1", "1/2"])
def test_both_protocols_offer_the_same_lamp(protocol: str) -> None:
    model = resolve_for(PRODUCT, protocol=protocol)
    assert model.segments == model.lights == 11
    assert Capability.COLOUR_TEMP not in model.capabilities
    assert model.registers == {Read.POWER_ON_BEHAVIOUR}
    assert set(model.effects) == set(MODEL.effects)
    assert model.music is None


@pytest.mark.parametrize(
    ("intent", "expected"),
    [
        (Colour((17, 34, 51)), "33 05 15 01 11 22 33 00 00 00 00 00 ff 07"),
        (SegmentColour((((1, 11), (17, 34, 51)),)), "33 05 15 01 11 22 33 00 00 00 00 00 01 04"),
        (Colour((255, 174, 84)), "33 05 15 01 ff ff ff 0a 8c ff ae 54 ff 07"),
        (Colour((255, 157, 63)), "33 05 15 01 ff 9d 3f 00 00 00 00 00 ff 07"),
        (SegmentBrightness((11,), 40), "33 05 15 02 28 00 04"),
        (SetRegister(Read.POWER_ON_BEHAVIOUR, 0), "33 41 02 00"),
        (SetRegister(Read.POWER_ON_BEHAVIOUR, 1), "33 41 02 01"),
        (SetRegister(Read.POWER_ON_BEHAVIOUR, 2), "33 41 02 02"),
        (Query(Read.COLOUR_MODE), "ac 03 02 41 a5"),
        (Query(Read.SEGMENTS, 3, standalone=True), "aa a5 03"),
    ],
)
def test_commands(intent: Any, expected: str) -> None:
    assert _sent(intent) == [_packet(expected)]


@pytest.mark.parametrize(
    ("content", "body"),
    [
        *(
            ({"family": family, "style": style}, f"{family:02x} 32 {style:02x}")
            for family, styles in {1: (1, 3), 2: (1, 3), 3: (1, 2, 3), 4: (6, 7, 8), 5: (5, 4), 6: (5, 4)}.items()
            for style in styles
        ),
        ({"family": 7, "style": 0}, "07 32 010101 0a"),
        ({"family": 7, "style": 0, "secondary": [[9, 8, 7]]}, "07 32 090807 0a"),
        ({"family": 8, "style": 0}, "08 32 05 02 00"),
        ({"family": 8, "style": 1, "direction": 4, "light_stream": 3}, "08 32 04 03 01"),
        ({"family": 9, "style": 0}, "09 32 0000ff 0a"),
        ({"family": 10, "style": 0}, "0a 32 05 00"),
        ({"family": 10, "style": 1, "direction": 4}, "0a 32 04 01"),
    ],
)
def test_effect_bodies(content: Mapping[str, Any], body: str) -> None:
    content = {"kind": "palette", "speed": 50, "palette": PALETTE, **content}
    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    [(_, envelope)] = uploads(sent)
    expected = bytes.fromhex(body + COLOURS)
    assert envelope[2:].rstrip(b"\0") == b"\x58" + len(expected).to_bytes(2, "little") + expected
    assert sent[-1][:-1].hex() == _packet("33 05 0a 25 00")


@pytest.mark.parametrize(
    "change",
    [
        {"style": 2},
        {"palette": []},
        {"palette": [[1, 2, 3]] * 9},
        {"speed": 101},
        {"secondary": [[1, 2, 3]]},
        {"direction": 5},
        {"family": 6, "style": 5, "palette": [[1, 2, 3]] * 6},
        {"family": 7, "style": 0, "secondary": []},
        {"family": 8, "style": 0, "light_stream": 4},
        {"family": 10, "style": 0, "light_stream": 2},
        {"family": 10, "style": 0, "direction": 3},
    ],
)
def test_effects_refuse_what_the_menu_lacks(change: Mapping[str, Any]) -> None:
    content: dict[str, Any] = {"kind": "palette", "family": 1, "style": 1, "speed": 50, "palette": PALETTE}
    with pytest.raises(EffectError):
        compile_content(MODEL, {**content, **change}, diy_code=37)


def test_studio_starts_each_effect_as_the_menu_does() -> None:
    effects = {effect["id"]: effect for effect in catalogue(MODEL)["palette"]["effects"]}
    assert sum(len(effect["styles"]) for effect in effects.values()) == 20
    assert {name: effect["rate_default"] for name, effect in effects.items() if effect["rate_default"] != 50} == {
        "crossing": 100
    }
    assert effects["spin"]["palette_default"] == [[255, 0, 0], [255, 255, 0], [0, 255, 0], [0, 0, 255], [139, 0, 255]]
    assert effects["crossing"]["palette_default"] == [[255, 0, 0], [0, 255, 0], [0, 0, 255]]
    assert (effects["crossing"]["secondary_default"], effects["starry_sky"]["secondary_default"]) == (
        [1, 1, 1],
        [0, 0, 255],
    )
    settings = {(name, item["name"]): item["default"] for name in effects for item in effects[name].get("settings", ())}
    assert settings == {
        ("flowing_light", "light_stream"): 2,
        ("flowing_light", "direction"): 5,
        ("stacking", "direction"): 5,
    }


@pytest.mark.parametrize("lamp", ["H60A4"], indirect=True)
async def test_one_combined_read_on_connection_and_pages_after_switching_on(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, PRODUCT))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    lamp.segments = [(n, (n, 0, 0)) for n in range(1, 12)]
    try:
        await device.refresh()
        assert [packet[:5].hex() for packet in lamp.written if packet[0] == 0xAC] == ["ac030241a5"]
        assert not any(packet[:2] in (b"\xaa\x01", b"\xaa\x04", b"\xaa\xa5", b"\xaa\x41") for packet in lamp.written)
        assert [device.state.value(("colour", n)) for n in (1, 11)] == [(1, 0, 0), (11, 0, 0)]
        assert device.state.value(("level", 11)) == 11
        assert device.state.value(Read.POWER_ON_BEHAVIOUR.value) is not None

        lamp.clients[-1].notify(frame(0xEE, 0x30, 0, 0))
        lamp.written.clear()
        lamp.clients[-1].notify(frame(0xEE, 0x30, 0, 1))
        await device.refresh()
        reads = [packet[:3].hex() for packet in lamp.written]
        assert reads == ["aa0501", "aaa501", "aaa502", "aaa503"]
    finally:
        await device.link.release()
