"""Kelvin direct colours, previews and position masks on segmented lights."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import resolve
from custom_components.ha_govee_led_ble.runtime.intents import ColourTemp, SegmentColourTemp, frames
from tests.fake_lamp import frame


@pytest.mark.parametrize(
    ("sku", "protocol", "mask"),
    [
        ("H7020", (1, 1), "ffffff3f"),
        ("H7020", (2, 1), "ffffff3f"),
        ("H7029", (1, 1), "ff"),
        ("H705A", (1, 1), "ff01"),
        ("H705A", (1, 2), "ff01"),
    ],
)
def test_outdoor_kelvin_keeps_white_for_whole_and_partial_selection(sku, protocol, mask) -> None:
    model = resolve(MODELS[sku], "1.00.10", "3.05.00", protocol)
    prefix = bytes.fromhex("33 05 15 01 ff ff ff 15 7c ff ee de")
    assert frames(model, ColourTemp(5500)) == [frame(*prefix, *bytes.fromhex(mask))]
    assert frames(model, SegmentColourTemp((1, 3), 5500)) == [frame(*prefix, 5)]


@pytest.mark.parametrize("protocol", [(1, 1), (2, 1)])
def test_h61e5_kelvin_uses_black_only_for_the_whole_strip(protocol) -> None:
    model = resolve(MODELS["H61E5"], "1.00.10", "3.05.00", protocol)
    assert frames(model, ColourTemp(5500)) == [frame(*bytes.fromhex("33 05 15 01 00 00 00 15 7c ff ee de ff 0f"))]
    with pytest.raises(ValueError, match="does not support segment_colour_temp"):
        frames(model, SegmentColourTemp((1,), 5500))
