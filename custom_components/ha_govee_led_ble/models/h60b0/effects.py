"""Fades and combined scenes across the lamp's separate light sources."""

from collections.abc import Mapping, Sequence
from functools import partial
from typing import Any

from ...protocol.converters import PERCENT_MAX, Rgb
from ...protocol.frame import child, parse_child, parse_exact, rgb_node, schema_root, serialize
from ...protocol.transport import Upload
from ...protocol.writers.effect_bodies import EffectBodies, SpeedPage, Subtype, apply_speed, layered_scene
from ..catalogue import SceneOperation, scenes
from ..editing import Editor, EffectError, integer, rgb
from ..scenes import SceneRoute

_WIRE = schema_root("h60b0")
_MIN_COLOURS, _MAX_COLOURS = 2, 8


def _palette(parent: Any, speed: int, colours: tuple[Rgb, ...]) -> Any:
    palette = child(_WIRE.Palette, parent)
    palette.speed, palette.num_colours = speed, len(colours)
    palette.colours = [rgb_node(palette, colour) for colour in colours]
    return palette


def _body(target: str, speed: int, colours: tuple[Rgb, ...], *, sections: bool) -> bytes:
    root = _WIRE.SourceFadeBody()
    root.padding = []
    palette_size = 2 + 3 * len(colours)
    if sections:
        top = target == "top"
        body = root.body = child(_WIRE.Sections, root)
        body.top = child(_WIRE.Ripple, body)
        body.top.flow_speed, body.top.enabled = 50, int(top)
        body.side = child(_WIRE.SideZone, body)
        body.side.family = 1 if top else 2
        if top:
            body.top.family = _WIRE.Ripple.fixed_family
            body.top.fade = _palette(body.top, speed, colours)
        else:
            body.side.fade = _palette(body.side, speed, colours)
        body.len_top = 4 + palette_size if top else 3
        body.len_side = 1 if top else 1 + palette_size
        root.layout = body.len_top + body.len_side + 4
        size = root.layout + 2
    else:
        if target == "side":
            root.layout = 13
            body = root.body = child(_WIRE.Advanced, root)
            body.len_side = 1 + palette_size
            whole = body.side = child(_WIRE.Whole, body)
            size = 5 + body.len_side
        else:
            root.layout = 1
            whole = root.body = child(_WIRE.Whole, root)
            size = 2 + palette_size
        whole.fade = _palette(whole, speed, colours)
    return serialize(root, size)


def _ripple(param: bytes, pages: Sequence[SpeedPage], option: int | None) -> bytes:
    source = parse_exact(EffectBodies.RippleCatalogue, param)
    upload = _WIRE.RippleUpload()
    upload.len_side, upload.len_top = len(source.side._raw_body), source.len_top
    upload.side = parse_child(_WIRE.LayeredEffect, upload, source.side._raw_body)
    upload.top = parse_child(_WIRE.RippleSection, upload, source.top)
    upload.padding = []
    if option is not None:
        apply_speed([record.body for record in upload.side.records], pages, option)
        for page in pages:
            if 0 <= page.page < len(upload.top.records):
                ripple = upload.top.records[page.page].body
                if option < len(page.ripple_move):
                    ripple.movement_speed = page.ripple_move[option]
                if option < len(page.ripple_colour):
                    ripple.colour_speed = page.ripple_colour[option]
    return serialize(upload, 4 + upload.len_side + upload.len_top)


def _is_ripple(param: bytes) -> bool:
    return param.startswith(EffectBodies.RippleCatalogue.marker)


def _scene(param: bytes, pages: Sequence[SpeedPage], option: int | None) -> Upload:
    if _is_ripple(param):
        return Upload(Subtype.ripple_scene, _ripple(param, pages, option))
    return layered_scene(param, pages, option, compose=True)


SCENES = SceneRoute(operations=frozenset({SceneOperation.PLAIN, SceneOperation.COMPOSE}), compose=_scene)


def _encode_ripple(content: Mapping[str, Any]) -> bytes:
    scene = scenes("h60b0").get(str(content.get("target")))
    if scene is None or not _is_ripple(scene.param):
        raise EffectError("a ripple effect requires a combined scene")
    speed = content.get("speed")
    if speed is not None and not scene.accepts_speed(speed):
        raise EffectError("unsupported ripple speed index")
    return _ripple(scene.param, scene.speed_pages, speed)


def _encode_fade(content: Mapping[str, Any], *, sections: bool) -> bytes:
    if content.get("target") not in (("top", "side") if sections else ("whole", "side")):
        raise EffectError("unsupported source fade target")
    palette = content.get("palette")
    if not isinstance(palette, list) or not _MIN_COLOURS <= len(palette) <= _MAX_COLOURS:
        raise EffectError("source fades need two to eight colours")
    colours = tuple(rgb(item, "fade colour") for item in palette)
    return _body(content["target"], integer(content, "speed", 1, PERCENT_MAX), colours, sections=sections)


def _fades(kind: str, targets: Mapping[str, str], *, sections: bool) -> Editor:
    return Editor(
        lambda: {"fades": [{"id": key, "label": f"{target.title()} fade"} for key, target in targets.items()]},
        partial(_encode_fade, sections=sections),
        templates={
            key: {"kind": kind, "target": target, "speed": 50, "palette": [[255, 0, 0], [0, 0, 255]]}
            for key, target in targets.items()
        },
    )


SOURCE_FADES = _fades(
    "source_fade", {"template:h60b0:1:single:1": "whole", "template:h60b0:1:1:1": "side"}, sections=False
)
SECTION_FADES = _fades("section_fade", {"template:h60b0:3:0:2": "top", "template:h60b0:3:1:2": "side"}, sections=True)
RIPPLE = Editor(
    dict,
    _encode_ripple,
    Subtype.ripple_scene,
    {"template:h60b0:combined": {"kind": "ripple_compose", "target": "dracarys"}},
)
