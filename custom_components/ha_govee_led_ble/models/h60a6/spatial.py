"""Spatial motions, expanded into the ceiling light's native layers."""

from collections.abc import Mapping
from random import Random
from typing import Any

from ...protocol.writers.effect_bodies import Subtype
from ..editing import Editor, EffectError, NativeDesign, integer, rgb
from . import bodies as native
from .effects import MUSIC_PALETTE

FAMILY = 797
_OFFSETS = {1: (0, -50), 2: (0, 50), 3: (50, 0), 4: (-50, 0)}
_RIGHT = 4
_CLEARED = -1  # what a turned flow holds in both of its points
_MAX_COLOURS = 8
_POINT_LIMIT = 120
_GAP = 5
_STARTING_POINTS = (1, 61)
_DIM_BACKGROUND = (9, 11, 12)
_BACKGROUND = (0, 0, 255)
_FLOW = ("up", "down", "left", "right")
_SCAN = ("clockwise", "anticlockwise")
_CONTROLS: dict[int, dict[str, Any]] = {
    1: {"motion": "flow", "direction": "right"},
    **{
        index: {"motion": "flow", "direction": f"line_{index}", "count": 2, "colourful": True, "rebound": False}
        for index in (2, 3, 4)
    },
    5: {"motion": "diffuse", "count": 5, "rebound": True},
    6: {"motion": "gather", "count": 5, "rebound": True},
    7: {"motion": "scanning", "direction": "clockwise", "angle": 90, "rebound": False},
    8: {"motion": "scanning", "direction": "clockwise", "angle": 90, "rebound": True},
    9: {"motion": "breathe", "count": 10, "synchronised": True, "speed": 100},
    10: {"motion": "breathe", "count": 10, "synchronised": False},
    13: {"motion": "gradient_block", "block_min": 1, "count": 12},
    14: {"motion": "fade"},
    **{
        index: {"motion": "spin", "style": f"spin_{index - 10}", "direction": "clockwise", "speed": 100}
        | {"count": 5, "trail": 3, "interval": 5}
        for index in (11, 12)
    },
}


def defaults() -> list[dict[str, Any]]:
    """Offer each direction once; scanning rebound is a separate control."""
    choices: list[dict[str, Any]] = []
    for template, controls in _CONTROLS.items():
        if template == 1:
            choices.extend(dict(controls, direction=value) for value in ("right", "up", "down", "left"))
        elif controls["motion"] == "scanning":
            if not any(choice["motion"] == "scanning" for choice in choices):
                choices.extend(dict(controls, direction=value) for value in _SCAN)
        else:
            choices.append(controls)
    return [
        {
            "kind": "spatial",
            "palette": [list(colour) for colour in MUSIC_PALETTE],
            "background": list(_BACKGROUND),
            "speed": 50,
            **choice,
        }
        for choice in choices
    ]


def controls() -> dict[str, dict[str, Any]]:
    """What Studio may change on each motion; a range may end at another field."""
    turns = {"direction": "Direction", "clockwise": "Clockwise", "anticlockwise": "Counterclockwise"}

    def laps(count: str) -> dict[str, Any]:
        return {
            "ranges": {"count": {"min": 1, "max": 5, "step": 1, "gap": 0}},
            "labels": {"count": count, "rebound": "Reverse"},
        }

    motions: dict[str, dict[str, Any]] = {
        "flow": {
            "label": "Flow",
            "options": {"direction": ("right", "up", "down", "left", "line_2", "line_3", "line_4")},
            "ranges": {"count": {"min": 1, "max": 5, "step": 1, "gap": 0}},
            "labels": {
                "direction": "Direction",
                "right": "Right",
                "up": "Up",
                "down": "Down",
                "left": "Left",
                "line_2": "Flow2",
                "line_3": "Flow3",
                "line_4": "Flow4",
                "count": "Dot Number",
                "colourful": "Colourful",
                "rebound": "Reverse",
            },
        },
        "diffuse": {"label": "Diffuse", **laps("Diffusion Circles")},
        "gather": {"label": "Gather", **laps("Gathering Circles")},
        "scanning": {
            "label": "Scanning",
            "options": {"direction": _SCAN},
            "ranges": {"angle": {"min": 30, "max": 360, "step": 30, "gap": 0}},
            "labels": turns | {"angle": "Angle Level (°)", "rebound": "Rebound"},
        },
        "breathe": {
            "label": "Breathe",
            "ranges": {"count": {"min": 1, "max": 30, "step": 1, "gap": 0}},
            "labels": {"count": "Lamp bead number", "synchronised": "Synchronised"},
        },
        "gradient_block": {
            "label": "Gradient Block",
            "ranges": {
                "block_min": {"min": 1, "max": "count", "gap": 1, "step": 1},
                "count": {"min": "block_min", "max": 12, "gap": 1, "step": 1},
            },
            "labels": {"block_min": "Colour block number (minimum)", "count": "Colour block number (maximum)"},
        },
        "fade": {"label": "Fade"},
        "spin": {
            "label": "Spin",
            "options": {"style": ("spin_1", "spin_2"), "direction": _SCAN},
            "ranges": {
                "count": {"min": 1, "max": 30, "step": 1, "gap": 0},
                "trail": {"min": 2, "max": 6, "step": 1, "gap": 0},
                "interval": {"min": 1, "max": 30, "step": 1, "gap": 0},
            },
            "labels": turns
            | {"style": "Style", "spin_1": "Spin1", "spin_2": "Spin2"}
            | {"count": "Lamp bead number", "trail": "Trailing Length", "interval": "Duration (s)"},
        },
    }
    base = {
        "speed": [0, 100],
        "palette": [1, _MAX_COLOURS],
        "advanced": False,
        "options": {},
        "ranges": {},
        "labels": {},
    }
    return {name: base | own for name, own in motions.items()}


