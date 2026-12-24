"""Validate editable matrix drawings before encoding a device-specific upload."""

from collections.abc import Mapping
from typing import Any

from ..models.effects import Canvas
from ..protocol.converters import Rgb
from ..protocol.transport import BODY_SIZE
from ..protocol.writers import drawing
from .content import EffectError, integer, rgb

_DURATIONS = {"raster": (3000, 25000), "coordinates": (10000, 30000), "curtain": (500, 30000), "bulb": (2000, 30000)}
_UPLOAD_HEADER = 3  # marker, frame count and subtype
_DURATION_STEP = 10
_ACTIONS = frozenset(range(9))
_ROTATION = frozenset({9, 10})
_STILL = 11
_BASE_ACTIONS = frozenset({0, 3, 4, _STILL})
_MODES = {mode.name: mode for mode in drawing.DrawingMode}


def defaults(format: str, canvas: Canvas) -> dict[str, Any]:
    duration, duration_max = _DURATIONS[format]
    return {
        "format": format,
        "width": canvas.width,
        "height": canvas.height,
        "max_layers": canvas.layers,
        "duration_max": duration_max,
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
                    "speed": 0 if format == "curtain" else 50,
                    "duration": duration,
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


def _pixels(value: object, canvas: Canvas, target: str) -> tuple[Rgb | None, ...]:
    if not isinstance(value, list) or len(value) != canvas.width * canvas.height:
        raise EffectError("drawing pixel count does not match the canvas")
    pixels = tuple(None if item is None else _colour(item) for item in value)
    if not any(pixels):
        raise EffectError("each drawing layer needs a painted cell")
    if (target == "lamp" and any(pixels[-canvas.width :])) or (target == "base" and any(pixels[: -canvas.width])):
        raise EffectError("painted cell outside drawing target")
    return pixels


def _layer(value: object, canvas: Canvas, mode: str, format: str) -> drawing.Layer:
    raw = _fields(value, "role", "target", "action", "speed", "duration", "priority", "pixels")
    role, target = raw["role"], raw["target"]
    roles: tuple[str, ...] = ("background", "frame", "foreground") if format == "raster" else ("overlay", "frame")
    if mode != "mixed":
        roles = ("overlay",) if mode == "overlay" else ("frame",)
    if role not in roles:
        raise EffectError("invalid drawing layer role")
    if target != "all" and (format != "raster" or target not in ("lamp", "base")):
        raise EffectError("invalid drawing target")
    action = integer(raw, "action", 0, _STILL)
    actions = frozenset(range(7)) if format == "bulb" else _ACTIONS
    if format == "raster":
        actions = _BASE_ACTIONS if target == "base" else _ACTIONS | {_STILL}
    elif format == "coordinates":
        actions |= _ROTATION
    if action not in actions:
        raise EffectError("invalid drawing action")
    duration = integer(raw, "duration", 100, _DURATIONS[format][1])
    if duration % _DURATION_STEP:
        raise EffectError("drawing duration must use 10 ms steps")
    ordered = (format == "coordinates" and mode == "mixed" and role == "overlay") or (
        format == "bulb" and mode == "animation"
    )
    return drawing.Layer(
        role,
        target,
        action,
        integer(raw, "speed", canvas.speed_min, 100),
        duration,
        integer(raw, "priority", 1, canvas.layers if ordered else 1),
        _pixels(raw["pixels"], canvas, target),
    )


def encode(format: str, canvas: Canvas, content: Mapping[str, Any], schema: str) -> bytes:
    raw = _fields(content, "kind", "mode", "background", "brightness", "layers")
    mode = raw["mode"]
    if raw["kind"] != "drawing" or not isinstance(mode, str) or mode not in _MODES:
        raise EffectError("invalid drawing kind or mode")
    if format == "curtain" and mode == "mixed":
        raise EffectError("curtain drawings require overlay or animation")
    mixed = format == "raster" and mode == "mixed"
    items = raw["layers"]
    limit = canvas.layers + 2 * drawing.OUTER_CAPACITY if mixed else canvas.layers
    if not isinstance(items, list) or not 1 <= len(items) <= limit:
        raise EffectError("invalid drawing layer count")
    layers = tuple(_layer(item, canvas, mode, format) for item in items)
    background = _colour(raw["background"])
    brightness = integer(raw, "brightness", 1, 100)
    if format == "bulb":
        if mode == "mixed" or (canvas.cells and any(any(layer.pixels[canvas.cells :]) for layer in layers)):
            raise EffectError(f"bulb drawings require overlay or animation on {canvas.cells} cells")
        return drawing.bulb(background, brightness, _MODES[mode], layers)
    if format == "curtain":
        payload = drawing.curtain(background, brightness, _MODES[mode], layers, canvas.width)
        if canvas.max_upload_frames and len(payload) + _UPLOAD_HEADER > canvas.max_upload_frames * BODY_SIZE:
            raise EffectError(f"drawing exceeds {canvas.max_upload_frames} upload frames; use fewer colours or layers")
        return payload
    if format == "coordinates":
        if (mode != "overlay" or len(layers) != 1) and any(layer.action in _ROTATION for layer in layers):
            raise EffectError("rotation requires one overlay")
        payload = drawing.coordinates(background, brightness, _MODES[mode], layers)
        if canvas.max_upload_frames and len(payload) + _UPLOAD_HEADER > canvas.max_upload_frames * BODY_SIZE:
            raise EffectError(f"drawing exceeds {canvas.max_upload_frames} upload frames; use fewer colours or cells")
        return payload
    if mixed:
        for role in ("background", "frame", "foreground"):
            maximum = canvas.layers if role == "frame" else drawing.OUTER_CAPACITY
            if sum(layer.role == role for layer in layers) > maximum:
                raise EffectError(f"too many drawing layers for {role}")
    return drawing.raster(schema, background, brightness, _MODES[mode], layers, canvas.width, canvas.layers)
