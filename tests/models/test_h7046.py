"""The bulb string's grouped scenes."""

import pytest

from custom_components.ha_govee_led_ble.models.h7046.drawing import DRAWING
from custom_components.ha_govee_led_ble.models.h7046.grouped import grouped_body, rewrite_scene


def test_grouped_scene_merges_identical_effects_and_clears_the_unused_field() -> None:
    scene = bytes.fromhex("000302 0400 0a6700 0200 0b01 0900 0a0000 0200 0a02 0200 0a4c00 0200 0b01")
    assert rewrite_scene(scene) == bytes.fromhex("000202 0900 0a0000 0200 0a02 0600 0a0000 0200 0b01")


def test_later_groups_reassign_bulbs_and_identical_effects_share_a_mask() -> None:
    up, down = (bytes.fromhex(f"0a32{direction}0202010203040506") for direction in ("03", "04"))
    assert grouped_body([([1, 9], up), ([10], up), ([9], down)]) == bytes.fromhex(
        "000202 0102 0a0000 0b00 0a32030202010203040506 0001 0a0000 0b00 0a32040202010203040506"
    )
    for selection in ([], [0], [11]):
        with pytest.raises(ValueError, match="segment"):
            grouped_body([(selection, up)])


def test_drawing_layers_take_the_last_movement_at_speed_zero() -> None:
    content = DRAWING.studio()["drawing"]["content"]
    content["layers"][0].update(action=8, speed=0)
    body = DRAWING.encode(content)
    assert isinstance(body, bytes)
    # speed, layer brightness, movement, priority, two-byte duration, reserved
    assert body.endswith(bytes.fromhex("00 64 08 01 d007 00000000"))
