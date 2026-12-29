"""The whole-device colour writer carries both direct RGB and a Kelvin companion, without a segment mask."""

import pytest

from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE, KelvinRange, Rgb
from custom_components.ha_govee_led_ble.protocol.frame import parse
from custom_components.ha_govee_led_ble.protocol.writers import whole_colour, whole_colour_temperature_flag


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


def test_a_companion_kelvin_write_repeats_the_companion_in_the_direct_field() -> None:
    kelvin, companion = KelvinRange(2000, 9000, palette_aliases=False)(2700)
    packet = whole_colour.companion_static_colour(RGB_WHITE, kelvin, companion, 1)
    assert packet == whole_colour.static_colour(companion, kelvin, companion, 1)
    assert whole_colour.companion_static_colour((18, 52, 86), 0, (0, 0, 0), 1) == whole_colour.static_colour(
        (18, 52, 86), 0, (0, 0, 0), 1
    )


def test_a_kelvin_companion_reads_back_as_its_kelvin_within_the_range() -> None:
    kelvin_range = KelvinRange(2000, 6500, palette_aliases=False)
    canonical_kelvin, canonical_companion = kelvin_range(2000)
    assert (canonical_kelvin, canonical_companion) == (2000, (255, 141, 11))
    assert kelvin_range.kelvin_of(canonical_companion) == canonical_kelvin
    assert kelvin_range.kelvin_of((255, 137, 18)) == 2000
    canonical_kelvin, canonical_companion = kelvin_range(4000)
    assert (canonical_kelvin, canonical_companion) == (4000, (255, 213, 161))
    assert kelvin_range.kelvin_of((255, 209, 163)) == 4000

    kelvin, companion = kelvin_range(5500)
    assert kelvin_range.kelvin_of(companion) == kelvin
    assert (
        kelvin_range.kelvin_of(KelvinRange(1000, 10000, palette_aliases=False)(9000)[1]) is None
    )  # off this model's range
    assert kelvin_range.kelvin_of((1, 2, 3)) is None


@pytest.mark.parametrize(
    ("rgb", "kelvin", "preview", "expected"),
    [
        ((18, 52, 86), 0, (0, 0, 0), "3305021234560000000000000000000000000044"),
        ((18, 52, 86), 0, (101, 67, 33), "3305021234560065432100000000000000000043"),
        (RGB_WHITE, *KelvinRange(2700, 6500, palette_aliases=False)(2700), "330502ffffff01ffae54000000000000000000cf"),
    ],
)
def test_whole_colour_temperature_flag_carries_a_flag_not_a_kelvin_value(
    rgb: Rgb, kelvin: int, preview: Rgb, expected: str
) -> None:
    assert whole_colour_temperature_flag.static_colour(rgb, kelvin, preview, 1).hex() == expected


@pytest.mark.parametrize("mask", [0, 2, 3])
def test_whole_colour_temperature_flag_rejects_segment_selection(mask: int) -> None:
    with pytest.raises(ValueError, match="cannot select segments"):
        whole_colour_temperature_flag.static_colour((255, 0, 0), 0, (0, 0, 0), mask)
