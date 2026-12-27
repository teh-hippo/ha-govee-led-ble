"""Early H6053 firmware colours the two bars rather than their sections."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import (
    ColourTemp,
    MusicIntent,
    SegmentColour,
    SegmentColourTemp,
    frames,
)
from tests.identified import resolve_for

EARLY = resolve_for(MODELS["H6053"], firmware="1.00.11", hardware="1.00.00", protocol="1/1")


@pytest.mark.parametrize(("segments", "mask"), [((1,), "01"), ((2,), "10"), ((1, 2), "11")])
def test_each_bar_has_its_own_address(segments: tuple[int, ...], mask: str) -> None:
    assert frames(EARLY, SegmentColour(((segments, (1, 2, 3)),)))[0].hex().startswith(f"33050d{mask}0102030000")
    assert frames(EARLY, SegmentColourTemp(segments, 4000))[0].hex().startswith(f"33050d{mask}ffd5a10fa0")


def test_a_recognised_white_is_written_as_a_temperature() -> None:
    assert frames(EARLY, SegmentColour((((1, 2), (255, 213, 161)),)))[0].hex().startswith("33050d11ffd5a10fa0")
    assert frames(EARLY, ColourTemp(4000))[0].hex().startswith("33050d11ffd5a10fa0")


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
def test_early_music_keeps_its_own_codes(mode: str, calm: bool | None, target: str | None, expected: str) -> None:
    intent = MusicIntent(mode, 30, calm=calm, colour=(1, 2, 3), colour_target=target, power_on=False)
    assert frames(EARLY, intent)[0].hex().startswith(expected)
