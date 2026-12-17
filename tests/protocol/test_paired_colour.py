"""Paired colour and music writes retain their independently addressed lights."""

import pytest

from custom_components.ha_govee_led_ble.protocol.converters import segment_mask_pair
from custom_components.ha_govee_led_ble.protocol.writers import paired_colour


@pytest.mark.parametrize(("segments", "expected"), [((1,), 1), ((2,), 16), ((1, 2), 17)])
def test_pair_mask_and_colour(segments: tuple[int, ...], expected: int) -> None:
    mask = segment_mask_pair(segments, 2)
    assert mask == expected
    packet = paired_colour.static_colour((1, 2, 3), 0, (0, 0, 0), mask)
    assert packet[:9] == bytes([0x33, 5, 13, expected, 1, 2, 3, 0, 0])


def test_pair_kelvin_uses_rendered_companion() -> None:
    packet = paired_colour.static_colour((255, 255, 255), 4000, (255, 213, 161), 17)
    assert packet[:9] == bytes.fromhex("33050d11ffd5a10fa0")


def test_pair_rgb_matching_kelvin_is_written_as_kelvin() -> None:
    packet = paired_colour.static_colour((255, 213, 161), 0, (0, 0, 0), 17)
    assert packet[:9] == bytes.fromhex("33050d11ffd5a10fa0")


@pytest.mark.parametrize(("segments", "count"), [((), 2), ((3,), 2), ((1,), 3)])
def test_pair_mask_rejects_invalid_selection(segments: tuple[int, ...], count: int) -> None:
    with pytest.raises(ValueError, match=r"segment|sections"):
        segment_mask_pair(segments, count)


@pytest.mark.parametrize(
    ("writer", "mode", "calm", "colour", "mask", "expected"),
    [
        (paired_colour.legacy_music, 0, False, (1, 2, 3), 17, "33050c001e0111010203"),
        (paired_colour.legacy_music, 5, True, (1, 2, 3), 1, "33050c051e010101010203"),
        (paired_colour.music, 3, True, (1, 2, 3), 16, "330513031e010110010203"),
        (paired_colour.music, 5, False, None, 17, "330513051e00"),
        (paired_colour.music, 73, False, None, 17, "330513491e"),
        (paired_colour.music, 80, False, None, 17, "330513501e"),
        (paired_colour.music, 81, False, None, 17, "330513511e"),
        (paired_colour.music, 82, False, None, 17, "330513521e"),
    ],
)
def test_pair_music_writes(writer, mode, calm, colour, mask, expected) -> None:
    assert writer(mode, 30, calm=calm, colour=colour, mask=mask).hex().startswith(expected)


@pytest.mark.parametrize("mode", [5, 8, 9])
@pytest.mark.parametrize("mask", [1, 16, 17])
def test_pair_music_fixed_colour_targets_for_base_modes(mode: int, mask: int) -> None:
    packet = paired_colour.music(mode, 30, colour=(1, 2, 3), mask=mask)
    assert packet[:10] == bytes([0x33, 5, 0x13, mode, 30, 1, mask, 1, 2, 3])


def test_pair_music_rejects_invalid_fixed_colour() -> None:
    with pytest.raises(ValueError, match="no fixed colour"):
        paired_colour.music(73, 30, colour=(1, 2, 3))
    with pytest.raises(ValueError, match="selected light"):
        paired_colour.music(5, 30, colour=(1, 2, 3), mask=2)
