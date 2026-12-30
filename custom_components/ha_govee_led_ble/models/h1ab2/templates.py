"""The strip's layer templates and what their editors change."""

from dataclasses import replace

from ...protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from .. import action_labels
from ..layer_patterns import coloured, edit_sparkle, edit_spin, overall_speed, reverse_meteors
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
    GREEN,
    ORANGE,
    VIOLET,
    Rgb,
)
from .music import MUSIC_PALETTE

STARTED_WHILE_EDITING = 2002

_CLOCKWISE = "Clockwise"
_ANTICLOCKWISE = "Anticlockwise"  # saved in effects; shown as the action label
_TURNS = ((_CLOCKWISE, action_labels.CLOCKWISE), (_ANTICLOCKWISE, action_labels.ANTICLOCKWISE))
_STILL = LayeredMovementSpec(0, 0, False, False, 128)

_SPARKLE = (
    preset_layer(
        palette=MUSIC_PALETTE,
        selection=RandomSelection(10, 5),
        brightness_blocks=brightness_block(1, 200, 1, 3, 255, 0),
        colour_speed=200,
        colour_retention=1,
        distribution=(False, 1),
        brightness_gradient=True,
        selected_movement=replace(_STILL, speed=200),
        overall_movement=LayeredMovementSpec(0, 0, False, False, 239),
        priority=0,
        area=(0, 0),
        brightness_algorithm=0,
    ),
    preset_layer(
        palette=(BLUE,),
        selection=QuantitySelection(
            1,
            continuous=False,
        ),
        brightness_blocks=brightness_block(20, 0, 20, 0, 20, 20),
        colour_speed=0,
        colour_retention=20,
        selected_movement=_STILL,
        overall_movement=_STILL,
        priority=0,
        distribution=(False, 0),
        area=(0, 0),
        brightness_gradient=False,
        brightness_algorithm=0,
    ),
)

_METEOR = preset_layer(
    area=(0, 2),
    palette=MUSIC_PALETTE,
    selection=QuantitySelection(
        1,
        continuous=False,
    ),
    brightness_blocks=brightness_block(1, 0, 1, 2, 255, 10),
    brightness_gradient=True,
    colour_speed=200,
    colour_retention=100,
    selected_movement=_STILL,
    overall_movement=LayeredMovementSpec(0, 0, True, False, 252),
    priority=0,
    distribution=(False, 0),
    brightness_algorithm=0,
)
_DEALT = 3  # the first meteors take the chosen colours
_SHOWER = (
    _METEOR,
    replace(_METEOR, area=LayeredAreaSpec(2, 2)),
    replace(_METEOR, area=LayeredAreaSpec(4, 2)),
    replace(_METEOR, area=LayeredAreaSpec(6, 2), palette=(GREEN, ORANGE)),
    replace(_METEOR, area=LayeredAreaSpec(8, 2), palette=(BLUE, VIOLET)),
)

_FORWARD = preset_layer(
    area=(0, 2),
    palette=MUSIC_PALETTE,
    selection=QuantitySelection(
        1,
        continuous=False,
    ),
    brightness_blocks=brightness_block(10, 128, 10, 3, 255, 0),
    brightness_gradient=True,
    colour_speed=243,
    colour_retention=20,
    selected_movement=LayeredMovementSpec(3, 0, True, True, 252),
    overall_movement=_STILL,
    priority=0,
    distribution=(False, 0),
    brightness_algorithm=0,
)
_BACKWARD = replace(_FORWARD.selected_movement, direction=1)
_SPIN = (
    _FORWARD,
    replace(_FORWARD, area=LayeredAreaSpec(2, 2), selected_movement=_BACKWARD),
    replace(_FORWARD, area=LayeredAreaSpec(4, 2), colour_speed=242),
    replace(_FORWARD, area=LayeredAreaSpec(6, 2), selected_movement=_BACKWARD),
    replace(_FORWARD, area=LayeredAreaSpec(8, 2)),
)


def _edit_sparkle(
    layers: tuple[LayeredLayerSpec, ...], colours: tuple[Rgb, ...], background: tuple[Rgb, ...], speed: int
) -> tuple[LayeredLayerSpec, ...]:
    """The page offers no brightness: sparkles always run from dark to full."""
    return edit_sparkle(layers, colours, background, speed, (0, 255), dimmest_background=20)


def _edit_shower(
    layers: tuple[LayeredLayerSpec, ...], colours: tuple[Rgb, ...], speed: int, direction: str
) -> tuple[LayeredLayerSpec, ...]:
    """Only the first three meteors follow the settings."""
    palettes = tuple(colours[index::_DEALT] for index in range(_DEALT))
    meteors = tuple(overall_speed(layer, speed) for layer in coloured(layers[:_DEALT], palettes))
    if direction == _ANTICLOCKWISE:
        meteors = reverse_meteors(meteors, (9, 5, 2), order=0, direction=2)
    return *meteors, *layers[_DEALT:]


def templates(lights: int) -> tuple[LayeredPreset, ...]:
    sparkle = TemplateEditor(
        _SPARKLE,
        _edit_sparkle,
        (
            Colours("Colours", "Embellishment color", 1, 8, start=MUSIC_PALETTE),
            Colours("Background", "Background color", 1, 1, start=(BLUE,)),
            Level("Speed", "Speed", 180, 255, start=200),
        ),
    )
    shower = TemplateEditor(
        (
            *(
                replace(
                    layer,
                    selection=QuantitySelection(
                        lights // 5,
                        continuous=False,
                    ),
                )
                for layer in _SHOWER[:_DEALT]
            ),
            *_SHOWER[_DEALT:],
        ),
        _edit_shower,
        (
            Colours("Colours", "Colours", 5, 8, start=MUSIC_PALETTE),
            Level("Speed", "Speed", 200, 255, start=252),
            Choice("Direction", "Direction", _TURNS, start=_CLOCKWISE),
        ),
    )
    spin = TemplateEditor(
        _SPIN,
        edit_spin,
        (Colours("Colours", "Colours", 2, 8, start=MUSIC_PALETTE), Level("Speed", "Speed", 200, 255, start=252)),
    )
    return (
        LayeredPreset(15, "Sparkle", "advanced", sparkle, 505, editor_scene_code=STARTED_WHILE_EDITING),
        LayeredPreset(16, "Colorful meteor shower", "advanced", shower, 504, editor_scene_code=STARTED_WHILE_EDITING),
        LayeredPreset(17, "Spin", "advanced", spin, 508),
    )
