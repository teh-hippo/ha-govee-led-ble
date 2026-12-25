import pytest

from custom_components.ha_govee_led_ble.protocol.frame import guard, parse, xor_checksum
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.protocol.writers import counted_palette_music

PALETTE = ((1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12), (13, 14, 15), (16, 17, 18))
PALETTE_BYTES = bytes(range(1, 19))
Music = counted_palette_music.CountedPaletteMusic


def test_music_body_needs_a_known_layout() -> None:
    with pytest.raises(ValueError, match="no music layout"):
        counted_palette_music.music_body(int(Music.OutdoorMode.hopping), PALETTE, {})


def test_flow_parameters_follow_the_schema_not_the_callers_order() -> None:
    settings = {"lights_per_group": 5, "direction": 1, "groups": 2}
    frames = counted_palette_music.music_body(counted_palette_music.BulbMusic.ModeCode.flow, PALETTE, settings)
    [(_, envelope)] = uploads(frames)
    assert envelope[2:26] == b"\x41\x59\x06" + PALETTE_BYTES + b"\x01\x02\x05"


def test_counted_palette_body_preserves_colour_and_brightness() -> None:
    mode = counted_palette_music.CountedPaletteMusic.OutdoorMode.hopping
    settings = {"relative_brightness": 25, "background": (1, 2, 3)}

    frames = counted_palette_music.music_body(mode, PALETTE, settings)
    [(end, envelope)] = uploads(frames)
    body = b"\x48\x06" + PALETTE_BYTES + b"\x01\x02\x03\x19"

    assert end == len(frames) - 1
    assert envelope[2 : 3 + len(body)] == bytes((0x41,)) + body
    decoded = parse(counted_palette_music.CountedPaletteMusic.Outdoor, body)
    assert (decoded.mode, decoded.num_palette, decoded.tail.relative_brightness) == (mode, len(PALETTE), 25)
    assert guard("musiccounted", frames) == frames


def test_counted_palette_selector_preserves_raw_code_and_sensitivity() -> None:
    opaque_code = 0
    sensitivity = 99
    sent = counted_palette_music.selector(opaque_code, sensitivity)
    expected = bytes.fromhex("330513") + bytes((opaque_code, sensitivity)) + bytes(14)

    assert sent[:-1] == expected
    assert sent[-1] == xor_checksum(expected)
    decoded = parse(counted_palette_music.CountedPaletteMusicSelector, sent)
    assert (decoded.mode, decoded.sensitivity) == (opaque_code, sensitivity)
    assert guard("musiccounted", [sent]) == [sent]


@pytest.mark.parametrize(
    "settings",
    [
        {"background": (1, 2), "relative_brightness": 10},
        {"background": (1, 2, 3), "relative_brightness": -1},
        {"background": (1, 2, 3), "relative_brightness": 0x100},
        {"background": (1, 2, 3)},
        {"background": (1, 2, 3), "relative_brightness": 10, "extra": 1},
    ],
)
def test_counted_palette_parameters_must_fit_the_wire_shape(settings: dict[str, int | tuple[int, ...]]) -> None:
    with pytest.raises(ValueError, match="music parameter"):
        counted_palette_music.music_body(
            counted_palette_music.CountedPaletteMusic.OutdoorMode.hopping, PALETTE, settings
        )
