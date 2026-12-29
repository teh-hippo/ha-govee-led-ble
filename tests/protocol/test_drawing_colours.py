"""Picture colours are rounded to the light's colour depth, the same way Studio rounds them."""

import zlib

from custom_components.ha_govee_led_ble.protocol.writers.drawing import png

_EIGHT_BITS = 255
_IDAT = 41  # where the compressed rows start, after the signature and the header
_TRAILER = 16  # the data checksum and the end chunk


def _nearest(value: int, bits: int) -> int:
    levels = (1 << bits) - 1
    return int(int(value * levels / _EIGHT_BITS + 0.5) * _EIGHT_BITS / levels + 0.5)


def test_every_channel_value_rounds_to_the_nearest_rgb565_level() -> None:
    values = range(_EIGHT_BITS + 1)
    rows = zlib.decompress(png([(value, value, value) for value in values], len(values))[_IDAT:-_TRAILER])
    assert list(rows[1:]) == [_nearest(value, bits) for value in values for bits in (5, 6, 5)]
