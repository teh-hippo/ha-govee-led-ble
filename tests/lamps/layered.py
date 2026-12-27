"""A made-up layer-template menu for synthetic lamps."""

from custom_components.ha_govee_led_ble.models.layered_presets import LayeredLayerSpec
from custom_components.ha_govee_led_ble.models.vocab import (
    LayeredPreset,
    QuantitySelection,
    brightness_block,
    preset_layer,
)


def twinkles(lights: int) -> tuple[LayeredPreset, ...]:
    return (LayeredPreset(501, "Drifting sparks", "advanced", _twinkle(lights)),)


def _twinkle(lights: int) -> tuple[LayeredLayerSpec, ...]:
    return (
        preset_layer(
            palette=((0, 0, 255),),
            selection=QuantitySelection(1),
            brightness_blocks=brightness_block(0, 0, 0, 1, 50, 50),
            colour_speed=250,
            colour_retention=0,
            distribution=(False, 2),
        ),
        preset_layer(
            palette=((255, 0, 0), (255, 255, 0)),
            selection=QuantitySelection(lights // 5, continuous=True),
            brightness_blocks=brightness_block(0, 200, 0, 1, 255, 50),
            colour_speed=250,
            colour_retention=10,
            priority=1,
            distribution=(False, 2),
        ),
    )
