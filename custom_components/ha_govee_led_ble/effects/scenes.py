"""Catalogue scene bodies as editable, shape-named content."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from kaitaistruct import KaitaiStructError, ValidationFailedError

from ..models.catalogue import Scene, SceneType
from ..models.editing import EffectError, integer, rgb
from ..models.product import Resolved
from ..models.vocab import SceneDirections
from ..protocol.frame import SharedValues, pack, parse, rgb_node, serialize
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
from .content import NATIVE_KINDS, SCENE_BUILTIN_KIND, SCENE_LAYERED_KIND, SCENE_PALETTE_KIND, canonical_hash
from .layers import scene_layer_content

_BYTE_MAX = 0xFF
_NIBBLE_MAX = 0x0F
_DIRECTION_MAX = 3
_SCENE_SETTINGS = {"speed_index", "colour_offset", "direction"}
_INLINE_LAYOUT = 1  # each step holds its own colour
_LONG_INLINE_COLOUR_STRIDE = 5
_RGB_CHANNELS = 3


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


def contents_edited(model: Resolved, content: Mapping[str, Any], scene: Scene) -> bool:
    """Whether more than the settings the scene offers was changed."""
    if content.get("kind") == SCENE_BUILTIN_KIND:
        return False
    chosen, own = (
        canonical_hash({key: value for key, value in each.items() if key not in _SCENE_SETTINGS})
        for each in (content, catalogue_content(model, scene))
    )
    return chosen != own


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
        return _encode_palette(model, content, scene)
    if kind == SCENE_LAYERED_KIND and scene.scene_type is SceneType.LAYERED:
        layers = content.get("layers")
        if not isinstance(layers, Sequence) or not layers:
            raise EffectError("scene layers must be a non-empty sequence")
        padding = integer(content, "padding_len", 0, _BYTE_MAX)
        return layered_effect_body(tuple(layer_from_content(value) for value in layers)) + bytes(padding)
    raise EffectError("scene content does not match the catalogue body")


def _palette_scene(param: bytes) -> Any:
    try:
        return parse(EffectBodies.PaletteScene, param)
    except (EOFError, KaitaiStructError, TypeError, ValueError, ValidationFailedError) as err:
        raise EffectError("scene palette body is invalid") from err


def _decode_palette(param: bytes) -> dict[str, Any]:
    root = _palette_scene(param)
    inline = root.layout == _INLINE_LAYOUT
    return {
        "kind": SCENE_PALETTE_KIND,
        "layout": int(root.layout),
        "colour_stride": int(root.colour_stride),
        "brightness_flag": bool(root.brightness_flag),
        "unknown_flag": bool(root.unknown_flag),
        "steps": [_inline_step(step, root.colour_stride) if inline else _step(step) for step in root.steps],
        "palette": [] if inline else [_rgb(colour) for colour in root.palette],
        "padding_len": len(root.padding),
    }


def _step(step: Any) -> dict[str, Any]:
    return {"colour": _rgb(step.colour), "value": step.value, "inline_colour": None, "unknown_stride_tail": None}


def _inline_step(step: Any, stride: int) -> dict[str, Any]:
    return _step(step.param) | {
        "inline_colour": _rgb(step.colour),
        "unknown_stride_tail": step.unknown_stride_tail if stride == _LONG_INLINE_COLOUR_STRIDE else None,
    }


def palette_choices(model: Resolved, scene: Scene) -> dict[str, int] | None:
    """How few and how many colours the scene may be edited to hold; None: its colours cannot be edited."""
    if model.scenes is None or (limits := model.scenes.palette_colours) is None:
        return None
    content = catalogue_content(model, scene)
    if content["kind"] != SCENE_PALETTE_KIND:
        return None
    steps = len(content["steps"])
    fewest, most = (steps, steps) if content["layout"] == _INLINE_LAYOUT else limits
    return {"fewest": fewest, "most": most}


def _encode_palette(model: Resolved, content: Mapping[str, Any], scene: Scene) -> bytes:
    """The lamp's own scene in the chosen colours, which are all that may differ from it."""
    limits = palette_choices(model, scene)
    if limits is None:
        raise EffectError("the scene's colours cannot be edited")
    root = _palette_scene(scene.param)
    inline = root.layout == _INLINE_LAYOUT
    colours = _sequence(content, "palette")
    if inline:
        colours = [step.get("inline_colour") for step in _sequence(content, "steps") if isinstance(step, Mapping)]
    chosen = [rgb(value, "scene colour") for value in colours]
    if _without_colours(_decode_palette(scene.param)) != _without_colours(content):
        raise EffectError("only a scene's colours can be edited")
    if not limits["fewest"] <= len(chosen) <= limits["most"]:
        raise EffectError(f"the scene takes {limits['fewest']} to {limits['most']} colours")
    size = len(scene.param)
    if inline:
        for step, colour in zip(root.steps, chosen, strict=True):
            step.colour = rgb_node(step, colour)
    else:
        size += _RGB_CHANNELS * (len(chosen) - root.num_palette)
        root.num_palette = len(chosen)
        root.palette = [rgb_node(root, colour) for colour in chosen]
    return serialize(root, size)


def _without_colours(content: Mapping[str, Any]) -> dict[str, Any]:
    kept = {
        key: content.get(key) for key in ("layout", "colour_stride", "brightness_flag", "unknown_flag", "padding_len")
    }
    return kept | {
        "steps": [
            {key: value for key, value in step.items() if key != "inline_colour"} if isinstance(step, Mapping) else step
            for step in _sequence(content, "steps")
        ]
    }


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
