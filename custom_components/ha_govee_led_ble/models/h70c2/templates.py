"""The string lights' layer templates, fixed for any number of lights."""

from ...protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from ..layered_presets import LayeredMovementSpec, LayeredPreset, brightness_block, preset_layer
from ..music import BLUE, CYAN, GREEN, ORANGE, RED, VIOLET, YELLOW

_BLACK = (0, 0, 0)
_WHITE = (255, 255, 255)
_SWEEP = LayeredMovementSpec(0, 0, False, False, 250)
_FALL = LayeredMovementSpec(0, 1, True, False, 253)
_BLOOM = LayeredMovementSpec(2, 1, True, False, 250)

_BRILLIANT = (
    preset_layer(
        palette=(GREEN,),
        selection=QuantitySelection(1),
        brightness_blocks=brightness_block(0, 0, 0, 1, 50, 50),
        colour_speed=250,
        colour_retention=0,
        distribution=(False, 2),
    ),
    preset_layer(
        palette=(ORANGE, BLUE),
        selection=RandomSelection(10, 5),
        brightness_blocks=brightness_block(0, 200, 0, 1, 255, 50),
        colour_speed=250,
        colour_retention=10,
        priority=1,
        distribution=(False, 2),
    ),
    preset_layer(
        palette=((242, 255, 0),),
        selection=RandomSelection(30, 10),
        brightness_blocks=brightness_block(0, 200, 0, 1, 255, 50),
        colour_speed=250,
        colour_retention=10,
        priority=2,
        distribution=(False, 1),
    ),
)

_STARRY_SKY = (
    preset_layer(
        palette=(BLUE,),
        selection=RandomSelection(15, 1),
        brightness_blocks=brightness_block(50, 200, 50, 1, 255, 0),
        colour_speed=200,
        colour_retention=50,
        priority=1,
        distribution=(False, 2),
    ),
    preset_layer(
        palette=(RED,),
        selection=RandomSelection(15, 1),
        brightness_blocks=brightness_block(20, 200, 20, 1, 255, 50),
        colour_speed=200,
        colour_retention=50,
        distribution=(False, 2),
    ),
)

_METEOR = (
    preset_layer(
        palette=((0, 170, 255), CYAN, _WHITE),
        selection=QuantitySelection(10, continuous=True),
        brightness_blocks=brightness_block(0, 0, 0, 2, 255, 10),
        colour_speed=0,
        colour_retention=0,
        distribution=(False, 2),
        area=(0, 2),
        brightness_gradient=True,
        selected_movement=_SWEEP,
        overall_movement=LayeredMovementSpec(0, 1, True, False, 254),
    ),
)

_METEOR_SHOWER = tuple(
    preset_layer(
        palette=palette,
        selection=QuantitySelection(10, continuous=True),
        brightness_blocks=brightness_block(0, 0, 0, 2, 255, 10),
        colour_speed=250,
        colour_retention=100,
        area=(start, 2),
        brightness_gradient=True,
        selected_movement=_SWEEP,
        overall_movement=_FALL,
    )
    for start, palette in (
        (0, (RED, BLUE, (255, 123, 255))),
        (4, (GREEN,)),
        (7, ((245, 0, 255),)),
    )
)

_SPARKLE = (
    preset_layer(
        palette=(RED, _WHITE, RED, GREEN, BLUE),
        selection=RandomSelection(20, 10),
        brightness_blocks=brightness_block(0, 240, 0, 0, 255, 200),
        colour_speed=240,
        colour_retention=0,
        priority=1,
        distribution=(False, 1),
        brightness_gradient=True,
        selected_movement=LayeredMovementSpec(0, 0, False, False, 255),
        overall_movement=LayeredMovementSpec(0, 1, True, False, 240),
    ),
    preset_layer(
        palette=(_BLACK,),
        selection=QuantitySelection(0, continuous=True),
        brightness_blocks=brightness_block(0, 0, 0, 0, 20, 20),
        colour_speed=0,
        colour_retention=50,
    ),
)

_BLOOM_LAYERS = (
    preset_layer(
        palette=(RED, _BLACK, YELLOW, _BLACK, BLUE, CYAN),
        selection=RandomSelection(15, 5),
        brightness_blocks=brightness_block(50, 255, 50, 2, 255, 0),
        colour_speed=255,
        colour_retention=2,
        distribution=(False, 2),
        overall_movement=_BLOOM,
    ),
    preset_layer(
        palette=(VIOLET, _BLACK, YELLOW, _BLACK, (255, 114, 255), CYAN),
        selection=RandomSelection(15, 5),
        brightness_blocks=brightness_block(50, 255, 50, 2, 255, 0),
        colour_speed=255,
        colour_retention=2,
        distribution=(False, 2),
        overall_movement=_BLOOM,
    ),
    preset_layer(
        palette=(CYAN, ORANGE),
        selection=QuantitySelection(25, continuous=True),
        brightness_blocks=brightness_block(50, 255, 50, 0, 255, 0),
        colour_speed=100,
        colour_retention=0,
        distribution=(False, 2),
        area=(0, 5),
        selected_movement=LayeredMovementSpec(0, 0, True, True, 255),
    ),
    preset_layer(
        palette=(RED, BLUE),
        selection=QuantitySelection(25, continuous=True),
        brightness_blocks=brightness_block(50, 255, 50, 0, 255, 0),
        colour_speed=100,
        colour_retention=0,
        distribution=(False, 2),
        area=(5, 5),
        selected_movement=LayeredMovementSpec(2, 0, True, True, 255),
    ),
)

_STACK = (
    preset_layer(
        palette=(RED, GREEN, BLUE),
        selection=QuantitySelection(1),
        brightness_blocks=brightness_block(0, 0, 0, 0, 100, 100),
        colour_speed=200,
        colour_retention=50,
        priority=1,
        selected_movement=LayeredMovementSpec(2, 0, True, True, 206),
    ),
    preset_layer(
        palette=(BLUE, RED, GREEN),
        selection=QuantitySelection(1, continuous=True),
        brightness_blocks=brightness_block(0, 0, 0, 0, 100, 100),
        colour_speed=200,
        colour_retention=50,
        selected_movement=LayeredMovementSpec(0, 0, True, True, 255),
    ),
)

_TEMPLATES = tuple(
    LayeredPreset(identifier, name, "effects", layers)
    for identifier, name, layers in (
        (21, "Brilliant", _BRILLIANT),
        (22, "Colorful starry sky", _STARRY_SKY),
        (23, "Colorful meteor", _METEOR),
        (24, "Colorful meteor shower", _METEOR_SHOWER),
        (25, "Sparkle", _SPARKLE),
        (26, "Bloom", _BLOOM_LAYERS),
        (27, "Stack", _STACK),
    )
)


def templates(_lights: int) -> tuple[LayeredPreset, ...]:
    return _TEMPLATES
