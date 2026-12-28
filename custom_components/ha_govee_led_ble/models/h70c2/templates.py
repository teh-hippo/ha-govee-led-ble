"""The string lights' layer templates and the colours and speed their editors change."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ...protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from ..editing import EffectError, integer, rgb
from ..layered_presets import (
    LayeredLayerSpec,
    LayeredMovementSpec,
    LayeredPreset,
    LayerTemplates,
    brightness_block,
    preset_layer,
)
from ..music import BLUE, CYAN, GREEN, MUSIC_PALETTE, MUSIC_PALETTE_MAX, ORANGE, RED, VIOLET, YELLOW, Rgb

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
        brightness_blocks=brightness_block(0, 0, 0, 0, 200, 200),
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

_LIGHTS_MAX = 0xFFFF
_RECIPE = "h70c2_templates"
type Palettes = tuple[tuple[Rgb, ...], ...]
type Apply = Callable[[tuple[LayeredLayerSpec, ...], Palettes, int, int, str], tuple[LayeredLayerSpec, ...]]
_CLOCKWISE = "Clockwise"
_ANTICLOCKWISE = "Anticlockwise"
_TWO_WAY = "Two-way"
_TURNS = (_CLOCKWISE, _ANTICLOCKWISE)


@dataclass(frozen=True)
class _Editor:
    name: str
    layers: tuple[LayeredLayerSpec, ...]
    groups: tuple[tuple[str, int, int], ...]  # label, fewest and most colours
    palettes: Palettes
    speeds: tuple[int, int, int] | None  # lowest, highest and starting speed
    apply: Apply
    directions: tuple[str, ...] = ()  # the first is where the editor starts


def _halves(colours: tuple[Rgb, ...]) -> tuple[tuple[Rgb, ...], tuple[Rgb, ...]]:
    return colours[0::2], colours[1::2]


def _coloured(layers: Sequence[LayeredLayerSpec], palettes: Sequence[tuple[Rgb, ...]]) -> list[LayeredLayerSpec]:
    return [replace(layer, palette=palette) for layer, palette in zip(layers, palettes, strict=True)]


def _counted(layer: LayeredLayerSpec, quantity: int) -> LayeredLayerSpec:
    return replace(layer, selection=QuantitySelection(quantity, continuous=True))


def _overall(layer: LayeredLayerSpec, speed: int) -> LayeredLayerSpec:
    return replace(layer, overall_movement=replace(layer.overall_movement, speed=speed))


def _changing(layer: LayeredLayerSpec, speed: int) -> LayeredLayerSpec:
    blocks = tuple(replace(block, change_speed=speed) for block in layer.brightness_blocks)
    return replace(layer, colour_speed=speed, brightness_blocks=blocks)


def _moved(movement: LayeredMovementSpec, direction: int) -> LayeredMovementSpec:
    return replace(movement, direction=direction)


def _anticlockwise(layer: LayeredLayerSpec, start: int) -> LayeredLayerSpec:
    return replace(
        layer,
        area=replace(layer.area, start_tenths=start),
        brightness_blocks=tuple(replace(block, order=0) for block in layer.brightness_blocks),
        overall_movement=_moved(layer.overall_movement, 2),
    )


def _brilliant(
    layers: tuple[LayeredLayerSpec, ...], palettes: Palettes, speed: int, _lights: int, _direction: str
) -> tuple[LayeredLayerSpec, ...]:
    adorn, (background,) = palettes
    found = _coloured(layers, ((background,), *_halves(adorn)))
    return (found[0], *(replace(layer, colour_speed=speed) for layer in found[1:]))


def _starry_sky(
    layers: tuple[LayeredLayerSpec, ...], palettes: Palettes, speed: int, _lights: int, _direction: str
) -> tuple[LayeredLayerSpec, ...]:
    (colours,) = palettes
    split = (colours, colours) if len(colours) == 1 else _halves(colours)
    return tuple(_changing(layer, speed) for layer in _coloured(layers, split))


def _meteor(
    layers: tuple[LayeredLayerSpec, ...], palettes: Palettes, speed: int, _lights: int, direction: str
) -> tuple[LayeredLayerSpec, ...]:
    found = tuple(_overall(layer, speed) for layer in _coloured(layers, palettes))
    return found if direction == _CLOCKWISE else tuple(_anticlockwise(layer, 9) for layer in found)


def _meteor_shower(
    layers: tuple[LayeredLayerSpec, ...], palettes: Palettes, speed: int, lights: int, direction: str
) -> tuple[LayeredLayerSpec, ...]:
    (colours,) = palettes
    found = _coloured(layers, tuple(colours[index :: len(layers)] for index in range(len(layers))))
    counted = tuple(_counted(_overall(layer, speed), lights // 5) for layer in found)
    if direction == _CLOCKWISE:
        return counted
    return tuple(_anticlockwise(layer, start) for layer, start in zip(counted, (9, 5, 2), strict=True))


def _sparkle(
    layers: tuple[LayeredLayerSpec, ...], palettes: Palettes, speed: int, _lights: int, _direction: str
) -> tuple[LayeredLayerSpec, ...]:
    colours, background = palettes
    sparkle, dark = _coloured(layers, (colours, background))
    sparkle = replace(_changing(sparkle, speed), selected_movement=replace(sparkle.selected_movement, speed=speed))
    return sparkle, dark


def _bloom(
    layers: tuple[LayeredLayerSpec, ...], palettes: Palettes, _speed: int, lights: int, direction: str
) -> tuple[LayeredLayerSpec, ...]:
    blooms, moving = palettes
    if direction == _TWO_WAY:
        found = _coloured(layers, (*_halves(blooms), *_halves(moving)))
        return (*found[:2], *(_counted(layer, lights // 2) for layer in found[2:]))
    found = _coloured(layers, (*_halves(blooms), moving, (_BLACK,)))
    turn = 0 if direction == _CLOCKWISE else 2
    whole = tuple(
        replace(
            layer,
            area=replace(layer.area, start_tenths=0, width_tenths=0),
            selected_movement=_moved(layer.selected_movement, turn),
        )
        for layer in found[2:]
    )
    return (*found[:2], replace(_counted(whole[0], lights), priority=1), _counted(whole[1], 1))


def _stack(
    layers: tuple[LayeredLayerSpec, ...], palettes: Palettes, _speed: int, _lights: int, direction: str
) -> tuple[LayeredLayerSpec, ...]:
    found = _coloured(layers, palettes)
    if direction == _CLOCKWISE:
        return tuple(found)
    return tuple(
        replace(layer, selected_movement=_moved(layer.selected_movement, turn))
        for layer, turn in zip(found, (0, 2), strict=True)
    )


_COLOURS = (("Colours", 1, MUSIC_PALETTE_MAX),)
_EDITORS = {
    21: _Editor(
        "Brilliant",
        _BRILLIANT,
        (("Colours", 4, MUSIC_PALETTE_MAX), ("Background", 1, 1)),
        (MUSIC_PALETTE, (BLUE,)),
        (1, 255, 200),
        _brilliant,
    ),
    22: _Editor(
        "Colorful starry sky",
        _STARRY_SKY,
        (("Colours", 2, MUSIC_PALETTE_MAX),),
        (MUSIC_PALETTE,),
        (0, 255, 250),
        _starry_sky,
    ),
    23: _Editor("Colorful meteor", _METEOR, _COLOURS, (MUSIC_PALETTE,), (200, 255, 253), _meteor, _TURNS),
    24: _Editor(
        "Colorful meteor shower",
        _METEOR_SHOWER,
        (("Colours", 3, MUSIC_PALETTE_MAX),),
        (MUSIC_PALETTE,),
        (200, 255, 253),
        _meteor_shower,
        _TURNS,
    ),
    25: _Editor(
        "Sparkle",
        _SPARKLE,
        (*_COLOURS, ("Background", 1, 1)),
        (MUSIC_PALETTE, (_BLACK,)),
        (200, 245, 240),
        _sparkle,
    ),
    26: _Editor(
        "Bloom",
        _BLOOM_LAYERS,
        (("Bloom colours", 2, MUSIC_PALETTE_MAX), ("Moving colours", 2, MUSIC_PALETTE_MAX)),
        (MUSIC_PALETTE, MUSIC_PALETTE),
        None,
        _bloom,
        (_TWO_WAY, *_TURNS),
    ),
    27: _Editor(
        "Stack",
        _STACK,
        (("Stack colours", 1, MUSIC_PALETTE_MAX), ("Moving colours", 1, MUSIC_PALETTE_MAX)),
        (MUSIC_PALETTE, (RED,)),
        None,
        _stack,
        _TURNS,
    ),
}


def _layers(
    editor: _Editor, palettes: Palettes, speed: int, lights: int, direction: str = ""
) -> tuple[LayeredLayerSpec, ...]:
    return tuple(editor.apply(editor.layers, palettes, speed, lights, direction or _first(editor)))


def _first(editor: _Editor) -> str:
    return editor.directions[0] if editor.directions else ""


def _start(editor: _Editor) -> int:
    return 0 if editor.speeds is None else editor.speeds[2]


def templates(lights: int) -> tuple[LayeredPreset, ...]:
    return tuple(
        LayeredPreset(editor_id, editor.name, "effects", _layers(editor, editor.palettes, _start(editor), lights))
        for editor_id, editor in _EDITORS.items()
    )


def _template(preset_id: int, lights: int) -> dict[str, Any]:
    editor = _EDITORS[preset_id]
    control = (
        {} if editor.speeds is None else {"control": "Speed", "minimum": editor.speeds[0], "maximum": editor.speeds[1]}
    )
    turning = {"directions": list(editor.directions)} if editor.directions else {}
    direction = {"direction": _first(editor)} if editor.directions else {}
    return {
        "kind": "layered",
        "preset_id": preset_id,
        "layers": [],
        "grouped": {
            "recipe": _RECIPE,
            "lights": lights,
            "value": _start(editor),
            "palettes": [[list(colour) for colour in palette] for palette in editor.palettes],
            **direction,
        },
        "editor": {"groups": editor.groups, "minimum": 0, **control, **turning},
    }


def _expand(content: Mapping[str, Any], installed: int | None) -> tuple[LayeredLayerSpec, ...]:
    editor = _EDITORS.get(integer(content, "preset_id", min(_EDITORS), max(_EDITORS)))
    if editor is None:
        raise EffectError("no template has this preset")
    draft = content["grouped"]
    lights = integer(draft, "lights", 1, _LIGHTS_MAX)
    if installed is not None and lights != installed:
        raise EffectError("grouped template does not match the current lamp geometry")
    speed = _start(editor) if editor.speeds is None else integer(draft, "value", *editor.speeds[:2])
    palettes = draft.get("palettes")
    if not isinstance(palettes, list) or len(palettes) != len(editor.groups):
        raise EffectError("wrong number of template colour groups")
    chosen = []
    for palette, (label, fewest, most) in zip(palettes, editor.groups, strict=True):
        if not isinstance(palette, list) or not fewest <= len(palette) <= most:
            raise EffectError(f"{label} needs {fewest} to {most} colours")
        chosen.append(tuple(rgb(colour, label) for colour in palette))
    direction = draft.get("direction", _first(editor))
    if direction not in (editor.directions or ("",)):
        raise EffectError("this template cannot move that way")
    return _layers(editor, tuple(chosen), speed, lights, direction)


TEMPLATES = LayerTemplates(_RECIPE, _template, _expand)
