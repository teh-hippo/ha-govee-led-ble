"""The whole-device colour writer carries both direct RGB and a Kelvin companion, without a segment mask."""

import pytest

from custom_components.ha_govee_led_ble.protocol.converters import KelvinRange
from custom_components.ha_govee_led_ble.protocol.frame import parse
from custom_components.ha_govee_led_ble.protocol.writers import whole_colour


def test_whole_device_colour_preserves_rgb_and_kelvin_fields() -> None:
    assert whole_colour.static_colour((255, 0, 0), 0, (0, 0, 0), 1).hex() == (
        "33050dff000000000000000000000000000000c4"
    )
    packet = whole_colour.static_colour((255, 255, 255), 2700, (255, 174, 84), 1)
    body = parse(whole_colour.Whole, packet).body
    assert body.kelvin == 2700
    assert (body.rgb_direct.red, body.rgb_direct.green, body.rgb_direct.blue) == (255, 255, 255)
    assert (body.rgb_preview.red, body.rgb_preview.green, body.rgb_preview.blue) == (255, 174, 84)
    with pytest.raises(ValueError, match="cannot select segments"):
        whole_colour.static_colour((255, 0, 0), 0, (0, 0, 0), 3)


def test_a_kelvin_companion_reads_back_as_its_kelvin_within_the_range() -> None:
    kelvin_range = KelvinRange(2700, 6500)
    kelvin, companion = kelvin_range(5500)
    assert kelvin_range.kelvin_of(companion) == kelvin
    assert kelvin_range.kelvin_of(KelvinRange(1000, 10000)(9000)[1]) is None  # off this model's range
    assert kelvin_range.kelvin_of((1, 2, 3)) is None
