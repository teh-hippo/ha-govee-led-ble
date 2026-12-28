"""Native edits preserve unknown layers and refuse ambiguous targets."""

import pytest

from custom_components.ha_govee_led_ble.models.h60a6 import bodies as native

PALETTE = ((1, 2, 3), (4, 5, 6))
UNKNOWN = native.OpaqueLayer(0xFE, b"\x03\x07\x00")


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
    data = body.upload()
    assert native.open_diy(data) == body
    with pytest.raises(ValueError, match="speeds do not match"):
        native.layer_speeds(data, (50,))
    with pytest.raises(ValueError, match="unknown layer"):
        native.layer_speeds(data, (50,) * len(body.layers))


def test_native_paint_preserves_unknown_layers() -> None:
    body = native.PaintBody((UNKNOWN,), PALETTE[0], 50, 1)
    assert native.open_paint(body.upload()) == body


def test_rotation_cannot_be_encoded_as_a_single_parameter_effect() -> None:
    layer = native.SingleParameterLayer(4, 50, PALETTE)
    with pytest.raises(ValueError, match="invalid native body: single-parameter"):
        native.DiyBody((layer,), (), 0).upload()


def test_a_painted_scene_keeps_the_last_group_listed_for_a_colour() -> None:
    settings = "02 47 64 01 1027 00000000"
    listed = "0200 ff0010 0102", "0200 000000 0304", "0100 000000 0c"
    scene = bytes.fromhex(f"20 ff694a 30 00 01 2300 03 1600 0300 {' '.join(listed)} {settings}")
    kept = bytes.fromhex(f"20 ff694a 30 00 01 1c00 03 0f00 0200 {listed[0]} {listed[2]} {settings}")
    assert native.paint_scene(scene) == kept
