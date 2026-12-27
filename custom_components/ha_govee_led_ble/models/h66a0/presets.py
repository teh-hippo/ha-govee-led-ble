"""Grouped template menu and editor choices for this model."""

from collections.abc import Mapping
from dataclasses import replace
from typing import Any, NamedTuple

from ..editing import EffectError, integer, rgb
from ..layer_patterns import bloom_layers, meteor_layers, shower_layers, stack_layers
from ..layered_presets import LayeredLayerSpec, LayeredPreset, LayerTemplates
from ..music import BLUE, GREEN, MUSIC_PALETTE, MUSIC_PALETTE_MAX, RED, Rgb

_RECIPE = "grouped_meteors"
_MOVING = (RED, GREEN, BLUE)
_MAX_SELECTION_WIDTH = 0xFFFF
_BYTE_MAX = 0xFF


class GroupedFamily(NamedTuple):
    groups: tuple[tuple[str, int], ...]
    palettes: tuple[tuple[Rgb, ...], ...]
    targets: tuple[tuple[int, ...], ...]
    control: str
    minimum: int
    default: int
    saved_scene: int
    directions: int = 2
    set_low: bool = False


_METEOR = GroupedFamily((("Meteor colours", 1),), (MUSIC_PALETTE,), ((0,),), "Speed", 200, 253, 503)
_SHOWER = GroupedFamily((("Shower colours", 3),), (MUSIC_PALETTE,), ((0, 1, 2),), "Speed", 200, 253, 504)
_BLOOM = GroupedFamily(
    (("Bloom colours", 2), ("Moving colours", 2)),
    (MUSIC_PALETTE, _MOVING),
    ((0, 1), (2,)),
    "Brightness",
    50,
    255,
    506,
    directions=3,
)
_STACK = GroupedFamily(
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
_MENU = {
    17: ("Colorful meteor1", _METEOR, 0),
    18: ("Colorful meteor2", _METEOR, 1),
    19: ("Colorful meteor shower1", _SHOWER, 0),
    20: ("Colorful meteor shower2", _SHOWER, 1),
    21: ("Bloom1", _BLOOM, 0),
    22: ("Bloom2", _BLOOM, 1),
    23: ("Bloom3", _BLOOM_TWO_WAY, 2),
    24: ("Stack1", _STACK, 0),
    25: ("Stack2", _STACK, 1),
}


def layers(lights: int) -> tuple[LayeredPreset, ...]:
    if type(lights) is not int or not 1 <= lights <= _MAX_SELECTION_WIDTH:
        raise ValueError("template geometry needs a positive two-byte IC count")
    bloom = bloom_layers(lights, sweep=MUSIC_PALETTE)
    patterns = {
        _METEOR: meteor_layers(),
        _SHOWER: shower_layers(lights),
        _BLOOM: bloom,
        _BLOOM_TWO_WAY: bloom,
        _STACK: stack_layers(sweep=MUSIC_PALETTE),
    }
    presets = []
    for identifier, (name, family, direction) in _MENU.items():
        found = list(patterns[family][direction])
        for palette, targets in zip(family.palettes, family.targets, strict=True):
            for offset, index in enumerate(targets):
                found[index] = replace(found[index], palette=palette[offset :: len(targets)])
        presets.append(
            LayeredPreset(identifier, name, "advanced", tuple(found), family.saved_scene, editor_scene_code=2002)
        )
    return tuple(presets)


def _template(preset_id: int, lights: int) -> dict[str, Any]:
    _, family, _ = _MENU[preset_id]
    return {
        "kind": "layered",
        "preset_id": preset_id,
        "layers": [],
        "grouped": {
            "recipe": _RECIPE,
            "lights": lights,
            "value": family.default,
            "palettes": [[list(colour) for colour in group] for group in family.palettes],
        },
        "editor": {"groups": family.groups, "control": family.control, "minimum": family.minimum},
    }


def _adjusted(layer: LayeredLayerSpec, family: GroupedFamily, value: int) -> LayeredLayerSpec:
    if family.control == "Speed":
        return replace(layer, overall_movement=replace(layer.overall_movement, speed=value))
    low = {"scope_low": value} if family.set_low else {}
    return replace(
        layer, brightness_blocks=tuple(replace(block, scope_high=value, **low) for block in layer.brightness_blocks)
    )


def _expand(content: Mapping[str, Any], installed: int | None) -> tuple[LayeredLayerSpec, ...]:
    draft = content["grouped"]
    preset_id = integer(content, "preset_id", min(_MENU), max(_MENU))
    lights = integer(draft, "lights", 1, _MAX_SELECTION_WIDTH)
    if installed is not None and lights != installed:
        raise EffectError("grouped template does not match the current lamp geometry")
    _, family, direction = _MENU[preset_id]
    if "direction" in draft and integer(draft, "direction", 0, family.directions - 1) != direction:
        raise EffectError("direction conflicts with the selected template")
    value = integer(draft, "value", family.minimum, _BYTE_MAX)
    palettes = draft.get("palettes")
    if not isinstance(palettes, list) or len(palettes) != len(family.groups):
        raise EffectError("wrong number of template colour groups")
    found = list(next(preset for preset in layers(lights) if preset.preset_id == preset_id).layers)
    for palette, (label, minimum), indices in zip(palettes, family.groups, family.targets, strict=True):
        if not isinstance(palette, list) or not minimum <= len(palette) <= MUSIC_PALETTE_MAX:
            raise EffectError(f"{label} needs {minimum} to {MUSIC_PALETTE_MAX} colours")
        colours = tuple(rgb(colour, label) for colour in palette)
        for offset, index in enumerate(indices):
            found[index] = replace(found[index], palette=colours[offset :: len(indices)])
    return tuple(_adjusted(layer, family, value) for layer in found)


TEMPLATES = LayerTemplates(_RECIPE, _template, _expand)
