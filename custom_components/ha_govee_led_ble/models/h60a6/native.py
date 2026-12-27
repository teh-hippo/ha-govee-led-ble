"""Saved content of the ceiling light's own effects, back to their bodies."""

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ...protocol.converters import Rgb
from ..editing import EffectError, integer, rgb
from . import bodies

if TYPE_CHECKING:
    from ..product import Resolved

_BYTE = 0xFF
_WORD = 0xFFFF
_PERCENT = 100
_PALETTE_MIN = 1
_PALETTE_MAX = 8
_SIGNED_MIN = -128
_SIGNED_MAX = 127
_LAYER_KINDS = bodies.Wire.LayerKind
_PAINT_PRIORITY = 1
_PAINT_DURATION = 10_000


def _layers(content: Mapping[str, Any], kind: str) -> Sequence[Any]:
    if content.get("kind") != kind:
        raise EffectError(f"native family requires {kind} content")
    if any(content.get(key) for key in ("projector_layers", "revision", "combined", "section_tail")):
        raise EffectError("native fields do not match this body's format")
    return _sequence(content.get("layers"), "layers", 1, _BYTE)


def read_diy(_model: Resolved, content: Mapping[str, Any]) -> bodies.DiyBody:
    return bodies.DiyBody(
        tuple(_diy(_mapping(layer)) for layer in _layers(content, bodies.DiyBody.kind)),
        tuple(rgb(c, "background") for c in _sequence(content.get("backgrounds"), "backgrounds", 0, _BYTE)),
        integer(content, "background_brightness", 0, _BYTE),
        _hex(content, "opaque"),
    )


def read_paint(model: Resolved, content: Mapping[str, Any]) -> bodies.PaintBody:
    layers = _layers(content, bodies.PaintBody.kind)
    capacity = model.lights
    if not isinstance(capacity, int) or capacity < 1:
        raise EffectError("native paint requires physical geometry")
    return bodies.PaintBody(
        tuple(_paint(_mapping(layer), capacity) for layer in layers),
        rgb(content.get("background"), "background"),
        integer(content, "background_brightness", 0, _BYTE),
        integer(content, "show_type", 0, _BYTE),
        _hex(content, "opaque"),
    )


def painted(
    effect: int,
    speed: int,
    level: int,
    background: Rgb,
    background_level: int | None,
    groups: Sequence[tuple[Rgb, tuple[int, ...]]],
) -> bytes:
    """A painted design as the lamp's own point layer."""
    if background_level is None:
        raise EffectError("the ceiling light's paint needs a background brightness")
    points = tuple(bodies.PaintGroup(fill, indices) for fill, indices in groups)
    layer = bodies.PaintLayer(points, effect, speed, level, _PAINT_PRIORITY, _PAINT_DURATION)
    return bodies.PaintBody((layer,), background, background_level, 0).encode()


def _mapping(value: object) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise EffectError("native layer or group must be a mapping")
    return value


def _sequence(value: object, name: str, low: int, high: int) -> Sequence[Any]:
    if not isinstance(value, (list, tuple)) or not low <= len(value) <= high:
        raise EffectError(f"{name} needs {low} to {high} entries")
    return value


def _hex(raw: Mapping[str, Any], key: str) -> bytes:
    value = raw.get(key, "")
    if not isinstance(value, str):
        raise EffectError(f"{key} must be hexadecimal")
    try:
        return bytes.fromhex(value)
    except ValueError as error:
        raise EffectError(f"{key} must be hexadecimal") from error


def _optional(raw: Mapping[str, Any], key: str, default: int = 0, high: int = _BYTE) -> int:
    return integer({key: raw.get(key, default)}, key, 0, high)


def _indices(value: object, high: int, count: int = _WORD, low: int = 0) -> tuple[int, ...]:
    return tuple(integer({"point": p}, "point", 0, high) for p in _sequence(value, "points", low, count))


def _palette(raw: Mapping[str, Any]) -> tuple[tuple[int, int, int], ...]:
    return tuple(
        rgb(colour, "palette") for colour in _sequence(raw.get("palette"), "palette", _PALETTE_MIN, _PALETTE_MAX)
    )


