"""The string lights' layer templates and what their editors change."""

from dataclasses import replace

from ...protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from .. import action_labels
from ..layer_patterns import changing, coloured, edit_meteor, edit_shower, halves, reverse_meteors
from ..layered_presets import (
    Choice,
    Colours,
    LayeredAreaSpec,
    LayeredLayerSpec,
    LayeredMovementSpec,
    LayeredPreset,
    Level,
    TemplateEditor,
    brightness_block,
    preset_layer,
)
from ..music import (
    BLUE,
    CYAN,
    GREEN,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    Rgb,
)
from .music import MUSIC_PALETTE

_STILL = LayeredMovementSpec(0, 0, False, False, 0)
_BLACK = (0, 0, 0)
_WHITE = (255, 255, 255)
_SWEEP = LayeredMovementSpec(0, 0, False, False, 250)
_FALL = LayeredMovementSpec(0, 1, True, False, 253)
_BLOOM = LayeredMovementSpec(2, 1, True, False, 250)

_BRILLIANT = (
    preset_layer(
        palette=(GREEN,),
        selection=QuantitySelection(
            1,
            continuous=False,
        ),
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
        palette=(ORANGE, BLUE),
        selection=RandomSelection(10, 5),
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
    preset_layer(
        palette=((242, 255, 0),),
        selection=RandomSelection(30, 10),
        brightness_blocks=brightness_block(0, 200, 0, 1, 255, 50),
        colour_speed=250,
        colour_retention=10,
        priority=2,
        distribution=(False, 1),
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        overall_movement=_STILL,
        brightness_algorithm=0,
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
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        overall_movement=_STILL,
        brightness_algorithm=0,
    ),
    preset_layer(
        palette=(RED,),
        selection=RandomSelection(15, 1),
        brightness_blocks=brightness_block(20, 200, 20, 1, 255, 50),
        colour_speed=200,
        colour_retention=50,
        distribution=(False, 2),
        priority=0,
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        overall_movement=_STILL,
        brightness_algorithm=0,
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
        priority=0,
        brightness_algorithm=0,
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
        priority=0,
        distribution=(False, 0),
        brightness_algorithm=0,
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
        area=(0, 0),
        brightness_algorithm=0,
    ),
    preset_layer(
        palette=(_BLACK,),
        selection=QuantitySelection(0, continuous=True),
        brightness_blocks=brightness_block(0, 0, 0, 0, 200, 200),
        colour_speed=0,
        colour_retention=50,
        priority=0,
        distribution=(False, 0),
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        overall_movement=_STILL,
        brightness_algorithm=0,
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
        priority=0,
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        brightness_algorithm=0,
    ),
    preset_layer(
        palette=(VIOLET, _BLACK, YELLOW, _BLACK, (255, 114, 255), CYAN),
        selection=RandomSelection(15, 5),
        brightness_blocks=brightness_block(50, 255, 50, 2, 255, 0),
        colour_speed=255,
        colour_retention=2,
        distribution=(False, 2),
        overall_movement=_BLOOM,
        priority=0,
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        brightness_algorithm=0,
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
        priority=0,
        brightness_gradient=False,
        overall_movement=_STILL,
        brightness_algorithm=0,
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
        priority=0,
        brightness_gradient=False,
        overall_movement=_STILL,
        brightness_algorithm=0,
    ),
)

_STACK = (
    preset_layer(
        palette=(RED, GREEN, BLUE),
        selection=QuantitySelection(
            1,
            continuous=False,
        ),
        brightness_blocks=brightness_block(0, 0, 0, 0, 100, 100),
        colour_speed=200,
        colour_retention=50,
        priority=1,
        selected_movement=LayeredMovementSpec(2, 0, True, True, 206),
        distribution=(False, 0),
        area=(0, 0),
        brightness_gradient=False,
        overall_movement=_STILL,
        brightness_algorithm=0,
    ),
    preset_layer(
        palette=(BLUE, RED, GREEN),
        selection=QuantitySelection(1, continuous=True),
        brightness_blocks=brightness_block(0, 0, 0, 0, 100, 100),
        colour_speed=200,
        colour_retention=50,
        selected_movement=LayeredMovementSpec(0, 0, True, True, 255),
        priority=0,
        distribution=(False, 0),
        area=(0, 0),
        brightness_gradient=False,
        overall_movement=_STILL,
        brightness_algorithm=0,
    ),
)

type _Layers = tuple[LayeredLayerSpec, ...]
type _Palette = tuple[Rgb, ...]
_CLOCKWISE = "Clockwise"
_ANTICLOCKWISE = "Anticlockwise"  # saved in effects; shown as the action label
_TURNS = ((_CLOCKWISE, action_labels.CLOCKWISE), (_ANTICLOCKWISE, action_labels.ANTICLOCKWISE))
_TWO_WAY = "Two-way"


def _counted(layer: LayeredLayerSpec, quantity: int) -> LayeredLayerSpec:
    return replace(layer, selection=QuantitySelection(quantity, continuous=True))


def _turned(layer: LayeredLayerSpec, direction: int) -> LayeredLayerSpec:
    return replace(layer, selected_movement=replace(layer.selected_movement, direction=direction))


def _brilliant(layers: _Layers, colours: _Palette, background: _Palette, speed: int) -> _Layers:
    still, *twinkles = coloured(layers, (background, *halves(colours)))
    return still, *(replace(layer, colour_speed=speed) for layer in twinkles)


def _starry_sky(layers: _Layers, colours: _Palette, speed: int) -> _Layers:
    return tuple(changing(layer, speed) for layer in coloured(layers, halves(colours)))


def _meteor(layers: _Layers, colours: _Palette, speed: int, direction: str) -> _Layers:
    found = edit_meteor(layers, colours, speed)
    return found if direction == _CLOCKWISE else reverse_meteors(found, (9,), order=0, direction=2)


def _sparkle(layers: _Layers, colours: _Palette, background: _Palette, speed: int) -> _Layers:
    sparkle, dark = coloured(layers, (colours, background))
    sparkle = replace(changing(sparkle, speed), selected_movement=replace(sparkle.selected_movement, speed=speed))
    return sparkle, dark


def _stack(layers: _Layers, stack: _Palette, moving: _Palette, direction: str) -> _Layers:
    turns = (2, 0) if direction == _CLOCKWISE else (0, 2)
    return tuple(_turned(layer, turn) for layer, turn in zip(coloured(layers, (stack, moving)), turns, strict=True))


def _meteor_shower(layers: _Layers, colours: _Palette, speed: int, direction: str) -> _Layers:
    found = edit_shower(layers, colours, speed)
    return found if direction == _CLOCKWISE else reverse_meteors(found, (9, 5, 2), order=0, direction=2)


def _bloom(layers: _Layers, blooms: _Palette, moving: _Palette, direction: str) -> _Layers:
    """The layers are two blooms, the pair that moves both ways, then the pair that moves one way."""
    still = coloured(layers[:2], halves(blooms))
    if direction == _TWO_WAY:
        return *still, *coloured(layers[2:4], halves(moving))
    turn = 0 if direction == _CLOCKWISE else 2
    return *still, *(_turned(layer, turn) for layer in coloured(layers[4:], (moving, (_BLACK,))))


def templates(lights: int) -> tuple[LayeredPreset, ...]:
    shower = tuple(_counted(layer, lights // 5) for layer in _METEOR_SHOWER)
    blooms, both_ways = _BLOOM_LAYERS[:2], _BLOOM_LAYERS[2:]
    whole, still = (replace(layer, area=LayeredAreaSpec(0, 0)) for layer in both_ways)
    bloom = (
        *blooms,
        *(_counted(layer, lights // 2) for layer in both_ways),
        replace(_counted(whole, lights), priority=1),
        _counted(still, 1),
    )
    colours = Colours("Colours", "Colours", 1, 8, start=MUSIC_PALETTE)
    embellishment = Colours("Colours", "Embellishment color", 1, 8, start=MUSIC_PALETTE)
    turns = Choice("Direction", "Direction", _TURNS, start=_CLOCKWISE)
    meteor_speed = Level("Speed", "Speed", 200, 255, start=253)
    return tuple(
        LayeredPreset(identifier, name, "effects", TemplateEditor(layers, edit, settings), scene)
        for identifier, scene, name, layers, edit, settings in (
            (
                21,
                501,
                "Brilliant",
                _BRILLIANT,
                _brilliant,
                (
                    Colours("Colours", "Embellishment color", 4, 8, start=MUSIC_PALETTE),
                    Colours("Background", "Background color", 1, 1, start=(BLUE,)),
                    Level("Speed", "Speed", 1, 255, start=200),
                ),
            ),
            (
                22,
                502,
                "Colorful starry sky",
                _STARRY_SKY,
                _starry_sky,
                (
                    Colours("Colours", "Embellishment color", 2, 8, start=MUSIC_PALETTE),
                    Level("Speed", "Speed", 0, 255, start=250),
                ),
            ),
            (23, 503, "Colorful meteor", _METEOR, _meteor, (colours, meteor_speed, turns)),
            (
                24,
                504,
                "Colorful meteor shower",
                shower,
                _meteor_shower,
                (Colours("Colours", "Colours", 3, 8, start=MUSIC_PALETTE), meteor_speed, turns),
            ),
            (
                25,
                505,
                "Sparkle",
                _SPARKLE,
                _sparkle,
                (
                    embellishment,
                    Colours("Background", "Background color", 1, 1, start=(_BLACK,)),
                    Level("Speed", "Speed", 200, 245, start=240),
                ),
            ),
            (
                26,
                506,
                "Bloom",
                bloom,
                _bloom,
                (
                    Colours("Bloom colours", "Bloom color", 2, 8, start=MUSIC_PALETTE),
                    Colours("Moving colours", "Moving color", 2, 8, start=MUSIC_PALETTE),
                    Choice("Direction", "Direction", ((_TWO_WAY, _TWO_WAY), *_TURNS), start=_TWO_WAY),
                ),
            ),
            (
                27,
                507,
                "Stack",
                _STACK,
                _stack,
                (
                    Colours("Stack colours", "Stack colors", 1, 8, start=MUSIC_PALETTE),
                    Colours("Moving colours", "Moving color", 1, 8, start=(RED,)),
                    turns,
                ),
            ),
        )
    )
