"""A made-up layer-template menu for synthetic lamps."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.models.layered_presets import (
    Colours,
    FillParameter,
    FillPattern,
    LayeredLayerSpec,
    TemplateEditor,
)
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
    colours = (Colours("Colours", "Colours", 1, 8, start=(RED, (255, 255, 0))),)
    return (
        LayeredPreset(501, "Drifting sparks", "advanced", TemplateEditor(_twinkle(lights), _recolour, colours), None),
    )


def _recolour(layers: tuple[LayeredLayerSpec, ...], colours: tuple[Rgb, ...]) -> tuple[LayeredLayerSpec, ...]:
    return layers[0], replace(layers[1], palette=colours)


def _twinkle(lights: int) -> tuple[LayeredLayerSpec, ...]:
    return (
        preset_layer(
            palette=((0, 0, 255),),
            selection=QuantitySelection(1, continuous=False),
            brightness_blocks=brightness_block(0, 0, 0, 1, 50, 50),
            colour_speed=250,
            colour_retention=0,
            distribution=(False, 2),
            priority=0,
            area=(0, 0),
            brightness_gradient=False,
            selected_movement=_STILL,
            overall_movement=_STILL,
            brightness_algorithm=0,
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
            brightness_algorithm=0,
        ),
    )


BLANK_LAYER = preset_layer(
    palette=(RED, BLUE),
    selection=QuantitySelection(1, continuous=False),
    brightness_blocks=brightness_block(20, 128, 20, 0, 255, 0),
    colour_speed=128,
    colour_retention=20,
    area=(0, 10),
    distribution=(False, 1),
    selected_movement=LayeredMovementSpec(0, 1, False, False, 128),
    overall_movement=LayeredMovementSpec(0, 1, False, False, 128),
    priority=0,
    brightness_gradient=False,
    brightness_algorithm=0,
)

MOVE_DISTANCE = FillParameter("distance", "ICs per Step", minimum=0, share=1, less=2, at_most=255, start=0)

FILL_PATTERNS = (
    FillPattern(
        1,
        "Select IC Continuously",
        (
            FillParameter(
                "quantity",
                "Number of IC",
                minimum=1,
                share=1,
                less=0,
                at_most=65535,
                start=None,
            ),
        ),
    ),
    FillPattern(
        2,
        "Select IC Randomly",
        (
            FillParameter(
                "param_2",
                "IC Minimum",
                minimum=1,
                share=1,
                less=0,
                at_most=25,
                start=1,
                not_above="param_1",
            ),
            FillParameter(
                "param_1",
                "IC Maximum",
                minimum=1,
                share=1,
                less=0,
                at_most=25,
                start=None,
                not_below="param_2",
            ),
        ),
    ),
    FillPattern(
        0,
        "Subsection",
        (
            FillParameter(
                "quantity",
                "Number of Segment",
                minimum=1,
                share=2,
                less=0,
                at_most=65535,
                start=None,
            ),
        ),
    ),
    FillPattern(
        3,
        "Customize Segment",
        (
            FillParameter(
                "param_1",
                "Number of IC in Each Segment",
                minimum=1,
                share=1,
                less=0,
                at_most=255,
                start=1,
            ),
            FillParameter(
                "param_2",
                "Number of IC in Each Interval",
                minimum=0,
                share=1,
                less=2,
                at_most=255,
                start=0,
            ),
        ),
    ),
)
