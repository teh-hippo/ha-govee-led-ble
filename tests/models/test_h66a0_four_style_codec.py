"""Movie/Game and capture style are independent axes."""

import pytest

from custom_components.ha_govee_led_ble.models.h66a0.video import compose
from custom_components.ha_govee_led_ble.models.video import PictureSettings
from custom_components.ha_govee_led_ble.protocol.frame import guard, parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import Transfer


@pytest.mark.parametrize("source", [0, 1])
@pytest.mark.parametrize("style", [8, 9, 10, 11])
def test_source_and_style_are_independent(source: int, style: int) -> None:
    frame = compose(source, PictureSettings(style, 44, True, 35))
    assert frame[:9] == bytes((0x33, 5, 0, source, style, 44, 1, 2, 35))
    assert guard("h66a0", [frame], frozenset({Transfer.BYTE_INDEX})) == [frame]
    reply = parse(schema_root("h66a0").VideoState, frame[3:-1])
    assert (reply.source, reply.picture_style, reply.softness) == (source, style, 35)


@pytest.mark.parametrize(("raw", "style"), [(255, 8), (7, 8), (12, 11)])
def test_report_clamps_signed_style_without_changing_source(raw: int, style: int) -> None:
    reply = parse(schema_root("h66a0").VideoState, bytes((1, raw, 44, 1, 2, 35)) + bytes(10))
    assert (reply.source, reply.raw_picture_style, reply.picture_style) == (1, -1 if raw == 255 else raw, style)
