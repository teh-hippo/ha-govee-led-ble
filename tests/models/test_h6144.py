"""Mode replies are independent of the active strip and music writers."""

import pytest

from custom_components.ha_govee_led_ble.models.h6144.music import short_energetic_selector
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, SegmentColour, frames
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import frame
from tests.identified import resolve_for


@pytest.mark.parametrize(("firmware", "supported"), [("1.05.99", False), ("1.06.00", True)])
def test_versioned_scenes_require_section_levels(firmware, supported) -> None:
    model = resolve_for(MODELS["H6144"], firmware=firmware, hardware="1.00.01", protocol="1/1")
    assert model.scenes is not None
    green_reign = next(scene for scene in model.scenes.by_name.values() if scene.code == 16183)
    assert model.scenes.accepts(green_reign) is supported


@pytest.mark.parametrize(
    ("pair", "firmware", "hardware", "colour", "music", "rhythm", "style"),
    [
        (ProtocolId(1, 1), "1.05.99", "1.00.01", 0x0B, 0x11, 17, (1,)),
        (ProtocolId(1, 2), "1.07.00", "1.00.01", 0x15, 0x11, 17, ()),
        (ProtocolId(2, 1), "2.03.99", "2.01.00", 0x15, 0x13, 3, (1,)),
        (ProtocolId(2, 1), "2.04.00", "2.01.00", 0x15, 0x13, 3, ()),
    ],
)
def test_mode_replies_across_controllers(pair, firmware, hardware, colour, music, rhythm, style) -> None:
    model = resolve_for(MODELS["H6144"], firmware=firmware, hardware=hardware, protocol=str(pair))
    if colour == 0x0B:
        command = frame(0x33, 5, colour, 17, 34, 51, 1, 0)
        page = frame(0xAA, 0xA2, 1, bytes((1, 2, 3)) * 4)
    else:
        command = frame(0x33, 5, colour, 1, 17, 34, 51, bytes(5), 1, 0)
        page = frame(0xAA, 0xA5, 1, bytes((31, 1, 2, 3)) * 3)
    assert frames(model, SegmentColour((((1,), (17, 34, 51)),))) == [command]
    assert frames(model, MusicIntent("rhythm", sensitivity=37, power_on=False)) == [
        frame(0x33, 5, music, rhythm, 37, *style)
    ]
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)

    def observe(packet: bytes) -> None:
        reply = decode(model, packet)
        assert isinstance(reply, Reply)
        state.observe(reply.fields, source=reply.key[0])

    for kelvin in (3000, 0, 3000, -1):
        observe(frame(0xAA, 5, 0x0B, 1, kelvin.to_bytes(2, "big", signed=True)))
        assert state.value("mode") == ("static", kelvin)
        assert not state.matches("mode", ("static", None), state.field("mode").observed)
        observe(frame(0xAA, 5, 0x0C, rhythm, 37))
        assert state.value("mode") == ("music", rhythm)
        observe(frame(0xAA, 5, 0x14))
        assert state.value("mode") == ("static", None)
        assert state.matches("mode", ("static", None), state.field("mode").observed)
        observe(page)
        assert state.value(("colour", 1)) == ((255, 185, 105) if kelvin > 0 else (1, 2, 3))


def test_short_energetic_music_omits_the_fixed_colour_flag() -> None:
    energetic = short_energetic_selector(16, 49)
    assert energetic[:-1] == bytes.fromhex("3305111031").ljust(19, b"\0")
    rhythm = short_energetic_selector(17, 49, calm=True, colour=(18, 52, 86))
    assert rhythm[:-1] == bytes.fromhex("33051111310101123456").ljust(19, b"\0")
