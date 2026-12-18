"""Early music dialects must retain their distinct colour and style positions."""

from collections.abc import Callable

import pytest
from kaitaistruct import KaitaiStructError

from custom_components.ha_govee_led_ble.protocol.frame import parse
from custom_components.ha_govee_led_ble.protocol.writers import early_commands, masked_music, plain_music


@pytest.mark.parametrize(("mode", "tail"), [(4, "01123456"), (5, "0001123456")])
def test_early_rhythm_places_colour_after_optional_style(mode: int, tail: str) -> None:
    packet = early_commands.music_selector(mode, 49, colour=(18, 52, 86))
    assert packet[:-1] == bytes.fromhex(f"33050c{mode:02x}31{tail}").ljust(19, b"\0")


@pytest.mark.parametrize(
    ("mode", "colour", "prefix"),
    [
        (16, None, "330511103100"),
        (17, None, "33051111310000"),
        (17, (18, 52, 86), "33051111310001123456"),
        (18, (18, 52, 86), "330511123101123456"),
        (50, None, "330511323100"),
    ],
)
def test_masked_music_optional_fields(mode: int, colour: tuple[int, int, int] | None, prefix: str) -> None:
    packet = masked_music.music_selector(mode, 49, colour=colour)
    expected = bytes.fromhex(prefix)
    assert packet[:-1] == expected + bytes(19 - len(expected))
    assert parse(masked_music.Music, packet).body.mode_id == mode


def test_masked_music_rhythm_style_is_not_added_to_companion_modes() -> None:
    assert masked_music.music_selector(17, 49, calm=True)[5] == 1
    assert masked_music.music_selector(50, 49, calm=True)[5:-1] == bytes(14)


def test_short_energetic_music_omits_the_fixed_colour_flag() -> None:
    energetic = masked_music.short_energetic_selector(16, 49)
    assert energetic[:-1] == bytes.fromhex("3305111031").ljust(19, b"\0")
    rhythm = masked_music.short_energetic_selector(17, 49, calm=True, colour=(18, 52, 86))
    assert rhythm[:-1] == bytes.fromhex("33051111310101123456").ljust(19, b"\0")


@pytest.mark.parametrize(
    ("mode", "prefix"), [(0, "3305010031"), (3, "3305010331"), (1, "3305010131123456"), (2, "3305010231123456")]
)
def test_plain_music_has_no_colour_flag(mode: int, prefix: str) -> None:
    packet = plain_music.music_selector(mode, 49, colour=(18, 52, 86))
    expected = bytes.fromhex(prefix)
    assert packet[:-1] == expected + bytes(19 - len(expected))
    assert parse(plain_music.Music, packet).body.mode_id == mode


@pytest.mark.parametrize("writer", [plain_music.music_selector, masked_music.music_selector])
def test_early_music_refuses_out_of_range_sensitivity(writer: Callable[..., bytes]) -> None:
    with pytest.raises(KaitaiStructError):
        writer(1, 100)
