"""Paired music writes retain their independently addressed lights."""

import pytest

from custom_components.ha_govee_led_ble.protocol.writers import paired_music


@pytest.mark.parametrize(
    ("mode", "calm", "colour", "mask", "expected"),
    [
        (3, True, (1, 2, 3), 16, "330513031e010110010203"),
        (5, False, None, 17, "330513051e00"),
        (73, False, None, 17, "330513491e"),
        (80, False, None, 17, "330513501e"),
        (81, False, None, 17, "330513511e"),
        (82, False, None, 17, "330513521e"),
    ],
)
def test_pair_music_writes(mode, calm, colour, mask, expected) -> None:
    assert paired_music.music(mode, 30, calm=calm, colour=colour, mask=mask).hex().startswith(expected)


@pytest.mark.parametrize("mode", [5, 8, 9])
@pytest.mark.parametrize("mask", [1, 16, 17])
def test_pair_music_fixed_colour_targets_for_base_modes(mode: int, mask: int) -> None:
    packet = paired_music.music(mode, 30, colour=(1, 2, 3), mask=mask, calm=False)
    assert packet[:10] == bytes([0x33, 5, 0x13, mode, 30, 1, mask, 1, 2, 3])


def test_pair_music_rejects_invalid_fixed_colour() -> None:
    with pytest.raises(ValueError, match="no fixed colour"):
        paired_music.music(73, 30, colour=(1, 2, 3), mask=17, calm=False)
    with pytest.raises(ValueError, match="selected light"):
        paired_music.music(5, 30, colour=(1, 2, 3), mask=2, calm=False)
