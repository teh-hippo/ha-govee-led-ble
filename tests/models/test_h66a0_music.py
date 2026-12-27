"""Companion bodies and selectors for the TV backlight's music editor."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import fragment_byte_indexed
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, frames
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.frames import frame
from tests.identified import resolve_for

PRODUCT = MODELS["H66A0"]

_DEFAULT = bytes.fromhex("07 ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff")
_EDIT = ((1, 2, 3), (4, 5, 6))


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_fountain_sensitivity_selector_preserves_body(protocol) -> None:
    model = resolve_for(PRODUCT, protocol=protocol)
    packets = frames(model, MusicIntent("fountain", 50, sensitivity_only=True))
    assert len(packets) == 1 and packets[0][:5] == bytes.fromhex("33 05 13 35 32")
    direction = MusicIntent("fountain", 50, parameters=(("direction", "clockwise"),))
    assert any(frame[0] == 0xA3 for frame in frames(model, direction))


def test_windmill_needs_two_colours() -> None:
    model = resolve_for(PRODUCT)
    with pytest.raises(ValueError, match="2 to 8"):
        frames(model, MusicIntent("windmill", palette=(_EDIT[0],)))


def test_three_light_fountain_edit_to_two_way_emits_zero_pieces(monkeypatch) -> None:
    model = resolve_for(PRODUCT, lights=3)
    assert model.music is not None
    fountain = next(mode for mode in model.music.modes if mode.slug == "fountain")
    assert fountain.preset is not None
    clockwise = replace(fountain.preset, settings={**fountain.preset.settings, "start_point": 0, "piece_num": 1})
    monkeypatch.setitem(vars(model), "music", replace(model.music, modes=(replace(fountain, preset=clockwise),)))
    intent = MusicIntent("fountain", parameters=(("direction", "two_way"),), power_on=False)
    assert frames(model, intent)[:-1] == fragment_byte_indexed(0x41, b"\x35" + _DEFAULT + bytes((1, 1, 0, 80)))


@pytest.mark.parametrize("lights", [1, 30, 60, None])
@pytest.mark.parametrize(
    ("slug", "code", "initial", "edits", "edited"),
    [
        ("splash", 132, b"", (), b""),
        ("spring", 133, b"", (), b""),
        ("painting", 85, b"\x01", (("colour_change", "single"),), b"\x00"),
        ("beat", 169, b"\x01\x00", (("direction", "centre"),), b"\x01\x02"),
        ("windmill", 120, b"", (), b""),
        ("flowing_light", 83, b"\x01", (("direction", "left"),), b"\x00"),
    ],
)
def test_companion_bytes(lights, slug, code, initial, edits, edited) -> None:
    model = resolve_for(PRODUCT, lights=lights)
    for palette, parameters, body in [
        (None, (), _DEFAULT + initial),
        (_EDIT, edits, bytes.fromhex("02010203040506") + edited),
    ]:
        packets = frames(model, MusicIntent(slug, 71, parameters=parameters, palette=palette, power_on=False))
        assert packets[:-1] == fragment_byte_indexed(0x41, bytes([code]) + body)
        assert packets[-1][:-1] == bytes((0x33, 5, 0x13, code, 71)) + bytes(14)


@pytest.mark.parametrize(
    ("lights", "two", "one", "speed"),
    [(1, 0, 0, 80), (3, 0, 1, 80), (29, 7, 9, 80), (30, 3, 5, 85), (60, 6, 10, 85), (None, 9, 15, 85)],
)
def test_fountain_direction_geometry(lights, two, one, speed) -> None:
    model = resolve_for(PRODUCT, lights=lights)
    for direction, start, length, count in [
        (None, 1, 2, two),
        ("two_way", 1, 2, two),
        ("clockwise", 0, 3, one),
        ("counterclockwise", 2, 3, one),
    ]:
        edits = (("direction", direction),) if direction else ()
        packets = frames(model, MusicIntent("fountain", parameters=edits, power_on=False))
        assert packets[:-1] == fragment_byte_indexed(
            0x41, b"\x35" + _DEFAULT + bytes((start, 1 if speed == 80 else length, count, speed))
        )


@pytest.mark.parametrize(("calm", "style", "speed"), [(None, 1, 20), (True, 1, 20), (False, 0, 80)])
def test_rhythm_and_bloom_start_soft(calm, style, speed) -> None:
    model = resolve_for(PRODUCT)
    settings = catalogue(model)["music"]["settings"]
    assert all(settings[mode]["calm_default"] for mode in ("rhythm", "bloom"))
    rhythm = frames(model, MusicIntent("rhythm", 50, calm=calm, power_on=False))
    assert rhythm == [frame(0x33, 5, 0x13, 3, 50, style, 0)]
    bloom = frames(model, MusicIntent("bloom", 50, calm=calm, power_on=False))
    assert bloom[:-1] == fragment_byte_indexed(0x41, b"\x30" + _DEFAULT + bytes((10, speed)))
