"""Native edits preserve unknown layers and refuse ambiguous targets."""

import pytest

from custom_components.ha_govee_led_ble.protocol.writers import effect_bodies
from custom_components.ha_govee_led_ble.protocol.writers import native_bodies as native

PALETTE = ((1, 2, 3), (4, 5, 6))
UNKNOWN = native.OpaqueLayer(0xFE, b"\x03\x07\x00")


def test_grouped_effect_reassigns_bulbs_and_merges_identical_bodies() -> None:
    up, down = (bytes.fromhex(f"0a32{direction}0202010203040506") for direction in ("03", "04"))
    assert effect_bodies.grouped_body(20, [([1, 9], up), ([20], up), ([9], down)]) == bytes.fromhex(
        "000203 010008 0a0000 0b00 0a32030202010203040506 000100 0a0000 0b00 0a32040202010203040506"
    )
    for selection in ([], [0], [21]):
        with pytest.raises(ValueError, match="segment"):
            effect_bodies.grouped_body(20, [(selection, up)])


def test_native_diy_preserves_mixed_layers_but_cannot_retime_unknown_data() -> None:
    body = native.DiyBody(
        (
            native.SpreadGatherLayer(40, PALETTE, 1, 3, 1),
            native.RotationLayer(55, PALETTE, 1, 90),
            UNKNOWN,
            native.MeteorLayer(33, PALETTE, 1, 20, 4, 2, 1),
            native.RandomGradientLayer(20, PALETTE, 2, 7),
            native.SingleParameterLayer(8, 15, PALETTE),
        ),
        PALETTE,
        80,
    )
    data = native.encode(body)
    assert native.decode(data, body_type=native.DiyBody) == body
    with pytest.raises(ValueError, match="speeds do not match"):
        native.layer_speeds(data, (50,))
    with pytest.raises(ValueError, match="unknown layer"):
        native.layer_speeds(data, (50,) * len(body.layers))


def test_native_paint_preserves_unknown_layers() -> None:
    body = native.PaintBody((UNKNOWN,), PALETTE[0], 50, 1)
    assert native.decode(native.encode(body), body_type=native.PaintBody) == body


def test_rotation_cannot_be_encoded_as_a_single_parameter_effect() -> None:
    layer = native.SingleParameterLayer(4, 50, PALETTE)
    with pytest.raises(ValueError, match="invalid native body: single-parameter"):
        native.encode(native.DiyBody((layer,), (), 0))
