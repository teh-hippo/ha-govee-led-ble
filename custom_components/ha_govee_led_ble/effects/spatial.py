"""Compile spatial motions into the native layers supported by a light."""

from collections.abc import Mapping
from random import Random
from typing import Any

from ..models.product import Resolved
from ..models.vocab import MUSIC_PALETTE
from ..protocol.writers import native_bodies as native
from .content import EffectError, integer, rgb

_OFFSETS = {1: (0, -50), 2: (0, 50), 3: (50, 0), 4: (-50, 0)}
_MAX_COLOURS = 8
_POINT_LIMIT = 120
_GAP = 5
_SYNC_BREATHING = 9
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
    9: {"motion": "breathe", "count": 10, "synchronised": True},
    10: {"motion": "breathe", "count": 10, "synchronised": False},
    13: {"motion": "gradient_block", "block_min": 1, "count": 12},
    14: {"motion": "fade"},
}


def defaults(model: Resolved) -> list[dict[str, Any]]:
    """Offer each direction once; scanning rebound is a separate control."""
    choices: list[dict[str, Any]] = []
    for family in model.native_families.values():
        for variant in family.spatial_variants:
            controls = _CONTROLS[variant]
            if variant == 1:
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
            "speed": 100 if choice.get("synchronised") else 50,
            **choice,
        }
        for choice in choices
    ]


def compile_body(model: Resolved, content: Mapping[str, Any]) -> tuple[int, native.DiyBody]:
    direction = content.get("direction")
    for family_id, family in model.native_families.items():
        for variant in family.spatial_variants:
            controls = _CONTROLS[variant]
            if (
                content.keys() != controls.keys() | {"kind", "palette", "speed"}
                or content["motion"] != controls["motion"]
            ):
                continue
            values = dict(content, variant=variant)
            if variant == 1:
                if direction not in _FLOW:
                    continue
                values["direction"] = _FLOW.index(direction) + 1
            elif variant in (2, 3, 4) and direction != controls["direction"]:
                continue
            elif variant in (7, 8):
                if content["rebound"] is not controls["rebound"] or direction not in _SCAN:
                    continue
                angle = integer(content, "angle", 30, 360)
                if angle % 30:
                    raise EffectError("scan angle must be a multiple of 30 degrees")
                values.update(direction=_SCAN.index(direction) + 8, count=angle // 30)
            elif variant in (9, 10) and content["synchronised"] is not controls["synchronised"]:
                continue
            return family_id, body(values)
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
    """Expand the selected variant, retaining its native background level."""
    variant = integer(content, "variant", 1, 14)
    speed = integer(content, "speed", 0, 100)
    colours = content.get("palette")
    if not isinstance(colours, list) or not 1 <= len(colours) <= _MAX_COLOURS:
        raise EffectError("palette must contain one to eight colours")
    palette = tuple(rgb(colour, "palette") for colour in colours)
    background = rgb(content.get("background", (0, 0, 255)), "background")
    layers: tuple[native.DiyLayer, ...]
    match variant:
        case 1:
            direction = integer(content, "direction", 1, 4)
            x, y = _OFFSETS[direction]
            layers = tuple(
                native.AreaFlowLayer(speed, palette, x * step, y * step, 50, 50, direction, 0, 0, 0, 0)
                for step in (1, 2)
            )
        case 2 | 3 | 4:
            count = integer(content, "count", 1, 5)
            seed = bytes(channel for colour in palette for channel in colour)
            layers = (
                native.LineFlowLayer(
                    speed,
                    palette,
                    variant + 6,
                    1,
                    _points(content, count, seed),
                    colourful=_switch(content, "colourful"),
                    rebound=_switch(content, "rebound"),
                ),
            )
        case 5 | 6:
            laps = integer(content, "count", 1, 5)
            layers = (
                native.SpreadGatherLayer(speed, palette, 1, laps, 11 - variant, rebound=_switch(content, "rebound")),
            )
        case 7 | 8:
            angle = integer(content, "count", 1, 12) * 30
            layers = (native.RotationLayer(speed, palette, integer(content, "direction", 8, 9), angle, variant - 7),)
        case 9 | 10:
            layers = (native.RandomBreathingLayer(speed, palette, integer(content, "count", 1, 30), 10 - variant),)
        case 13:
            upper = integer(content, "count", 1, 12)
            lower = integer(content, "block_min", 1, upper) if "block_min" in content else 1
            layers = (native.RandomGradientLayer(speed, palette, lower, upper),)
        case 14:
            layers = (native.SingleParameterLayer(8, speed, palette),)
        case _:
            raise EffectError("Unsupported ceiling variant")
    return native.DiyBody(layers, (background,), 5 if variant == _SYNC_BREATHING else 15)
