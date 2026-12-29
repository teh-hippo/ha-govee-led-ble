"""A made-up layer-template menu for synthetic lamps."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.models.layered_presets import Colours, LayeredLayerSpec, TemplateEditor
from custom_components.ha_govee_led_ble.models.vocab import (
    BLUE,
    RED,
    LayeredMovementSpec,
    LayeredPreset,
    QuantitySelection,
    Rgb,
    brightness_block,
    preset_layer,
)

_STILL = LayeredMovementSpec(0, 0, False, False, 0)


def twinkles(lights: int) -> tuple[LayeredPreset, ...]:
    colours = (Colours("Colours", 1, 8, start=(RED, (255, 255, 0))),)
    return (LayeredPreset(501, "Drifting sparks", "advanced", TemplateEditor(_twinkle(lights), _recolour, colours)),)


def _recolour(layers: tuple[LayeredLayerSpec, ...], colours: tuple[Rgb, ...]) -> tuple[LayeredLayerSpec, ...]:
    return layers[0], replace(layers[1], palette=colours)


def _twinkle(lights: int) -> tuple[LayeredLayerSpec, ...]:
    return (
        preset_layer(
            palette=((0, 0, 255),),
            selection=QuantitySelection(1),
            brightness_blocks=brightness_block(0, 0, 0, 1, 50, 50),
            colour_speed=250,
            colour_retention=0,
            distribution=(False, 2),
            priority=0,
            area=(0, 0),
            brightness_gradient=False,
            selected_movement=_STILL,
            overall_movement=_STILL,
        ),
        preset_layer(
            palette=((255, 0, 0), (255, 255, 0)),
            selection=QuantitySelection(lights // 5, continuous=True),
            brightness_blocks=brightness_block(0, 200, 0, 1, 255, 50),
            colour_speed=250,
            colour_retention=10,
            priority=1,
            distribution=(False, 2),
            area=(0, 0),
            brightness_gradient=False,
            selected_movement=_STILL,
            overall_movement=_STILL,
        ),
    )


BLANK_LAYER = preset_layer(
    palette=(RED, BLUE),
    selection=QuantitySelection(1),
    brightness_blocks=brightness_block(20, 128, 20, 0, 255, 0),
    colour_speed=128,
    colour_retention=20,
    area=(0, 10),
    distribution=(False, 1),
    selected_movement=LayeredMovementSpec(0, 1, False, False, 128),
    overall_movement=LayeredMovementSpec(0, 1, False, False, 128),
    priority=0,
    brightness_gradient=False,
)
