"""Parameterised spatial effects for a matrix."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ..protocol.writers import matrix_motion
from .content import EffectError, integer, rgb

_COLOURS = {
    "r": (255, 0, 0),
    "o": (255, 127, 0),
    "y": (255, 255, 0),
    "g": (0, 255, 0),
    "b": (0, 0, 255),
    "c": (0, 255, 255),
    "v": (139, 0, 255),
}
_VERTICAL = ("up", "down")
_SHAPES = ("circle", "square", "diamond")
_WIDTHS = (1, 2, 3, 4)
_COUNTS = (1, 2, 3)
_MAX_COLOURS = 8
_MAX_SPEED = 100


@dataclass(frozen=True)
class _Motion:
    colours: str
    palette_min: int = 1
    speed_min: int = 1
    background: bool = False
    direction: tuple[str, ...] = ()
    shape: str = ""
    width: int = 0
    widths: tuple[int, ...] = _WIDTHS
    count: int = 0
    cube: int = 0
    trail: bool = False

    def options(self) -> dict[str, tuple[str | int, ...]]:
        choices: dict[str, tuple[str | int, ...]] = {}
        if self.direction:
            choices["direction"] = self.direction
        if self.shape:
            choices["shape"] = _SHAPES
        if self.width:
            choices["width"] = self.widths
        if self.count:
            choices["count"] = _COUNTS
        if self.cube:
            choices["cube"] = _WIDTHS
        return choices


_MOTIONS = {
    "breathe": _Motion("roygc", speed_min=0),
    "gradient": _Motion("royg", 2, speed_min=0),
    "fire": _Motion("royg", speed_min=0),
    "rainbow": _Motion("roygbcv", 2, speed_min=0),
    "dream": _Motion("roygb", speed_min=0, direction=_VERTICAL),
    "hopping": _Motion("roygbvc", background=True),
    "fireworks": _Motion("roygv", 2, background=True),
    "smudge": _Motion("roygc", 2, direction=("down", "up")),
    "ripple": _Motion("rygcvo", background=True),
    "flexing": _Motion("roygb", 2, direction=_VERTICAL),
    "alternate": _Motion("royg", direction=("horizontal", "vertical")),
    "alternate_shape": _Motion("rygb"),
    "flexing_shape": _Motion("rygbcv", 2, shape="diamond"),
    "kaleidoscope": _Motion("royg", 2, direction=("diffuse", "gather"), shape="circle", width=1),
    "stacking": _Motion("roygc", direction=("down", "up"), width=2),
    "stacking_shape": _Motion("royb", direction=("gather", "diffuse"), shape="diamond", width=2),
    "bouncing_ball": _Motion("rygbcv", background=True, count=3, trail=True),
    "snake": _Motion("rvygvo", background=True, count=2),
    "candy_crush": _Motion("rygbcv", 3, cube=1),
    "stripes": _Motion(
        "roygb", speed_min=0, direction=(*_VERTICAL, "clockwise", "anticlockwise"), width=3, widths=(*_WIDTHS, 5)
    ),
}


def controls() -> dict[str, dict[str, Any]]:
    """Choice controls supplement the RGB and boolean fields present in each default."""
    return {
        name: {
            "speed_min": spec.speed_min,
            "palette_min": spec.palette_min,
            "options": spec.options(),
            "advanced": name
            in {
                "flexing_shape",
                "kaleidoscope",
                "stacking",
                "stacking_shape",
                "bouncing_ball",
                "snake",
                "candy_crush",
                "stripes",
            },
        }
        for name, spec in _MOTIONS.items()
    }


def defaults() -> list[dict[str, Any]]:
    values: list[dict[str, Any]] = []
    for name, spec in _MOTIONS.items():
        content: dict[str, Any] = {
            "kind": "spatial",
            "motion": name,
            "speed": 50,
            "palette": [list(_COLOURS[key]) for key in spec.colours],
        }
        for key, choices in spec.options().items():
            content[key] = choices[0] if key == "direction" else getattr(spec, key)
        if spec.background:
            content["background"] = list(_COLOURS["b"])
        if spec.trail:
            content["trail"] = True
        values.append(content)
    return values


def encode(content: Mapping[str, Any]) -> bytes:
    name = content.get("motion")
    if content.get("kind") != "spatial" or not isinstance(name, str) or name not in _MOTIONS:
        raise EffectError("Unsupported matrix motion")
    spec = _MOTIONS[name]
    palette = content.get("palette")
    if not isinstance(palette, list) or not spec.palette_min <= len(palette) <= _MAX_COLOURS:
        raise EffectError(f"{name} needs {spec.palette_min} to {_MAX_COLOURS} colours")
    params: dict[str, Any] = {}
    for key, choices in spec.options().items():
        value = content.get(key)
        if type(value) is not type(choices[0]) or value not in choices:
            raise EffectError(f"Invalid {key} for {name}")
        params[key] = value
    if spec.background:
        params["background"] = rgb(content.get("background"), "background")
    if spec.trail:
        if not isinstance(content.get("trail"), bool):
            raise EffectError("trail must be boolean")
        params["trail"] = content["trail"]
    if content.keys() != params.keys() | {"kind", "motion", "palette", "speed"}:
        raise EffectError(f"Unexpected controls for {name}")
    speed = integer(content, "speed", spec.speed_min, _MAX_SPEED)
    return matrix_motion.encode(name, speed, tuple(rgb(value, "palette") for value in palette), **params)
