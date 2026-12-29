"""The mask-only dialect must not insert the other dialect's Kelvin bytes."""

import pytest
from kaitaistruct import KaitaiStructError

from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE, KelvinRange
from custom_components.ha_govee_led_ble.protocol.writers import masked_colour


def test_masked_rgb_places_mask_directly_after_colour() -> None:
    packet = masked_colour.static_colour((18, 52, 86), 0, (0, 0, 0), 0x4001)
    assert packet[:8] == bytes.fromhex("33050b1234560140")
    assert packet[8:-1] == bytes(11)


def test_masked_temperature_uses_companion_without_numeric_kelvin() -> None:
    kelvin, preview = KelvinRange(2000, 9000, palette_aliases=False)(2700)
    packet = masked_colour.static_colour(RGB_WHITE, kelvin, preview, 1)
    assert packet[:8] == bytes.fromhex("33050bffae540100")


@pytest.mark.parametrize("mask", [0, 0x8000])
def test_masked_colour_rejects_empty_or_out_of_range_selection(mask: int) -> None:
    with pytest.raises(KaitaiStructError):
        masked_colour.static_colour((18, 52, 86), 0, (0, 0, 0), mask)
