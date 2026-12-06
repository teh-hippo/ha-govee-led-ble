"""Saved native content becomes named layer settings; unknown wire fields are retained."""

from collections.abc import Mapping, Sequence
from typing import Any

from ..models.vocab import EffectKind, Model
from ..protocol.writers import native_bodies as bodies
from .content import EffectError, integer, rgb

_BYTE = 0xFF
_WORD = 0xFFFF
_PERCENT = 100
_CATEGORY = {"single-layer": "effects", "multi-layered": "multi_layered", "advanced": "advanced"}


def categories(model: Model, catalogue: Mapping[str, Any]) -> frozenset[str]:
    """Studio's categories for the native templates whose family this identity takes authored content of."""
    return frozenset(
        _CATEGORY.get(template["category"], "effects")
        for template in catalogue["templates"]
        if (family := model.native_families.get(template["content"].get("family"))) is not None
        and family.body in model.effects
    )


def category(content: Mapping[str, Any], catalogue: Mapping[str, Any]) -> str:
    if content.get("template") is not None:
        return "scenes"
    preset = content.get("preset_id")
    if preset is not None:
        template = next(
            (
                t
                for t in catalogue["templates"]
                if t["content"].get("preset_id") == preset and t["content"].get("family") == content.get("family")
            ),
            None,
        )
        if template is not None:
            return _CATEGORY.get(template["category"], "effects")
    return "effects"


def decode(
    model: Model, content: Mapping[str, Any], catalogue: Mapping[str, Any], *, scene: bool = False
) -> bodies.Body:
    """The body of saved native content: a scene needs only its family's route; authored content also the lamp's
    permission for the family's body format."""
    if content.get("model") != model.sku:
        raise EffectError("native content belongs to another model")
    family = model.native_families.get(integer(content, "family", 0, _WORD))
    if family is None or not (scene or family.body in model.effects):
        raise EffectError("native effect family is not supported by this identity")
    kind = family.body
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
        tuple(_diy(_mapping(layer), catalogue["catalogue"]["limits"]) for layer in layers),
        tuple(rgb(c, "background") for c in _sequence(content.get("backgrounds"), "backgrounds", 0, _BYTE)),
        integer(content, "background_flag", 0, _BYTE),
        _hex(content, "opaque"),
    )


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


def _optional(raw: Mapping[str, Any], key: str, high: int = _BYTE) -> int:
    return integer({key: raw.get(key, 0)}, key, 0, high)


def _indices(value: object, high: int, count: int = _WORD) -> tuple[int, ...]:
    return tuple(integer({"point": p}, "point", 0, high) for p in _sequence(value, "points", 0, count))


def _diy(raw: Mapping[str, Any], limits: Mapping[str, Any]) -> bodies.DiyLayer | bodies.OpaqueLayer:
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
    return bodies.DiyLayer(
        kind,
        integer(raw, "speed", 0, _PERCENT),
        tuple(
            rgb(c, "palette")
            for c in _sequence(raw.get("palette"), "palette", limits["palette_min"], limits["palette_max"])
        ),
        _hex(raw, "parameters"),
        _optional(raw, "parameter"),
        _optional(raw, "flag"),
        _indices(raw.get("points", []), _BYTE, _BYTE),
        _optional(raw, "direction"),
        _optional(raw, "angle", _WORD),
        _hex(raw, "opaque"),
    )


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
