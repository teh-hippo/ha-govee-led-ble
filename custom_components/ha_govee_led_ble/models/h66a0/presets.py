"""Grouped template menu and editor choices for this model."""

from dataclasses import replace
from typing import NamedTuple

from ..layer_patterns import bloom_layers, meteor_layers, shower_layers, stack_layers
from ..layered_presets import LayeredPreset
from ..music import BLUE, GREEN, MUSIC_PALETTE, RED, Rgb

_MOVING = (RED, GREEN, BLUE)
MAX_COLOURS = 8
_MAX_SELECTION_WIDTH = 0xFFFF


class Family(NamedTuple):
    groups: tuple[tuple[str, int], ...]
    palettes: tuple[tuple[Rgb, ...], ...]
    targets: tuple[tuple[int, ...], ...]
    control: str
    minimum: int
    default: int
    saved_scene: int
    directions: int = 2
    set_low: bool = False


_METEOR = Family((("Meteor colours", 1),), (MUSIC_PALETTE,), ((0,),), "Speed", 200, 253, 503)
_SHOWER = Family((("Shower colours", 3),), (MUSIC_PALETTE,), ((0, 1, 2),), "Speed", 200, 253, 504)
_BLOOM = Family(
    (("Bloom colours", 2), ("Moving colours", 2)),
    (MUSIC_PALETTE, _MOVING),
    ((0, 1), (2,)),
    "Brightness",
    50,
    255,
    506,
    directions=3,
)
_STACK = Family(
    (("Stack colours", 1), ("Moving colours", 1)),
    (MUSIC_PALETTE, _MOVING),
    ((0,), (1,)),
    "Brightness",
    25,
    140,
    507,
    set_low=True,
)
_BLOOM_TWO_WAY = _BLOOM._replace(targets=((0, 1), (2, 3)))

# ID, displayed name, family and direction within that family.
MENU = {
    17: ("Meteor 1", _METEOR, 0),
    18: ("Meteor 2", _METEOR, 1),
    19: ("Meteor Shower 1", _SHOWER, 0),
    20: ("Meteor Shower 2", _SHOWER, 1),
    21: ("Bloom 1", _BLOOM, 0),
    22: ("Bloom 2", _BLOOM, 1),
    23: ("Bloom 3", _BLOOM_TWO_WAY, 2),
    24: ("Stack 1", _STACK, 0),
    25: ("Stack 2", _STACK, 1),
}


def template_seeds(lights: int) -> tuple[LayeredPreset, ...]:
    if type(lights) is not int or not 1 <= lights <= _MAX_SELECTION_WIDTH:
        raise ValueError("template geometry needs a positive two-byte IC count")
    bloom = bloom_layers(lights)
    patterns = {
        _METEOR: meteor_layers(),
        _SHOWER: shower_layers(lights),
        _BLOOM: bloom,
        _BLOOM_TWO_WAY: bloom,
        _STACK: stack_layers(),
    }
    presets = []
    for identifier, (name, family, direction) in MENU.items():
        layers = list(patterns[family][direction])
        for palette, targets in zip(family.palettes, family.targets, strict=True):
            for offset, index in enumerate(targets):
                layers[index] = replace(layers[index], palette=palette[offset :: len(targets)])
        presets.append(
            LayeredPreset(identifier, name, "advanced", tuple(layers), family.saved_scene, editor_scene_code=2002)
        )
    return tuple(presets)
