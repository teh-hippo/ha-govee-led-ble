"""Saved native content becomes named layer settings; unknown wire fields are retained."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from typing import Any

from ..models.product import Resolved
from ..models.vocab import EffectKind, NativeFamily
from ..protocol.writers import native_bodies as bodies
from ..protocol.writers import single_palette_diy as single
from .content import (
    ACCUMULATION_KIND,
    DUAL_SECTION_KIND,
    NATIVE_DIY_KIND,
    NATIVE_PAINT_KIND,
    SIZED_PALETTE_KIND,
    EffectError,
    integer,
    rgb,
)

_BYTE = 0xFF
_WORD = 0xFFFF
_PERCENT = 100
_PALETTE_MIN = 1
_PALETTE_MAX = 8
_SIGNED_MIN = -128
_SIGNED_MAX = 127
_LAYER_KINDS = bodies.Layers.LayerKind


def decode(model: Resolved, content: Mapping[str, Any], *, scene: bool = False) -> bodies.Body:
    """The body of saved native content: a scene needs only its family's route; authored content also the lamp's
    permission for the family's body format."""
    family = model.native_families.get(integer(content, "family", 0, _WORD))
    if family is None or not (scene or family.body in model.effects):
        raise EffectError("native effect family is not supported by this identity")
    kind = family.body
    if kind is EffectKind.DUAL_SECTION:
        basic = content.get("basic")
        if (
            content.get("kind") != DUAL_SECTION_KIND
            or set(content) - ({"template"} if scene else set()) != {"kind", "family", "basic", "first", "second"}
            or not isinstance(basic, bool)
            or (basic and content["first"] is not None)
            or (content["first"] is None and content["second"] is None)
        ):
            raise EffectError("invalid native section selection")
        return bodies.DualBody(
            _section(model, content["first"], first=True),
            _section(model, content["second"], first=False),
            basic,
        )
    if kind is EffectKind.SIZED_PALETTE:
        if scene:
            raise EffectError("sized palette authoring does not replace a catalogue scene")
        return _sized_palette(family, content)
    if kind is EffectKind.ACCUMULATION:
        if content.get("kind") != ACCUMULATION_KIND:
            raise EffectError("native family requires accumulation content")
        direction = integer(content, "direction", 1, 2)
        returning = content.get("return_flag")
        if not isinstance(returning, bool):
            raise EffectError("return_flag must be a boolean")
        return bodies.AccumulationBody(
            integer(content, "speed", 1, _PERCENT),
            direction,
            returning,
            tuple(rgb(c, "palette") for c in _sequence(content.get("palette"), "palette", _PALETTE_MIN, _PALETTE_MAX)),
        )
    expected = NATIVE_DIY_KIND if kind is EffectKind.NATIVE_DIY else NATIVE_PAINT_KIND
    if content.get("kind") != expected:
        raise EffectError(f"native family requires {expected} content")
    if any(content.get(key) for key in ("projector_layers", "revision", "combined", "section_tail")):
        raise EffectError("native fields do not match this body's format")
    layers = _sequence(content.get("layers"), "layers", 1, _BYTE)
    if kind is EffectKind.NATIVE_PAINT:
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
    if kind is not EffectKind.NATIVE_DIY:
        raise EffectError("native family has no layer reader")
    return bodies.DiyBody(
        tuple(_diy(_mapping(layer)) for layer in layers),
        tuple(rgb(c, "background") for c in _sequence(content.get("backgrounds"), "backgrounds", 0, _BYTE)),
        integer(content, "background_brightness", 0, _BYTE),
        _hex(content, "opaque"),
    )


def _section(model: Resolved, value: object, *, first: bool) -> bodies.Section | None:
    if value is None:
        return None
    layer = _mapping(value)
    if set(layer) != {"effect", "speed", "palette", "parameter", "flag", "kelvin", "background"}:
        raise EffectError("invalid section fields")
    effect = integer(layer, "effect", 1, _BYTE)
    parameter = integer(layer, "parameter", 0, _BYTE)
    flag = integer(layer, "flag", 0, _BYTE)
    for preset in model.native_presets:
        if not isinstance(preset.body, bodies.DualBody):
            continue
        option = preset.body.first if first else preset.body.second
        if option is None or option.effect != effect or flag != option.flag:
            continue
        if option.kelvin:
            if layer["palette"] != [] or layer["background"] is not None:
                raise EffectError("a temperature section cannot take a palette")
            return bodies.Section(
                effect,
                integer(layer, "speed", 0, _PERCENT),
                parameter=integer(layer, "parameter", 1, _PERCENT),
                kelvin=integer(layer, "kelvin", model.commands.kelvin.low, model.commands.kelvin.high),
            )
        if parameter != option.parameter:
            continue
        integer(layer, "kelvin", 0, 0)
        if (option.background is None) != (layer["background"] is None):
            raise EffectError("invalid section background")
        background = None if option.background is None else rgb(layer["background"], "background")
        colours = _sequence(layer["palette"], "palette", _PALETTE_MIN, _PALETTE_MAX)
        return bodies.Section(
            effect,
            integer(layer, "speed", option.speed_min(first=first), _PERCENT),
            tuple(rgb(c, "palette") for c in colours),
            parameter,
            flag,
            background=background,
        )
    raise EffectError("unsupported effect or variation for this section")