def _diy(raw: Mapping[str, Any]) -> bodies.DiyLayer | bodies.OpaqueLayer:
    kind = integer(raw, "kind", 0, _BYTE)
    if raw.get("type") == "opaque":
        return bodies.OpaqueLayer(kind, _hex(raw, "data"))
    if (
        raw.get("type") != "diy"
        or raw.get("enabled", True) is not True
        or raw.get("secondary_palette")
        or raw.get("temperatures")
    ):
        raise EffectError("native layer does not match the DIY format")
    speed, palette, unknown_tail = integer(raw, "speed", 0, _PERCENT), _palette(raw), _hex(raw, "opaque")
    if kind == _LAYER_KINDS.area_flow:
        return bodies.AreaFlowLayer(
            speed,
            palette,
            integer(raw, "start_x", _SIGNED_MIN, _SIGNED_MAX),
            integer(raw, "start_y", _SIGNED_MIN, _SIGNED_MAX),
            integer(raw, "width", 0, _BYTE),
            integer(raw, "height", 0, _BYTE),
            integer(raw, "direction", 0, _BYTE),
            integer(raw, "point_1_x", _SIGNED_MIN, _SIGNED_MAX),
            integer(raw, "point_1_y", _SIGNED_MIN, _SIGNED_MAX),
            integer(raw, "point_2_x", _SIGNED_MIN, _SIGNED_MAX),
            integer(raw, "point_2_y", _SIGNED_MIN, _SIGNED_MAX),
            _optional(raw, "scale_start", _PERCENT),
            _optional(raw, "scale_end", _PERCENT),
            _optional(raw, "mode", 1),
            _optional(raw, "rebound", 1),
            unknown_tail,
        )
    if kind == _LAYER_KINDS.line_flow:
        return bodies.LineFlowLayer(
            speed,
            palette,
            integer(raw, "direction", 0, _BYTE),
            integer(raw, "random_points", 0, _BYTE),
            _indices(raw.get("points"), _BYTE, _BYTE, _PALETTE_MIN),
            _optional(raw, "range_start", _PERCENT),
            _optional(raw, "range_end", _PERCENT),
            _optional(raw, "mode", 1),
            _optional(raw, "colourful", 1),
            _optional(raw, "rebound"),
            unknown_tail,
        )
    if kind == _LAYER_KINDS.spread_gather:
        return bodies.SpreadGatherLayer(
            speed,
            palette,
            integer(raw, "mode", 0, _BYTE),
            integer(raw, "laps", 0, _BYTE),
            integer(raw, "direction", 0, _BYTE),
            _optional(raw, "range_start", _PERCENT),
            _optional(raw, "range_end", _PERCENT),
            _optional(raw, "style", 1),
            _optional(raw, "rebound", 1),
            unknown_tail,
        )
    if kind == _LAYER_KINDS.rotation:
        return bodies.RotationLayer(
            speed,
            palette,
            integer(raw, "direction", 0, _BYTE),
            integer(raw, "angle", 0, _WORD),
            _optional(raw, "rebound"),
            unknown_tail,
        )
    if kind == _LAYER_KINDS.random_breathing:
        return bodies.RandomBreathingLayer(
            speed,
            palette,
            integer(raw, "led_count", 0, _BYTE),
            integer(raw, "synchronised", 0, _BYTE),
            unknown_tail,
        )
    if kind == _LAYER_KINDS.meteor:
        return bodies.MeteorLayer(
            speed,
            palette,
            integer(raw, "direction", 0, _BYTE),
            integer(raw, "led_count", 0, _BYTE),
            integer(raw, "trail_length", 0, _BYTE),
            integer(raw, "interval_seconds", 0, _BYTE),
            integer(raw, "mode", 0, _BYTE),
            unknown_tail,
        )
    if kind == _LAYER_KINDS.random_gradient:
        return bodies.RandomGradientLayer(
            speed,
            palette,
            integer(raw, "block_min", 0, _BYTE),
            integer(raw, "block_max", 0, _BYTE),
            unknown_tail,
        )
    if kind in {_LAYER_KINDS.fade, _LAYER_KINDS.breathing, _LAYER_KINDS.flashing}:
        return bodies.SingleParameterLayer(kind, speed, palette, _optional(raw, "mode", 1), unknown_tail)
    raise EffectError(f"unknown native DIY layer kind {kind}")


def _paint(raw: Mapping[str, Any], capacity: int) -> bodies.PaintLayer | bodies.OpaqueLayer:
    if raw.get("type") == "opaque":
        return bodies.OpaqueLayer(integer(raw, "kind", 0, _BYTE), _hex(raw, "data"))
    if raw.get("type") != "paint":
        raise EffectError("native layer does not match the paint format")
    groups = []
    for value in _sequence(raw.get("groups"), "groups", 0, _WORD):
        group = _mapping(value)
        groups.append(
            bodies.PaintGroup(rgb(group.get("colour"), "paint colour"), _indices(group.get("indices"), capacity - 1))
        )
    return bodies.PaintLayer(
        tuple(groups),
        integer(raw, "action", 0, _BYTE),
        integer(raw, "speed", 0, _BYTE),
        integer(raw, "brightness", 0, _BYTE),
        integer(raw, "priority", 0, _BYTE),
        integer(raw, "duration", 0, _WORD),
        _hex(raw, "opaque"),
        _hex(raw, "data_opaque"),
        _hex(raw, "trailing"),
    )
