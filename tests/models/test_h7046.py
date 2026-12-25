"""The bulb string's grouped scenes."""

from custom_components.ha_govee_led_ble.models.h7046.grouped import rewrite_scene


def test_grouped_scene_merges_identical_effects_and_clears_the_unused_field() -> None:
    scene = bytes.fromhex("000302 0400 0a6700 0200 0b01 0900 0a0000 0200 0a02 0200 0a4c00 0200 0b01")
    assert rewrite_scene(scene) == bytes.fromhex("000202 0900 0a0000 0200 0a02 0600 0a0000 0200 0b01")
