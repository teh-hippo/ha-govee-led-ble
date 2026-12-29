"""Catalogue scene bodies as editable, shape-named content."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from kaitaistruct import KaitaiStructError, ValidationFailedError

from ..models.catalogue import Scene, SceneType
from ..models.editing import EffectError, integer, rgb
from ..models.product import Resolved
from ..models.vocab import SceneDirections
from ..protocol.frame import SharedValues, child, pack, parse, rgb_node, serialize
from ..protocol.writers.effect_bodies import (
    FULL_WIDTH_TENTHS,
    EffectBodies,
    Layer,
    Movement,
    layered_effect_body,
    read_selection,
)
from ..protocol.writers.recolour import turned as turned_colour
from . import native
from .content import NATIVE_KINDS, SCENE_BUILTIN_KIND, SCENE_LAYERED_KIND, SCENE_PALETTE_KIND
from .layers import scene_layer_content

_BYTE_MAX = 0xFF
_NIBBLE_MAX = 0x0F
_DIRECTION_MAX = 3
_SHORT_INLINE_COLOUR_STRIDE = 3
_RGB_CHANNELS = 3
_PALETTE_STEP_SIZE = 5
_PALETTE_HEADER_SIZE = 2


def catalogue_content(
    model: Resolved, scene: Scene, body: bytes | None = None, speed: int | None = None, colour: int | None = None
) -> dict[str, Any]:
    """The scene as content.  A colour shift is named only where one other than the lamp's start is chosen."""
    content = _catalogue_content(model, scene, body, speed)
    offered = None if model.scenes is None else model.scenes.recolouring
    if offered is None or colour is None or colour == offered.start or colour not in offered.offsets:
        return content
    return content | {"colour_offset": colour} if model.scene_recolour(scene) else content


def _catalogue_content(model: Resolved, scene: Scene, body: bytes | None, speed: int | None) -> dict[str, Any]:
    param = scene.param if body is None else body
    speed_index = scene.speed_default if speed is None else speed
    template = {"scene_id": scene.template[0], "effect_id": scene.template[1]} if scene.template is not None else None
    if template is None or not param or model.scenes is None or model.scenes.by_selector(scene):
        return {"kind": SCENE_BUILTIN_KIND, "template": template, "speed_index": speed_index}
    if (directions := scene_directions(model, scene)) is not None:
        return {
            "kind": SCENE_BUILTIN_KIND,
            "template": template,
            "speed_index": speed_index,
            "direction": directions.of(param),
        }
    try:
        if scene.scene_type is SceneType.PALETTE:
            return {**_decode_palette(param), "template": template, "speed_index": speed_index}
        if scene.scene_type is SceneType.LAYERED:
            root = parse(EffectBodies.LayeredEffect, param)
            return {
                "kind": SCENE_LAYERED_KIND,
                "template": template,
                "layers": [scene_layer_content(record.body) for record in root.records],
                "speed_index": speed_index,
                "padding_len": len(root.padding),
            }
        if scene.scene_type is SceneType.NATIVE and scene.native_family is not None:
            family = model.native_families.get(scene.native_family)
            if family is not None and family.open_scene is not None:
                decoded = family.open_scene(family.from_catalogue(param))
                return native.content(decoded, scene.native_family, template, speed_index)
    except EOFError, EffectError, KaitaiStructError, TypeError, ValueError, ValidationFailedError:
        pass
    return {"kind": SCENE_BUILTIN_KIND, "template": template, "speed_index": speed_index}


def colour_choices(model: Resolved, scene: Scene) -> dict[str, Any] | None:
    """The colour shifts offered on one scene, each with a preview of its first colours."""
    recolour = model.scene_recolour(scene)
    if recolour is None:
        return None
    assert model.scenes is not None and model.scenes.recolouring is not None
    offered, colours = model.scenes.recolouring, recolour.colours(scene.param)
    return {
        "start": offered.start,
        "options": [
            {"offset": offset, "colours": [list(turned_colour(colour, offset)) for colour in colours]}
            for offset in offered.offsets
        ],
    }


def scene_directions(model: Resolved, scene: Scene) -> SceneDirections | None:
    """How to read and change the scene's direction, when its catalogue entry offers a choice."""
    if not scene.directions or scene.native_family is None:
        return None
    family = model.native_families.get(scene.native_family)
    return None if family is None else family.directions