def _sized_palette(family: NativeFamily, content: Mapping[str, Any]) -> bodies.SizedPaletteBody:
    required = {"kind", "family", "variant", "speed", "palette"}
    if content.get("kind") != SIZED_PALETTE_KIND or not required <= content.keys() <= required | {"direction"}:
        raise EffectError("native family requires closed sized palette content")
    variant = integer(content, "variant", 0, single.SIZED_VARIANT_MAX)
    selected = next((option for option in family.variants if option.variant == variant), None)
    if selected is None:
        raise EffectError("sized palette variant is not supported by this family")
    options = single.sized_directions(selected.variant)
    direction = None
    if options:
        value = content.get("direction")
        if value not in options:
            raise EffectError("unsupported sized palette direction")
        direction = single.Sized.Movement[value]
    elif "direction" in content:
        raise EffectError("this sized palette variant does not take a direction")
    palette = _sequence(content.get("palette"), "palette", selected.palette_min, single.SIZED_PALETTE_MAX)
    return bodies.SizedPaletteBody(
        selected.variant,
        integer(content, "speed", single.SIZED_SPEED_MIN, single.SIZED_SPEED_MAX),
        tuple(rgb(c, "palette") for c in palette),
        direction,
    )


def content(
    body: bodies.Body,
    family: int,
    template: Mapping[str, int] | None = None,
    speed: int | None = None,
    *,
    preset_id: int | None = None,
) -> dict[str, Any]:
    if isinstance(body, bodies.DualBody):
        return {
            "kind": DUAL_SECTION_KIND,
            "family": family,
            "basic": body.basic,
            "first": _section_content(body.first),
            "second": _section_content(body.second),
        }
    if isinstance(body, bodies.SizedPaletteBody):
        return {
            "kind": SIZED_PALETTE_KIND,
            "family": family,
            "variant": body.variant,
            "speed": body.speed,
            "palette": [list(colour) for colour in body.palette],
            **({"direction": single.Sized.Movement(body.direction).name} if body.direction is not None else {}),
        }
    if isinstance(body, bodies.AccumulationBody):
        return {
            "kind": ACCUMULATION_KIND,
            "family": family,
            "speed": body.speed,
            "direction": body.direction,
            "return_flag": body.return_flag,
            "palette": [list(colour) for colour in body.palette],
            "preset_id": preset_id,
        }
    if isinstance(body, bodies.PaintBody):
        return {
            "kind": NATIVE_PAINT_KIND,
            "family": family,
            "layers": [_paint_content(layer) for layer in body.layers],
            "background": list(body.background),
            "background_brightness": body.background_brightness,
            "show_type": body.show_type,
            "opaque": body.unknown_tail.hex(),
            "preset_id": preset_id,
            "template": dict(template) if template is not None else None,
            "speed_index": speed,
        }
    return {
        "kind": NATIVE_DIY_KIND,
        "family": family,
        "layers": [_diy_content(layer) for layer in body.layers],
        "backgrounds": [list(colour) for colour in body.backgrounds],
        "background_brightness": body.background_brightness,
        "opaque": body.unknown_tail.hex(),
        "preset_id": preset_id,
        "template": dict(template) if template is not None else None,
        "speed_index": speed,
    }


def _section_content(section: bodies.Section | None) -> dict[str, Any] | None:
    if section is None:
        return None
    return {
        **asdict(section),
        "palette": [list(c) for c in section.palette],
        "background": list(section.background) if section.background is not None else None,
    }


def _paint_content(layer: bodies.PaintLayer | bodies.OpaqueLayer) -> dict[str, Any]:
    if isinstance(layer, bodies.OpaqueLayer):
        return {"type": "opaque", "kind": layer.kind, "data": layer.unknown_data.hex()}
    return {
        "type": "paint",
        "groups": [{"colour": list(group.colour), "indices": list(group.indices)} for group in layer.groups],
        "action": layer.action,
        "speed": layer.speed,
        "brightness": layer.brightness,
        "priority": layer.priority,
        "duration": layer.duration,
        "opaque": layer.unknown_tail.hex(),
        "data_opaque": layer.unknown_data_tail.hex(),
        "trailing": layer.unknown_trailing.hex(),
    }


def _diy_content(layer: bodies.DiyLayer | bodies.OpaqueLayer) -> dict[str, Any]:
    if isinstance(layer, bodies.OpaqueLayer):
        return {"type": "opaque", "kind": layer.kind, "data": layer.unknown_data.hex()}
    fields = asdict(layer)
    fields["palette"] = [list(colour) for colour in layer.palette]
    fields["opaque"] = fields.pop("unknown_tail").hex()
    fields["type"] = "diy"
    fields["kind"] = (
        layer.kind
        if isinstance(layer, bodies.SingleParameterLayer)
        else int(
            {
                bodies.AreaFlowLayer: bodies.Layers.LayerKind.area_flow,
                bodies.LineFlowLayer: bodies.Layers.LayerKind.line_flow,
                bodies.SpreadGatherLayer: bodies.Layers.LayerKind.spread_gather,
                bodies.RotationLayer: bodies.Layers.LayerKind.rotation,
                bodies.RandomBreathingLayer: bodies.Layers.LayerKind.random_breathing,
                bodies.MeteorLayer: bodies.Layers.LayerKind.meteor,
                bodies.RandomGradientLayer: bodies.Layers.LayerKind.random_gradient,
            }[type(layer)]
        )
    )
    return fields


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