def encode(content: Mapping[str, Any]) -> NativeDesign:
    direction = content.get("direction")
    for template, controls in _CONTROLS.items():
        fields = controls.keys() | {"kind", "palette", "speed"}
        if content.keys() - {"background"} != fields or content["motion"] != controls["motion"]:
            continue
        values = dict(content, template=template)
        if template == 1:
            if direction not in _FLOW:
                continue
            values["direction"] = _FLOW.index(direction) + 1
        elif template in (2, 3, 4) and direction != controls["direction"]:
            continue
        elif template in (7, 8):
            if content["rebound"] is not controls["rebound"] or direction not in _SCAN:
                continue
            angle = integer(content, "angle", 30, 360)
            if angle % 30:
                raise EffectError("scan angle must be a multiple of 30 degrees")
            values.update(direction=_SCAN.index(direction) + 8, count=angle // 30)
        elif template in (9, 10) and content["synchronised"] is not controls["synchronised"]:
            continue
        elif template in (11, 12):
            if content["style"] != controls["style"] or direction not in _SCAN:
                continue
            values["direction"] = _SCAN.index(direction) + 8
        return NativeDesign(FAMILY, body(values))
    raise EffectError("This light does not support these spatial settings")


def _switch(content: Mapping[str, Any], key: str) -> int:
    value = content.get(key)
    if not isinstance(value, bool):
        raise EffectError(f"{key} must be a boolean")
    return int(value)


def _points(content: Mapping[str, Any], count: int, seed: bytes) -> tuple[int, ...]:
    saved = content.get("points")
    if "points" in content and (not isinstance(saved, list) or len(saved) != count):
        raise EffectError("points must match count")
    if saved is None and count == len(_STARTING_POINTS):
        return _STARTING_POINTS
    # Replay the same spaced draw when the editor has not stored explicit positions.
    draw = Random(seed)  # noqa: S311 - repeatable visual pattern
    available = list(range(_POINT_LIMIT + 1))
    points = []
    for index in range(count):
        point = draw.choice(available) if saved is None else saved[index]
        if type(point) is not int or point not in available:
            raise EffectError("Invalid or overlapping ceiling points")
        points.append(point)
        available = [
            other
            for other in available
            if abs(point - other) >= _GAP and not (min(point, other) < _GAP and max(point, other) > _POINT_LIMIT - _GAP)
        ]
    return tuple(sorted(points))


def body(content: Mapping[str, Any]) -> native.DiyBody:
    """Expand the selected template, retaining its native background level."""
    template = integer(content, "template", 1, 14)
    speed = integer(content, "speed", 0, 100)
    colours = content.get("palette")
    if not isinstance(colours, list) or not 1 <= len(colours) <= _MAX_COLOURS:
        raise EffectError("palette must contain one to eight colours")
    palette = tuple(rgb(colour, "palette") for colour in colours)
    background = rgb(content.get("background", _BACKGROUND), "background")
    layers: tuple[native.DiyLayer, ...]
    match template:
        case 1:
            direction = integer(content, "direction", 1, 4)
            x, y = _OFFSETS[direction]
            points = (0 if direction == _RIGHT else _CLEARED,) * 4
            layers = tuple(
                native.AreaFlowLayer(speed, palette, x * step, y * step, 50, 50, direction, *points) for step in (1, 2)
            )
        case 2 | 3 | 4:
            count = integer(content, "count", 1, 5)
            seed = bytes(channel for colour in palette for channel in colour)
            layers = (
                native.LineFlowLayer(
                    speed,
                    palette,
                    template + 6,
                    1,
                    _points(content, count, seed),
                    colourful=_switch(content, "colourful"),
                    rebound=_switch(content, "rebound"),
                ),
            )
        case 5 | 6:
            laps = integer(content, "count", 1, 5)
            layers = (
                native.SpreadGatherLayer(speed, palette, 1, laps, 11 - template, rebound=_switch(content, "rebound")),
            )
        case 7 | 8:
            angle = integer(content, "count", 1, 12) * 30
            layers = (native.RotationLayer(speed, palette, integer(content, "direction", 8, 9), angle, template - 7),)
        case 9 | 10:
            layers = (native.RandomBreathingLayer(speed, palette, integer(content, "count", 1, 30), 10 - template),)
        case 13:
            upper = integer(content, "count", 2, 12)
            lower = integer(content, "block_min", 1, upper - 1) if "block_min" in content else 1
            layers = (native.RandomGradientLayer(speed, palette, lower, upper),)
        case 14:
            layers = (native.SingleParameterLayer(8, speed, palette),)
        case 11 | 12:
            layers = (
                native.MeteorLayer(
                    speed,
                    palette,
                    integer(content, "direction", 8, 9),
                    integer(content, "count", 1, 30),
                    integer(content, "trail", 2, 6),
                    integer(content, "interval", 1, 30),
                    12 - template,
                ),
            )
        case _:
            raise EffectError("Unsupported ceiling template")
    return native.DiyBody(layers, (background,), 5 if template in _DIM_BACKGROUND else 15)


def studio() -> dict[str, Any]:
    """Offer the motions and what Studio may change on each."""
    return {"spatial": defaults(), "spatial_controls": controls(), "spatial_start": "flow"}


SPATIAL = Editor(studio, encode, subtype=Subtype.native_layers)