def turned(model: Resolved, scene: Scene, direction: object) -> bytes | None:
    """The scene's body in the chosen direction; None: its own."""
    if direction is None:
        return None
    directions = scene_directions(model, scene)
    if directions is None or type(direction) is not int or direction not in scene.directions:
        raise EffectError("the scene does not offer this direction")
    body = directions.turned(scene.param, direction)
    return None if body == scene.param else body


def encode(model: Resolved, content: Mapping[str, Any], scene: Scene) -> bytes:
    kind = content.get("kind")
    if kind == SCENE_BUILTIN_KIND:
        return scene.param
    if kind in NATIVE_KINDS and scene.scene_type is SceneType.NATIVE:
        assert scene.native_family is not None
        family = model.native_families[scene.native_family]
        return family.to_catalogue(native.decode(model, content, scene=True).upload())
    if kind == SCENE_PALETTE_KIND and scene.scene_type is SceneType.PALETTE:
        return _encode_palette(content)
    if kind == SCENE_LAYERED_KIND and scene.scene_type is SceneType.LAYERED:
        layers = content.get("layers")
        if not isinstance(layers, Sequence) or not layers:
            raise EffectError("scene layers must be a non-empty sequence")
        padding = integer(content, "padding_len", 0, _BYTE_MAX)
        return layered_effect_body(tuple(layer_from_content(value) for value in layers)) + bytes(padding)
    raise EffectError("scene content does not match the catalogue body")


def _decode_palette(param: bytes) -> dict[str, Any]:
    try:
        root = parse(EffectBodies.PaletteScene, param)
    except (EOFError, KaitaiStructError, TypeError, ValueError, ValidationFailedError) as err:
        raise EffectError("scene palette body is invalid") from err
    if root.layout != 0:
        raise EffectError("layout-1 palette scene uploads are not supported")
    return {
        "kind": SCENE_PALETTE_KIND,
        "layout": 0,
        "colour_stride": int(root.colour_stride),
        "brightness_flag": bool(root.brightness_flag),
        "unknown_flag": bool(root.unknown_flag),
        "steps": [
            {"colour": _rgb(step.colour), "value": step.value, "inline_colour": None, "unknown_stride_tail": None}
            for step in root.steps
        ],
        "palette": [_rgb(colour) for colour in root.palette],
        "padding_len": len(root.padding),
    }


def _encode_palette(content: Mapping[str, Any]) -> bytes:
    layout = integer(content, "layout", 0, 1)
    if layout != 0:
        raise EffectError("layout-1 palette scene uploads are not supported")
    stride = integer(content, "colour_stride", 0, 7)
    if stride != _SHORT_INLINE_COLOUR_STRIDE:
        raise EffectError("scene palette colour stride does not match its layout")
    brightness = content.get("brightness_flag")
    if not isinstance(brightness, bool):
        raise EffectError("brightness_flag must be true or false")
    unknown_flag = content.get("unknown_flag", False)
    if not isinstance(unknown_flag, bool):
        raise EffectError("unknown_flag must be true or false")
    root = EffectBodies.PaletteScene()
    root.brightness_flag = brightness
    root.layout = layout
    root.unknown_flag = unknown_flag
    root.colour_stride = stride
    raw_steps = content.get("steps")
    if not isinstance(raw_steps, Sequence) or len(raw_steps) > _BYTE_MAX:
        raise EffectError("scene steps must be a sequence")
    root.num_steps = len(raw_steps)
    root.steps = []
    for raw in raw_steps:
        if not isinstance(raw, Mapping):
            raise EffectError("scene step must be a mapping")
        step = child(EffectBodies.PaletteStep, root)
        step.colour = rgb_node(step, rgb(raw.get("colour"), "scene step colour"))
        step.value = integer(raw, "value", 0, 0xFFFF)
        root.steps.append(step)
    palette_raw = content.get("palette", ())
    if not isinstance(palette_raw, Sequence) or isinstance(palette_raw, str):
        raise EffectError("scene palette must be a sequence")
    root.palette = []
    root.num_palette = len(palette_raw)
    root.palette = [rgb_node(root, rgb(value, "scene palette colour")) for value in palette_raw]
    root.padding = [0] * integer(content, "padding_len", 0, _BYTE_MAX)
    size = (
        _PALETTE_HEADER_SIZE
        + _PALETTE_STEP_SIZE * len(root.steps)
        + 1
        + _RGB_CHANNELS * len(root.palette)
        + len(root.padding)
    )
    try:
        return serialize(root, size)
    except (EOFError, KaitaiStructError, TypeError, ValueError, ValidationFailedError) as err:
        raise EffectError("scene palette content is invalid") from err


