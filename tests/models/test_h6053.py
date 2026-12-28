"""H6053 firmware 1.00.11 colours the two bars rather than their sections."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import (
    ColourTemp,
    MusicIntent,
    SegmentColour,
    SegmentColourTemp,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.frames import frame
from tests.identified import resolve_for

FW_1_00_11 = resolve_for(MODELS["H6053"], firmware="1.00.11", hardware="1.00.00", protocol="1/1")


@pytest.mark.parametrize(("segments", "mask"), [((1,), "01"), ((2,), "10"), ((1, 2), "11")])
def test_each_bar_has_its_own_address(segments: tuple[int, ...], mask: str) -> None:
    assert frames(FW_1_00_11, SegmentColour(((segments, (1, 2, 3)),)))[0].hex().startswith(f"33050d{mask}0102030000")
    assert frames(FW_1_00_11, SegmentColourTemp(segments, 4000))[0].hex().startswith(f"33050d{mask}ffd5a10fa0")


def test_a_recognised_white_is_written_as_a_temperature() -> None:
    assert frames(FW_1_00_11, SegmentColour((((1, 2), (255, 213, 161)),)))[0].hex().startswith("33050d11ffd5a10fa0")
    assert frames(FW_1_00_11, ColourTemp(4000))[0].hex().startswith("33050d11ffd5a10fa0")


@pytest.mark.parametrize(
    ("mode", "calm", "target", "expected"),
    [
        ("energetic", None, None, "33050c001e0111010203"),
        ("rhythm", True, "left_bar", "33050c051e010101010203"),
        ("rhythm", False, "right_bar", "33050c051e000110010203"),
        ("impact", None, None, "33050c061e0111010203"),
        ("spray", None, None, "33050c071e0111010203"),
    ],
)
def test_music_0c_keeps_its_own_codes(mode: str, calm: bool | None, target: str | None, expected: str) -> None:
    intent = MusicIntent(mode, 30, calm=calm, colour=(1, 2, 3), colour_target=target, power_on=False)
    assert frames(FW_1_00_11, intent)[0].hex().startswith(expected)


def test_music_0c_reports_the_colour_both_bars_share() -> None:
    reply = frame(0xAA, 5, 0x0C, bytes.fromhex("05 1e 01 01 010203 010203"))
    decoded = decode(FW_1_00_11, reply)
    assert isinstance(decoded, Reply) and (observed := decoded.inline_music)
    assert (observed.sensitivity, observed.colour, observed.style) == (30, (1, 2, 3), 1)
