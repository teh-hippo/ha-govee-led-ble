"""Validate editable matrix drawings before encoding a device-specific upload."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ..protocol.converters import Rgb
from ..protocol.transport import BODY_SIZE
from ..protocol.writers import drawing
from .content import EffectError, integer, rgb


@dataclass(frozen=True)
class _Canvas:
    width: int
    height: int
    max_layers: int
    duration: int
    duration_max: int
    speed_min: int


_RASTER = _Canvas(21, 11, drawing.MIDDLE_CAPACITY, 3000, 25000, 0)
_COORDINATES = _Canvas(12, 11, 3, 10000, 30000, 1)
_CURTAIN = _Canvas(20, 26, 5, 500, 30000, 0)
_BULB = _Canvas(10, 6, 3, 2000, 30000, 0)
_UPLOAD_HEADER = 3  # marker, frame count and subtype
_CURTAIN_BYTES = 97 * BODY_SIZE - _UPLOAD_HEADER
_COORDINATE_BYTES = 24 * BODY_SIZE - _UPLOAD_HEADER
_DURATION_STEP = 10
_ACTIONS = frozenset(range(9))
_ROTATION = frozenset({9, 10})
_STILL = 11
_BASE_ACTIONS = frozenset({0, 3, 4, _STILL})
_MODES = {mode.name: mode for mode in drawing.DrawingMode}


def _canvas(format: str) -> _Canvas:
    if format == "bulb":
        return _BULB
    if format == "raster":
        return _RASTER
    if format == "coordinates":
        return _COORDINATES
    if format == "curtain":
        return _CURTAIN
    raise EffectError("unknown drawing format")


def defaults(format: str) -> dict[str, Any]:
    canvas = _canvas(format)
    return {
        "format": format,
        "width": canvas.width,
        "height": canvas.height,
        "max_layers": canvas.max_layers,
        "duration_max": canvas.duration_max,
        "content": {
            "kind": "drawing",
            "mode": "overlay",
            "background": [255, 255, 255],
            "brightness": 100,
            "layers": [
                {
                    "role": "overlay",
                    "target": "all",
                    "action": 0,
                    "speed": 0 if canvas is _CURTAIN else 50,
                    "duration": canvas.duration,
                    "priority": 1,
                    "pixels": [[255, 0, 0], *([None] * (canvas.width * canvas.height - 1))],
                }
            ],
        },
    }


def _fields(value: object, *keys: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(keys):
        raise EffectError(f"expected drawing fields: {', '.join(keys)}")
    return value


def _colour(value: object) -> Rgb:
    if not isinstance(value, list):
        raise EffectError("drawing colours must be RGB arrays")
    return rgb(value, "drawing colour")


def _pixels(value: object, canvas: _Canvas, target: str) -> tuple[Rgb | None, ...]:
    if not isinstance(value, list) or len(value) != canvas.width * canvas.height:
        raise EffectError("drawing pixel count does not match the canvas")
    pixels = tuple(None if item is None else _colour(item) for item in value)
    if not any(pixels):
        raise EffectError("each drawing layer needs a painted cell")
    if (target == "lamp" and any(pixels[-canvas.width :])) or (target == "base" and any(pixels[: -canvas.width])):
        raise EffectError("painted cell outside drawing target")
    return pixels


def _layer(value: object, canvas: _Canvas, mode: str) -> drawing.Layer:
    raw = _fields(value, "role", "target", "action", "speed", "duration", "priority", "pixels")
    role, target = raw["role"], raw["target"]
    roles: tuple[str, ...] = ("background", "frame", "foreground") if canvas is _RASTER else ("overlay", "frame")
    if mode != "mixed":
        roles = ("overlay",) if mode == "overlay" else ("frame",)
    if role not in roles:
        raise EffectError("invalid drawing layer role")
    if target != "all" and (canvas is not _RASTER or target not in ("lamp", "base")):
        raise EffectError("invalid drawing target")
    action = integer(raw, "action", 0, _STILL)
    actions = frozenset(range(7)) if canvas is _BULB else _ACTIONS
    if canvas is _RASTER:
        actions = _BASE_ACTIONS if target == "base" else _ACTIONS | {_STILL}
    elif canvas is _COORDINATES:
        actions |= _ROTATION
    if action not in actions:
        raise EffectError("invalid drawing action")
    duration = integer(raw, "duration", 100, canvas.duration_max)
    if duration % _DURATION_STEP:
        raise EffectError("drawing duration must use 10 ms steps")
    manual_priority = canvas is _COORDINATES and mode == "mixed" and role == "overlay"
    return drawing.Layer(
        role,
        target,
        action,
        integer(raw, "speed", canvas.speed_min, 100),
        duration,
        integer(raw, "priority", 1, canvas.max_layers if manual_priority else 1),
        _pixels(raw["pixels"], canvas, target),
    )


def encode(format: str, content: Mapping[str, Any], schema: str) -> bytes:
    canvas = _canvas(format)
    raw = _fields(content, "kind", "mode", "background", "brightness", "layers")
    mode = raw["mode"]
    if raw["kind"] != "drawing" or not isinstance(mode, str) or mode not in _MODES:
        raise EffectError("invalid drawing kind or mode")
    if canvas is _CURTAIN and mode == "mixed":
        raise EffectError("curtain drawings require overlay or animation")
    mixed = canvas is _RASTER and mode == "mixed"
    items = raw["layers"]
    limit = canvas.max_layers + 2 * drawing.OUTER_CAPACITY if mixed else canvas.max_layers
    if not isinstance(items, list) or not 1 <= len(items) <= limit:
        raise EffectError("invalid drawing layer count")
    layers = tuple(_layer(item, canvas, mode) for item in items)
    background = _colour(raw["background"])
    brightness = integer(raw, "brightness", 1, 100)
    if canvas is _BULB:
        if mode == "mixed" or any(any(layer.pixels[55:]) for layer in layers):
            raise EffectError("bulb drawings require overlay or animation on 55 cells")
        return drawing.bulb(background, brightness, _MODES[mode], layers)
    if canvas is _CURTAIN:
        payload = drawing.curtain(background, brightness, _MODES[mode], layers, canvas.width)
        if len(payload) > _CURTAIN_BYTES:
            raise EffectError("drawing exceeds 97 upload frames; use fewer colours or layers")
        return payload
    if canvas is _COORDINATES:
        if (mode != "overlay" or len(layers) != 1) and any(layer.action in _ROTATION for layer in layers):
            raise EffectError("rotation requires one overlay")
        payload = drawing.coordinates(schema, background, brightness, _MODES[mode], layers)
        if len(payload) > _COORDINATE_BYTES:
            raise EffectError("drawing exceeds 24 upload frames; use fewer colours or cells")
        return payload
    if mixed:
        for role in ("background", "frame", "foreground"):
            maximum = canvas.max_layers if role == "frame" else drawing.OUTER_CAPACITY
            if sum(layer.role == role for layer in layers) > maximum:
                raise EffectError(f"too many drawing layers for {role}")
    return drawing.raster(schema, background, brightness, _MODES[mode], layers, canvas.width, canvas.max_layers)