def with_brightness_algorithm(layer: Layer, algorithm: int) -> Layer:
    return replace(layer, layer_flags=pack(SharedValues.LayerFlags, layer.layer_flags, brightness_algorithm=algorithm))


def layer_from_content(raw: Mapping[str, Any]) -> Layer:
    try:
        area = _mapping(raw, "area")
        selection = _mapping(raw, "selection")
        distribution = _mapping(raw, "distribution")
        flags = pack(
            SharedValues.LayerFlags,
            0,
            brightness_algorithm=_optional_integer(raw, "brightness_algorithm", _NIBBLE_MAX),
            unknown_type_high=_optional_integer(raw, "unknown_type_high", 3),
            brightness_gradient=raw.get("brightness_gradient") is True,
            unknown_type_low=_optional_integer(raw, "unknown_type_low", 1),
        )
        return Layer(
            pack(
                SharedValues.AppliedArea,
                0,
                width_tenths=integer(area, "width_tenths", 0, FULL_WIDTH_TENTHS),
                start_tenths=integer(area, "start_tenths", 0, _NIBBLE_MAX),
            ),
            read_selection(bytes(integer(selection, key, 0, _BYTE_MAX) for key in ("type", "param_1", "param_2"))),
            flags,
            tuple(_brightness(value) for value in _sequence(raw, "brightness_patterns")),
            pack(
                SharedValues.Distribution,
                0,
                backwards=distribution.get("backwards") is True,
                unknown_extensions=_optional_integer(distribution, "unknown_extensions", 7),
                method=integer(distribution, "method", 0, _NIBBLE_MAX),
            ),
            integer(raw, "colour_speed", 0, _BYTE_MAX),
            integer(raw, "colour_retention", 0, _BYTE_MAX),
            tuple(rgb(value, "layer colour") for value in _sequence(raw, "palette")),
            (
                _movement(_mapping(raw, "selected_movement")),
                _movement(_mapping(raw, "overall_movement")),
            ),
            integer(raw, "priority", 0, _BYTE_MAX),
            bytes.fromhex(str(raw.get("excess", ""))),
        )
    except (KeyError, TypeError, ValueError) as err:
        if isinstance(err, EffectError):
            raise
        raise EffectError(f"layer is invalid: {err}") from err


def _brightness(value: Any) -> tuple[int, int, int, int, int, int]:
    raw = _mapping({"value": value}, "value")
    return (
        integer(raw, "scope_high", 0, _BYTE_MAX),
        integer(raw, "scope_low", 0, _BYTE_MAX),
        integer(raw, "order", 0, max(SharedValues.BrightnessOrder)),
        integer(raw, "change_speed", 0, _BYTE_MAX),
        integer(raw, "brightest_retention", 0, _BYTE_MAX),
        integer(raw, "darkest_retention", 0, _BYTE_MAX),
    )


def _movement(raw: Mapping[str, Any]) -> Movement:
    flags = pack(
        SharedValues.MovementFlags,
        0,
        unknown_high=_optional_integer(raw, "unknown_high", 7),
        enabled=raw.get("enabled") is True,
        unknown_middle=_optional_integer(raw, "unknown_middle", 1),
        enter_exit_effect=raw.get("enter_exit") is True,
        direction=integer(raw, "direction", 0, _DIRECTION_MAX),
    )
    return Movement(flags, integer(raw, "distance", 0, _BYTE_MAX), integer(raw, "speed", 0, _BYTE_MAX))


def _mapping(value: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    found = value[key]
    if not isinstance(found, Mapping):
        raise EffectError(f"{key} must be a mapping")
    return found


def _sequence(value: Mapping[str, Any], key: str) -> Sequence[Any]:
    found = value[key]
    if not isinstance(found, Sequence) or isinstance(found, str):
        raise EffectError(f"{key} must be a sequence")
    return found


def _optional_integer(raw: Mapping[str, Any], key: str, high: int) -> int:
    return 0 if key not in raw else integer(raw, key, 0, high)


def _rgb(value: Any) -> list[int]:
    return [value.red, value.green, value.blue]
